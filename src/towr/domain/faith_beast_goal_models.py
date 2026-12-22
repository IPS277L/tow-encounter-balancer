"""Finite GM beast goals, PG1.4 VII141 and accepted ADR-0141 C57.

A goal names an outcome; it neither grants an action nor executes text IDs.
The native scene owns real movement, lawful attacks and departure.
"""
from __future__ import annotations
from dataclasses import dataclass,field
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.faith_world_models import world_id,world_bool,world_source,BeastOrderFacts
from towr.domain.faith_prayer_test_models import PrayerTestResult

if TYPE_CHECKING:
    from towr.domain.faith_world_context_models import BeastCommandOffer
    from towr.domain.faith_world_prayer_models import LordOfTheWildResult
    from towr.domain.pc_platter_models import PlatterArrivalSource


class BeastGoalKind(str,Enum):
    ATTACK='attack'
    MOVE='move'
    FOLLOW='follow'
    HOLD='hold'
    CEASE='cease'
    LEAVE='leave'


@dataclass(frozen=True,slots=True)
class BeastCommandExit:
    gm_confirmation_id:str
    zone_id:str
    outside_battle_confirmed:bool=True
    portal_path_id:str|None=None

    def __post_init__(self):
        world_id(self.gm_confirmation_id,'beast-command exit GM source')
        world_id(self.zone_id,'actual beast-command exit Zone')
        world_bool(self.outside_battle_confirmed,'actual exit from battle')
        if not self.outside_battle_confirmed:
            raise ValueError('beast departure requires an actual confirmed exit from battle')
        if self.portal_path_id is not None:world_id(self.portal_path_id,'actual existing exit Portal path')


def validate_beast_exit_path(exit,portal_scene):
    """The exit references an existing directed local route, never new geometry."""
    world_source(exit,BeastCommandExit)
    relevant=() if portal_scene is None else tuple(row for row in portal_scene.boundaries
        if exit.zone_id in row.shape.zone_ids)
    if not relevant:
        if exit.portal_path_id is not None:
            raise ValueError('beast exit Portal path needs its actual declared boundary routes')
        return
    if exit.portal_path_id is None:
        raise ValueError('an exit in a Portal Zone needs its explicit existing local physical path')
    for boundary in relevant:
        route=next((row for row in boundary.routes if row.id==exit.portal_path_id),None)
        if route is None or (route.origin_zone_id,route.destination_zone_id)!=(exit.zone_id,exit.zone_id):
            raise ValueError('beast exit path must exist against every actual local Portal boundary')


@dataclass(frozen=True,slots=True)
class BeastCombatGoal:
    kind:BeastGoalKind
    target_id:str|None=None
    zone_id:str|None=None
    exit:BeastCommandExit|None=None
    target_arrival_source:PlatterArrivalSource|None=None

    def __post_init__(self):
        if type(self.kind) is not BeastGoalKind:
            raise TypeError('beast goal requires its finite typed meaning')
        actor=self.kind in (BeastGoalKind.ATTACK,BeastGoalKind.FOLLOW)
        move=self.kind is BeastGoalKind.MOVE
        leave=self.kind is BeastGoalKind.LEAVE
        if actor:
            if (self.target_id is None)==(self.target_arrival_source is None):
                raise ValueError('beast goal requires its actual target or arrival source')
            if self.target_arrival_source is None:
                world_id(self.target_id,'actual beast-goal actor')
            else:
                from towr.domain.pc_platter_models import PlatterArrivalSource
                world_source(self.target_arrival_source,PlatterArrivalSource)
        elif self.target_id is not None or self.target_arrival_source is not None:
            raise ValueError('this beast goal cannot borrow a target actor')
        if move:world_id(self.zone_id,'actual beast-goal Zone')
        elif self.zone_id is not None:raise ValueError('this beast goal cannot borrow a destination Zone')
        if leave:world_source(self.exit,BeastCommandExit)
        elif self.exit is not None:raise ValueError('only leaving names an actual exit')


def beast_order_for_offer(offer,willpower:PrayerTestResult)->BeastOrderFacts:
    """Interpret only a declared GM alternative after the real final Test."""
    from towr.domain.faith_world_context_models import BeastCommandOffer
    world_source(offer,BeastCommandOffer)
    world_source(willpower,PrayerTestResult)
    complication=offer.misunderstood_goal is not None and willpower.test.effective_successes==1
    return BeastOrderFacts(offer.gm_confirmation_id,offer.beast_id,offer.intended_order_id,
        offer.intended_order_id+':misunderstood' if complication else offer.intended_order_id,
        offer.within_understanding,offer.great_danger,offer.far_from_hunting_grounds,
        complication,willpower.source.test.id if complication else None)


@dataclass(frozen=True,slots=True)
class BeastCommandBinding:
    result:'LordOfTheWildResult'
    offer:'BeastCommandOffer'
    goal:BeastCombatGoal|None=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_world_context_models import BeastCommandOffer
        from towr.domain.faith_world_prayer_models import LordOfTheWildResult
        from towr.domain.faith_prayer_test_models import _same
        world_source(self.result,LordOfTheWildResult)
        world_source(self.offer,BeastCommandOffer)
        if self.result.source.activation.actor_id not in self.offer.accessible_actor_ids:
            raise ValueError('beast command cannot borrow another actor GM access')
        expected=beast_order_for_offer(self.offer,self.result.willpower)
        order=self.result.order
        if order.complication_applied and self.result.willpower.test.effective_successes!=1:
            raise ValueError('beast misunderstanding requires the actual marginal final Test')
        if self.offer.combat_goal is None:
            # Existing world-only GM orders remain opaque world facts.
            names=('gm_confirmation_id','beast_id','intended_order_id','within_understanding',
                'great_danger','far_from_hunting_grounds')
            matches=all(getattr(order,name)==getattr(expected,name) for name in names)
        else:matches=_same(order,expected)
        if not matches:
            raise ValueError('beast command replaced its actual offer or final GM interpretation')
        goal=(self.offer.misunderstood_goal if expected.complication_applied else self.offer.combat_goal)
        object.__setattr__(self,'goal',goal if self.result.accepted_order_id is not None else None)

    @property
    def beast_id(self):return self.offer.beast_id
    @property
    def instance_id(self):return self.result.source.activation.instance_id
