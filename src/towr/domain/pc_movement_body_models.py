"""The existing incidental anatomy price for actual physical movement.

The phase owner proves that movement happened. This helper neither moves an
actor nor charges an action, a movement allowance, a wound or Fate.
"""
from towr.domain.faith_prayer_test_models import _same


def apply_pc_movement_body_price(before, updates, actor, identifier):
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_character_body
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_drowned_prayer_models import _put_injury
    view = MorrPhysicalView(before, dict(updates))
    previous = pc_actor_injury(view, actor)
    if type(previous) is not CharacterInjuryState:
        return
    after = pc_injury_after_hand_use(view, actor, None, ())
    if _same(after, previous):
        return
    protections = list(getattr(view, 'morr_protections', ()))
    ledger = next((row for row in protections if row.target_id == actor), None)
    if ledger is not None:
        from towr.domain.faith_morr_body_use_models import MorrBodyUse, MorrBodyUseKind
        from towr.domain.faith_morr_death_models import append_morr_mortality
        body = pc_actor_character_body(view, actor)
        receipt = MorrBodyUse(identifier, actor, previous, MorrBodyUseKind.MOVEMENT, (), body.body_facts)
        if not _same(receipt.state, after):
            raise ValueError('movement medical suppression needs its complete shared mortality body-use source')
        protections[protections.index(ledger)] = append_morr_mortality(ledger, receipt)
        updates['morr_protections'] = tuple(protections)
    _put_injury(before, updates, actor, after)
