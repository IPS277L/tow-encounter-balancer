"""The actual Rough Shove, Ogre Charge and Mighty Throw (GM1.1 VII103)."""
from dataclasses import dataclass

OGRE_THROW_RULE_ID='BOOK-GM-GUIDE:1.1:VII:103:mighty-throw'
OGRE_SHOVE_RULE_ID='BOOK-GM-GUIDE:1.1:VII:103:rough-shove'
OGRE_CHARGE_RULE_ID='BOOK-GM-GUIDE:1.1:VII:103:ogre-charge'
OGRE_GREATHAMMER_RULE_ID='BOOK-GM-GUIDE:1.1:VII:103:ogre-greathammer'


@dataclass(frozen=True,slots=True)
class OgreThrowDeclaration:
    actor_id:str
    round_number:int
    zone_id:str
    gm_confirmation_id:str

    def __post_init__(self):
        if (any(type(value) is not str or not value.strip() for value in (
                self.actor_id,self.zone_id,self.gm_confirmation_id)) or type(self.round_number) is not int or self.round_number<1):
            raise ValueError('Mighty Throw needs actual Ogre, landing Zone and round')


def ogre_source(definition):
    from towr.domain.npc_natural_combat_models import natural_combat_source
    source=natural_combat_source(definition)
    return source is not None and any(row.rough_shove for row in source.attacks)


def ogre_greathammer_profile(definition):
    """GM103 explicitly prints 2d/4 for the Imperial Ogre's WS3 hammer."""
    from towr.domain.test_models import InlineProfile,Skill
    from towr.domain.attack_models import DamageProfile
    from towr.domain.ranged_weapon_profiles import RangedWeaponHands,RangedWeaponRange
    from towr.domain.npc_attack_preparation_models import NpcAttackProfile
    if not ogre_source(definition) or definition.source_rule_id!='BOOK-GM-GUIDE:1.1:VII:103:imperial_ogre_greathammer':
        return None
    return NpcAttackProfile('greathammer',OGRE_GREATHAMMER_RULE_ID,Skill.MELEE,InlineProfile(2,4,6),
        DamageProfile(8),RangedWeaponRange.CLOSE,RangedWeaponRange.CLOSE,RangedWeaponHands.TWO_HANDED)


def validate_ogre_throws(scene,sources,actor_ids,max_rounds,battlefield,*,generated_ids=()):
    rows=scene.ogre_throws
    if type(rows) is not tuple or any(type(row) is not OgreThrowDeclaration for row in rows):
        raise TypeError('Mighty Throw requires actual immutable declarations')
    if len({(row.actor_id,row.round_number) for row in rows})!=len(rows):
        raise ValueError('Mighty Throw requires distinct source and round')
    for row in rows:
        source=sources.get(row.actor_id)
        if (row.actor_id not in actor_ids or row.round_number>max_rounds
                or row.actor_id not in generated_ids and not ogre_source(source)
                or row.zone_id not in battlefield.spatial.graph.zone_ids):
            raise ValueError('Mighty Throw requires an actual Ogre, Zone and round')
