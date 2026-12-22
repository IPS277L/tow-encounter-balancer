"""Confirmed innate support abilities, GM1.1 VII96–168."""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.automatic_help_models import AutomaticHelpEffectKind
from towr.domain.test_models import Skill
from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
from typing import TYPE_CHECKING
if TYPE_CHECKING:
    from towr.domain.grimoire_models import GrimoireSource


class AutomaticHelpAbility(str, Enum):
    TORCHES_AND_PITCHFORKS = 'torches_and_pitchforks'
    STRENGTH_IN_NUMBERS = 'strength_in_numbers'
    HORDE = 'horde'
    POWER_OF_THE_WAAAGH = 'power_of_the_waaagh'

    @property
    def effect(self):
        return (AutomaticHelpEffectKind.FREE_SUCCESS if self is AutomaticHelpAbility.POWER_OF_THE_WAAAGH
            else AutomaticHelpEffectKind.BONUS_DIE_BEYOND_CAP)

    def supports_skill(self, skill):
        if self in (AutomaticHelpAbility.TORCHES_AND_PITCHFORKS, AutomaticHelpAbility.POWER_OF_THE_WAAAGH):
            return skill is Skill.MELEE
        return skill in (Skill.MELEE, Skill.SHOOTING, Skill.THROWING, Skill.BRAWN)


@dataclass(frozen=True, slots=True)
class NpcSupportSource:
    gm_confirmation_id: str
    automatic_help: AutomaticHelpAbility | None = None
    noble_service: bool = False
    cooler_heads: bool = False
    heard_it_all_before: bool = False
    look_out_sir: bool = False
    martial_prowess: bool = False
    ladys_grace: bool = False
    paragons: bool = False
    unbreakable: bool = False
    supporting_action: bool = False
    detachment: bool = False
    whistleblower: bool = False
    my_will_be_done: bool = False
    for_the_order: bool = False
    pass_sentence: bool = False
    fight_dirty: bool = False
    waaagh: bool = False
    furious_charge: bool = False
    orc: bool = False
    battle_howl: bool = False
    magic_resistance: bool = False
    ulrics_favour: bool = False
    sigmars_favour: bool = False
    beacon_of_righteous_virtue: bool = False
    nehekharan_immortal: bool = False
    curse_of_necropolis: bool = False
    cunning_plan: bool = False
    goblin: bool = False
    skulking_menace: bool = False
    backstabba: bool = False
    taals_favour: bool = False
    tanglefoot: bool = False
    child_of_the_forest: bool = False
    snipers_nest: bool = False
    rapid_reload: bool = False
    scitter_scatter: bool = False
    primal_spite: bool = False
    primal_rage: bool = False
    blood_rage: bool = False
    foe_render: bool = False
    devour_the_fallen: bool = False
    craven_opportunist: bool = False
    drunken_rampage: bool = False
    charging_bull: bool = False
    dirty_coward: bool = False
    brayhorn: bool = False
    beastman: bool = False
    dark_spirit: bool = False
    down_in_the_dark: bool = False
    grudges_to_settle: bool = False
    now_you_see_me: bool = False
    thieving_blighter: bool = False
    streetwise: bool = False
    professional_pride: bool = False
    lurker: bool = False
    hard_bargain: bool = False
    spellcasting: NpcSpellcastingKind | None = None
    arcane_paraphernalia: bool = False
    grimoire: "GrimoireSource | None" = None

    def __post_init__(self):
        if type(self.gm_confirmation_id) is not str or not self.gm_confirmation_id.strip():
            raise ValueError('NPC support requires an actual confirmed source')
        if self.automatic_help is not None and type(self.automatic_help) is not AutomaticHelpAbility:
            raise TypeError('automatic Help ability requires its exact kind')
        flags = (self.noble_service,self.cooler_heads,self.heard_it_all_before,self.look_out_sir,
            self.martial_prowess,self.ladys_grace,self.paragons,self.unbreakable,
            self.supporting_action,self.detachment,self.whistleblower,self.my_will_be_done,
            self.for_the_order,self.pass_sentence,self.fight_dirty,self.waaagh,self.furious_charge,self.orc,self.battle_howl,self.magic_resistance,self.ulrics_favour,
            self.sigmars_favour,self.beacon_of_righteous_virtue,self.nehekharan_immortal,self.curse_of_necropolis,self.cunning_plan,self.goblin,self.skulking_menace,self.backstabba,
            self.taals_favour,self.tanglefoot,self.child_of_the_forest,self.snipers_nest,self.rapid_reload,self.scitter_scatter,
            self.primal_spite,self.primal_rage,self.blood_rage,self.foe_render,self.devour_the_fallen,self.craven_opportunist,self.drunken_rampage,self.charging_bull,self.dirty_coward,self.brayhorn,self.beastman,self.dark_spirit,self.down_in_the_dark,self.grudges_to_settle,self.now_you_see_me,self.thieving_blighter,self.streetwise,self.professional_pride,self.lurker,self.hard_bargain)
        if any(type(flag) is not bool for flag in flags):
            raise TypeError('NPC support requires exact ability flags')
        if (self.skulking_menace or self.backstabba or self.dirty_coward) and not self.goblin:
            raise ValueError("Skulker abilities require a confirmed Goblin source")
        if self.goblin and self.orc or self.goblin and self.spellcasting is NpcSpellcastingKind.WEIRDBOY or self.orc and self.spellcasting is NpcSpellcastingKind.ODDGIT:
            raise ValueError('NPC source has conflicting confirmed Greenskin species')
        if self.brayhorn and not npc_support_flag(self,'beastman'):
            raise ValueError('Brayhorn requires actual Beastman source')
        from towr.domain.npc_spellcasting_models import validate_intrinsic_grimoire
        validate_intrinsic_grimoire(self.spellcasting,self.grimoire)
        if self.spellcasting is not None and type(self.spellcasting) is not NpcSpellcastingKind:
            raise TypeError('intrinsic NPC magic requires its exact source')
        if type(self.arcane_paraphernalia) is not bool or self.arcane_paraphernalia and self.spellcasting is None:
            raise ValueError('arcane paraphernalia requires its actual intrinsic caster')
        if self.automatic_help is None and not any(flags) and self.spellcasting is None:
            raise ValueError('empty NPC support source grants no ability')


