"""Intrinsic NPC spellcasting from the actual GM1.1 VII133,170–171 sources."""
from dataclasses import dataclass,field,replace
from enum import Enum
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.grimoire_models import GrimoireSource



class NpcSpellcastingKind(str, Enum):
    NECROMANCER = 'necromancer'
    COURT_ASTRONOMER = 'court_astronomer'
    DAEMONOLOGIST = 'daemonologist'
    HERMIT_WITCH = 'hermit_witch'
    MORTUARY_CULTIST = 'mortuary_cultist'
    VAMPIRE = 'vampire'
    BRAY_SHAMAN = 'bray_shaman'
    WEIRDBOY = 'weirdboy'
    ODDGIT = 'oddgit'
    TROLL_HAG = 'troll_hag'


@dataclass(frozen=True, slots=True)
class NpcSpellcastingProfile:
    kind: NpcSpellcastingKind
    arcane_paraphernalia: bool
    grimoire: "GrimoireSource | None" = field(default=None,kw_only=True)

    def __post_init__(self):
        if type(self.kind) is not NpcSpellcastingKind or type(self.arcane_paraphernalia) is not bool:
            raise TypeError('intrinsic NPC magic retains its actual archetype and paraphernalia')
        validate_intrinsic_grimoire(self.kind,self.grimoire)

    @property
    def wizard_level(self):
        return 2

    @property
    def lores(self):
        if self.kind is NpcSpellcastingKind.COURT_ASTRONOMER:return ('battle_magic',)
        if self.kind is NpcSpellcastingKind.DAEMONOLOGIST:return ('daemonology',)
        if self.kind is NpcSpellcastingKind.HERMIT_WITCH:return ('illusion',)
        if self.kind is NpcSpellcastingKind.TROLL_HAG:return ('troll_hag',)
        if self.kind is NpcSpellcastingKind.BRAY_SHAMAN:return ('beastmen',)
        if self.kind is NpcSpellcastingKind.WEIRDBOY:return ('gork',)
        if self.kind is NpcSpellcastingKind.ODDGIT:return ('mork',)
        return ('necromancy',)

    @property
    def memorised_spells(self):
        from towr.domain.pc_magic_source_models import PcSpellId
        if self.kind in (NpcSpellcastingKind.COURT_ASTRONOMER,NpcSpellcastingKind.DAEMONOLOGIST):return ()
        if self.kind is NpcSpellcastingKind.HERMIT_WITCH:
            return (PcSpellId.GLITTERING_ROBE,PcSpellId.MIND_RAZOR,PcSpellId.SHIMMERING_TWIN)
        if self.kind is NpcSpellcastingKind.TROLL_HAG:
            return (PcSpellId.BIG_SMARTZ,PcSpellId.TROLL_BRAINZ,PcSpellId.FOETID_WHIRLPOOL)
        if self.kind is NpcSpellcastingKind.BRAY_SHAMAN:
            return (PcSpellId.MANTLE_OF_GHOROK,PcSpellId.VILETIDE,PcSpellId.DEVOLVE)
        if self.kind is NpcSpellcastingKind.WEIRDBOY:
            return (PcSpellId.FIST_OF_GORK,PcSpellId.EVIL_SUN_SHININ,PcSpellId.GAZE_OF_GORK)
        if self.kind is NpcSpellcastingKind.ODDGIT:
            return (PcSpellId.FIST_OF_MORK,PcSpellId.BAD_MOON_RIZIN,PcSpellId.MORKS_CURSE)
        if self.kind is NpcSpellcastingKind.MORTUARY_CULTIST:
            return (PcSpellId.ARISE, PcSpellId.DJAFS_INCANTATION_OF_CURSED_BLADES,
                PcSpellId.USEKHPS_INCANTATION_OF_DESICCATION)
        if self.kind is NpcSpellcastingKind.VAMPIRE:
            return (PcSpellId.NIGHTS_DARK_MASTER, PcSpellId.INVOCATION_OF_NEHEK,
                PcSpellId.NPC_VANHELS_DANSE_MACABRE)
        return (PcSpellId.INVOCATION_OF_NEHEK, PcSpellId.NPC_VANHELS_DANSE_MACABRE,
            PcSpellId.NPC_THE_DWELLERS_BELOW)

    @property
    def origin(self):
        return None

    @property
    def arcane_items(self):
        from towr.domain.arcane_item_models import ArcaneItems
        return ArcaneItems()


def npc_spellcasting_profile(support):
    kind = getattr(support, 'spellcasting', None)
    return None if kind is None else NpcSpellcastingProfile(kind,support.arcane_paraphernalia,grimoire=support.grimoire)


