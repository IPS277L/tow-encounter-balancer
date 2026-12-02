"""One explicitly restored life of Morr, PG1.4 VII145; accepted C54.

This pure body transition keeps the former death and injuries in its source.
The native owner proves the actual confirmed death, paid intervention and
new lifetime. Repair is limited to the GM-selected injuries and limbs.
"""
from dataclasses import dataclass,replace

from towr.domain.condition_models import Condition
from towr.domain.faith_miracle_healing_models import (
    MiracleBodyFunction,_id,_limbs,_injury,_repair_miracle_body,
)
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_terminal_wound_models import MorrLimb
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState,ProfileDirectDeathCause


@dataclass(frozen=True,slots=True)
class MorrMiracleReturn:
    id:str
    target_id:str
    wound_sequences:tuple[int,...]
    profile_wounds:int
    regrown_limbs:tuple[MorrLimb,...]
    body_function:MiracleBodyFunction
    body_restoration_confirmed:bool

    def __post_init__(self):
        _id(self.id,'Morr return');_id(self.target_id,'Morr returned hero')
        if (type(self.wound_sequences) is not tuple
                or any(type(sequence) is not int or sequence<1 for sequence in self.wound_sequences)):
            raise TypeError('Morr return selects exact positive injury sequences')
        if len(set(self.wound_sequences))!=len(self.wound_sequences):
            raise ValueError('Morr return cannot select an injury twice')
        if type(self.profile_wounds) is not int or self.profile_wounds<0:
            raise TypeError('Morr profile return requires an exact nonnegative Wound count')
        if self.wound_sequences and self.profile_wounds:
            raise ValueError('Morr return cannot mix Character injuries and Profile Wound counters')
        _limbs(self.regrown_limbs,'Morr return regrowth')
        if (type(self.body_function) is not MiracleBodyFunction
                or not _same(self.body_function,replace(self.body_function))):
            raise TypeError('Morr return retains its full exact actual body-function outcome')
        if type(self.body_restoration_confirmed) is not bool:
            raise TypeError('Morr return retains an exact GM body-restoration confirmation')
        if not self.body_restoration_confirmed:
            raise ValueError('Morr return requires confirmed actual body restoration')


def _values(spec,injury,independent_conditions,lost_limbs,limb_sources,death_source_id):
    if type(spec) is not MorrMiracleReturn or not _same(spec,replace(spec)):
        raise TypeError('Morr return retains its full exact immutable GM outcome')
    _id(death_source_id,'Morr confirmed death source')
    _injury(injury)
    if type(injury) is CharacterInjuryState:
        if not injury.dead:raise ValueError('Morr return requires an actually dead Character body')
        working=replace(injury,dead=False)
    else:
        if not injury.defeated:raise ValueError('Morr return requires an actually defeated Profile body')
        if type(injury.defeat_cause) is ProfileDirectDeathCause:
            raise ValueError('PG159 Catastrophic Death leaves the body beyond salvation or reanimation')
        # Confirmed death is supplied by the native chronology. Its historical
        # cause remains in before; a new life does not silently heal any HP.
        working=replace(injury,defeat_cause=None,defeated=injury.wounds>=injury.wound_limit)
    return _repair_miracle_body(working,spec.wound_sequences,spec.profile_wounds,
        spec.regrown_limbs,spec.body_function,independent_conditions,lost_limbs,limb_sources,
        require_change=False)


@dataclass(frozen=True,slots=True)
class MorrReturnTransition:
    spec:MorrMiracleReturn
    before:CharacterInjuryState|ProfileInjuryState
    after:CharacterInjuryState|ProfileInjuryState
    independent_conditions:frozenset[Condition]
    lost_limbs:tuple[MorrLimb,...]
    limb_sources:tuple[tuple[int,MorrLimb],...]
    death_source_id:str

    def __post_init__(self):
        expected=_values(self.spec,self.before,self.independent_conditions,self.lost_limbs,
            self.limb_sources,self.death_source_id)
        _injury(self.after)
        if not _same(self.after,expected):
            raise ValueError('Morr return result differs from its actual death, body and selected repair')


def resolve_morr_miracle_return(spec,injury,independent_conditions:frozenset[Condition],
        lost_limbs:tuple[MorrLimb,...]=(),*,limb_sources:tuple[tuple[int,MorrLimb],...]=(),
        death_source_id:str)->MorrReturnTransition:
    after=_values(spec,injury,independent_conditions,lost_limbs,limb_sources,death_source_id)
    return MorrReturnTransition(spec,injury,after,independent_conditions,lost_limbs,limb_sources,death_source_id)
