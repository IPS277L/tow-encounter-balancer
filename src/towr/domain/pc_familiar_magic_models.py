"""Actual Familiar sources for magical Tests and one Miscast Table reroll.

PG1.4 III75, VIII157; C62 permits the unqualified bonuses while a Familiar
is alive, including Linked/Skulker absence. Physical bonuses have other gates.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_familiar_models import PcFamiliarState

from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_prayer_test_models import _same
from towr.domain.familiar_models import FamiliarAccess,FamiliarFacts,validate_familiar_facts
from towr.domain.familiar_miscast_models import FamiliarMiscastReroll,canonical_miscast_roll
from towr.domain.magic_models import MiscastRollRequest,MiscastRollResult,WizardMagicState
from towr.domain.magic_willpower_models import MagicWillpowerPurpose
from towr.domain.talent_catalog import FamiliarEffect
from towr.domain.test_models import DiceModifier,TestRequest


POISON_TONGUE_RULE_ID='RULE-TALENT-002:familiar-poison-tongue'


@dataclass(frozen=True,slots=True)
class FamiliarMagicSource:
    owner_id:str
    access:FamiliarAccess
    facts:FamiliarFacts
    component:PcFamiliarState|None=field(default=None,kw_only=True)

    def __post_init__(self):
        if type(self.owner_id) is not str or not self.owner_id.strip():
            raise TypeError('Familiar magic retains its exact actual owner identifier')
        validate_familiar_facts(self.access,self.facts)
        if self.component is not None:
            from towr.domain.pc_familiar_models import PcFamiliarState
            if type(self.component) is not PcFamiliarState or not _same(self.component,replace(self.component)):
                raise TypeError('battle Familiar magic retains its exact complete actual component')
            if (self.component.owner_id!=self.owner_id or not _same(self.component.access,self.access)
                    or not _same(self.component.facts,self.facts)):
                raise ValueError('Familiar magic component differs from its actual owner/acquisition/current facts')

    def grants(self,effect:FamiliarEffect)->bool:
        if type(effect) is not FamiliarEffect:
            raise TypeError('Familiar magic requires its exact chosen effect')
        if not _same(self,replace(self)):
            raise ValueError('Familiar magic changed its full actual acquisition/facts source')
        return self.facts.alive and effect in self.access.effects


def pc_familiar_magic_source(state,actor_id)->FamiliarMagicSource|None:
    from towr.domain.pc_familiar_models import pc_familiar
    current=pc_familiar(state,actor_id)
    return None if current is None else FamiliarMagicSource(actor_id,current.access,current.facts,component=current)


def familiar_dispel_test(source:FamiliarMagicSource|None,test:TestRequest,
        purpose:MagicWillpowerPurpose,conditions:ConditionState)->TestRequest:
    if type(test) is not TestRequest or type(purpose) is not MagicWillpowerPurpose or type(conditions) is not ConditionState:
        raise TypeError('Poison Tongue uses the exact prepared magical Test, purpose and Conditions')
    if not _same(test,replace(test)) or not _same(conditions,replace(conditions)):
        raise ValueError('Poison Tongue changed its actual Test or current Conditions')
    if source is not None and type(source) is not FamiliarMagicSource:
        raise TypeError('Poison Tongue requires the actual typed Familiar owner source')
    if any(mod.rule_id==POISON_TONGUE_RULE_ID for mod in test.dice_modifiers):
        raise ValueError('Poison Tongue cannot be applied twice to one prepared Test')
    if (source is None or purpose is MagicWillpowerPurpose.MAINTAINING
            or conditions.has(Condition.DRAINED) or not source.grants(FamiliarEffect.POISON_TONGUE)):
        return test
    return replace(test,dice_modifiers=(*test.dice_modifiers,DiceModifier(POISON_TONGUE_RULE_ID,1)))


def pc_familiar_dispel_modifiers(state,actor_id,purpose):
    """Prepare before common Drained filtering and Oath/Fate pool decisions."""
    if purpose is None:return ()
    if type(purpose) is not MagicWillpowerPurpose:
        raise TypeError('Familiar Dispel bonus needs its actual typed magical purpose')
    source=pc_familiar_magic_source(state,actor_id)
    if (purpose is MagicWillpowerPurpose.MAINTAINING or source is None
            or not source.grants(FamiliarEffect.POISON_TONGUE)):
        return ()
    return (DiceModifier(POISON_TONGUE_RULE_ID,1),)


@dataclass(frozen=True,slots=True)
class PcFamiliarMiscastReroll:
    source:FamiliarMagicSource
    reroll:FamiliarMiscastReroll

    def __post_init__(self):
        if type(self.source) is not FamiliarMagicSource or type(self.reroll) is not FamiliarMiscastReroll:
            raise TypeError('Chaos Sink retains its complete actual Familiar and one recorded table reroll')
        if not self.source.grants(FamiliarEffect.CHAOS_SINK):
            raise ValueError('Chaos Sink requires its actual live acquired Familiar source')
        if not _same(self.reroll,replace(self.reroll)):
            raise ValueError('Chaos Sink changed its canonical original/replacement table evidence')
        if self.reroll.request.target_id!=self.source.owner_id:
            raise ValueError('Chaos Sink cannot reroll another owner\'s Miscast Table')


def validate_familiar_miscast(source:FamiliarMagicSource|None,request:MiscastRollRequest,
        magic:WizardMagicState,result:MiscastRollResult,reroll:PcFamiliarMiscastReroll|None)->None:
    """Readmit final table evidence against the current owner, before effects."""
    if type(request) is not MiscastRollRequest or type(magic) is not WizardMagicState:
        raise TypeError('Miscast source requires its exact pending request and actual magic state')
    if reroll is None:
        canonical_miscast_roll(request,result)
        if not _same(result.state,magic):raise ValueError('Miscast result lost its actual current magic state')
        return
    if type(reroll) is not PcFamiliarMiscastReroll or not _same(reroll,replace(reroll)):
        raise TypeError('Miscast reroll requires its exact canonical Familiar receipt')
    if source is None or not _same(reroll.source,source):
        raise ValueError('Miscast reroll borrowed an absent, changed or different Familiar source')
    if (not _same(reroll.reroll.request,request) or not _same(reroll.reroll.original.state,magic)
            or not _same(reroll.reroll.result,result)):
        raise ValueError('Miscast reroll replaced its actual pending pool/request/final result')


def choose_familiar_miscast_die(source:FamiliarMagicSource|None,original:MiscastRollResult)->int|None:
    """C62's explicit bounded tactic: reduce expected sum, without future dice."""
    if source is None or not source.grants(FamiliarEffect.CHAOS_SINK):return None
    maximum=max(original.roll_values)
    return original.roll_values.index(maximum) if maximum>=6 else None


