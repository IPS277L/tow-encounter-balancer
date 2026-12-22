"""A concrete GM Hazard's actual Profile Wound, without an invented attacker."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import TYPE_CHECKING

from towr.domain.injury_models import ProfileInjuryState, ProfileWoundRequest, ProfileWoundResult
from towr.domain.minion_defeat_models import NpcDefeatDisposition

if TYPE_CHECKING:
    from towr.domain.faith_portal_forced_models import PortalForcedHazardFact
    from towr.domain.pc_water_hazard_models import PcWaterHazardProof
    from towr.domain.pc_ingestion_models import PcIngestionProof,ingestion_disposition,project_pc_ingestion
    from towr.domain.pc_falling_models import PcFallingProof
    from towr.domain.pc_melee_result_models import PcMeleeState


@dataclass(frozen=True, slots=True)
class MorrHazardProfileWound:
    source: PcMeleeState
    proof: PcFallingProof
    hazard: PortalForcedHazardFact = field(init=False)
    request: ProfileWoundRequest = field(init=False)
    result: ProfileWoundResult = field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_falling_models import (
            PcFallingProof, falling_forced_hazard, falling_profile_disposition, project_pc_falling_step,
        )
        from towr.domain.pc_water_hazard_models import PcWaterHazardProof,project_pc_water_hazard,water_hazard_disposition
        from towr.domain.pc_ingestion_models import PcIngestionProof,ingestion_disposition,project_pc_ingestion
        from towr.domain.injury_models import ProfileNpcType, validate_profile_wound_result_provenance
        if type(self.source) is not PcMeleeState or type(self.proof) not in (PcFallingProof,PcWaterHazardProof,PcIngestionProof):
            raise TypeError('Morr Hazard Wound retains its exact full native source and actual falling proof')
        water=type(self.proof) is PcWaterHazardProof
        ingestion=type(self.proof) is PcIngestionProof
        hazard = self.proof.request.fact if water or ingestion else falling_forced_hazard(self.proof.request)
        if hazard is None or hazard.profile_defeat_disposition is None:
            raise ValueError('Morr Hazard Wound needs its actual concrete GM defeat source')
        result = self.proof.result
        if result is None or type(result.profile_wound) is not ProfileWoundResult:
            raise ValueError('Morr Hazard Wound needs its actual resolved Profile Wound')
        if water:project_pc_water_hazard(self.source,self.proof)
        elif ingestion:project_pc_ingestion(self.source,self.proof)
        else:project_pc_falling_step(self.source, self.proof)
        falling = self.proof.request
        request = ProfileWoundRequest(falling.id + ':wound', ProfileNpcType(falling.target_policy.value),
            falling.target_injury, base_wounds=result.shortfall, negation_options=falling.wound_negation_options,
            target_id=falling.actor_id, living_profile_harm=falling.living_profile_harm)
        validate_profile_wound_result_provenance(request, result.profile_wound)
        disposition = ingestion_disposition(falling,result) if ingestion else water_hazard_disposition(falling,result) if water else falling_profile_disposition(self.source, falling.actor_id, result, request=falling)
        if self.proof.npc_disposition is not disposition:
            raise ValueError('Morr Hazard Wound changed its actual accepted GM defeat outcome')
        object.__setattr__(self, 'hazard', hazard)
        object.__setattr__(self, 'request', request)
        object.__setattr__(self, 'result', result.profile_wound)

    @property
    def target_id(self):
        return self.proof.request.actor_id

    @property
    def previous_state(self) -> ProfileInjuryState:
        permission = self.request.living_profile_harm
        return permission.ledger.state if permission is not None else self.request.state

    @property
    def state(self) -> ProfileInjuryState:
        return self.result.state

    @property
    def source_id(self):
        return self.request.id

    @property
    def battle_id(self):
        return self.source.source.id

    @property
    def cause_key(self):
        return ('profile', self.source_id)

    @property
    def disposition(self):
        from towr.domain.pc_falling_models import forced_hazard_profile_disposition
        from towr.domain.pc_water_hazard_models import PcWaterHazardProof,water_hazard_disposition
        from towr.domain.pc_ingestion_models import PcIngestionProof,ingestion_disposition,project_pc_ingestion
        if type(self.proof) is PcIngestionProof:return ingestion_disposition(self.proof.request,self.proof.result)
        if type(self.proof) is PcWaterHazardProof:return water_hazard_disposition(self.proof.request,self.proof.result)
        return forced_hazard_profile_disposition(self.hazard, self.result)

    @property
    def fatal(self):
        return self.disposition is NpcDefeatDisposition.KILLED


def hazard_profile_outcome_at(history,index,actor):
    """An explicit non-Attack outcome, distinguished from raw HP defeat.

    The historical helper name also covers C61's actual nearby-wave ACK.
    That branch retains its own typed GM source; it creates no Hazard or Test.
    """
    from towr.domain.nearby_profile_defeat_models import nearby_profile_outcome_at
    nearby=nearby_profile_outcome_at(history,index,actor)
    if nearby is not None:return nearby
    from towr.domain.pc_falling_models import PcFallingProof,falling_forced_hazard,forced_hazard_profile_disposition,_canonical_hazard
    from towr.domain.pc_hazard_stagger_models import PcHazardProfileAck,_pending_impact,hazard_stagger_disposition
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProfileAck
    from towr.domain.faith_prayer_test_models import _same
    proof=history[index]
    from towr.domain.pc_water_hazard_models import PcWaterHazardProof,water_hazard_disposition
    from towr.domain.pc_ingestion_models import PcIngestionProof,ingestion_disposition,project_pc_ingestion
    if type(proof) in (PcWaterHazardProof,PcIngestionProof) and proof.actor_id==actor:
        result=proof.result
        if result is None or result.profile_wound is None:return None
        _canonical_hazard(proof.request,proof.test,result)
        disposition=ingestion_disposition(proof.request,result) if type(proof) is PcIngestionProof else water_hazard_disposition(proof.request,result)
        if proof.npc_disposition is not disposition:
            raise ValueError('water Hazard defeat changed its concrete GM outcome')
        return None if disposition is None else (disposition,proof.request.id+':defeat')
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof, _canonical_hazard as canonical_area
    from towr.domain.pc_unsteady_models import UNSTEADY_RULE_ID
    if (type(proof) is PcWeaponHazardProof and proof.request.actor_id == actor
            and proof.request.exposure.rule_id == UNSTEADY_RULE_ID):
        wound = proof.result.profile_wound
        if wound is None or not wound.wounds_inflicted or not wound.state.defeated:
            return None
        canonical_area(proof.request,proof.test,proof.result)
        return None if proof.npc_disposition is None else (proof.npc_disposition,proof.request.id+':defeat')
    if type(proof) is PcFallingProof and proof.actor_id==actor:
        result=proof.result
        if result is None or result.profile_wound is None:return None
        wound=result.profile_wound
        if not wound.wounds_inflicted or not wound.state.defeated:return None
        _canonical_hazard(proof.request,proof.test,result)
        hazard=falling_forced_hazard(proof.request)
        if hazard is not None and proof.npc_disposition is not forced_hazard_profile_disposition(hazard,wound):
            raise ValueError('Hazard defeat changed the actual concrete GM outcome')
        return None if proof.npc_disposition is None else (proof.npc_disposition,proof.request.id+':defeat')
    if type(proof) is PcHazardProfileAck and proof.target_id==actor:
        if not _same(proof.source.history,history[:index]) or not _same(proof,replace(proof)):
            raise ValueError('Hazard price defeat changed its actual accepted ACK source')
        impact=_pending_impact(proof.source,proof.stagger_id)
        wound=impact.result.profile_wound
        if wound is not None and wound.wounds_inflicted and wound.state.defeated:
            disposition=hazard_stagger_disposition(impact)
            return None if disposition is None else (disposition,proof.id+':defeat')
        destruction=impact.result.minion_stagger_defeat
        if destruction is not None:
            from towr.domain.injury_models import MinionStaggerDefeatOutcome
            if destruction.cause.outcome is MinionStaggerDefeatOutcome.DESTROYED:
                return NpcDefeatDisposition.KILLED,destruction.request_id
    if type(proof) is PcPortalGiveGroundProfileAck and proof.target_id==actor:
        from towr.domain.pc_hazard_stagger_models import PcHazardStaggerProof
        from towr.domain.pc_portal_give_ground_models import _pending_price
        if not _same(proof.source.history,history[:index]):
            raise ValueError('refused Hazard retreat defeat changed its actual accepted ACK source')
        original=_pending_price(proof.source,proof.price_id)
        if type(original.request.pending.producer) is PcHazardStaggerProof:
            replace(proof)
            wound=original.fallback_result.profile_wound
            if wound is not None and wound.wounds_inflicted and wound.state.defeated:
                return None if proof.disposition is None else (proof.disposition,proof.id+':defeat')
    return None


@dataclass(frozen=True,slots=True)
class HazardNpcDefeatSource:
    source:PcMeleeState
    history_index:int
    target_id:str

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(self.source) is not PcMeleeState or type(self.history_index) is not int:
            raise TypeError('initial Hazard defeat retains its complete actual native source')
        if not 0<=self.history_index<len(self.source.history) or self.outcome is None:
            raise ValueError('initial Hazard defeat lost its actual accepted environmental outcome')
        from towr.domain.pc_npc_distraction_models import _confirmed_death_source
        from towr.domain.pc_morr_observation_models import pc_npc_knockout_source
        if (self.outcome[0] is not NpcDefeatDisposition.KNOCKED_OUT
                or _confirmed_death_source(self.source.history,self.target_id) is not None
                or any(row.target_id==self.target_id and row.dead for row in self.source.morr_protections)):
            raise ValueError('initial Hazard defeat cannot resurrect a confirmed killed target')
        latest=pc_npc_knockout_source(self.source.history,self.target_id)
        if latest is None or latest[0]!=self.history_index:
            raise ValueError('initial Hazard defeat cannot borrow a stale knockout outcome')
        if type(self.state) is not ProfileInjuryState or not self.state.defeated:
            raise ValueError('initial Hazard defeat cannot borrow an undefeated or Character body')

    @property
    def outcome(self):return hazard_profile_outcome_at(self.source.history,self.history_index,self.target_id)
    @property
    def state(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        return pc_actor_injury(self.source,self.target_id)
    @property
    def battle_id(self):return self.source.source.id
    @property
    def disposition(self):return self.outcome[0]
    @property
    def gm_approved(self):return True
