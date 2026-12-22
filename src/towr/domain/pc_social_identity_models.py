"""One declared pre-battle preparation per actor, using real tools and Tests."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.talent_catalog import TalentId, TalentStatusTier
from towr.domain.test_models import Skill, TestRequest, TestResult
from towr.domain.tool_inventory_models import ToolKind
from towr.domain.weapon_inventory_models import WeaponGrip, WeaponItemLocation

if TYPE_CHECKING:
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_melee_result_models import PcFateDecline

QUICK_CHANGE_RULE_ID = 'RULE-TALENT-002:quick-change'
SECRET_BLOODLINE_RULE_ID = 'RULE-TALENT-002:secret-bloodline'


@dataclass(frozen=True, slots=True)
class PcQuickChangePreparation:
    id: str
    actor_id: str
    tool_id: str
    seconds_available: int
    apparent_status: TalentStatusTier

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.id,self.actor_id,self.tool_id)):
            raise TypeError('Quick Change requires actual preparation, actor and tool IDs')
        if type(self.seconds_available) is not int or self.seconds_available < 60:
            raise ValueError('Quick Change needs a confirmed minute before battle')
        if type(self.apparent_status) is not TalentStatusTier:
            raise TypeError('Quick Change needs the actual chosen apparent Status')


def validate_identity_preparations(rows):
    if type(rows) is not tuple or any(type(row) is not PcQuickChangePreparation for row in rows):
        raise TypeError('Quick Change needs immutable complete preparation sources')
    for row in rows:
        replace(row)
    if len({row.id for row in rows}) != len(rows) or len({row.actor_id for row in rows}) != len(rows):
        raise ValueError('only one declared Quick Change before battle per actor')


def validate_identity_profiles(scene, sources):
    if not scene.quick_changes:
        return
    from towr.domain.pc_distraction_models import distract_skill_profile
    from towr.domain.talent_actor_models import generated_talent_owner_facts, pc_talent_owner_facts
    from towr.domain.talent_models import has_talent
    for row in scene.quick_changes:
        source = sources.get(row.actor_id)
        if source is None or not has_talent(source.talents,TalentId.QUICK_CHANGE):
            continue
        pc = getattr(source,'pc',None)
        description = source if pc is None else pc
        facts = generated_talent_owner_facts(source) if pc is None else pc_talent_owner_facts(source)
        if facts.status is None or facts.status is row.apparent_status:
            continue
        if any(tool.id == row.tool_id and tool.kind is ToolKind.GROOMING_KIT for tool in description.tools):
            distract_skill_profile(description,Skill.DEXTERITY)


def _quick_change_uses(state, preparation):
    from towr.domain.pc_hand_use_models import pc_actor_free_hands, pc_actor_usable_hands
    from towr.domain.pc_tool_models import actor_tools
    actor = preparation.actor_id
    for tool in actor_tools(state,actor).items:
        if tool.source_item_id != preparation.tool_id or tool.kind is not ToolKind.GROOMING_KIT:
            continue
        if (tool.location is WeaponItemLocation.HELD
                and set(tool.occupied_hands) <= set(pc_actor_usable_hands(state,actor))):
            return tool.id,tool.occupied_hands
        if tool.location is WeaponItemLocation.CARRIED:
            free = pc_actor_free_hands(state,actor)
            if len(free) >= tool.hands_required:
                return tool.id,free[:tool.hands_required]
    return None


@dataclass(frozen=True, slots=True)
class PcQuickChangeRequest:
    preparation: PcQuickChangePreparation
    item_id: str
    hands: tuple[WeaponGrip, ...]
    test: TestRequest


def expected_quick_change(state):
    scene = state.source.battlefield
    clock = state.round_state
    if (scene is None or not scene.quick_changes or clock.round_number != 1
            or clock.active_turn is not None or clock.completed_turn_entity_ids or state.pending
            or state.pending_wound is not None or state.magic_pending is not None):
        return None
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_scrutiny_models import _owner, _social_test
    from towr.domain.talent_actor_models import actor_has_talent
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    used = {row.request.preparation.id for event in state.history
        if type(row := pc_melee_proof_event(event)) is PcQuickChangeProof}
    for preparation in scene.quick_changes:
        actor = preparation.actor_id
        if (preparation.id in used or not actor_has_talent(state,actor,TalentId.QUICK_CHANGE)
                or not _available_body(state,actor)):
            continue
        _, facts = _owner(state,actor)
        status = getattr(facts,'status',None)
        use = _quick_change_uses(state,preparation)
        if status is not None and status is not preparation.apparent_status and use is not None:
            identifier = f'{state.source.id}:{actor}:{preparation.id}:quick-change'
            test = _social_test(state,actor,identifier,Skill.DEXTERITY,None)
            from towr.domain.pc_professional_pride_models import professional_pride_test
            from towr.domain.pc_luckstone_models import prepare_luckstone_test
            test=prepare_luckstone_test(state,actor,professional_pride_test(state,actor,test,(use[0],)))
            return PcQuickChangeRequest(preparation,*use,test)
    return None


@dataclass(frozen=True, slots=True)
class PcQuickChangeProof:
    request: PcQuickChangeRequest
    result: TestResult
    decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None

    @property
    def actor_id(self):
        return self.request.preparation.actor_id

    @property
    def id(self):
        return self.request.test.id

    @property
    def tests(self):
        test = self.request.test if self.glorious is None else self.glorious.test
        return ((self.actor_id,test,self.result),)


def project_pc_quick_change(state, proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_distraction_models import project_distract_test
    request = expected_quick_change(state)
    if request is None:
        raise ValueError('Quick Change requires its actual unused preparation')
    _same(proof.request,request,'Quick Change changed its actual unused preparation, tool or Test')
    updates = {}
    project_distract_test(state,updates,proof.actor_id,Skill.DEXTERITY,request.test,proof.result,
        proof.decline,proof.glorious,hands=request.hands)
    return updates


def successful_quick_change(state, actor, preparation_id):
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    return next((row for event in state.history if type(row := pc_melee_proof_event(event)) is PcQuickChangeProof
        and row.actor_id == actor and row.request.preparation.id == preparation_id and row.result.succeeded),None)


def known_bloodline(state, actor, bloodline_id):
    from towr.domain.talent_actor_models import actor_acquired_talents
    from towr.domain.talent_models import BloodlineChoice
    return any(type(acquisition.choice) is BloodlineChoice and acquisition.choice.bloodline_id == bloodline_id
        for talent in actor_acquired_talents(state,actor) if talent.id is TalentId.SECRET_BLOODLINE
        for acquisition in talent.acquisitions)


def generated_bloodline(bloodline_id):
    from towr.domain.talent_models import (
        AcquiredTalent, BloodlineChoice, TalentAcquisition, TalentAcquisitionPhase, TalentFunding,
    )
    return AcquiredTalent(TalentId.SECRET_BLOODLINE,(TalentAcquisition(
        TalentAcquisitionPhase.CREATION,TalentFunding.XP,BloodlineChoice(bloodline_id)),))
