"""One physical Flying Carpet and declared rider transitions (GM1.1 VI89)."""
from dataclasses import dataclass, replace

from towr.domain.condition_models import Condition
from towr.domain.pc_battlefield_models import PcBattlefieldState,battlefield_is_midair
from towr.domain.pc_mount_models import CarpetMount,PcMountedState
from towr.domain.turn_models import CombatRoundState


CARPET_RULE_ID='RULE-MAGIC-ITEM-007:flying-carpet'


def rides_flying_carpet(state,actor):
    return any(row.actor_id==actor and row.mount is CarpetMount.FLYING_CARPET
        and row.mounted and carpet_body_has_access(state,row) for row in state.mounts)


def carpet_body_has_access(state,member):
    """The bank owns one physical carpet; focusing a body cannot duplicate it."""
    if member.carpet_body_id is None:
        return True
    from towr.domain.pc_bilocation_combat import current_bilocation_target
    body=current_bilocation_target(state,member.actor_id)
    return body is not None and body.body_id==member.carpet_body_id


def bilocation_carpet_falling_body(state,field,bodies):
    """The unsupported body loses physical support at the appearance itself."""
    actor=bodies.source.caster_id
    member=next((row for row in state.mounts if row.actor_id==actor
        and row.mount is CarpetMount.FLYING_CARPET),None)
    if member is None:return None
    from towr.domain.pc_enchanted_drinks_models import actor_enchanted_items
    from towr.domain.pc_bilocation_models import BilocationBody
    from towr.domain.bilocation_impact_models import BilocationImpactTarget
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids,pc_npc_creature_source
    from towr.domain.faith_creature_source_models import FullCreatureSource
    if actor in pc_npc_actor_ids(state):
        creature=pc_npc_creature_source(state,actor)
        if type(creature) is FullCreatureSource and creature.can_fly:return None
    chosen=actor_enchanted_items(state,actor).carpet_body
    unsupported=tuple(row for body,row in ((BilocationBody.FIRST,bodies.first),(BilocationBody.SECOND,bodies.second))
        if (body is not chosen or not member.mounted) and battlefield_is_midair(field,row.placement.entity_id))
    if not unsupported:return None
    # A previously grounded, dismounted caster can only create one unsupported
    # body. A riding caster always gives support to exactly one physical body.
    if len(unsupported)!=1:raise ValueError('Bilocation appearance requires one actual unsupported body')
    return BilocationImpactTarget(bodies.effect,unsupported[0].placement.entity_id)


def pending_bilocation_carpet_fall(state):
    from towr.domain.pc_bilocation_combat import PcBilocationAppearance
    from towr.domain.pc_falling_models import PcFallingProof
    from towr.domain.pc_portal_forced_movement_models import PcPortalForcedMovementProof
    from towr.domain.faith_portal_forced_models import PortalForcedPhase
    if state.pending or state.pending_wound is not None:return None
    used={row.request.dismount_history_index for row in state.history if type(row) is PcFallingProof}
    used.update(row.producer_index for row in state.history if type(row) is PcPortalForcedMovementProof
        and row.phase is PortalForcedPhase.FALL)
    return next(((index,row) for index,row in enumerate(state.history)
        if type(row) is PcBilocationAppearance and row.falling_body is not None and index not in used),None)


def carpet_mounts_after_bilocation(state,bank,proof,*,index=None):
    """Commit appearance or disappearance against the same physical item bank."""
    from towr.domain.pc_bilocation_combat import (
        PcBilocationAppearance,PcBilocationRevealProof,PcBilocationEnd,bilocation_body_targets,
        _survivor_after_reveal,
    )
    from towr.domain.pc_bilocation_models import BilocationBody
    if type(proof) is PcBilocationAppearance:
        actor=proof.bodies.source.caster_id
        member=next((row for row in bank if row.actor_id==actor and row.mount is CarpetMount.FLYING_CARPET),None)
        if member is None:return bank
        from towr.domain.pc_enchanted_drinks_models import actor_enchanted_items
        body=actor_enchanted_items(state,actor).carpet_body
        if body is None:raise ValueError('Flying Carpet requires its actual Bilocation body')
        body_id=actor if body is BilocationBody.FIRST else proof.bodies.second.placement.entity_id
        return tuple(replace(row,carpet_body_id=body_id) if row is member else row for row in bank)
    if type(proof) not in (PcBilocationRevealProof,PcBilocationEnd):return bank
    survivor=proof.survivor if type(proof) is PcBilocationEnd else _survivor_after_reveal(proof)
    actor=survivor.effect.caster_id
    member=next((row for row in bank if row.actor_id==actor and row.mount is CarpetMount.FLYING_CARPET),None)
    if member is None:return bank
    if member.mounted and member.carpet_body_id!=survivor.body_id:
        if index is not None:
            from towr.domain.pc_morr_body_models import MorrPhysicalView
            state=MorrPhysicalView(state,{'history':state.history[:index]})
        placement=next(placement for placement,body in bilocation_body_targets(state,actor).items()
            if body.body_id==member.carpet_body_id)
        member_after=replace(member,mounted=False,carpet_body_id=None,
            carpet_zone_id=proof.before.spatial.placement_for(placement).zone_id)
    else:
        member_after=replace(member,carpet_body_id=None)
    return tuple(member_after if row is member else row for row in bank)