def complete_pc_miscast_roll(state,original:MiscastRollResult,die_index:int|None,rng):
    """Native choice after the real initial roll; None explicitly declines."""
    from towr.domain.pc_magic_actor_models import actor_magic_state
    from towr.domain.pc_magic_models import PcMiscastRollProof
    phase=state.magic_pending
    if phase is None or phase.miscast_request is None or phase.tasks:
        raise ValueError('Chaos Sink requires the actual unique pending table-roll phase')
    request=phase.miscast_request
    canonical_miscast_roll(request,original)
    if not _same(original.state,actor_magic_state(state,phase.caster_id)):
        raise ValueError('Chaos Sink initial roll changed its current actual pool')
    source=pc_familiar_magic_source(state,phase.caster_id)
    if die_index is None:return PcMiscastRollProof(request,original)
    if source is None or not source.grants(FamiliarEffect.CHAOS_SINK):
        raise ValueError('a Miscast die cannot be rerolled without the actual live Chaos Sink')
    if type(die_index) is not int or not 0<=die_index<request.dice_count:
        raise ValueError('Chaos Sink chooses one real table die before drawing its replacement')
    reroll=PcFamiliarMiscastReroll(source,FamiliarMiscastReroll(request,original,die_index,rng.randint(1,10)))
    return PcMiscastRollProof(request,reroll.reroll.result,familiar_reroll=reroll)


def build_pc_miscast_roll(state,rng):
    from towr.domain.pc_magic_actor_models import actor_magic_state
    from towr.rules.miscast_resolution import resolve_miscast_roll
    phase=state.magic_pending
    if phase is None or phase.miscast_request is None or phase.tasks:
        raise ValueError('Miscast roll requires its actual pending source, before effect execution')
    source=pc_familiar_magic_source(state,phase.caster_id)
    original=resolve_miscast_roll(phase.miscast_request,actor_magic_state(state,phase.caster_id),rng)
    return complete_pc_miscast_roll(state,original,choose_familiar_miscast_die(source,original),rng)
