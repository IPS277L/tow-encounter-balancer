"""Fresh explicit PC and generated-NPC scenarios for Bash Attack consumers."""
from dataclasses import replace
from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.support.talent_sources import paid_talent
from towr.domain.armour_models import ArmourLoadout
from towr.domain.armour_models import ShieldKind
from towr.domain.generated_npc_models import GeneratedNpc
from towr.domain.npc_roster_models import NpcProtectionProfile
from towr.domain.pc_combat_equipment_models import PcWeaponItem
from towr.domain.pc_melee_models import PcShieldHandConflictPolicy
from towr.domain.pc_melee_models import PcShieldLoadout
from towr.domain.pc_melee_models import PcShieldRecoveryPolicy
from towr.domain.pc_melee_models import PcWeaponHand
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import InlineProfile
from towr.domain.test_models import Skill
from towr.domain.weapon_catalog import WeaponKind as W
from towr.domain.weapon_inventory_models import WeaponGrip as G
from towr.domain.weapon_inventory_models import WeaponItemLocation as L
from towr.domain.weapon_inventory_models import WeaponItemSource


def pc_source(*, carried=False, melee=True, rounds=1):
    source = make_pc_melee_scenario(max_rounds=rounds)
    row = source.party[0]
    items = (PcWeaponItem('knuckles', W.KNUCKLEDUSTERS, L.HELD, PcWeaponHand.LEFT),)
    if melee:
        items += (PcWeaponItem('melee', W.HALBERD if carried else W.SWORD,
            L.CARRIED if carried else L.HELD, None if carried else PcWeaponHand.RIGHT),)
    shield = (PcShieldLoadout(PcWeaponHand.RIGHT, PcShieldHandConflictPolicy.WEAPON_FIRST,
        PcShieldRecoveryPolicy.RESTORE_BEFORE_ATTACK) if carried else None)
    row = replace(row, pc=replace(row.pc, weapon=W.KNUCKLEDUSTERS, strength=5, toughness=20,
        brawn=6), initial_weapon_hand=PcWeaponHand.LEFT, combat_equipment=items,
        talents=(paid_talent(TalentId.BASH_ATTACK),), shield=shield)
    enemy = source.enemies[0]
    resilience = replace(enemy.definition.resilience, toughness=20)
    definition = replace(enemy.definition, resilience=resilience, protection=(
        NpcProtectionProfile('authored:minion:athletics', Skill.ATHLETICS, InlineProfile(2,4)),))
    enemy = replace(enemy, definition=definition, state=replace(enemy.state, current_resilience=resilience))
    return replace(source, party=(row,), enemies=(enemy,),
        facts=replace(source.facts, outnumbering_bonus_approved=False))


def npc_source(*, carried=False):
    source = make_pc_melee_scenario(max_rounds=1)
    row = source.party[0]
    row = replace(row, pc=replace(row.pc, weapon_skill=1, strength=1, toughness=20,
        melee=1, defence=1, endurance=1))
    items = (WeaponItemSource('knuckles', W.KNUCKLEDUSTERS, L.HELD, G.LEFT),
        WeaponItemSource('melee', W.HALBERD if carried else W.SWORD,
            L.CARRIED if carried else L.HELD, None if carried else G.RIGHT))
    components = GeneratedNpc(1, 5, 20, 1, 2, 2, items,
        ArmourLoadout(shield=ShieldKind.SHIELD if carried else None), defence=2, brawn=6,
        talents=(paid_talent(TalentId.BASH_ATTACK),))
    return replace(source, party=(row,), enemies=(components.participant('minion1'),),
        facts=replace(source.facts, outnumbering_bonus_approved=False))