def validate_intrinsic_grimoire(kind,grimoire):
    if kind in (NpcSpellcastingKind.COURT_ASTRONOMER,NpcSpellcastingKind.DAEMONOLOGIST):
        from towr.domain.grimoire_models import GrimoireSource
        from towr.domain.pc_magic_source_models import PcSpellId
        spells=({PcSpellId.HAMMERHAND,PcSpellId.FIREBALL,PcSpellId.OAKEN_SHIELD} if kind is NpcSpellcastingKind.COURT_ASTRONOMER
            else {PcSpellId.THE_SUMMONING,PcSpellId.GATHERING_DARKNESS,PcSpellId.DAEMONIC_VESSEL})
        if (type(grimoire) is not GrimoireSource or not grimoire.own or not grimoire.literacy_confirmed
                or set(grimoire.spells)!=spells):
            raise ValueError('Intrinsic spellcaster requires its actual own readable three-spell grimoire')
        replace(grimoire)
    elif grimoire is not None:
        raise ValueError('only Court Astronomer or Daemonologist uses this intrinsic Grimoire source')


def validate_npc_spellcasting_source(support, injury_policy, *, wizard=None, reason=None, willpower=None,
        full=False,undead=None,monstrosity=None,tools=None):
    from towr.domain.resolution_models import TargetInjuryPolicy
    profile = npc_spellcasting_profile(support)
    if profile is None:
        return
    if profile.kind is NpcSpellcastingKind.TROLL_HAG:
        from towr.domain.monstrosity_models import MonstrositySource,MonstrosityReactionKind
        if (injury_policy is not TargetInjuryPolicy.MONSTROSITY or type(monstrosity) is not MonstrositySource
                or monstrosity.reaction is not MonstrosityReactionKind.REGENERATION or not monstrosity.unwounded_casting_bonus
                or wizard is not None):
            raise ValueError('Troll Hag spellcasting requires actual Monstrosity regeneration and zero-Wound casting bonus')
    elif injury_policy is not TargetInjuryPolicy.CHAMPION or wizard is not None:
        raise ValueError('intrinsic NPC spellcasting needs its actual Champion and separate intrinsic source')
    if profile.kind is NpcSpellcastingKind.VAMPIRE and undead is False:
        raise ValueError('Vampire source must retain its actual undeath')
    if profile.grimoire is not None and tools is not None:
        from towr.domain.grimoire_models import validate_grimoire_tool
        validate_grimoire_tool(profile.grimoire,tools)
    if full:
        from towr.domain.test_models import TestProfile
        TestProfile(reason, willpower)


def npc_spellcasting_definition(spell):
    from towr.domain.magic_models import FormalSpellDefinition, SpellDuration, SpellRange, SpellTargetKind
    from towr.domain.pc_magic_source_models import PcSpellId
    if spell in (PcSpellId.BIG_SMARTZ,PcSpellId.TROLL_BRAINZ,PcSpellId.FOETID_WHIRLPOOL):
        from towr.domain.pc_troll_hag_models import troll_hag_spell_definition
        return troll_hag_spell_definition(spell)
    if spell in (PcSpellId.THE_SUMMONING,PcSpellId.GATHERING_DARKNESS,PcSpellId.DAEMONIC_VESSEL):
        from towr.domain.pc_daemonologist_magic_models import daemonologist_spell_definition
        return daemonologist_spell_definition(spell)
    if spell is PcSpellId.SHIMMERING_TWIN:
        return FormalSpellDefinition('RULE-NPC-MAGIC:shimmering-twin','illusion',3,SpellTargetKind.ZONE,SpellRange.LONG,SpellDuration.BATTLE)
    if spell in (PcSpellId.MANTLE_OF_GHOROK,PcSpellId.VILETIDE,PcSpellId.DEVOLVE):
        from towr.domain.pc_bray_magic_models import bray_spell_definition
        return bray_spell_definition(spell)
    if spell in (PcSpellId.FIST_OF_GORK,PcSpellId.EVIL_SUN_SHININ,PcSpellId.GAZE_OF_GORK,
            PcSpellId.FIST_OF_MORK,PcSpellId.BAD_MOON_RIZIN,PcSpellId.MORKS_CURSE):
        from towr.domain.pc_greenskin_magic_models import greenskin_spell_definition
        return greenskin_spell_definition(spell)
    rows = {
        PcSpellId.INVOCATION_OF_NEHEK: ('RULE-NPC-MAGIC:invocation-of-nehek',2,SpellTargetKind.CREATURE,SpellRange.MEDIUM,SpellDuration.INSTANT),
        PcSpellId.ARISE: ('RULE-NPC-MAGIC:arise',2,SpellTargetKind.CREATURE,SpellRange.MEDIUM,SpellDuration.INSTANT),
        PcSpellId.DJAFS_INCANTATION_OF_CURSED_BLADES: ('RULE-NPC-MAGIC:djafs-cursed-blades',2,SpellTargetKind.ZONE,SpellRange.MEDIUM,SpellDuration.POTENCY_TURNS),
        PcSpellId.USEKHPS_INCANTATION_OF_DESICCATION: ('RULE-NPC-MAGIC:usekhps-desiccation',2,SpellTargetKind.CREATURE,SpellRange.MEDIUM,SpellDuration.POTENCY_TURNS),
        PcSpellId.NPC_VANHELS_DANSE_MACABRE: ('RULE-NPC-MAGIC:vanhels-danse-macabre',2,SpellTargetKind.CREATURE,SpellRange.LONG,SpellDuration.BATTLE),
        PcSpellId.NPC_THE_DWELLERS_BELOW: ('RULE-NPC-MAGIC:the-dwellers-below',3,SpellTargetKind.ZONE,SpellRange.LONG,SpellDuration.POTENCY_TURNS),
        PcSpellId.NIGHTS_DARK_MASTER: ('RULE-NPC-MAGIC:nights-dark-master',1,SpellTargetKind.SELF,SpellRange.SELF,SpellDuration.POTENCY_TURNS),
    }
    row = rows.get(spell)
    return None if row is None else FormalSpellDefinition(row[0],'necromancy',*row[1:])


