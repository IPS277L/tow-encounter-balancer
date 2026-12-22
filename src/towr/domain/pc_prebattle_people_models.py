"""Finite confirmed prebattle contests for GM1.1 VII96,97,107 people abilities."""
from dataclasses import dataclass,replace
from enum import Enum
from towr.domain.talent_catalog import TalentStatusTier
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.test_models import (Skill,TestRequest,TestResult,OpposedTestRequest,OpposedTestResult,OpposedSide,
    DiceModifier,QualityModifier,TestQuality)

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcFateDecline
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_thieving_blighter_models import PcPhysicalTheftReceipt

STREETWISE_RULE_ID='RULE-PROFILE-TALABEC-003:streetwise'
LURKER_RULE_ID='RULE-PROFILE-TALABEC-005:lurker'
HARD_BARGAIN_RULE_ID='RULE-PROFILE-PEOPLES-005:hard-bargain'


def _ids(*values):
    if any(type(value) is not str or not value.strip() for value in values):
        raise ValueError('prebattle opportunity requires its actual unique and confirmed identifiers')


def _participants(identifier,first,second,confirmation):
    _ids(identifier,first,second,confirmation)
    if first==second:raise ValueError('prebattle opportunity requires two distinct actual actors')


@dataclass(frozen=True,slots=True)
class PcPrebattleSpot:
    id: str
    observer_id: str
    footpad_id: str
    gm_confirmation_id: str
    opposed: bool=True

    def __post_init__(self):
        _participants(self.id,self.observer_id,self.footpad_id,self.gm_confirmation_id)
        if type(self.opposed) is not bool:raise TypeError('spotting needs exact GM opposed permission')


@dataclass(frozen=True,slots=True)
class PcPrebattlePickpocket:
    id: str
    thief_id: str
    owner_id: str
    item_id: str
    gm_confirmation_id: str

    def __post_init__(self):
        _participants(self.id,self.thief_id,self.owner_id,self.gm_confirmation_id)
        _ids(self.item_id)


class BarterHiddenCost(str,Enum):
    POOR_QUALITY='poor_quality'
    STOLEN_GOODS='stolen_goods'
    FAVOUR='favour'


@dataclass(frozen=True,slots=True)
class PcPrebattleBarter:
    id: str
    buyer_id: str
    merchant_id: str
    gm_confirmation_id: str
    buyer_status: TalentStatusTier
    price_status: TalentStatusTier
    hidden_cost: BarterHiddenCost
    purchase_id: str

    def __post_init__(self):
        _participants(self.id,self.buyer_id,self.merchant_id,self.gm_confirmation_id)
        _ids(self.purchase_id)
        if type(self.buyer_status) is not TalentStatusTier or type(self.price_status) is not TalentStatusTier or type(self.hidden_cost) is not BarterHiddenCost:
            raise TypeError('Barter requires its actual buyer and price levels and confirmed hidden cost')
        tiers=tuple(TalentStatusTier)
        if tiers.index(self.price_status)-tiers.index(self.buyer_status) not in (0,1):
            raise ValueError('Barter only covers a purchase at the buyer’s own or next Status')

    @property
    def reduced_price(self):
        tiers=tuple(TalentStatusTier)
        return None if self.buyer_status is self.price_status else tiers[tiers.index(self.price_status)-1]


PrebattleOpportunity=PcPrebattleSpot|PcPrebattlePickpocket|PcPrebattleBarter


def _roles(row):
    if type(row) is PcPrebattleSpot:
        return row.observer_id,Skill.AWARENESS,row.footpad_id,Skill.STEALTH if row.opposed else None
    if type(row) is PcPrebattlePickpocket:
        return row.thief_id,Skill.DEXTERITY,row.owner_id,Skill.AWARENESS
    if type(row) is PcPrebattleBarter:
        return row.buyer_id,Skill.CHARM,row.merchant_id,Skill.WILLPOWER
    raise TypeError('unknown prebattle opportunity')


def _support(definition,flag):
    from towr.domain.npc_support_models import npc_support_source
    return definition is not None and getattr(npc_support_source(definition),flag,False)


def _source_skill(scenario,actor,skill):
    from towr.domain.pc_book_npc_test_sources import book_skulking_profile
    from towr.domain.pc_distraction_models import distract_skill_profile
    from towr.domain.pc_perception_models import declared_perception_stealth_profile
    if actor in scenario.pc_activation_order:
        description=scenario.participant(actor).pc
        return getattr(description,skill.value+'_profile')
    definition=scenario.npc(actor).definition
    description=definition.generated_components
    if skill is Skill.STEALTH:
        return declared_perception_stealth_profile(definition)
    if skill is Skill.AWARENESS:
        profile=book_skulking_profile(definition,skill) if description is None else description.awareness_profile
        if profile is None:raise ValueError('prebattle spotting/pickpocket requires actual Awareness')
        return profile
    return distract_skill_profile(description,skill,definition=definition)


