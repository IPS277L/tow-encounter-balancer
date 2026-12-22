"""Complete book examples, GM1.1 VII153 and 184–185."""

from towr.domain.armour_models import ArmourLoadout
from towr.domain.attack_models import ResilienceProfile
from towr.domain.book_brute_sources import _skills
from towr.domain.faith_creature_source_models import CreatureCharacteristics, FullCreatureSource
from towr.domain.giant_models import giant_table_profiles
from towr.domain.monstrosity_models import MonstrosityNaturalAttack, MonstrosityReactionKind, MonstrositySource
from towr.domain.movement_models import MovementSpeed
from towr.domain.npc_roster_models import NpcDefinition, NpcProtectionProfile
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import InlineProfile, Skill


def giant_creature_source(gm_confirmation_id, *, size):
    """GM1.1 VII184–185: fixed printed attack table, no held inventory."""
    rule='BOOK-GM-GUIDE:1.1:VII:185:giant'
    characteristics=CreatureCharacteristics(3,1,6,6,2,3,2,1)
    skills=_skills(1,melee=3,brawn=5,endurance=5,awareness=2,athletics=3,willpower=4)
    monster=MonstrositySource(size,MonstrosityReactionKind.UNSTEADY,gm_confirmation_id,
        speed=MovementSpeed.NORMAL,giant_attacks=True,terrifying=True)
    definition=NpcDefinition('book-creature:giant',rule,TargetInjuryPolicy.MONSTROSITY,6,
        ResilienceProfile(6,1,armoured=True),giant_table_profiles(),
        (NpcProtectionProfile(rule,Skill.ATHLETICS,InlineProfile(3,3)),),monstrosity=monster)
    return FullCreatureSource(gm_confirmation_id,characteristics,skills,MovementSpeed.NORMAL,definition,
        (),ArmourLoadout(),(),None,False,False,usable_hands=())


def ghorgon_creature_source(gm_confirmation_id, *, size):
    """GM1.1 VII153: three independent natural attacks and complete reaction."""
    rule='BOOK-GM-GUIDE:1.1:VII:153:ghorgon'
    characteristics=CreatureCharacteristics(4,0,6,6,4,3,4,2)
    skills=_skills(2,melee=4,brawn=4,endurance=4,awareness=4,athletics=4,willpower=4)
    natural=(MonstrosityNaturalAttack('cleaver_limbs',Skill.MELEE,1),
        MonstrosityNaturalAttack('stomp',Skill.BRAWN,-1),
        MonstrosityNaturalAttack('swallow_whole',Skill.MELEE,0,swallow_whole=True,base_dice_modifier=-1))
    monster=MonstrositySource(size,MonstrosityReactionKind.REGENERATION,gm_confirmation_id,
        natural_attacks=natural,speed=MovementSpeed.FAST,terrifying=True)
    attacks=tuple(row.profile(strength=characteristics.strength,weapon_skill=characteristics.weapon_skill,
        melee=skills.melee,brawn=skills.brawn) for row in natural)
    protection=(
        NpcProtectionProfile(rule,Skill.DEFENCE,InlineProfile(4,2)),
        NpcProtectionProfile(rule,Skill.ATHLETICS,InlineProfile(3,4)))
    definition=NpcDefinition('book-creature:ghorgon',rule,TargetInjuryPolicy.MONSTROSITY,6,
        ResilienceProfile(6,1,armoured=True),attacks,protection,monstrosity=monster)
    return FullCreatureSource(gm_confirmation_id,characteristics,skills,MovementSpeed.FAST,definition,
        (),ArmourLoadout(),(),None,False,False,usable_hands=())
