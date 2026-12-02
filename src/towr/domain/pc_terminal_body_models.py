"""Actual C38 terminal anatomy, separate from ordinary Wounds20/21.

The native owner binds this retained bank to its accepted mortality sources.
Queries add no Conditions, numerical penalties, equipment drops or healing.
"""
from dataclasses import fields,replace

from towr.domain.pc_melee_models import PcWeaponHand


def _bank(body):
    bank=getattr(body,'terminal_body',())
    if type(bank) is not tuple:
        raise TypeError('terminal body retains its exact immutable application tuple')
    return bank


def validate_terminal_body(body)->None:
    bank=_bank(body)
    if not bank:return
    from towr.domain.faith_morr_death_models import MorrTerminalWoundApplication
    from towr.domain.injury_models import CharacterInjuryState,WoundRecord
    if type(body.actor_id) is not str or not body.actor_id.strip():
        raise TypeError('terminal body retains its actual nonempty actor identifier')
    if type(body.injury) is not CharacterInjuryState or replace(body.injury)!=body.injury:
        raise TypeError('terminal body requires its actual complete Character injury')
    sequences=set();causes=set();sources=set()
    mutable_flags={'treated','effect_resolved','healed'}
    for application in bank:
        from towr.domain.pc_miracle_life_models import MorrReturnedBodyApplication
        if type(application) is MorrReturnedBodyApplication:
            if replace(application)!=application or application.target_id!=body.actor_id:
                raise ValueError('returned body changed its actual paid life or actor')
            previous=application.transition.after.wounds
            if len(body.injury.wounds)<len(previous):
                raise ValueError('returned body cannot erase its earlier injury history')
            for old,current in zip(previous,body.injury.wounds):
                if any(type(getattr(old,item.name)) is not type(getattr(current,item.name))
                        or getattr(old,item.name)!=getattr(current,item.name)
                        for item in fields(WoundRecord) if item.name not in mutable_flags):
                    raise ValueError('returned body replaced an intrinsic earlier injury source')
            continue
        if type(application) is not MorrTerminalWoundApplication or replace(application)!=application:
            raise TypeError('terminal body retains complete canonical terminal Wound applications')
        receipt=application.source
        sequence=application.wound_sequence
        if receipt.target_id!=body.actor_id or application.facts.target_id!=body.actor_id:
            raise ValueError('terminal body cannot borrow another actual actor source')
        if (sequence in sequences or receipt.cause_key in causes or receipt.source_id in sources):
            raise ValueError('terminal body cannot repeat or alias an actual Wound application')
        sequences.add(sequence);causes.add(receipt.cause_key);sources.add(receipt.source_id)
        if type(sequence) is not int or not 1<=sequence<=len(body.injury.wounds):
            raise ValueError('terminal anatomy requires its actual current Wound record')
        current=body.injury.wounds[sequence-1]
        original=receipt.state.wounds[sequence-1]
        if type(current) is not WoundRecord or replace(current)!=current:
            raise TypeError('terminal body retains its canonical current Wound record')
        if not application.facts.matches_wound(current):
            raise ValueError('terminal body facts conflict with the actual current Wound entry')
        if application.restoration is not None and not current.healed:
            raise ValueError('restored terminal anatomy requires the actual healed Wound record')
        for item in fields(WoundRecord):
            if item.name in mutable_flags:continue
            actual=getattr(current,item.name);expected=getattr(original,item.name)
            if type(actual) is not type(expected) or actual!=expected:
                raise ValueError('terminal body replaced its intrinsic Wound source')
        # Treatment/healing alters the Wound flags, not its actual acquired
        # physical damage. Both present and original flags retain exact types.
        if any(type(getattr(current,name)) is not bool for name in mutable_flags):
            raise TypeError('terminal body retains exact current Wound flags')


def terminal_body_hands(body)->tuple[PcWeaponHand,...]:
    bank=_bank(body)
    return tuple(side for side in PcWeaponHand if all(
        any(hand.value==side.value for hand in application.current_facts.usable_hands)
        for application in bank))


def terminal_body_excluded_sides(body,excluded_kinds):
    """Actual absent/crushed limbs participate in anatomical side selection.

    No ordinary Wound20/21 body fact is invented for a C38 injury.
    A crushed arm is still present; it is excluded only for usable-arm queries.
    """
    from towr.domain.pc_heavy_wound_models import PcBodyFactKind as K
    from towr.domain.faith_terminal_wound_models import MorrLimb
    missing={limb for application in _bank(body) for limb in application.current_facts.severed_limbs}
    crushed={limb for application in _bank(body) for limb in application.current_facts.crushed_limbs}
    blocked=set()
    for side,arm,leg in ((PcWeaponHand.LEFT,MorrLimb.LEFT_ARM,MorrLimb.LEFT_LEG),
            (PcWeaponHand.RIGHT,MorrLimb.RIGHT_ARM,MorrLimb.RIGHT_LEG)):
        if (K.LOST_ARM in excluded_kinds and arm in missing
                or K.UNUSABLE_ARM in excluded_kinds and arm in crushed
                or K.LOST_LEG in excluded_kinds and leg in missing):
            blocked.add(side)
    return blocked


def terminal_body_allows_actions(body)->bool:
    return all(application.current_facts.conscious and application.current_facts.voluntary_actions_allowed
        for application in _bank(body))


def terminal_body_allows_movement(body)->bool:
    return all(application.current_facts.conscious and application.current_facts.voluntary_movement_allowed
        for application in _bank(body))


def terminal_body_conscious(body)->bool:
    return all(application.current_facts.conscious for application in _bank(body))


def retain_returned_body(body,terminal):
    """A new ward's Wound bank cannot erase the independent restored life."""
    from towr.domain.pc_miracle_life_models import MorrReturnedBodyApplication
    if any(type(row) is MorrReturnedBodyApplication for row in terminal):return terminal
    return (*tuple(row for row in _bank(body) if type(row) is MorrReturnedBodyApplication),*terminal)


def mortal_wound_applications(body):
    from towr.domain.faith_morr_death_models import MorrTerminalWoundApplication
    return tuple(row for row in _bank(body) if type(row) is MorrTerminalWoundApplication)