def validate_prebattle_people(scenario):
    scene=scenario.battlefield
    if scene is None:return
    definitions={row.state.actor_id:row.definition for row in scenario.npc_sources}
    actors=set(definitions)|set(scenario.pc_activation_order)
    ids=set()
    for rows,cls in ((scene.prebattle_spots,PcPrebattleSpot),
            (scene.prebattle_pickpockets,PcPrebattlePickpocket),(scene.prebattle_barters,PcPrebattleBarter)):
        if type(rows) is not tuple or any(type(row) is not cls for row in rows):
            raise TypeError('prebattle declarations require immutable tuples of exact source facts')
        for row in rows:
            replace(row)
            if row.id in ids:raise ValueError('prebattle opportunities require distinct IDs')
            ids.add(row.id)
            first,left,second,right=_roles(row)
            if first not in actors or second not in actors:
                raise ValueError('prebattle opportunity needs its actual original actors')
            if type(row) is PcPrebattleSpot and not _support(definitions.get(second),'lurker'):
                raise ValueError('prebattle spotting needs its confirmed Lurker target')
            if type(row) is PcPrebattleBarter:
                if second not in definitions:raise ValueError('Barter requires an actual NPC seller')
                from towr.domain.talent_actor_models import pc_talent_owner_facts,generated_talent_owner_facts
                facts=pc_talent_owner_facts(scenario.participant(first)) if first in scenario.pc_activation_order else (
                    generated_talent_owner_facts(definitions[first].generated_components) if definitions[first].generated_components is not None
                    else definitions[first].talent_facts)
                status=getattr(facts,'status',None)
                if status is not None and status is not row.buyer_status:raise ValueError('Barter buyer Status disagrees with actual source')
            if type(row) is PcPrebattlePickpocket and not any(item.id==row.item_id and item.owner_arrival_source is None for item in scene.thievable_items):
                raise ValueError('prebattle pickpocket needs its confirmed unheld item')
            _source_skill(scenario,first,left)
            if right is not None:_source_skill(scenario,second,right)


def streetwise_awareness_test(state,actor,test):
    from towr.domain.pc_npc_psychology_models import actor_npc_support
    from towr.domain.pc_actor_models import pc_actor_injury
    support=actor_npc_support(state,actor)
    if support is None or not support.streetwise or pc_actor_injury(state,actor).conditions.has(Condition.DRAINED):
        return test
    return replace(test,dice_modifiers=(*test.dice_modifiers,DiceModifier(STREETWISE_RULE_ID,1)))


@dataclass(frozen=True,slots=True)
class PcPrebattlePeopleRequest:
    opportunity: PrebattleOpportunity
    initiator: TestRequest
    opposition: OpposedTestRequest|None

    @property
    def id(self):return self.initiator.id


@dataclass(frozen=True,slots=True)
class PcPrebattlePeopleProof:
    request: PcPrebattlePeopleRequest
    initiator_result: TestResult
    opposed_result: OpposedTestResult|None=None
    decline: 'PcFateDecline|None'=None
    glorious: 'FateGloriousSpendResult|None'=None
    opposition_decline: 'PcFateDecline|None'=None
    opposition_glorious: 'FateGloriousSpendResult|None'=None
    physical_receipt: 'PcPhysicalTheftReceipt|None'=None

    @property
    def id(self):return self.request.id

    @property
    def actor_id(self):return _roles(self.request.opportunity)[0]

    @property
    def successful(self):
        return self.initiator_result.succeeded if self.opposed_result is None else self.opposed_result.winner is OpposedSide.INITIATOR

    @property
    def barter_price(self):
        row=self.request.opportunity
        return None if type(row) is not PcPrebattleBarter or not self.successful else row.reduced_price

    @property
    def barter_hidden_cost(self):
        row=self.request.opportunity
        return row.hidden_cost if type(row) is PcPrebattleBarter and self.successful else None

    @property
    def tests(self):
        actor,_,other,_=_roles(self.request.opportunity)
        left=self.request.initiator if self.glorious is None else self.glorious.test
        if self.opposed_result is None:return ((actor,left,self.initiator_result),)
        right=self.request.opposition.opponent if self.opposition_glorious is None else self.opposition_glorious.test
        return ((actor,left,self.initiator_result),(other,right,self.opposed_result.opponent))


