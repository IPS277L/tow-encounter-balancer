"""Actual Talent recovery and retreat Conditions under Morr's protection."""
from dataclasses import dataclass,field,replace
from towr.domain.condition_models import Condition
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState


@dataclass(frozen=True,slots=True)
class MorrQuestingRecovery:
    proof:object
    previous_state:CharacterInjuryState|ProfileInjuryState=field(init=False)
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_vow_models import PcQuestingRecoveryProof
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.faith_prayer_test_models import _same
        if type(self.proof) is not PcQuestingRecoveryProof or not _same(self.proof,replace(self.proof)):
            raise TypeError('Morr Questing recovery retains its actual canonical paid Vow continuation')
        if self.proof.mode=='none':raise ValueError('an unpaid Questing continuation cannot change a protected body')
        previous=pc_actor_injury(self.source,self.target_id)
        object.__setattr__(self,'previous_state',previous)
        object.__setattr__(self,'state',replace(previous,conditions=previous.conditions.without_condition(Condition.BROKEN)))

    @property
    def source(self):return self.proof.source
    @property
    def target_id(self):return self.proof.actor_id
    @property
    def battle_id(self):return self.source.source.id
    @property
    def source_id(self):return self.proof.id


@dataclass(frozen=True,slots=True)
class MorrGiveGroundConditions:
    source:object
    proof:object
    previous_state:CharacterInjuryState|ProfileInjuryState=field(init=False)
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_give_ground_models import PcGiveGroundProof,PcAfterGiveGroundProof,project_pc_give_ground
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        if type(self.source) is not PcMeleeState or type(self.proof) not in (PcGiveGroundProof,PcAfterGiveGroundProof):
            raise TypeError('protected Give Ground retains its actual movement/Condition receipt')
        updates=project_pc_give_ground(self.source,self.proof)
        previous=pc_actor_injury(self.source,self.target_id)
        after=pc_actor_injury(MorrPhysicalView(self.source,updates),self.target_id)
        if replace(after,conditions=previous.conditions)!=previous:
            raise ValueError('Give Ground Conditions cannot change health or mortality')
        object.__setattr__(self,'previous_state',previous)
        object.__setattr__(self,'state',after)

    @property
    def target_id(self):return self.proof.actor_id
    @property
    def battle_id(self):return self.source.source.id
    @property
    def source_id(self):
        from towr.domain.pc_give_ground_models import PcGiveGroundProof
        request=self.proof.request.source if type(self.proof) is PcGiveGroundProof else self.proof.request
        return request.resolution_id+':morr-ground:'+type(self.proof).__name__+':'+request.rule_id


@dataclass(frozen=True,slots=True)
class MorrConditionRecovery:
    source: object
    proof: object
    target_id: str
    previous_state: CharacterInjuryState | ProfileInjuryState = field(init=False)
    state: CharacterInjuryState | ProfileInjuryState = field(init=False)

    def __post_init__(self):
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_condition_recover_models import PcConditionRecoverProof, project_condition_recover
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        if type(self.source) is not PcMeleeState or type(self.proof) is not PcConditionRecoverProof:
            raise TypeError('protected Condition Recover needs its actual preceding frame and Test')
        if self.target_id not in (self.proof.actor_id,self.proof.target_id):
            raise ValueError('protected Condition Recover requires an actual participant in this action')
        updates = project_condition_recover(self.source, self.proof)
        object.__setattr__(self, 'previous_state', pc_actor_injury(self.source, self.target_id))
        object.__setattr__(self, 'state', pc_actor_injury(MorrPhysicalView(self.source, updates), self.target_id))

    @property
    def battle_id(self): return self.source.source.id

    @property
    def source_id(self): return self.proof.request.id + ':morr-condition-recover'