def actor_intrinsic_spellcasting(state,actor):
    from towr.domain.pc_magic_actor_models import actor_wizard
    wizard=actor_wizard(state,actor)
    return wizard if type(wizard) is NpcSpellcastingProfile else None


def stationary_ritual_ready(state,actor):
    from towr.domain.turn_models import CombatActionKind, CombatTurnStartResult
    from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
    from towr.domain.pc_portal_prayer_models import PcPortalMovementProof
    from towr.domain.pc_water_hazard_models import _movement_segments
    turn=state.round_state.active_turn
    if turn is None or turn.actor_id!=actor:
        return False
    if state.battlefield is not None and actor in state.battlefield.spatial.free_move_used_entity_ids:
        return False
    if any(slot.declaration.kind not in (CombatActionKind.IMPROVISE,) for slot in turn.action_slots):
        return False
    for proof in reversed(state.history):
        if type(proof) is CombatTurnStartResult and proof.turn.actor_id==actor:
            break
        if any(segment.request.plan.actor_id==actor and segment.completed_zone_ids for segment in _movement_segments(proof)):
            return False
        movement=proof.request.intent if type(proof) is PcPortalMovementProof else proof
        if type(movement) is PcBattlefieldMoveProof and movement.actor_id==actor:
            return False
    return True


def intrinsic_casting_dice(state,actor):
    from towr.domain.test_models import DiceModifier
    profile=actor_intrinsic_spellcasting(state,actor)
    if profile is not None and profile.kind is NpcSpellcastingKind.BRAY_SHAMAN:
        from towr.domain.pc_bray_magic_models import born_into_magic_dice
        return born_into_magic_dice(state,actor)
    if profile is not None and profile.kind in (NpcSpellcastingKind.WEIRDBOY,NpcSpellcastingKind.ODDGIT):
        from towr.domain.pc_greenskin_magic_models import chosen_casting_dice
        return chosen_casting_dice(state,actor,profile.kind)
    if (profile is not None and profile.kind is NpcSpellcastingKind.MORTUARY_CULTIST
            and stationary_ritual_ready(state,actor)):
        return (DiceModifier('RULE-NPC-MAGIC:mortuary-cultist',1),)
    if profile is not None and profile.kind is NpcSpellcastingKind.VAMPIRE:
        from towr.domain.pc_vampire_models import available_dark_arts,DARK_ARTS_RULE_ID
        if available_dark_arts(state,actor):
            return (DiceModifier(DARK_ARTS_RULE_ID,1),)
    return ()


def intrinsic_spell_position_selected(state,actor):
    """An intrinsic caster's selected spell keeps its actual useful casting range."""
    from towr.domain.turn_models import CombatActionKind
    if actor_intrinsic_spellcasting(state,actor) is None:
        return False
    from towr.domain.pc_magic_actor_models import npc_magic_tactic
    return npc_magic_tactic(state,actor) is CombatActionKind.IMPROVISE


# Incrementally admitted by the same native spell release/effect owners.
# Retain a closed list so no unfinished printed branch reaches numeric Damage.
def executable_npc_spells():
    from towr.domain.pc_magic_source_models import PcSpellId
    return (PcSpellId.THE_SUMMONING,PcSpellId.GATHERING_DARKNESS,PcSpellId.DAEMONIC_VESSEL,
        PcSpellId.BIG_SMARTZ,PcSpellId.TROLL_BRAINZ,PcSpellId.FOETID_WHIRLPOOL,
        PcSpellId.SHIMMERING_TWIN,PcSpellId.INVOCATION_OF_NEHEK,PcSpellId.ARISE,
        PcSpellId.NPC_VANHELS_DANSE_MACABRE,PcSpellId.DJAFS_INCANTATION_OF_CURSED_BLADES,
        PcSpellId.USEKHPS_INCANTATION_OF_DESICCATION,PcSpellId.NPC_THE_DWELLERS_BELOW,PcSpellId.NIGHTS_DARK_MASTER,
        PcSpellId.MANTLE_OF_GHOROK,PcSpellId.VILETIDE,PcSpellId.DEVOLVE,
        PcSpellId.FIST_OF_GORK,PcSpellId.EVIL_SUN_SHININ,PcSpellId.GAZE_OF_GORK,
        PcSpellId.FIST_OF_MORK,PcSpellId.BAD_MOON_RIZIN,PcSpellId.MORKS_CURSE)
