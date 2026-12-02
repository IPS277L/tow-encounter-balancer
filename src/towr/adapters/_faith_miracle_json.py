"""Current concrete Miracle permissions, without commands or future results."""
from dataclasses import replace

from towr.domain.faith_miracle_models import FaithMiracleOffer, MiracleCost, MiracleTiming
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_terminal_wound_models import MorrLimb
from towr.domain.talent_models import DeityId
from towr.domain.weapon_inventory_models import WeaponGrip


_OFFER_REQUIRED = {'id', 'gm_confirmation_id', 'deity', 'timing', 'cost', 'recoveries'}
_RECOVERY_REQUIRED = {'id', 'target_id', 'wound_sequences', 'profile_wounds', 'regrown_limbs',
    'still_breathing_confirmed', 'body_recoverable_confirmed'}
_RETURN_FIELDS = {'id', 'target_id', 'wound_sequences', 'profile_wounds', 'regrown_limbs',
    'body_function', 'body_restoration_confirmed'}
_BODY_FIELDS = {'conscious', 'usable_hands', 'voluntary_actions_allowed', 'voluntary_movement_allowed'}


def _closed(raw, required, optional, label):
    if type(raw) is not dict:
        raise TypeError(label + ' requires its exact JSON object')
    if not required <= raw.keys() or raw.keys() - required - optional:
        raise ValueError(label + ' requires its closed declared fields')
    return raw


def _body_function(raw):
    from towr.adapters._faith_json import _array, _enum
    from towr.domain.faith_miracle_healing_models import MiracleBodyFunction
    body = _closed(raw, _BODY_FIELDS, set(), 'Miracle body function')
    return MiracleBodyFunction(body['conscious'],
        tuple(_enum(hand, WeaponGrip, 'Miracle usable hand')
            for hand in _array(body['usable_hands'], 'Miracle usable hands')),
        body['voluntary_actions_allowed'], body['voluntary_movement_allowed'])


def _body_function_document(body):
    from towr.domain.faith_miracle_healing_models import MiracleBodyFunction
    if type(body) is not MiracleBodyFunction or not _same(body, replace(body)):
        raise TypeError('Miracle output retains its actual typed body function')
    return dict(conscious=body.conscious, usable_hands=[hand.value for hand in body.usable_hands],
        voluntary_actions_allowed=body.voluntary_actions_allowed,
        voluntary_movement_allowed=body.voluntary_movement_allowed)


def _repair_document(value):
    return dict(id=value.id, target_id=value.target_id,
        wound_sequences=list(value.wound_sequences), profile_wounds=value.profile_wounds,
        regrown_limbs=[limb.value for limb in value.regrown_limbs])


def parse_faith_miracle_offers(raw) -> tuple[FaithMiracleOffer, ...]:
    from towr.adapters._faith_json import _array, _enum
    if raw is None:
        return ()
    from towr.domain.faith_miracle_healing_models import ShallyaMiracleRecovery
    from towr.domain.faith_miracle_revival_models import MorrMiracleReturn
    offers = []
    for row in _array(raw, 'Miracle offers'):
        row = _closed(row, _OFFER_REQUIRED, {'actor_ids', 'returns','reinforcements'}, 'Miracle offer')
        recoveries = []
        for value in _array(row['recoveries'], 'Miracle recoveries'):
            value = _closed(value, _RECOVERY_REQUIRED, {'body_function'}, 'Shallya Miracle recovery')
            body = value.get('body_function')
            if body is not None:
                body = _body_function(body)
            recoveries.append(ShallyaMiracleRecovery(value['id'], value['target_id'],
                tuple(_array(value['wound_sequences'], 'Miracle Wound sequences')), value['profile_wounds'],
                tuple(_enum(limb, MorrLimb, 'Miracle regrown limb')
                    for limb in _array(value['regrown_limbs'], 'Miracle regrown limbs')),
                value['still_breathing_confirmed'], value['body_recoverable_confirmed'], body))
        returns = []
        for value in _array(row.get('returns', []), 'Morr Miracle returns'):
            value = _closed(value, _RETURN_FIELDS, set(), 'Morr Miracle return')
            returns.append(MorrMiracleReturn(value['id'], value['target_id'],
                tuple(_array(value['wound_sequences'], 'Morr return Wound sequences')), value['profile_wounds'],
                tuple(_enum(limb, MorrLimb, 'Morr regrown limb')
                    for limb in _array(value['regrown_limbs'], 'Morr regrown limbs')),
                _body_function(value['body_function']), value['body_restoration_confirmed']))
        from towr.adapters._faith_reinforcement_json import parse_reinforcements
        from towr.adapters.ranged_json_errors import RangedInputError
        reinforcements=parse_reinforcements(row.get('reinforcements',[]),path='/miracle_offers/reinforcements',error_type=RangedInputError)
        offers.append(FaithMiracleOffer(row['id'], row['gm_confirmation_id'],
            _enum(row['deity'], DeityId, 'Miracle deity'),
            _enum(row['timing'], MiracleTiming, 'Miracle timing'),
            _enum(row['cost'], MiracleCost, 'Miracle cost'), tuple(recoveries),
            tuple(_array(row.get('actor_ids', []), 'Miracle allowed actors')), returns=tuple(returns),reinforcements=reinforcements))
    return tuple(offers)


def faith_miracle_offers_document(offers: tuple[FaithMiracleOffer, ...]) -> list[dict]:
    if type(offers) is not tuple:
        raise TypeError('Miracle output retains its exact immutable offer bank')
    document = []
    for offer in offers:
        if type(offer) is not FaithMiracleOffer or not _same(offer, replace(offer)):
            raise TypeError('Miracle output retains its canonical complete typed offer')
        recoveries = []
        for recovery in offer.recoveries:
            row = _repair_document(recovery)
            row.update(still_breathing_confirmed=recovery.still_breathing_confirmed,
                body_recoverable_confirmed=recovery.body_recoverable_confirmed)
            body = recovery.body_function
            if body is not None:
                row['body_function'] = _body_function_document(body)
            recoveries.append(row)
        row = dict(id=offer.id, gm_confirmation_id=offer.gm_confirmation_id, deity=offer.deity.value,
            timing=offer.timing.value, cost=offer.cost.value, recoveries=recoveries)
        if offer.actor_ids:
            row['actor_ids'] = list(offer.actor_ids)
        if offer.reinforcements:
            from towr.adapters._faith_reinforcement_json import reinforcements_document
            row['reinforcements']=reinforcements_document(offer.reinforcements)
        if offer.returns:
            returns = []
            for value in offer.returns:
                item = _repair_document(value)
                item.update(body_function=_body_function_document(value.body_function),
                    body_restoration_confirmed=value.body_restoration_confirmed)
                returns.append(item)
            row['returns'] = returns
        document.append(row)
    return document
