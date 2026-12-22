"""Innate Taal priest and forest terrain source, GM1.1 VII102/114/143–152."""
from dataclasses import dataclass,replace

from towr.domain.condition_models import Condition
from towr.domain.faith_favour_models import FaithFavourTestPurpose
from towr.domain.test_models import QualityModifier, TestQuality
from towr.domain.turn_models import (
    ActionExecutionReceipt, CombatActionDeclaration, CombatActionKind, CombatRoundState, ImproviseKind,
)


TAAL_INNATE_FAVOUR_RULE_ID='BOOK-GM-GUIDE:1.1:p102:taals-favour'
TAAL_INNATE_TANGLEFOOT_RULE_ID='BOOK-GM-GUIDE:1.1:p102:tanglefoot'
TAAL_INNATE_TANGLEFOOT_DECLARATION=CombatActionDeclaration(CombatActionKind.IMPROVISE,
    improvise_kind=ImproviseKind.ABILITY,improvise_approach_id=TAAL_INNATE_TANGLEFOOT_RULE_ID)
WILDERNESS_PURPOSES=(FaithFavourTestPurpose.HUNT,FaithFavourTestPurpose.TRACK,
    FaithFavourTestPurpose.WILDERNESS_STEALTH)


@dataclass(frozen=True,slots=True)
class PcWildernessZone:
    index: int
    gm_confirmation_id: str
    wilderness: bool
    woodland: bool = False
    vegetation: bool = False
    woodland_difficult_terrain: bool = False
    ruins_difficult_terrain: bool = False
    vertical_difficult_terrain: bool = False

    def __post_init__(self):
        if type(self.index) is not int or type(self.gm_confirmation_id) is not str or not self.gm_confirmation_id.strip():
            raise TypeError('wilderness requires its actual ground Zone index and GM confirmation')
        if any(type(value) is not bool for value in (self.wilderness,self.woodland,self.vegetation,
                self.woodland_difficult_terrain,self.ruins_difficult_terrain,self.vertical_difficult_terrain)):
            raise TypeError('wilderness facts require exact booleans')
        if self.woodland and (not self.wilderness or not self.vegetation) or self.woodland_difficult_terrain and not self.woodland:
            raise ValueError('woodland terrain must be actual vegetated wilderness')


@dataclass(frozen=True,slots=True)
class PcInnateTanglefoot:
    actor_id: str
    round_number: int
    zone: int
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.actor_id,self.gm_confirmation_id)):
            raise ValueError('Tanglefoot requires the actual priest and GM confirmation')
        if type(self.round_number) is not int or self.round_number < 1 or type(self.zone) is not int:
            raise ValueError('Tanglefoot requires an actual round and ground Zone')


def validate_wilderness_scene(zones,choices,initial_range):
    from towr.domain.pc_battlefield_models import _INITIAL_ZONE_OFFSETS
    for values,kind in ((zones,PcWildernessZone),(choices,PcInnateTanglefoot)):
        if type(values) is not tuple or any(type(row) is not kind for row in values):
            raise TypeError('wilderness and Tanglefoot require immutable typed scene facts')
        for row in values:replace(row)
    maximum=_INITIAL_ZONE_OFFSETS[initial_range]+3
    if len({row.index for row in zones})!=len(zones) or any(not -3<=row.index<=maximum for row in zones):
        raise ValueError('wilderness sources require distinct actual ground Zones')
    if len({(row.actor_id,row.round_number) for row in choices})!=len(choices):
        raise ValueError('one Tanglefoot declaration per actual priest and round')
    if any(not any(zone.index==row.zone and zone.vegetation for zone in zones) for row in choices):
        raise ValueError('Tanglefoot requires actual confirmed vegetation in its chosen Zone')


def wilderness_zone(state,zone_id):
    scene=state.source.battlefield
    if scene is None:return None
    return next((row for row in getattr(scene,'wilderness_zones',())
        if zone_id==f'{state.source.facts.zone_id}:zone:{row.index}'),None)


def _support(state,actor):
    from towr.domain.pc_npc_psychology_models import actor_npc_support
    return actor_npc_support(state,actor)


def innate_taal_favour(state,actor):
    from towr.domain.pc_actor_models import pc_companion
    if actor in state.source.pc_activation_order or pc_companion(state,actor) is not None:
        return False
    return bool(getattr(_support(state,actor),'taals_favour',False))


def taal_favoured(state,actor):
    if innate_taal_favour(state,actor):return True
    from towr.domain.pc_faith_models import actor_faith
    from towr.domain.talent_models import DeityId
    owner=actor_faith(state,actor) if state.faith_actors else None
    return (owner is not None and owner.observance.benefits_active
        and owner.observance.miracles.access.has_favour and owner.observance.miracles.access.deity is DeityId.TAAL)


