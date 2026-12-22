"""Intrinsic natural weapons and bodies (GM1.1 VII136–138,175)."""
from dataclasses import dataclass, replace

from towr.domain.monstrosity_models import MonstrosityNaturalAttack
from towr.domain.movement_models import MovementSpeed
from towr.domain.test_models import Skill

NATURAL_ATTACK_RULE_ID='RULE-NPC-003:natural-attack'
NATURAL_CHARGE_RULE_ID='RULE-NPC-003:natural-charge'


@dataclass(frozen=True,slots=True)
class NpcNaturalCombatSource:
    gm_confirmation_id:str
    attacks:tuple[MonstrosityNaturalAttack,...]
    speed:MovementSpeed=MovementSpeed.NORMAL
    natural_armour:int=0
    usable_hands:bool=False
    pin_and_tear:tuple[str,str]|None=None
    enduring_strength:bool=False
    fearsome:bool=False
    crown_of_antlers:bool=False

    def __post_init__(self):
        if type(self.gm_confirmation_id) is not str or not self.gm_confirmation_id.strip():
            raise ValueError('natural combat requires its actual source')
        if (type(self.attacks) is not tuple or not self.attacks
                or any(type(row) is not MonstrosityNaturalAttack for row in self.attacks)
                or len({row.id for row in self.attacks})!=len(self.attacks)):
            raise ValueError('natural combat requires distinct ordered natural attack sources')
        for row in self.attacks:replace(row)
        if type(self.speed) is not MovementSpeed or type(self.natural_armour) is not int or self.natural_armour<0:
            raise ValueError('natural combat requires its own speed and nonnegative natural armour')
        if any(type(value) is not bool for value in (self.usable_hands,self.enduring_strength,self.fearsome,self.crown_of_antlers)):
            raise TypeError('natural combat abilities require exact booleans')
        if self.crown_of_antlers:
            antlers=next((row for row in self.attacks if row.id=='mighty_antlers'),None)
            trample=next((row for row in self.attacks if row.id=='trample'),None)
            if (antlers is None or antlers.skill is not Skill.MELEE or antlers.prone_only
                    or antlers.swallow_whole or antlers.rough_shove or antlers.prone_on_hit
                    or trample is None or trample.skill is not Skill.BRAWN or not trample.prone_only
                    or trample.rough_shove or trample.swallow_whole):
                raise ValueError('Crown of Antlers needs actual Mighty Antlers and Prone-only Trample')
        if self.pin_and_tear is not None:
            if (type(self.pin_and_tear) is not tuple or len(self.pin_and_tear)!=2
                    or any(type(value) is not str for value in self.pin_and_tear)
                    or self.pin_and_tear[0]==self.pin_and_tear[1]):
                raise ValueError('Pin and Tear requires two distinct actual natural attacks')
            jaws,claws=(next((row for row in self.attacks if row.id==key),None) for key in self.pin_and_tear)
            if (jaws is None or claws is None or not jaws.forbids_give_ground
                    or jaws.skill is not Skill.MELEE or claws.skill is not Skill.MELEE
                    or jaws.swallow_whole or claws.swallow_whole):
                raise ValueError('Pin and Tear needs actual Clamping Jaws and Rending Claws sources')

    def validate_wound_limit(self,limit):
        if any(row.disabled_from_wounds is not None and (limit is None or row.disabled_from_wounds>=limit)
                for row in self.attacks):
            raise ValueError('natural attack loss requires an actual surviving profile Wound threshold')


def natural_combat_source(definition):
    return getattr(definition,'natural_combat',None)