@dataclass(frozen=True, slots=True)
class NobleServiceLink:
    helper_id: str
    knight_id: str
    gm_confirmation_id: str

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.helper_id,self.knight_id,self.gm_confirmation_id)) or self.helper_id == self.knight_id:
            raise ValueError('Noble Service requires a distinct confirmed squire and knight')


def npc_support_flag(source,flag):
    if source is None:return False
    if flag=='beastman':
        return source.beastman or source.spellcasting is NpcSpellcastingKind.BRAY_SHAMAN
    if flag=='orc':
        return source.orc or source.spellcasting is NpcSpellcastingKind.WEIRDBOY
    if flag=='goblin':
        return source.goblin or source.spellcasting is NpcSpellcastingKind.ODDGIT
    return getattr(source,flag)


def npc_support_source(definition):
    """Use a complete authored component or the exact reserved printed profile."""
    source = definition.support
    if source is not None:
        return source
    name = definition.id
    if not name.startswith('pc-book-npc:'):
        return None
    name = name.removeprefix('pc-book-npc:')
    flags = {}
    if name in ('empire_peasant','sigmarite_cultist_warhammer'):
        ability = AutomaticHelpAbility.TORCHES_AND_PITCHFORKS
    elif name=='empire_townsfolk':
        ability,flags=None,{'streetwise':True}
    elif name=='artisan':
        ability,flags=None,{'professional_pride':True}
    elif name=='footpad':
        ability,flags=None,{'lurker':True}
    elif name=='elf_merchant_jewelled_blade':
        ability,flags=None,{'hard_bargain':True}
    elif name == 'free_company_militia_blades':
        ability, flags = AutomaticHelpAbility.STRENGTH_IN_NUMBERS, {'detachment': True}
    elif name in ('goblin_warrior_spear','night_goblin_spear','night_goblin_net_spear'):
        ability, flags = AutomaticHelpAbility.HORDE, {'goblin': True,'dirty_coward': True}
    elif name in ('orc_boy_choppas','big_un_choppas','orc_boy_spear_shield','big_un_spear_shield',
            'orc_boy_spear','big_un_spear'):
        ability, flags = AutomaticHelpAbility.POWER_OF_THE_WAAAGH, {'orc': True}
    elif name == 'nasty_skulker':
        ability, flags = None, {'goblin': True, 'skulking_menace': True, 'backstabba': True}
    elif name in ('gor_axe','gor_axe_shield','gor_dual_axes'):
        ability, flags = None, {'child_of_the_forest': True,'primal_rage':True,'beastman':True}
    elif name == 'ungor_spear':
        ability, flags = None, {'child_of_the_forest':True,'primal_spite':True,'beastman':True}
    elif name == 'bestigor_massive_axe':
        ability, flags = None, {'child_of_the_forest':True,'blood_rage':True,'beastman':True}
    elif name == 'centigor_spear':
        ability,flags = None, {'child_of_the_forest':True,'drunken_rampage':True,'beastman':True}
    elif name == 'chaos_warhound':
        ability, flags = None, {'child_of_the_forest': True}
    elif name == 'skin_wolf':
        ability,flags = None, {'blood_rage':True}
    elif name == 'razorgor':
        ability,flags = None, {'devour_the_fallen':True}
    elif name in ('minotaur_axe','minotaur_dual_axes','minotaur_greataxe'):
        ability,flags = None, {'devour_the_fallen':True,'charging_bull':True,'beastman':True}
    elif name == 'brigand_axe':
        ability,flags = None, {'craven_opportunist':True}
    elif name == 'giant_spider':
        ability,flags = None, {'scitter_scatter':True}
    elif name == 'hochland_sharpshooter_axe':
        ability, flags = None, {'snipers_nest': True, 'rapid_reload': True}
    elif name == 'bretonnian_squire_sword':
        ability, flags = None, {'noble_service': True}
    elif name == 'dwarf_brewguard_warhammer':
        ability, flags = None, {'cooler_heads': True}
    elif name in ('empire_official_dagger','empire_official_pistol'):
        ability, flags = None, {'heard_it_all_before': True}
    elif name == 'elf_militia_spear':
        ability, flags = None, {'martial_prowess': True}
    elif name in ('empire_state_trooper_halberd','empire_state_trooper_spear'):
        ability, flags = None, {'supporting_action': True}
    elif name=='knight_white_wolf_hammer':
        ability,flags=None,{'furious_charge':True}
    elif name.startswith('dwarf_miner_'):
        ability,flags=None,{'down_in_the_dark':True,'grudges_to_settle':True}
    elif name.startswith('halfling_thief_'):
        ability,flags=None,{'now_you_see_me':True,'thieving_blighter':True}
    elif name in ('empire_knight_lance','empire_knight_lance_shield'):
        ability, flags = None, {'for_the_order': True}
    elif name == 'town_watch_polearm':
        ability, flags = None, {'whistleblower': True}
    elif name in ('flagellant_flails','flagellant_hooks_chains'):
        ability, flags = None, {'unbreakable': True}
    else:
        return None
    from towr.domain.pc_npc_catalog import validate_pc_book_npc_definition
    validate_pc_book_npc_definition(definition)
    return NpcSupportSource(definition.source_rule_id,ability,**flags)
