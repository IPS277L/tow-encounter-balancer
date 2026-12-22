"""Actual paid summons, independent physical bodies and end-of-battle expiry.

The source roster is immutable. New actors belong to this explicit bank and
join the ordinary turn queue only at the next round, as accepted in C33.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_summon_models import (
    SummonedNpcSource, SummonedNpcState, SummonedNpcHistory, SummonedNpcBattleEnd,
    initial_summoned_npc_state,
)

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


@dataclass(frozen=True, slots=True)
class PcSummonPrayerEffect:
    source: PaidPrayerEffectSource
    creature: SummonedNpcSource = field(init=False)

    def __post_init__(self):
        creature=SummonedNpcSource(self.source)
        from towr.domain.pc_battlefield_models import battlefield_is_midair
        if battlefield_is_midair(self.source.activation_battlefield,creature.summoner_id):
            raise ValueError('Howl requires an accessible Close arrival for the actual ground creature')
        object.__setattr__(self,'creature',creature)


def prepare_pc_summon(before, action):
    effect=PcSummonPrayerEffect(PaidPrayerEffectSource(
        action.prayer,action.prayer.observance,before.battlefield))
    from towr.domain.pc_portal_prayer_models import pc_portal_sides
    pc_summon_arrival_sides(before.source.battlefield.faith_context,pc_portal_sides(before),effect.creature)
    return effect


def pc_summon_arrival_sides(context, sides, creature):
    """C52: derive the new body side from the actual paid arrival prefix."""
    scene=context.portal_scene
    if scene is None:return ()
    zone=creature.initial_placement.zone_id
    relevant=tuple(offer.shape.boundary_id for offer in scene.boundaries if zone in offer.shape.zone_ids)
    known=tuple(row for row in sides if row.actor_id==creature.summoner_id)
    if relevant and not context.summon_arrival_same_portal_side_confirmed:
        raise ValueError('Howl at a Portal boundary needs its explicit same-side arrival confirmation')
    if not context.summon_arrival_same_portal_side_confirmed:return ()
    if any(not any(row.boundary_id==boundary and row.zone_id==zone for row in known) for boundary in relevant):
        raise ValueError('confirmed summon arrival still needs its summoner actual current Portal side')
    from towr.domain.faith_portal_scene_models import PortalActorSideFact
    return tuple(PortalActorSideFact(creature.actor_id+':arrival-side:'+row.boundary_id,
        context.gm_confirmation_id,row.boundary_id,creature.actor_id,zone,row.side)
        for row in known if row.zone_id==zone)


def summon_battlefield(field, creature):
    if not _same(field,creature.prayer.activation_battlefield):
        raise ValueError('summon insertion changed its actual paid spatial prefix')
    # Close is not transitive: the accepted appearance is Close to its owner.
    return creature.initial_battlefield


def apply_pc_summon(before,proof,updates):
    creature=proof.effect.creature
    from towr.domain.pc_portal_prayer_models import pc_portal_sides
    pc_summon_arrival_sides(before.source.battlefield.faith_context,pc_portal_sides(before),creature)
    current=tuple(updates.get('summons',before.summons))
    SummonedNpcHistory((*tuple(row.source for row in current),creature))
    updates['summons']=(*current,initial_summoned_npc_state(creature))
    updates['battlefield']=summon_battlefield(before.battlefield,creature)
    # No current participant, turn, action slot or free move is manufactured.


def refresh_pc_summon_positions(values):
    rows=values.get('summons',())
    if not rows:return
    field=values['battlefield']
    values['summons']=tuple(row if row.vanished else replace(row,
        placement=field.spatial.placement_for(row.source.actor_id)) for row in rows)


def validate_pc_summons(state):
    rows=state.summons
    if type(rows) is not tuple or any(type(row) is not SummonedNpcState for row in rows):
        raise TypeError('summons require their exact immutable body bank')
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    sources=tuple(proof.effect.creature for proof in state.history
        if type(proof) is PcPrayerEffectProof and type(proof.effect) is PcSummonPrayerEffect)
    SummonedNpcHistory(sources)
    if len(rows)!=len(sources):
        raise ValueError('summon bodies must match every actual paid invocation exactly once')
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    from towr.domain.pc_npc_resilience_models import npc_current_resilience
    endings=tuple(proof for proof in state.history if type(proof) is PcSummonBattleEndProof)
    if len(endings)>1:raise ValueError('the actual battle may expire its summons only once')
    for row,source in zip(rows,sources,strict=True):
        replace(row)
        validate_pc_melee_source_types(row.source,source)
        if not _same(row.source,source):
            raise ValueError('summoned body replaced its actual full paid Prayer source')
        if row.battle_end!=(None if not endings else endings[0].ending):
            raise ValueError('summon disappearance lost its actual terminal source')
        if not row.vanished:
            if row.placement!=state.battlefield.spatial.placement_for(source.actor_id):
                raise ValueError('summon body placement differs from its actual spatial history')
            if row.snapshot.state.current_resilience!=npc_current_resilience(state,source.actor_id):
                raise ValueError('summon Resilience lost its actual ongoing benefits or paid loss')


@dataclass(frozen=True,slots=True)
class PcSummonBattleEndProof:
    source: PcMeleeState
    ending: SummonedNpcBattleEnd

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState or type(self.ending) is not SummonedNpcBattleEnd:
            raise TypeError('summon expiry retains its complete actual terminal native source')
        if not self.source.summons or any(row.vanished for row in self.source.summons):
            raise ValueError('summon expiry cannot repeat or create a missing creature')
        if self.source.pending or self.source.pending_wound is not None or self.source.magic_pending is not None:
            raise ValueError('summon expiry must wait for actual mandatory health work')
        if self.source.live_party and self.source.live_enemies:
            raise ValueError('a round budget is not the actual end of the battle')
        from towr.domain.pc_briarroot_models import expected_briarroot_update
        if expected_briarroot_update(self.source) is not None:
            raise ValueError('summon expiry must wait for actual pending Briarroot consequences')
        expected=SummonedNpcBattleEnd(self.source.source.id,
            self.source.source.id+':summons:battle-end',self.source.round_state)
        if not _same(self.ending,expected):
            raise ValueError('summon expiry replaced its actual battle, outcome identity or clock')
        from towr.domain.pc_melee_result_models import PcMeleeOutcome,validate_pc_melee_terminal
        from towr.domain.pc_miracle_end_models import pc_miracle_battle_outcome
        from towr.domain.pc_reinforcement_end_models import pc_reinforcement_battle_outcome
        outcome=(pc_miracle_battle_outcome(self.source) or pc_reinforcement_battle_outcome(self.source) or
            (PcMeleeOutcome.PARTY_DEFEATED if not self.source.live_party else PcMeleeOutcome.OBJECTIVE_ACHIEVED))
        validate_pc_melee_terminal(self.source,outcome,None,_settling_summons=True)

    @property
    def id(self):return self.ending.source_result_id


def expected_pc_summon_battle_end(state):
    from towr.domain.pc_unsteady_models import current_unsteady_fall
    if current_unsteady_fall(state) is not None:return None
    if (not getattr(state,'summons',()) or any(row.vanished for row in state.summons)
            or state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.live_party and state.live_enemies):return None
    return PcSummonBattleEndProof(state,SummonedNpcBattleEnd(state.source.id,
        state.source.id+':summons:battle-end',state.round_state))


def summon_expired_battlefield(field,ids):
    spatial=field.spatial
    return replace(field,spatial=replace(spatial,
        placements=tuple(row for row in spatial.placements if row.entity_id not in ids),
        attached_aliases=tuple(row for row in spatial.attached_aliases
            if row.body_id not in ids and row.owner_id not in ids),
        gave_ground_entity_ids=tuple(actor for actor in spatial.gave_ground_entity_ids if actor not in ids),
        free_move_used_entity_ids=tuple(actor for actor in spatial.free_move_used_entity_ids if actor not in ids),
        difficult_terrain_tested_entity_ids=tuple(actor for actor in spatial.difficult_terrain_tested_entity_ids if actor not in ids)),
        close_pairs=tuple(pair for pair in field.close_pairs if not set(pair)&set(ids)))


def apply_pc_summon_battle_end(before,proof,updates):
    if not _same(proof.source,before) or not _same(proof,expected_pc_summon_battle_end(before)):
        raise ValueError('summon expiry changed its complete terminal before frame')
    # End physical contact while the real bodies still have their final
    # placement, settle any deferred mortality, then remove the apparition.
    from towr.domain.pc_morr_combat_models import settle_morr_contacts
    settle_morr_contacts(before,proof,updates)
    updates['summons']=tuple(replace(row,battle_end=proof.ending)
        for row in updates.get('summons',before.summons))
    updates['battlefield']=summon_expired_battlefield(before.battlefield,
        tuple(row.source.actor_id for row in before.summons))
