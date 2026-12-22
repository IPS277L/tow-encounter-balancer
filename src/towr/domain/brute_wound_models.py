"""Confirmed Brute wound bands (GM1.1 VII92–93 and profile cards)."""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.monstrosity_models import MonstrosityNaturalAttack
from towr.domain.movement_models import MovementSpeed


class BruteRegenerationKind(str, Enum):
    TROLL = 'troll'
    WARPED_FORM = 'warped_form'


@dataclass(frozen=True, slots=True)
class BruteWoundSource:
    gm_confirmation_id: str
    broken_from_wounds: int | None = None
    staggered_from_wounds: int | None = None
    prone_from_wounds: int | None = None
    drained_from_wounds: int | None = None
    cancel_aim: bool = False
    distract_attacker: bool = False
    glorious_next_attack: bool = False
    melee_die_per_wound: bool = False
    must_choose_wound_at_zero: bool = False
    feel_no_pain: bool = False
    speed: MovementSpeed | None = None
    wounded_speed: MovementSpeed | None = None
    fly: bool = False
    flight_lost_from_wounds: int | None = None
    natural_attacks: tuple[MonstrosityNaturalAttack, ...] = ()
    regeneration: BruteRegenerationKind | None = None
    fearsome: bool = False
    stupidity: bool = False
    vomit: bool = False
    stone_troll: bool = False
    river_troll: bool = False
    quickening_storm: bool = False
    undead_warlord: bool = False
    sundering_blow: bool = False

    def __post_init__(self):
        if type(self.gm_confirmation_id) is not str or not self.gm_confirmation_id.strip():
            raise ValueError('Brute wound bands require a confirmed source')
        for threshold in self.thresholds:
            if threshold is not None and (type(threshold) is not int or threshold < 1):
                raise ValueError('Brute wound thresholds must be positive exact integers')
        for flag in (self.cancel_aim,self.distract_attacker,self.glorious_next_attack,
                self.melee_die_per_wound,self.must_choose_wound_at_zero,self.feel_no_pain,self.fly,
                self.fearsome,self.stupidity,self.vomit,self.stone_troll,self.river_troll,self.quickening_storm,
                self.undead_warlord,self.sundering_blow):
            if type(flag) is not bool:
                raise TypeError('Brute wound flags must be exact booleans')
        if self.stone_troll and self.river_troll:
            raise ValueError('Stone Troll and River Troll variants require distinct sources')
        for speed in (self.speed,self.wounded_speed):
            if speed is not None and type(speed) is not MovementSpeed:
                raise TypeError('Brute speed requires its exact typed value')
        if self.wounded_speed is not None and self.speed is None:
            raise ValueError('wounded speed requires its unwounded speed')
        if self.flight_lost_from_wounds is not None and not self.fly:
            raise ValueError('flight loss requires actual Fly')
        if self.regeneration is not None and type(self.regeneration) is not BruteRegenerationKind:
            raise TypeError('Brute regeneration requires an exact kind')
        if type(self.natural_attacks) is not tuple or any(type(row) is not MonstrosityNaturalAttack for row in self.natural_attacks):
            raise TypeError('Brute natural attacks require their immutable sources')
        if len({row.id for row in self.natural_attacks}) != len(self.natural_attacks):
            raise ValueError('Brute natural attack IDs must be distinct')
        for row in self.natural_attacks:
            replace(row)

    @property
    def thresholds(self):
        return (self.broken_from_wounds,self.staggered_from_wounds,self.prone_from_wounds,
            self.drained_from_wounds,self.flight_lost_from_wounds,
            *(row.disabled_from_wounds for row in self.natural_attacks))

    @property
    def minimum_wound_limit(self):
        return max((1,*(value for value in self.thresholds if value is not None)))+1

    def validate_wound_limit(self,limit):
        if limit < self.minimum_wound_limit or self.feel_no_pain and limit != 2:
            raise ValueError('Brute wound bands require compatible surviving thresholds and limit')

    def current_speed(self,wounds):
        return self.wounded_speed if wounds and self.wounded_speed is not None else self.speed


def brute_wound_source(definition):
    """Use the same rules for admitted authored and reserved printed profiles."""
    if definition.brute_wounds is not None:
        return definition.brute_wounds
    name = definition.id
    if not name.startswith('pc-book-npc:') and name != 'faith:white-wolf':
        return None
    name = name.removeprefix('pc-book-npc:')
    fields = None
    if name in ('empire_official_dagger','empire_official_pistol'):
        fields = dict(broken_from_wounds=1)
    elif name in ('empire_knight_lance','empire_knight_lance_shield','knight_white_wolf_hammer',
            'big_un_choppas','big_un_spear_shield','big_un_spear','bear_sweeping_claws','bear_crushing_weight',
            'demigryph','white_wolf_clamping_jaws','white_wolf_rending_claws','faith:white-wolf'):
        fields = dict(drained_from_wounds=1)
    elif name == 'great_stag':
        fields = dict(drained_from_wounds=2)
    elif name in ('imperial_ogre_greathammer','imperial_ogre_pistol'):
        fields = dict(speed=MovementSpeed.FAST,wounded_speed=MovementSpeed.NORMAL)
    elif name == 'elf_merchant_jewelled_blade':
        fields = dict(staggered_from_wounds=1)
    elif name == 'dwarf_brewguard_warhammer':
        fields = dict(distract_attacker=True)
    elif name == 'hochland_sharpshooter_axe':
        fields = dict(cancel_aim=True)
    elif name in ('flagellant_flails','flagellant_hooks_chains'):
        fields = dict(feel_no_pain=True)
    elif name == 'bestigor_massive_axe':
        fields = dict(glorious_next_attack=True,must_choose_wound_at_zero=True)
    elif name in ('razorgor','minotaur_axe','minotaur_dual_axes','minotaur_greataxe'):
        fields = dict(melee_die_per_wound=True)
    elif name == 'centigor_spear':
        fields = dict(prone_from_wounds=1)
    elif name == 'pegasus_grounded':
        fields = dict(speed=MovementSpeed.FAST,fly=True,flight_lost_from_wounds=1)
    elif name == 'skin_wolf':
        fields = dict(regeneration=BruteRegenerationKind.WARPED_FORM)
    if fields is None:
        return None
    from towr.domain.pc_npc_ability_models import validate_pc_npc_ability_definition
    validate_pc_npc_ability_definition(definition)
    return BruteWoundSource(definition.source_rule_id,**fields)