def carpet_after_rift_departure(state,actor):
    member=next((row for row in state.mounts if row.actor_id==actor
        and row.mount is CarpetMount.FLYING_CARPET),None)
    if member is None or member.carpet_body_id is None:return None
    if member.mounted and not carpet_body_has_access(state,member):
        from towr.domain.pc_bilocation_combat import bilocation_body_targets
        placement=next(placement for placement,body in bilocation_body_targets(state,actor).items()
            if body.body_id==member.carpet_body_id)
        return replace(member,mounted=False,carpet_body_id=None,
            carpet_zone_id=state.battlefield.spatial.placement_for(placement).zone_id)
    return replace(member,carpet_body_id=None)


def _shared_move(field,actor):
    """The declared mounting operation consumes the actor's incidental move."""
    if actor in field.spatial.free_move_used_entity_ids:
        raise ValueError('Flying Carpet cannot consume a second free movement')
    return replace(field,spatial=replace(field.spatial,free_move_used_entity_ids=(
        *field.spatial.free_move_used_entity_ids,actor)))


@dataclass(frozen=True,slots=True)
class PcCarpetMoveProof:
    id:str
    history_index:int
    source_round:CombatRoundState
    previous_mount:PcMountedState
    mount:PcMountedState
    previous_battlefield:PcBattlefieldState
    battlefield:PcBattlefieldState

    def __post_init__(self):
        if type(self.id) is not str or not self.id.strip() or type(self.history_index) is not int or self.history_index<0:
            raise TypeError('Flying Carpet movement retains exact source identity')
        for value,kind in ((self.source_round,CombatRoundState),(self.previous_mount,PcMountedState),
                (self.mount,PcMountedState),(self.previous_battlefield,PcBattlefieldState),
                (self.battlefield,PcBattlefieldState)):
            if type(value) is not kind:
                raise TypeError('Flying Carpet movement retains its exact clock and physical source')
            replace(value)
        turn=self.source_round.active_turn
        if turn is None or turn.actor_id!=self.actor_id or turn.action_slots:
            raise ValueError('Flying Carpet movement needs its current free-movement phase')
        if self.previous_mount.mount is not CarpetMount.FLYING_CARPET:
            raise ValueError('Flying Carpet transition requires the actual enchanted item')
        zone=self.previous_battlefield.spatial.placement_for(self.actor_id).zone_id
        if battlefield_is_midair(self.previous_battlefield,self.actor_id):
            raise ValueError('voluntary Flying Carpet mounting or dismounting needs a ground position')
        previous=self.previous_mount
        expected=(replace(previous,mounted=False,carpet_zone_id=zone) if previous.mounted else
            replace(previous,mounted=True,carpet_zone_id=None))
        if (not previous.mounted and previous.carpet_zone_id!=zone or self.mount!=expected
                or self.battlefield!=_shared_move(self.previous_battlefield,self.actor_id)):
            raise ValueError('Flying Carpet moved without actual rider access and free-move expense')

    @property
    def actor_id(self):return self.previous_mount.actor_id

    @property
    def applied_rule_ids(self):return (CARPET_RULE_ID,'RULE-COMBAT-014:free-movement')


def expected_pc_carpet_move(state):
    if state.battlefield is None or state.pending or state.pending_wound is not None             or state.magic_pending is not None or state.casting_window is not None             or state.ongoing_dispel_window is not None or state.interceptions:
        return None
    turn=state.round_state.active_turn
    if turn is None or turn.action_slots:return None
    actor=turn.actor_id
    previous=next((row for row in state.mounts if row.actor_id==actor and row.mount is CarpetMount.FLYING_CARPET),None)
    if previous is None or not carpet_body_has_access(state,previous):return None
    from towr.domain.pc_enchanted_drinks_models import actor_enchanted_items
    declaration=actor_enchanted_items(state,actor)
    rounds=(declaration.carpet_dismount_rounds if previous.mounted else declaration.carpet_mount_rounds)
    if state.round_state.round_number not in rounds:return None
    field=state.battlefield
    if actor in field.spatial.free_move_used_entity_ids or battlefield_is_midair(field,actor):return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_pit_of_despair_models import pit_burial
    if (not _available_body(state,actor) or pit_burial(state,actor) is not None
            or any(pc_actor_injury(state,actor).conditions.has(condition)
                for condition in (Condition.PRONE,Condition.BROKEN))):
        return None
    from towr.domain.pc_justice_models import pc_justice_defeated_actor_ids
    if actor in pc_justice_defeated_actor_ids(state):return None
    zone=field.spatial.placement_for(actor).zone_id
    if not previous.mounted and previous.carpet_zone_id!=zone:return None
    changed=(replace(previous,mounted=False,carpet_zone_id=zone) if previous.mounted else
        replace(previous,mounted=True,carpet_zone_id=None))
    return PcCarpetMoveProof(f'{state.source.id}:r{state.round_state.round_number}:{actor}:carpet',
        len(state.history),state.round_state,previous,changed,field,_shared_move(field,actor))


def project_pc_carpet_move(state,proof):
    from towr.domain._pc_projection_common import _same
    _same(proof,expected_pc_carpet_move(state),'Flying Carpet transition changed its actual source or position')
    return dict(mounts=tuple(proof.mount if row.actor_id==proof.actor_id else row for row in state.mounts),
        battlefield=proof.battlefield)
