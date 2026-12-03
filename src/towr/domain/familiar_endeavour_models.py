"""Real spell study and Familiar re-summoning Endeavours, PG75/134–135.

These receipts own only their declared downtime Test and progress. Learning
metadata never creates a spell effect, battle action, healthy actor or item.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from enum import Enum
from fractions import Fraction
from typing import TYPE_CHECKING

from towr.domain.condition_models import ConditionState
from towr.domain.drained_test_models import DrainedTestPreparationRequest
from towr.domain.exacting_test_models import (
    ExactingTestProgress,ExactingTestContributionRequest,ExactingTestContributionResult,
)
from towr.domain.familiar_models import FamiliarAccess,FamiliarFacts,FamiliarPresence,validate_familiar_facts
from towr.domain.familiar_observation_models import FamiliarObservationResult
from towr.domain.familiar_book_handoff_models import FamiliarBookHandoffResult
from towr.domain.magic_models import FormalSpellDefinition
from towr.domain.talent_catalog import FamiliarEffect,TalentId
from towr.domain.talent_models import AcquiredTalent,TalentOwnerFacts,TalentLoreFact,has_talent,validate_acquired_talents
from towr.domain.talent_test_source import validate_completed_talent_test
from towr.domain.test_models import TestRequest,TestResult,DiceModifier,FateGloriousProof
from towr.domain.wound_expiry_models import _exact

if TYPE_CHECKING:
    from towr.domain.familiar_lifecycle_models import FamiliarDestructionResult


FORMALISE_RULE_ID='RULE-TALENT-002:familiar:formalise-spell'
MEMORISE_RULE_ID='RULE-TALENT-002:familiar:memorise-spell'
RESUMMON_RULE_ID='RULE-TALENT-002:familiar:resummon'
BABBLER_RULE_ID='RULE-TALENT-002:familiar:babbler'
BOOKREST_RULE_ID='RULE-TALENT-002:familiar:bookrest-study'


def _id(value,label):
    if type(value) is not str or not value.strip():
        raise TypeError(label+' requires an exact nonempty identifier')


def _canonical(value,kind,label):
    if type(value) is not kind:
        raise TypeError(label+' requires its exact typed source')
    canonical=replace(value)
    if canonical!=value:
        raise ValueError(label+' changed its canonical source')
    _exact(value,canonical)


class SpellStudyOrigin(str,Enum):
    IMPROVISED='improvised'
    WITNESSED_FORMAL='witnessed_formal'
    OTHER_GRIMOIRE='other_grimoire'
    OWN_GRIMOIRE='own_grimoire'


class SpellStudyOperation(str,Enum):
    FORMALISE='formalise'
    MEMORISE='memorise'


@dataclass(frozen=True,slots=True)
class SpellStudySource:
    id:str
    gm_confirmation_id:str
    spell:FormalSpellDefinition
    origin:SpellStudyOrigin
    provenance_id:str
    grimoire_id:str|None=None
    grimoire_owner_id:str|None=None
    source_actor_id:str|None=None
    completed_study:SpellStudyCompletion|None=field(default=None,kw_only=True)

    def __post_init__(self):
        for value,label in ((self.id,'study source'),(self.gm_confirmation_id,'study GM confirmation'),
                (self.provenance_id,'actual witnessed/read/improvised spell source')):_id(value,label)
        _canonical(self.spell,FormalSpellDefinition,'studied spell metadata')
        if type(self.origin) is not SpellStudyOrigin:
            raise TypeError('spell study retains its actual typed origin')
        book=self.origin in (SpellStudyOrigin.OTHER_GRIMOIRE,SpellStudyOrigin.OWN_GRIMOIRE)
        if book:
            _id(self.grimoire_id,'actual source grimoire')
            if self.grimoire_owner_id is not None:_id(self.grimoire_owner_id,'source grimoire owner')
            if self.origin is SpellStudyOrigin.OWN_GRIMOIRE and self.grimoire_owner_id is None:
                raise ValueError('own-grimoire study needs its actual owner')
        elif self.grimoire_id is not None or self.grimoire_owner_id is not None:
            raise ValueError('a witnessed/improvised source cannot invent a source grimoire')
        if book:
            if self.source_actor_id is not None:
                raise ValueError('grimoire study retains its actual book source, not a fictional witnessed caster')
        else:_id(self.source_actor_id,'actual original caster')
        if self.completed_study is not None:
            _canonical(self.completed_study,SpellStudyCompletion,'earlier completed spell knowledge')
            known=self.completed_study
            if known.spell!=self.spell or self.origin is SpellStudyOrigin.IMPROVISED:
                raise ValueError('completed formal knowledge cannot change spell or become improvised again')
            if book:
                if (known.operation is not SpellStudyOperation.FORMALISE or known.grimoire_id!=self.grimoire_id
                        or known.actor_id!=self.grimoire_owner_id):
                    raise ValueError('completed grimoire knowledge must retain its actual book and author')
            elif known.actor_id!=self.source_actor_id:
                raise ValueError('completed witnessed knowledge belongs to its actual other Wizard')

    @property
    def casting_value(self)->Fraction:
        return Fraction(self.spell.casting_value) if self.completed_study is None else self.completed_study.casting_value


def _owner(talents,facts):
    _canonical(facts,TalentOwnerFacts,'Endeavour acquisition facts')
    validate_acquired_talents(talents,facts)


def _history(source):
    history=source.history
    if type(history) is not tuple:
        raise TypeError('Endeavours retain their exact immutable earlier receipts')
    for index,row in enumerate(history):
        if type(row) not in (SpellStudyResult,FamiliarResummonResult):
            raise TypeError('Endeavour history contains an unknown activity receipt')
        _canonical(row,type(row),'earlier Endeavour')
        previous=row.source_request
        if previous.actor_id!=source.actor_id or previous.history!=history[:index]:
            raise ValueError('Endeavour history changed its actual actor or ordered source prefix')
        if previous.id==source.id or previous.test.id==source.test.id:
            raise ValueError('one actual Endeavour/Test source cannot be consumed twice')
        if (previous.downtime_id,previous.endeavour_id)==(source.downtime_id,source.endeavour_id):
            raise ValueError('one Endeavour permits only one actual Test')


def _test(source,bonus_rule=None):
    _canonical(source.test,TestRequest,'actual Endeavour Test')
    _canonical(source.conditions,ConditionState,'current Endeavour Conditions')
    if source.test.id!=source.id+(':recall' if type(source) is SpellStudyRequest else ':willpower'):
        raise ValueError('Endeavour Test identity must retain its actual activity source')
    reserved=(BABBLER_RULE_ID,BOOKREST_RULE_ID)
    if any(row.rule_id in reserved for row in source.test.dice_modifiers):
        raise ValueError('Familiar study bonus belongs to its actual owner, not the incoming Test')
    prepared=source.test
    if bonus_rule is not None:
        prepared=replace(prepared,dice_modifiers=(*prepared.dice_modifiers,DiceModifier(bonus_rule,1)))
    from towr.rules.drained_test_resolution import prepare_drained_test
    return prepare_drained_test(DrainedTestPreparationRequest(source.id+':drained',source.actor_id,
        source.conditions,prepared,fate_glorious_proofs=source.fate_glorious_proofs)).test


def _study_bonus(source):
    access=FamiliarAccess(source.talents)
    if source.familiar is None:
        return None
    validate_familiar_facts(access,source.familiar)
    # Accepted C62C retains these printed nonphysical bonuses while alive,
    # including linked-away/hidden. Physical Bookrest holding is separate.
    if not source.familiar.alive:return None
    effect=(FamiliarEffect.BOOKREST if source.operation is SpellStudyOperation.FORMALISE else FamiliarEffect.BABBLER)
    return (BOOKREST_RULE_ID if effect is FamiliarEffect.BOOKREST else BABBLER_RULE_ID) if effect in access.effects else None


@dataclass(frozen=True,slots=True)
class SpellStudyRequest:
    id:str
    actor_id:str
    downtime_id:str
    endeavour_id:str
    operation:SpellStudyOperation
    study:SpellStudySource
    talents:tuple[AcquiredTalent,...]
    owner_facts:TalentOwnerFacts
    known_lore_ids:tuple[str,...]
    literacy_lore:TalentLoreFact|None
    test:TestRequest
    destination_grimoire_id:str|None=None
    familiar:FamiliarFacts|None=None
    conditions:ConditionState=field(default_factory=ConditionState)
    history:tuple[SpellStudyResult|FamiliarResummonResult,...]=()
    fate_glorious_proofs:tuple[FateGloriousProof,...]=field(default=(),kw_only=True)
    progress:ExactingTestProgress=field(init=False)
    prepared_test:TestRequest=field(init=False)

    def __post_init__(self):
        for name in ('id','actor_id','downtime_id','endeavour_id'):_id(getattr(self,name),name)
        if type(self.operation) is not SpellStudyOperation:raise TypeError('study requires a typed operation')
        _canonical(self.study,SpellStudySource,'actual study provenance')
        _owner(self.talents,self.owner_facts)
        if not has_talent(self.talents,TalentId.WIZARD):
            raise ValueError('Formalise/Memorise Spell operatively requires the actual Wizard Talent')
        if (type(self.known_lore_ids) is not tuple or not self.known_lore_ids
                or len(set(self.known_lore_ids))!=len(self.known_lore_ids)):
            raise TypeError('study retains distinct actual current Magic Lores')
        for lore in self.known_lore_ids:_id(lore,'current Magic Lore')
        if self.study.spell.lore_id not in self.known_lore_ids:
            raise ValueError('the studied spell must correspond to an actual known Magic Lore')
        if any(row.id in self.known_lore_ids and not row.magic for row in self.owner_facts.lores):
            raise ValueError('current Magic Lore conflicts with its existing Lore classification')
        if self.literacy_lore is not None:
            _canonical(self.literacy_lore,TalentLoreFact,'current Literacy Lore')
            if self.literacy_lore.id!='literacy' or self.literacy_lore.magic:
                raise ValueError('spell study Literacy is the actual ordinary Literacy Lore')
            existing=next((row for row in self.owner_facts.lores if row.id=='literacy'),None)
            if existing is not None and existing!=self.literacy_lore:
                raise ValueError('current Literacy conflicts with its existing Lore classification')
        own=self.study.origin is SpellStudyOrigin.OWN_GRIMOIRE
        if self.study.origin is SpellStudyOrigin.IMPROVISED and self.study.source_actor_id!=self.actor_id:
            raise ValueError('an improvised study source must be a spell the learner actually cast')
        if self.study.origin is SpellStudyOrigin.WITNESSED_FORMAL and self.study.source_actor_id==self.actor_id:
            raise ValueError('a witnessed formal study source must retain the other actual Wizard')
        if own and self.study.grimoire_owner_id!=self.actor_id:
            raise ValueError('own-grimoire study cannot borrow another actor\'s four-success target')
        if self.study.origin is SpellStudyOrigin.OTHER_GRIMOIRE and self.study.grimoire_owner_id==self.actor_id:
            raise ValueError('another Wizard\'s grimoire cannot be relabelled as the current owner')
        if self.operation is SpellStudyOperation.FORMALISE:
            if self.literacy_lore is None:raise ValueError('Formalise Spell requires actual current Literacy Lore')
            _id(self.destination_grimoire_id,'actual destination grimoire')
            if own:raise ValueError('an already inscribed own-grimoire spell does not need formalising again')
        elif self.destination_grimoire_id is not None:
            raise ValueError('Memorise Spell cannot invent a new inscribed grimoire')
        _test(self)
        _history(self)
        required=4 if self.operation is SpellStudyOperation.FORMALISE or own else 8
        matching=tuple(row for row in self.history if type(row) is SpellStudyResult
            and row.source_request.operation is self.operation and row.source_request.study==self.study
            and row.source_request.destination_grimoire_id==self.destination_grimoire_id)
        if matching and matching[-1].progress.completed:
            raise ValueError('a completed spell study cannot accept another Endeavour')
        contributions=tuple(row.contribution.contribution for row in matching)
        progress=ExactingTestProgress(self.actor_id+':'+self.study.id+':'+self.operation.value,
            required,contributions)
        object.__setattr__(self,'progress',progress)
        object.__setattr__(self,'prepared_test',_test(self,_study_bonus(self)))


@dataclass(frozen=True,slots=True)
class SpellStudyResult:
    source_request:SpellStudyRequest
    test_result:TestResult
    contribution:ExactingTestContributionResult=field(init=False)
    progress:ExactingTestProgress=field(init=False)

    def __post_init__(self):
        _canonical(self.source_request,SpellStudyRequest,'completed spell study source')
        source=self.source_request
        validate_completed_talent_test(source.prepared_test,self.test_result)
        from towr.rules.exacting_test_resolution import complete_exacting_test_contribution
        contribution=complete_exacting_test_contribution(ExactingTestContributionRequest(
            source.id+':contribution',source.progress,source.actor_id,source.prepared_test),self.test_result)
        object.__setattr__(self,'contribution',contribution)
        object.__setattr__(self,'progress',contribution.progress)

    @property
    def completion(self)->SpellStudyCompletion|None:
        return SpellStudyCompletion(self) if self.progress.completed else None


@dataclass(frozen=True,slots=True)
class SpellStudyCompletion:
    source:SpellStudyResult
    casting_value:Fraction=field(init=False)

    def __post_init__(self):
        _canonical(self.source,SpellStudyResult,'spell knowledge completion')
        if not self.source.progress.completed:
            raise ValueError('spell knowledge requires actual completed Exacting progress')
        study=self.source.source_request.study
        value=study.casting_value/(2 if study.origin is SpellStudyOrigin.IMPROVISED else 1)
        object.__setattr__(self,'casting_value',value)

    @property
    def actor_id(self):return self.source.source_request.actor_id
    @property
    def operation(self):return self.source.source_request.operation
    @property
    def spell(self):return self.source.source_request.study.spell
    @property
    def grimoire_id(self):return self.source.source_request.destination_grimoire_id


@dataclass(frozen=True,slots=True)
class FamiliarResummonRequest:
    id:str
    actor_id:str
    downtime_id:str
    endeavour_id:str
    access:FamiliarAccess
    owner_facts:TalentOwnerFacts
    familiar:FamiliarFacts
    ritual_confirmation_id:str
    arrival:FamiliarFacts
    test:TestRequest
    conditions:ConditionState=field(default_factory=ConditionState)
    history:tuple[SpellStudyResult|FamiliarResummonResult,...]=()
    fate_glorious_proofs:tuple[FateGloriousProof,...]=field(default=(),kw_only=True)
    destruction_source:FamiliarDestructionResult|None=field(default=None,kw_only=True)
    observations:tuple[FamiliarObservationResult|FamiliarBookHandoffResult,...]=field(default=(),kw_only=True)
    prepared_test:TestRequest=field(init=False)

    def __post_init__(self):
        for name in ('id','actor_id','downtime_id','endeavour_id','ritual_confirmation_id'):_id(getattr(self,name),name)
        _canonical(self.access,FamiliarAccess,'re-summoning acquisition')
        _owner(self.access.talents,self.owner_facts)
        validate_familiar_facts(self.access,self.familiar)
        validate_familiar_facts(self.access,self.arrival)
        if self.familiar.alive:raise ValueError('re-summoning requires the actually destroyed Familiar')
        if not self.arrival.alive or (self.arrival.id,self.arrival.gm_confirmation_id)!=(
                self.familiar.id,self.familiar.gm_confirmation_id):
            raise ValueError('re-summoning retains the same real Familiar and its explicit living arrival')
        if self.arrival.holding_grimoire_id is not None:
            raise ValueError('re-summoning does not pick up a grimoire or restore held equipment')
        _test(self)
        _history(self)
        prior=next((row for row in reversed(self.history) if type(row) is FamiliarResummonResult
            and row.source_request.familiar.id==self.familiar.id and row.familiar.alive),None)
        if self.destruction_source is not None:
            from towr.domain.familiar_lifecycle_models import FamiliarDestructionResult
            _canonical(self.destruction_source,FamiliarDestructionResult,'actual Familiar destruction')
            destroyed=self.destruction_source
            if (destroyed.owner_id!=self.actor_id or destroyed.access!=self.access
                    or destroyed.state!=self.familiar):
                raise ValueError('re-summoning replaced its actual owner or destroyed body source')
            if type(self.observations) is not tuple:
                raise TypeError('intervening Familiar observations retain an immutable actual source chain')
            preceding=None if prior is None else prior.familiar
            seen_observations=set()
            consumed_observations={event.id for row in self.history
                if type(row) is FamiliarResummonResult and row.familiar.alive
                    and row.familiar.id==self.familiar.id
                for event in row.source_request.observations}
            preceding_scene=None
            for observation in self.observations:
                if type(observation) not in (FamiliarObservationResult,FamiliarBookHandoffResult):
                    raise TypeError('intervening Familiar source needs an actual observation or physical book handoff')
                _canonical(observation,type(observation),'actual intervening Familiar observation or handoff')
                if observation.owner_id!=self.actor_id or observation.source.access!=self.access:
                    raise ValueError('intervening observation belongs to another Familiar owner or acquisition')
                if observation.id in consumed_observations:
                    raise ValueError('an intervening Familiar receipt cannot be reused after a successful re-summon')
                if preceding is not None and observation.previous!=preceding:
                    raise ValueError('intervening observation changed its actual preceding Familiar state')
                if preceding_scene is not None and observation.source.previous!=preceding_scene:
                    raise ValueError('intervening observation changed its complete physical preceding scene')
                preceding_scene=observation.state
                if observation.id in seen_observations:raise ValueError('Familiar observation cannot repeat in its source chain')
                seen_observations.add(observation.id)
                preceding=observation.state.facts
            if preceding is not None and destroyed.previous!=preceding:
                raise ValueError('a later destruction must follow the actual restored Familiar and observations')
            if any(type(row) is FamiliarResummonResult and row.familiar.alive
                    and row.source_request.destruction_source is not None
                    and row.source_request.destruction_source.id==destroyed.id for row in self.history):
                raise ValueError('one actual destruction cannot authorize two successful re-summons')
        elif prior is not None or self.observations:
            raise ValueError('an already re-summoned or observed Familiar needs an actual new destruction source')
        object.__setattr__(self,'prepared_test',_test(self))


@dataclass(frozen=True,slots=True)
class FamiliarResummonResult:
    source_request:FamiliarResummonRequest
    test_result:TestResult
    familiar:FamiliarFacts=field(init=False)

    def __post_init__(self):
        _canonical(self.source_request,FamiliarResummonRequest,'completed re-summoning source')
        validate_completed_talent_test(self.source_request.prepared_test,self.test_result)
        object.__setattr__(self,'familiar',self.source_request.arrival if self.test_result.succeeded
            else self.source_request.familiar)

