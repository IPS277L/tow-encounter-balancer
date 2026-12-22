"""Printed Giant Attack table, GM1.1 VII184–185."""
from __future__ import annotations
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_bilocation_models import BilocationBody

GIANT_ATTACK_RULE_ID='BOOK-GM-GUIDE:1.1:p184:giant:attacks'
GIANT_HEADBUTT_RULE_ID=GIANT_ATTACK_RULE_ID+':headbutt'
GIANT_THROW_RULE_ID=GIANT_ATTACK_RULE_ID+':get-lost'
GIANT_CLUB_RULE_ID=GIANT_ATTACK_RULE_ID+':club-swing'
GIANT_JUMP_RULE_ID=GIANT_ATTACK_RULE_ID+':jump-up-down'
GIANT_STOMP_RULE_ID='BOOK-GM-GUIDE:1.1:p185:giant:stomp'


class GiantAttackRow(str,Enum):
    HEADBUTT='headbutt'
    DEVOUR='devour'
    GET_LOST='get_lost'
    CLUB_SWING='club_swing'
    JUMP_UP_DOWN='jump_up_down'


def giant_attack_row(die):
    if type(die) is not int or not 1<=die<=10:
        raise ValueError('Giant Attack table requires an actual d10 result')
    return tuple(GiantAttackRow)[(die-1)//2]


@dataclass(frozen=True,slots=True)
class GiantThrowImpactSpec:
    actor_id: str
    rule_id: str=GIANT_THROW_RULE_ID

    def __post_init__(self):
        from towr.domain.ogre_models import OGRE_THROW_RULE_ID
        if type(self.actor_id) is not str or not self.actor_id.strip() or self.rule_id not in (GIANT_THROW_RULE_ID,OGRE_THROW_RULE_ID):
            raise ValueError('Get Lost requires its actual Giant and printed attack')


@dataclass(frozen=True,slots=True)
class GiantThrowDeclaration:
    actor_id: str
    round_number: int
    zone_id: str
    gm_confirmation_id: str
    on_top_actor_id: str|None=None
    on_top_body: BilocationBody|None=None

    def __post_init__(self):
        from towr.domain.pc_bilocation_models import BilocationBody
        if (any(type(value) is not str or not value.strip() for value in (self.actor_id,self.zone_id,self.gm_confirmation_id))
                or type(self.round_number) is not int or self.round_number<1):
            raise ValueError('Get Lost retains the actual Giant, round, landing Zone and confirmation')
        if self.on_top_actor_id is not None and (type(self.on_top_actor_id) is not str
                or not self.on_top_actor_id.strip() or self.on_top_actor_id==self.actor_id):
            raise ValueError('Get Lost landing occupant requires its actual distinct ID')
        if self.on_top_body is not None and (type(self.on_top_body) is not BilocationBody
                or self.on_top_actor_id is None):
            raise ValueError('Get Lost landing body requires its exact declared occupant')


def giant_table_profiles():
    from towr.domain.attack_models import DamageProfile,ProneBeforeGiveGroundSpec
    from towr.domain.gullet_models import GIANT_DEVOUR_RULE_ID
    from towr.domain.npc_attack_preparation_models import NpcAttackProfile
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.test_models import InlineProfile,Skill
    def profile(identifier,rule,dice,threshold,damage=None,**impact):
        return NpcAttackProfile(identifier,rule,Skill.MELEE,InlineProfile(dice,threshold),
            None if damage is None else DamageProfile(damage),RangedWeaponRange.CLOSE,RangedWeaponRange.CLOSE,None,**impact)
    return (
        profile('giant_headbutt',GIANT_HEADBUTT_RULE_ID,6,5,8),
        profile('giant_devour',GIANT_DEVOUR_RULE_ID,2,3,gullet_impact=True),
        profile('giant_get_lost',GIANT_THROW_RULE_ID,6,5,giant_throw_impact=True,
            secondary_effects=(ProneBeforeGiveGroundSpec(GIANT_THROW_RULE_ID),)),
        profile('giant_club_swing',GIANT_CLUB_RULE_ID,3,3,7),
        profile('giant_stomp',GIANT_STOMP_RULE_ID,6,5,5),
    )


def validate_giant_throws(scene, sources, actor_ids, max_rounds, battlefield, *, generated_ids=()):
    rows = scene.giant_throws
    if type(rows) is not tuple or any(type(row) is not GiantThrowDeclaration for row in rows):
        raise TypeError('Get Lost requires exact ordered declarations')
    if len({(row.actor_id, row.round_number) for row in rows}) != len(rows):
        raise ValueError('Get Lost declaration repeats a Giant and round')
    for row in rows:
        if (row.actor_id not in actor_ids or row.round_number > max_rounds
                or row.actor_id not in generated_ids and not getattr(sources.get(row.actor_id), 'giant_attacks', False)
                or row.zone_id not in battlefield.spatial.graph.zone_ids
                or row.on_top_actor_id is not None and row.on_top_actor_id not in actor_ids):
            raise ValueError('Get Lost requires its actual Giant, Zone, round and declared occupant')
        bilocated=any(fact.caster_id==row.on_top_actor_id for fact in scene.bilocations)
        if bilocated != (row.on_top_body is not None):
            raise ValueError('Get Lost requires a first or second body for a declared Bilocation occupant')