def wilderness_static_terrain_ignored(state,actor,zone,*,woodland_cause):
    if zone is None or not zone.woodland:return False
    from towr.domain.pc_mount_models import pc_is_mounted,actor_has_scitter_scatter
    if woodland_cause and actor_has_scitter_scatter(state,actor):return True
    from towr.domain.pc_actor_models import pc_companion
    if pc_is_mounted(state,actor) or pc_companion(state,actor) is not None:return False
    source=_support(state,actor)
    from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
    if (getattr(source,'child_of_the_forest',False) or getattr(source,'snipers_nest',False)
            or getattr(source,'spellcasting',None) is NpcSpellcastingKind.BRAY_SHAMAN):
        return True
    return woodland_cause and bool(getattr(source,'taals_favour',False))


def taal_wilderness_test(state,actor,test,purpose,zone_id):
    zone=wilderness_zone(state,zone_id)
    if purpose not in WILDERNESS_PURPOSES or zone is None or not zone.wilderness:
        return test
    from towr.domain.pc_actor_models import pc_actor_injury
    conditions=pc_actor_injury(state,actor).conditions
    if conditions.has(Condition.DRAINED):
        return test
    if innate_taal_favour(state,actor):
        modifier=QualityModifier(TAAL_INNATE_FAVOUR_RULE_ID,TestQuality.GLORIOUS)
        return replace(test,quality_modifiers=(*test.quality_modifiers,modifier)) if modifier not in test.quality_modifiers else test
    from towr.domain.pc_faith_models import actor_faith
    from towr.domain.faith_favour_models import faith_favour_test
    owner=actor_faith(state,actor) if state.faith_actors else None
    return test if owner is None else faith_favour_test(owner.observance.effective_favour_source,test,purpose,conditions)


def selected_innate_tanglefoot(state,*,paid=False):
    scene=state.source.battlefield
    turn=state.round_state.active_turn
    if (scene is None or turn is None or not getattr(scene,'innate_tanglefoot',()) or state.pending
            or state.pending_wound is not None or state.magic_pending is not None or state.casting_window is not None
            or state.ongoing_dispel_window is not None or state.interceptions):
        return None
    if paid:
        if (len(turn.action_slots)!=1 or turn.action_slots[0].closed
                or turn.action_slots[0].declaration!=TAAL_INNATE_TANGLEFOOT_DECLARATION):
            return None
    elif turn.action_slots:return None
    use=next((row for row in scene.innate_tanglefoot if row.actor_id==turn.actor_id
        and row.round_number==state.round_state.round_number),None)
    if use is None:return None
    source=_support(state,use.actor_id)
    from towr.domain.pc_actor_models import pc_actor_injury,pc_spatial_actor_id
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    if (not getattr(source,'tanglefoot',False) or not _available_body(state,use.actor_id)
            or pc_actor_injury(state,use.actor_id).conditions.has(Condition.BROKEN)
            or active_bilocation_channel(state) is not None):
        return None
    from towr.domain.pc_battlefield_models import _zone_distance
    zone=f'{state.source.facts.zone_id}:zone:{use.zone}'
    fact=wilderness_zone(state,zone)
    spatial=state.battlefield.spatial
    origin=spatial.placement_for(pc_spatial_actor_id(state,use.actor_id)).zone_id
    if fact is None or not fact.vegetation or _zone_distance(spatial.graph,origin,zone)>2:
        return None
    return use


@dataclass(frozen=True,slots=True)
class PcInnateTanglefootProof:
    id: str
    actor_id: str
    use: PcInnateTanglefoot
    zone_id: str
    previous_round: CombatRoundState
    round_state: CombatRoundState
    receipt: ActionExecutionReceipt

    @property
    def applied_rule_ids(self):return (TAAL_INNATE_TANGLEFOOT_RULE_ID,)


def build_innate_tanglefoot(state):
    use=selected_innate_tanglefoot(state,paid=True)
    if use is None:raise ValueError('Tanglefoot requires its actual paid source and Zone')
    previous=state.round_state
    turn=previous.active_turn
    slot=turn.action_slots[0]
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    identifier=pc_melee_action_id(state,use.actor_id)+':innate-tanglefoot'
    receipt=ActionExecutionReceipt(identifier+':execute',TAAL_INNATE_TANGLEFOOT_RULE_ID,identifier,identifier,
        use.actor_id,previous.round_number,slot.index,slot.declaration)
    after=replace(previous,active_turn=replace(turn,action_slots=(replace(slot,execution=receipt),)))
    zone=f'{state.source.facts.zone_id}:zone:{use.zone}'
    return PcInnateTanglefootProof(identifier,use.actor_id,use,zone,previous,after,receipt)


def project_innate_tanglefoot(state,proof):
    from towr.domain._pc_projection_common import _same
    expected=build_innate_tanglefoot(state)
    _same(proof,expected,'Tanglefoot changed its actual paid source or Zone')
    return dict(round_state=expected.round_state)


def innate_tanglefoot_difficult(state,actor,zone):
    scene=state.source.battlefield
    if scene is None or not getattr(scene,'innate_tanglefoot',()):return False
    from towr.domain.pc_mount_models import pc_is_mounted
    mounted=pc_is_mounted(state,actor)
    if taal_favoured(state,actor) and not mounted:return False
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    return any(type(proof:=pc_melee_proof_event(row)) is PcInnateTanglefootProof
        and proof.zone_id==zone and (proof.actor_id!=actor or mounted) for row in state.history)
