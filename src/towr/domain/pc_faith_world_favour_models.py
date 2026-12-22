"""Current narrative Favours from acquired Faith and actual GM world facts.

These are knowledge and permissions. A rescue destination grants no instant
move, a meal fact creates no food, and a penalty exemption creates no success.
"""
from __future__ import annotations
from dataclasses import dataclass,field
from typing import TYPE_CHECKING

from towr.domain import faith_world_favour_models as favour

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


@dataclass(frozen=True,slots=True)
class PcFaithWorldFavours:
    source:PcMeleeState
    actor_id:str
    meals:tuple[tuple[favour.RhyaMealFact,bool],...]=field(init=False)
    homes:tuple[tuple[favour.RhyaWelcomeFact,str|None],...]=field(init=False)
    following:tuple[tuple[favour.TaalFollowingFact,bool|None],...]=field(init=False)
    mortality:tuple[tuple[favour.MorrMortalityFact,bool|None],...]=field(init=False)
    corpse_ages:tuple[tuple[favour.MorrCorpseAgeFact,int|None],...]=field(init=False)
    wolves:tuple[tuple[favour.WildWolfFact,favour.WolfRecognition|None],...]=field(init=False)
    games:tuple[tuple[favour.RanaldGamblingFact,str|None],...]=field(init=False)
    witnesses:tuple[tuple[favour.RanaldWitnessFact,bool],...]=field(init=False)
    speech:tuple[tuple[favour.VerenaSpeechFact,tuple[str,...]],...]=field(init=False)
    references:tuple[tuple[favour.VerenaReferenceFact,str|None],...]=field(init=False)
    water:tuple[favour.ManannWaterProtection,...]=field(init=False)
    ignored_penalty_ids:tuple[str,...]=field(init=False)

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,validate_pc_melee_state_source
        from towr.domain.pc_actor_models import pc_actor_side
        from towr.domain.pc_faith_models import actor_faith
        if type(self.source) is not PcMeleeState:
            raise TypeError('native world Favours require the complete actual current frame')
        validate_pc_melee_state_source(self.source)
        pc_actor_side(self.source,self.actor_id)
        owner=actor_faith(self.source,self.actor_id)
        context=None if self.source.source.battlefield is None else self.source.source.battlefield.faith_context
        world=None if context is None else context.world
        queries=(('meals','rhya_meals',favour.rhya_meal_satisfies_day),
            ('homes','rhya_homes',favour.rhya_welcoming_home),
            ('following','taal_following',favour.taal_knows_followed),
            ('mortality','morr_mortality',favour.morr_knows_near_death),
            ('corpse_ages','morr_corpse_ages',favour.morr_corpse_age),
            ('wolves','wild_wolves',favour.ulric_wolf_recognition),
            ('games','gambling_opportunities',favour.ranald_gambling_opportunity),
            ('witnesses','ranald_witnesses',favour.ranald_witnesses_cannot_agree),
            ('speech','verena_speech',favour.verena_credible_to),
            ('references','verena_references',favour.verena_reference))
        from towr.domain.pc_taal_priest_models import innate_taal_favour
        for name,collection,query in queries:
            if name=='following' and world is not None and innate_taal_favour(self.source,self.actor_id):
                rows=tuple((fact,fact.being_followed if fact.in_wilderness else None)
                    for fact in world.taal_following if fact.actor_id==self.actor_id)
            else:
                rows=() if owner is None or world is None else tuple(
                    (fact,query(owner.observance,fact)) for fact in getattr(world,collection)
                    if fact.actor_id==self.actor_id)
            object.__setattr__(self,name,rows)
        water=() if owner is None or world is None else tuple(
            favour.manann_water_protection(owner.observance,fact)
            for fact in world.manann_water if fact.actor_id==self.actor_id)
        object.__setattr__(self,'water',water)
        object.__setattr__(self,'ignored_penalty_ids',pc_faith_ignored_penalties(self.source,self.actor_id))


def pc_faith_ignored_penalties(state,actor)->tuple[str,...]:
    """Exempt only named, actual GM-classified penalty sources, never a Skill."""
    context=None if state.source.battlefield is None else state.source.battlefield.faith_context
    world=None if context is None else context.world
    if world is None or not (world.penalties or world.manann_water):return ()
    from towr.domain.pc_faith_models import actor_faith
    owner=actor_faith(state,actor)
    if owner is None:return ()
    values=[row.source_id for row in world.penalties
        if row.actor_id==actor and favour.narrative_penalty_prevented(owner.observance,row)]
    for row in world.manann_water:
        if row.actor_id==actor:
            values.extend(favour.manann_water_protection(owner.observance,row).ignored_fishing_gear_penalty_ids)
    return tuple(dict.fromkeys(values))


def pc_faith_world_favours(state,actor)->PcFaithWorldFavours:
    return PcFaithWorldFavours(state,actor)