def expected_prebattle_people(state):
    scene=state.source.battlefield
    clock=state.round_state
    if (scene is None or not (scene.prebattle_spots or scene.prebattle_pickpockets or scene.prebattle_barters)
            or clock.round_number!=1 or clock.active_turn is not None or clock.completed_turn_entity_ids or clock.excluded_turn_entity_ids
            or state.pending or state.pending_wound is not None or state.magic_pending is not None):return None
    from towr.domain.pc_npc_grudge_models import expected_pc_npc_grudge_encounter
    if expected_pc_npc_grudge_encounter(state) is not None:return None
    from towr.domain.pc_scrutiny_models import _social_test,_scrutiny_tie_break
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_thieving_blighter_models import thievable_item_available
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    used={row.request.opportunity.id for entry in state.history
        if type(row:=pc_melee_proof_event(entry)) is PcPrebattlePeopleProof}
    for opportunity in (*scene.prebattle_spots,*scene.prebattle_pickpockets,*scene.prebattle_barters):
        if opportunity.id in used:continue
        first,left,second,right=_roles(opportunity)
        if not _available_body(state,first) or not _available_body(state,second):continue
        if type(opportunity) is PcPrebattlePickpocket and not thievable_item_available(state,opportunity.item_id,second):continue
        identifier=state.source.id+':prebattle-people:'+opportunity.id
        instigator=_social_test(state,first,identifier+':'+left.value,left,second,
            sight_required=left is Skill.AWARENESS,profile_override=_source_skill(state.source,first,left))
        if type(opportunity) is PcPrebattleSpot:
            instigator=replace(instigator,quality_modifiers=(*instigator.quality_modifiers,QualityModifier(LURKER_RULE_ID,TestQuality.GRIM)))
        if type(opportunity) is PcPrebattleBarter:
            from towr.domain.pc_npc_psychology_models import actor_npc_support
            from towr.domain.pc_social_expectation_models import pc_social_standing,social_expectation_test
            from towr.domain.pc_social_illusion_models import modify_social_illusion_test
            instigator=social_expectation_test(instigator,pc_social_standing(state,first,second,opportunity.id,left))
            instigator=modify_social_illusion_test(state,first,second,opportunity.id,left,instigator)
            if getattr(actor_npc_support(state,second),'hard_bargain',False):
                instigator=replace(instigator,dice_modifiers=(*instigator.dice_modifiers,DiceModifier(HARD_BARGAIN_RULE_ID,-1)))
        instigator=prepare_luckstone_test(state,first,instigator)
        opposed=None
        if right is not None:
            observer=_social_test(state,second,identifier+':'+right.value,right,first,
                sight_required=right is Skill.AWARENESS,profile_override=_source_skill(state.source,second,right))
            if type(opportunity) is PcPrebattlePickpocket:observer=streetwise_awareness_test(state,second,observer)
            observer=prepare_luckstone_test(state,second,observer)
            opposed=OpposedTestRequest(identifier+':opposed',instigator,observer,_scrutiny_tie_break(state,first,second,
                initiator_skill=left,opponent_skill=right))
        return PcPrebattlePeopleRequest(opportunity,instigator,opposed)
    return None


def project_prebattle_people(state,proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.rules.opposed_test import complete_opposed_test
    expected=expected_prebattle_people(state)
    if expected is None:raise ValueError('prebattle proof requires its actual unused opportunity')
    _same(proof.request,expected,'prebattle proof changed its actual source or Tests')
    actor,skill,other,opposition_skill=_roles(expected.opportunity)
    updates={}
    left=project_distract_test(state,updates,actor,skill,expected.initiator,proof.initiator_result,proof.decline,proof.glorious)
    if expected.opposition is None:
        if any(value is not None for value in (proof.opposed_result,proof.opposition_decline,proof.opposition_glorious)):
            raise ValueError('Basic prebattle spot cannot include an opposition Test')
    else:
        if type(proof.opposed_result) is not OpposedTestResult:
            raise ValueError('prebattle contest requires both actual rolls')
        right=project_distract_test(state,updates,other,opposition_skill,expected.opposition.opponent,proof.opposed_result.opponent,
            proof.opposition_decline,proof.opposition_glorious)
        _same(proof.opposed_result,complete_opposed_test(replace(expected.opposition,initiator=left,opponent=right),
            proof.initiator_result,proof.opposed_result.opponent),'prebattle contest changed the actual opposed result')
    from towr.domain.pc_magic_models import consume_magic_modifiers
    updates['magic_modifiers']=consume_magic_modifiers(state.magic_modifiers,proof.initiator_result)
    if proof.opposed_result is not None:updates['magic_modifiers']=consume_magic_modifiers(updates['magic_modifiers'],proof.opposed_result.opponent)
    receipt=prebattle_physical_receipt(state,expected.opportunity,proof.opposed_result)
    _same(proof.physical_receipt,receipt,'prebattle theft changed actual physical custody')
    from towr.domain.pc_thieving_blighter_models import apply_physical_theft
    return apply_physical_theft(state,updates,receipt)


def prebattle_physical_receipt(state,opportunity,contest):
    if type(opportunity) is not PcPrebattlePickpocket or contest.winner is not OpposedSide.INITIATOR:return None
    from towr.domain.pc_thieving_blighter_models import physical_theft_receipt
    return physical_theft_receipt(state,opportunity.item_id,opportunity.owner_id,opportunity.thief_id)
