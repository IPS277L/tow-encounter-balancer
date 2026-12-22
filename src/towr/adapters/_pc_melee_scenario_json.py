"""Pure source-preserving PC scenario codec, without execution or RNG."""
from dataclasses import asdict, replace
from enum import Enum
from functools import partial
from towr.adapters._hatred_json import parse_groups,groups_document
from towr.adapters._scrutiny_json import parse_scrutiny,scrutiny_document
from towr.adapters._perception_json import parse_perception,perception_document
from towr.domain.monstrosity_models import MonstrosityReactionChoice
from towr.adapters._pc_arcane_scene_json import ARCANE_SCENE_FIELDS, arcane_scene_document, parse_arcane_scene
from towr.adapters._pc_aftermath_json import aftermath_document, parse_aftermath
from towr.adapters._ingestion_json import parse_toxin_exposures,toxin_exposures_document
from towr.adapters._golden_voice_json import parse_golden_voice,golden_voice_document
from towr.adapters._familiar_json import parse_familiar_source,familiar_source_document
from towr.adapters._oath_json import parse_oath_context, oath_context_document
from towr.adapters._faith_json import (parse_faith_battle_source,faith_battle_source_document,
    parse_faith_scene_context,faith_scene_context_document)
from towr.adapters._water_scene_json import parse_water_scene,water_scene_document

from towr.adapters._json_common import build_value, resilience_document
from towr.adapters.pc_melee_json_errors import PcMeleeInputError
from towr.adapters.ranged_json_errors import RangedInputErrorCode as Code
from towr.domain.attack_models import ConditionImpactSpec, HazardImpactSpec, ConditionOnHitSpec, DamageProfile, ResilienceProfile, ProneBeforeGiveGroundSpec
from towr.domain.condition_models import Condition, ConditionState, EffectClassification
from towr.domain.fate_models import (
    FateBurnKind, FateBurnRecord, FateRefreshRecord, FateSessionState,
    FateSpendFunding, FateSpendKind, FateSpendRecord,
    FateTemporaryCredit, FateTemporaryCreditKind,
)
from towr.domain.injury_models import ProfileInjuryState
from towr.domain.potion_models import ConsumableItem, ConsumableKind
from towr.domain.pc_magic_source_models import PcWizardProfile, PcSpellId
from towr.adapters._talent_json import (
    parse_acquired_talents, acquired_talents_document,
    parse_talent_owner_facts, talent_owner_facts_document,
)
from towr.adapters._tool_json import parse_tool_item_sources, tool_item_sources_document
from towr.adapters._talisman_json import parse_talisman, talisman_document
from towr.adapters._enchanted_item_json import parse_enchanted_items, enchanted_items_document, parse_consumables, consumables_document, parse_platter, platter_document
from towr.domain.tool_inventory_models import initial_tool_inventory
from towr.domain.battlefield_music_models import BattlefieldMusicAcoustics
from towr.domain.pc_combat_equipment_models import PcWeaponItem,PcItemLocation
from towr.domain.generated_npc_models import GeneratedNpc, GeneratedWeapon, GeneratedAbility, TalentId, GeneratedRangedFacts
from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
from towr.domain.npc_attack_preparation_models import NpcAttackProfile
from towr.domain.npc_roster_models import (
    NpcDefinition, NpcParticipantSnapshot, NpcParticipantState, NpcProtectionProfile,
)
from towr.domain.pc_npc_help_models import PcNpcHelpPolicy
from towr.domain.pc_npc_close_shooting_models import PcNpcCloseShootingProtectionPolicy
from towr.domain.pc_npc_grudge_policy_models import PcNpcGrudgePolicy
from towr.domain.pc_flagellant_policy_models import PcFlagellantPolicy,PcFeelNoPainPolicy
from towr.domain.pc_warped_form_policy_models import PcWarpedFormPolicy
from towr.domain.pc_npc_net_policy_models import PcNpcNetMode,PcNpcNetPolicy,NET_DEFINITION_ID
from towr.domain.pc_npc_ranged_source_models import (
    PC_NPC_RANGED_DEFINITION_IDS, PcNpcRangedPolicy, PcNpcRangedReloadHandPolicy,
)
from towr.domain.pc_melee_models import (
    PcFatePolicy, PcNearMissPolicy, PcGloriousPolicy, PcHelpPolicy, PcHelpTarget, PcAllyRecoverPolicy, PcMeleeDefinition, PcMeleeFacts, PcMeleeParticipant, PcMeleePolicy, PcMeleeScenario,
    PcMeleeWeapon, PcRandomSidePolicy, PcHeavyWoundPolicy, PcWeaponHand, PcTwoHandedGrip, PcBackupWeaponPolicy, PcAdjacentNpcExitPolicy, validate_pc_melee_scenario_admission,validate_pc_melee_scenario_source,
    PcShieldLoadout, PcShieldHandConflictPolicy, PcShieldRecoveryPolicy,
    PC_RANGED_WEAPONS, PcRangedProfile, PcRangedReloadHandPolicy, PcRepeaterBonusPolicy,
    PcShortRangeOpening, PcBlunderbussNearby, PcAimSecondActionPolicy,
)
from towr.domain.ranged_weapon_profiles import RangedWeaponHands, RangedWeaponRange
from towr.domain.weapon_capability_models import weapon_ranged_requirements
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponItemSource,WeaponItemLocation,WeaponGrip
from towr.domain.pc_battlefield_models import PcBattlefieldSpec,PcAirspaceSpec
from towr.domain.pc_companion_policy_models import DismountedMountPolicy
from towr.domain.pc_single_combat_models import PcSingleCombatPair
from towr.domain.pc_scene_feature_models import PcPhysicalObstacle, PcZoneFeatures,PcVisibilityFact
from towr.domain.pc_mount_models import CombatMount, RiderKind
from towr.domain.armour_models import ArmourLoadout, BodyArmour, HelmetKind, ShieldKind
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.test_models import InlineProfile, Skill
from towr.domain.turn_models import CombatSide


_NPC_RANGED_FIELDS = ('has_blackpowder_lore',
    'has_blackpowder_kit', 'ammunition_supply_confirmed', 'reload_hand_policy')


def _plain(value):
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, dict):
        return {name: _plain(child) for name, child in value.items()}
    if isinstance(value, (tuple, list)):
        return [_plain(child) for child in value]
    return value


def parse_armour_loadout(raw, *, path_prefix, error_type):
    """Read the one closed item-source shape shared by native and dynamic JSON."""
    expected = {'body', 'benefit', 'helmet', 'shield', 'barding'}
    if type(raw) is not dict or set(raw) != expected or type(raw['body']) is not list:
        raise error_type(Code.INVALID_INPUT, 'armour requires its complete closed equipment source',
            path=path_prefix)
    try:
        return build_value(error_type, path_prefix, ArmourLoadout,
            tuple(BodyArmour(value) for value in raw['body']),
            None if raw['benefit'] is None else BodyArmour(raw['benefit']),
            None if raw['helmet'] is None else HelmetKind(raw['helmet']),
            None if raw['shield'] is None else ShieldKind(raw['shield']), raw['barding'])
    except error_type:
        raise
    except (ValueError, TypeError) as error:
        raise error_type(Code.INVALID_INPUT, str(error), path=path_prefix) from error


def parse_medical_preparation(raw, *, path, error_type):
    if raw is None:
        return None
    from towr.domain.medical_preparation_models import MedicalPreparationFacts
    from towr.domain.injury_models import WoundEntryId
    required={'anatomy_lore','treatment_supplies','surgery_supplies'}
    optional={'recovery_supports','self_treatment_modifier','makeshift_modifier'}
    if type(raw) is not dict or not required <= raw.keys() or raw.keys()-required-optional:
        raise error_type(Code.INVALID_INPUT,'medical preparation needs explicit knowledge and supplies',path=path)
    try:
        values=dict(raw,recovery_supports=tuple(WoundEntryId(value) for value in raw.get('recovery_supports',())))
    except (TypeError,ValueError) as error:
        raise error_type(Code.INVALID_INPUT,str(error),path=path+'/recovery_supports') from error
    return build_value(error_type,path,MedicalPreparationFacts,**values)


def parse_surgery_risk(raw, *, path, error_type):
    if raw is None:
        return None
    from towr.domain.surgery_failure_resolution_models import SurgeryRiskPolicy
    from towr.domain.injury_models import DecisionOwner
    required={'id','no_complication','permanent_disfigurement','death'}
    if type(raw) is not dict or not required <= raw.keys() or raw.keys()-required-{'disfigurement_description','owner'}:
        raise error_type(Code.INVALID_INPUT,'surgery risk needs an explicit complete GM weight policy',path=path)
    try:
        owner=DecisionOwner(raw.get('owner','gm'))
    except (TypeError,ValueError) as error:
        raise error_type(Code.INVALID_INPUT,str(error),path=path+'/owner') from error
    return build_value(error_type,path,SurgeryRiskPolicy,**dict(raw,owner=owner))


def parse_generated_medical_sources(raw, *, path, error_type):
    from towr.application.generated_medical_sources import GeneratedMedicalSource
    if type(raw) is not list:
        raise error_type(Code.INVALID_INPUT,'allowed medical sources must be an explicit list',path=path)
    sources=[]
    for index,item in enumerate(raw):
        current=path+'/'+str(index)
        if type(item) is not dict or set(item)!={'medical','tools'}:
            raise error_type(Code.INVALID_INPUT,'medical source requires its preparation and physical tools',path=current)
        sources.append(build_value(error_type,current,GeneratedMedicalSource,
            parse_medical_preparation(item['medical'],path=current+'/medical',error_type=error_type),
            parse_tool_item_sources(item['tools'],path_prefix=current+'/tools',error_type=error_type)))
    return tuple(sources)


def generated_medical_sources_document(sources):
    from towr.application.generated_medical_sources import GeneratedMedicalSource
    if type(sources) is not tuple or any(type(source) is not GeneratedMedicalSource for source in sources):
        raise TypeError('medical source documents retain their exact initial source tuple')
    return [dict(medical=_plain(asdict(source.medical)),tools=tool_item_sources_document(source.tools))
        for source in sources]


def parse_wizard_profile(raw, *, path, error_type):
    if raw is None:
        return None
    required={'origin','wizard_level','lores','memorised_spells','arcane_paraphernalia'}
    if type(raw) is not dict or not required<=raw.keys() or raw.keys()-required-{'grimoire','arcane_items'}:
        raise error_type(Code.INVALID_INPUT,'Wizard requires its closed knowledge/preparation source.',path=path)
    if type(raw['lores']) is not list or type(raw['memorised_spells']) is not list:
        raise error_type(Code.INVALID_INPUT,'Wizard knowledge requires explicit ordered arrays.',path=path)
    from towr.domain.grimoire_models import GrimoireSource
    grimoire=raw.get('grimoire')
    if grimoire is not None:
        from towr.adapters._talent_json import _object
        grimoire=_object(grimoire,allowed=('tool_source_id','spells','own','literacy_confirmed'),required=('tool_source_id','spells','own','literacy_confirmed'),path=path+'/grimoire',error_type=error_type)
        if type(grimoire['spells']) is not list:
            raise error_type(Code.INVALID_INPUT,'Grimoire spells require an exact array.',path=path+'/grimoire/spells')
        grimoire=build_value(error_type,path+'/grimoire',GrimoireSource,**dict(grimoire,spells=tuple(build_value(error_type,path+'/grimoire/spells/'+str(i),PcSpellId,item) for i,item in enumerate(grimoire['spells']))))
    from towr.adapters._arcane_item_json import parse_arcane_items
    arcane_items = parse_arcane_items(raw.get('arcane_items'),path=path+'/arcane_items',error_type=error_type)
    return build_value(error_type,path,PcWizardProfile,
        **dict(raw,grimoire=grimoire,arcane_items=arcane_items,lores=tuple(raw['lores']),
            memorised_spells=tuple(build_value(error_type,path+'/memorised_spells/'+str(index),PcSpellId,value)
                for index,value in enumerate(raw['memorised_spells']))))


def parse_generated_magic_sources(raw, *, path, error_type):
    from towr.application.generated_magic_sources import GeneratedMagicSource
    if type(raw) is not list:
        raise error_type(Code.INVALID_INPUT,'Allowed Magic sources require an explicit array.',path=path)
    result=[]
    for index,item in enumerate(raw):
        entry=path+'/'+str(index)
        if type(item) is not dict or not {'magic','talent','talent_facts'} <= item.keys() or item.keys()-{'magic','talent','talent_facts','tools'}:
            raise error_type(Code.INVALID_INPUT,'Magic source requires complete knowledge/acquisition facts.',path=entry)
        talents=parse_acquired_talents([item['talent']],path=entry+'/talent',error_type=error_type)
        result.append(build_value(error_type,entry,GeneratedMagicSource,
            parse_wizard_profile(item['magic'],path=entry+'/magic',error_type=error_type),talents[0],
            parse_talent_owner_facts(item['talent_facts'],path=entry+'/talent_facts',error_type=error_type),
            parse_tool_item_sources(item.get('tools',[]),path_prefix=entry+'/tools',error_type=error_type)))
    return tuple(result)


def wizard_profile_document(wizard):
    from towr.adapters._arcane_item_json import arcane_items_document
    document = _plain(asdict(wizard))
    items = arcane_items_document(wizard.arcane_items)
    if items:
        document['arcane_items'] = items
    else:
        del document['arcane_items']
    return document


def generated_magic_sources_document(sources):
    from towr.application.generated_magic_sources import GeneratedMagicSource
    if type(sources) is not tuple or any(type(source) is not GeneratedMagicSource for source in sources):
        raise TypeError('Magic export requires its exact immutable allowed sources')
    for source in sources:
        replace(source)
    return [dict(magic=wizard_profile_document(source.wizard),
        talent=acquired_talents_document((source.talent,))[0],
        talent_facts=talent_owner_facts_document(source.talent_facts),
        **({'tools':tool_item_sources_document(source.tools)} if source.tools else {})) for source in sources]


def parse_monstrosity(raw, *, path_prefix, error_type):
    from towr.domain.monstrosity_models import MonstrositySource, MonstrosityReactionKind, MonstrosityNaturalAttack
    from towr.domain.movement_models import MovementSpeed
    if raw is None:
        return None
    attacks = tuple(build_value(error_type,f'{path_prefix}/natural_attacks/{index}',MonstrosityNaturalAttack,
        **dict(row,skill=Skill(row['skill']))) for index,row in enumerate(raw.get('natural_attacks',())))
    return build_value(error_type,path_prefix,MonstrositySource,raw['size'],
        MonstrosityReactionKind(raw['reaction']),raw['gm_confirmation_id'],attacks,
        speed=None if raw.get('speed') is None else MovementSpeed(raw['speed']),
        fly=raw.get('fly',False),flight_lost_from_wounds=raw.get('flight_lost_from_wounds'),
        unwounded_casting_bonus=raw.get('unwounded_casting_bonus',False),giant_attacks=raw.get('giant_attacks',False),terrifying=raw.get('terrifying',False))


def parse_swarm(raw, *, path_prefix,error_type):
    from towr.domain.swarm_models import SwarmSource
    return None if raw is None else build_value(error_type,path_prefix,SwarmSource,**raw)


def parse_npc_support(raw, *, path_prefix, error_type):
    from towr.domain.npc_support_models import NpcSupportSource, AutomaticHelpAbility
    if raw is None:
        return None
    fields = dict(raw)
    if fields.get('automatic_help') is not None:
        fields['automatic_help'] = AutomaticHelpAbility(fields['automatic_help'])
    from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
    if fields.get('spellcasting') is not None:
        fields['spellcasting'] = NpcSpellcastingKind(fields['spellcasting'])
    if fields.get('grimoire') is not None:
        from towr.domain.grimoire_models import GrimoireSource
        from towr.domain.pc_magic_source_models import PcSpellId
        book=fields['grimoire']
        fields['grimoire']=build_value(error_type,path_prefix+'/grimoire',GrimoireSource,
            **dict(book,spells=tuple(PcSpellId(value) for value in book['spells'])))
    return build_value(error_type,path_prefix,NpcSupportSource,**fields)


def parse_natural_combat(raw, *, path_prefix, error_type):
    from towr.domain.npc_natural_combat_models import NpcNaturalCombatSource
    from towr.domain.monstrosity_models import MonstrosityNaturalAttack
    from towr.domain.movement_models import MovementSpeed
    if raw is None:return None
    attacks=tuple(build_value(error_type,f'{path_prefix}/attacks/{i}',MonstrosityNaturalAttack,
        **dict(row,skill=Skill(row['skill']))) for i,row in enumerate(raw['attacks']))
    return build_value(error_type,path_prefix,NpcNaturalCombatSource,**dict(raw,attacks=attacks,
        speed=MovementSpeed(raw.get('speed','normal')),
        pin_and_tear=None if raw.get('pin_and_tear') is None else tuple(raw['pin_and_tear'])))


def parse_brute_wounds(raw, *, path_prefix, error_type):
    from towr.domain.brute_wound_models import BruteWoundSource,BruteRegenerationKind
    from towr.domain.monstrosity_models import MonstrosityNaturalAttack
    from towr.domain.movement_models import MovementSpeed
    if raw is None:
        return None
    fields = dict(raw)
    for key in ('speed','wounded_speed'):
        if fields.get(key) is not None:
            fields[key] = MovementSpeed(fields[key])
    if fields.get('regeneration') is not None:
        fields['regeneration'] = BruteRegenerationKind(fields['regeneration'])
    fields['natural_attacks'] = tuple(build_value(error_type,f'{path_prefix}/natural_attacks/{index}',
        MonstrosityNaturalAttack,**dict(row,skill=Skill(row['skill']))) for index,row in enumerate(raw.get('natural_attacks',())))
    return build_value(error_type,path_prefix,BruteWoundSource,**fields)


def parse_monstrosity_choice(raw, *, path_prefix, error_type):
    from towr.domain.pc_platter_models import PlatterArrivalKind,PlatterArrivalSource
    fields=dict(raw)
    if 'undead_outcome' in fields:
        from towr.domain.resolution_models import UndeadMonstrosityReactionChoice
        fields['undead_outcome']=UndeadMonstrosityReactionChoice(fields['undead_outcome'])
    if 'arrival_source' in fields:
        reference=dict(fields['arrival_source'])
        reference['kind']=build_value(error_type,path_prefix+'/arrival_source/kind',
            PlatterArrivalKind,reference['kind'])
        fields['arrival_source']=build_value(error_type,path_prefix+'/arrival_source',PlatterArrivalSource,**reference)
    return build_value(error_type,path_prefix,MonstrosityReactionChoice,**fields)


def parse_mounted_monster_targets(raw,*,path,error_type):
    from towr.domain.pc_mounted_monster_target_models import MountedMonsterTarget
    return tuple(build_value(error_type,f'{path}/{index}',MountedMonsterTarget,**row) for index,row in enumerate(raw))


def parse_generated_components(raw, *, path_prefix, error_type):
    """Readmit the complete generated source without rebuilding or dropping facts."""
    return build_value(error_type, path_prefix, GeneratedNpc,
        **dict({name:value for name,value in raw.items() if name!='magic'},
            wizard=parse_wizard_profile(raw.get('magic'),path=path_prefix+'/magic',error_type=error_type), weapons=tuple(parse_weapon_item_source(item,
                path_prefix=f'{path_prefix}/weapons/{index}',error_type=error_type)
            for index,item in enumerate(raw['weapons'])),
            tools=parse_tool_item_sources(raw.get('tools', []),
                path_prefix=path_prefix+'/tools', error_type=error_type),
            armour=parse_armour_loadout(raw.get('armour'),
                path_prefix=path_prefix+'/armour', error_type=error_type),
            talisman=parse_talisman(raw.get('talisman'),path=path_prefix+'/talisman',error_type=error_type),
            enchanted_items=parse_enchanted_items(raw.get('enchanted_items'),path=path_prefix+'/enchanted_items',error_type=error_type),
            consumables=parse_consumables(raw.get('consumables',[]),path=path_prefix+'/consumables',error_type=error_type),
            mount=None if raw.get('mount') is None else CombatMount(raw['mount']),
            rider_kind=None if raw.get('rider_kind') is None else RiderKind(raw['rider_kind']),
            ranged=None if raw.get('ranged') is None else build_value(error_type,
                path_prefix+'/ranged', GeneratedRangedFacts, **raw['ranged']),
            medical=parse_medical_preparation(raw.get('medical'),path=path_prefix+'/medical',error_type=error_type),
            injury_policy=TargetInjuryPolicy(raw.get('injury_policy','minion')),
            monstrosity=parse_monstrosity(raw.get('monstrosity'),path_prefix=path_prefix+'/monstrosity',error_type=error_type),
            brute_wounds=parse_brute_wounds(raw.get('brute_wounds'),path_prefix=path_prefix+'/brute_wounds',error_type=error_type),
            support=parse_npc_support(raw.get('support'),path_prefix=path_prefix+'/support',error_type=error_type),
            swarm=parse_swarm(raw.get('swarm'),path_prefix=path_prefix+'/swarm',error_type=error_type),
            natural_combat=parse_natural_combat(raw.get('natural_combat'),path_prefix=path_prefix+'/natural_combat',error_type=error_type),
            abilities=tuple(GeneratedAbility(value) for value in raw['abilities']),
            oath_context=parse_oath_context(raw.get('oath_context'), path=path_prefix+'/oath_context',error_type=error_type),
            faith=build_value(error_type,path_prefix+'/faith',parse_faith_battle_source,raw.get('faith')),
            familiar=parse_familiar_source(raw.get('familiar'),path_prefix=path_prefix+'/familiar',error_type=error_type),
            voice=parse_golden_voice(raw.get('voice'),path=path_prefix+'/voice',error_type=error_type),
            groups=parse_groups(raw.get('groups',[]),path=path_prefix+'/groups',error_type=error_type),
            scrutiny=parse_scrutiny(raw.get('scrutiny'),path=path_prefix+'/scrutiny',error_type=error_type),
            perception=parse_perception(raw.get('perception'),path=path_prefix+'/perception',error_type=error_type),
            talents=parse_acquired_talents(raw['talents'],path=path_prefix+'/talents',error_type=error_type),
            talent_facts=None if raw.get('talent_facts') is None else parse_talent_owner_facts(
                raw['talent_facts'],path=path_prefix+'/talent_facts',error_type=error_type)))


def parse_weapon_item_source(raw,*,path_prefix,error_type):
    required={'id','weapon','location','hand'}
    if type(raw) is not dict or not required <= raw.keys() or raw.keys()-required-{'initially_loaded','gm_fit_confirmed','initial_charges','quantity'}:
        raise error_type(Code.INVALID_INPUT,'weapon item needs its complete closed initial source',path=path_prefix)
    return build_value(error_type,path_prefix,WeaponItemSource,raw['id'],WeaponKind(raw['weapon']),
        WeaponItemLocation(raw['location']),None if raw['hand'] is None else WeaponGrip(raw['hand']),
        quantity=raw.get('quantity',1),initially_loaded=raw.get('initially_loaded'),
        initial_charges=raw.get('initial_charges',0),gm_fit_confirmed=raw.get('gm_fit_confirmed'))


def weapon_item_source_document(item):
    document=dict(id=item.id,weapon=item.kind.value,location=item.initial_location.value,
        hand=None if item.initial_grip is None else item.initial_grip.value)
    if item.initially_loaded is not None:
        document['initially_loaded']=item.initially_loaded
    if item.quantity!=1:
        document['quantity']=item.quantity
    if item.kind is WeaponKind.SCARAB_KNIFE:
        document['initial_charges']=item.initial_charges
    if item.gm_fit_confirmed is not None:
        document['gm_fit_confirmed']=item.gm_fit_confirmed
    return document


def generated_components_document(npc):
    document=_plain(asdict(npc))
    if npc.wound_limit is None:del document['wound_limit']
    if npc.monstrosity is None:del document['monstrosity']
    if npc.brute_wounds is None:del document['brute_wounds']
    if npc.support is None:del document['support']
    if npc.swarm is None:del document['swarm']
    if npc.natural_combat is None:del document['natural_combat']
    if npc.talisman is None:
        del document['talisman']
    else:
        document['talisman']=talisman_document(npc.talisman)
    items=enchanted_items_document(npc.enchanted_items)
    if items:document['enchanted_items']=items
    else:del document['enchanted_items']
    if npc.consumables:document['consumables']=consumables_document(npc.consumables)
    else:del document['consumables']
    wizard=document.pop('wizard')
    if wizard is not None:
        document['magic']=wizard_profile_document(npc.wizard)
    document['weapons']=[weapon_item_source_document(item) for item in npc.weapons]
    if npc.tools:
        document['tools'] = tool_item_sources_document(npc.tools)
    else:
        del document['tools']
    document['talents']=acquired_talents_document(npc.talents)
    document['groups']=groups_document(npc.groups)
    if npc.scrutiny is None:document.pop('scrutiny',None)
    else:document['scrutiny']=scrutiny_document(npc.scrutiny)
    if npc.perception is None:document.pop('perception',None)
    else:document['perception']=perception_document(npc.perception)
    if npc.voice is None:document.pop('voice',None)
    else:document['voice']=golden_voice_document(npc.voice)
    if npc.familiar is None:document.pop('familiar',None)
    else:document['familiar']=familiar_source_document(npc.familiar)
    if npc.faith is None:
        del document['faith']
    else:
        document['faith']=faith_battle_source_document(npc.faith)
    if npc.oath_context is None:
        del document['oath_context']
    else:
        document['oath_context']=oath_context_document(npc.oath_context)
    if npc.talent_facts is None:
        del document['talent_facts']
    return document


def parse_npc_allies(raw, *, path_prefix, error_type):
    """Original same-side NPC actors use the standalone generated NPC source."""
    if type(raw) is not list:
        raise error_type(Code.INVALID_INPUT,'NPC allies require an ordered array.',path=path_prefix)
    allies=[]
    for index,row in enumerate(raw):
        path=f'{path_prefix}/{index}'
        if type(row) is not dict or set(row)!={'actor_id','npc'}:
            raise error_type(Code.INVALID_INPUT,'An NPC ally requires actor_id and its complete npc source.',path=path)
        npc=parse_generated_components(row['npc'],path_prefix=path+'/npc',error_type=error_type)
        allies.append(build_value(error_type,path,npc.participant,row['actor_id'],side=CombatSide.PLAYERS_AND_ALLIES))
    return tuple(allies)


def npc_allies_document(allies):
    return [dict(actor_id=ally.state.actor_id,npc=generated_components_document(ally.definition.generated_components))
        for ally in allies]


def parse_facts(data: dict) -> PcMeleeFacts:
    return PcMeleeFacts(**data)


def facts_document(facts: PcMeleeFacts) -> dict:
    document = asdict(facts)
    if document.get('daylight_confirmed') is None:
        document.pop('daylight_confirmed',None)
    return document


def _parse_close_shooting_policies(data, *, path_prefix, error_type):
    name = 'npc_close_shooting_protection_policies'
    if name not in data:
        return None
    path = path_prefix + '/' + name
    raw = data[name]
    if type(raw) is not list or not raw:
        raise error_type(Code.INVALID_INPUT, 'Close Shooting policies require a nonempty list', path=path)
    policies = []
    for index, value in enumerate(raw):
        item_path = path + '/' + str(index)
        if (type(value) is not dict or set(value) != {'actor_id','skill'}
                or type(value['skill']) is not str):
            raise error_type(Code.INVALID_INPUT, 'Close Shooting policy requires actor_id and skill', path=item_path)
        policies.append(build_value(error_type,item_path,PcNpcCloseShootingProtectionPolicy,
            value['actor_id'],Skill(value['skill'])))
    return tuple(policies)


def parse_scenario(data: dict, *, path_prefix: str, error_type: type[PcMeleeInputError]) -> PcMeleeScenario:
    try:
        return _parse_scenario(data, path_prefix=path_prefix, error_type=error_type)
    except PcMeleeInputError:
        raise
    except (TypeError, ValueError) as error:
        raise error_type(Code.INVALID_INPUT, str(error), path=path_prefix) from error


def _parse_short_range_opening(data, *, path_prefix, error_type):
    name = 'short_range_opening'
    if name not in data:
        return None
    raw = data[name]
    path = path_prefix + '/' + name
    if type(raw) is not dict or set(raw) != {'party_clustered_confirmed','npc_approach_clear_confirmed'}:
        raise error_type(Code.INVALID_INPUT, 'Short opening requires its complete closed confirmations', path=path)
    return build_value(error_type, path, PcShortRangeOpening, **raw)


def _parse_battlefield(data, *, path_prefix, error_type):
    raw = data.get('battlefield')
    if raw is None:
        return None
    path = path_prefix + '/battlefield'
    if (type(raw) is not dict or not {'initial_range','two_handed_max_range'} <= raw.keys()
            or set(raw)-{'initial_range','two_handed_max_range','airspace','zone_features','physical_obstacles','monster_breaths','wyvern_stench_drops','visibility','darkness','illumination','enemy_zone_blocking','dismounted_mount_policy','dismounted_mounts_are_combatants','faith_context','water','toxin_exposures','platter_of_peace','ambush','short_size_passages','short_size_hiding','distract_opportunities','noble_service_links','cooler_heads_uses','whistleblower_calls','battle_howls','cunning_plans','giant_throws','group_retreat','trained_pets','prebattle_spots','prebattle_pickpockets','prebattle_barters','persuade_opportunities','professional_pride_purchases','combat_vehicles','vehicle_drives','vehicle_attacks','vehicle_luggage','vehicle_boardings','vehicle_douses','vehicle_animal_attacks','vehicle_traction_losses','vehicle_skittish','vehicle_traction_recoveries','thievable_items','thieving_blighter_attempts','stolen_item_pickups','npc_grudge_policies','ogre_throws','charging_bulls','changelings','brayhorn_uses','swarm_environmental_tests','wilderness_zones','innate_tanglefoot','npc_dwellers_hazards','vampire_sunlight','vampire_weaknesses','vampire_dark_master_choices','beasts_and_monsters','chariot_crossings','social_encounters','quick_changes','investigation_opportunities','aftermath','spites','arcane_observations','improvised_spells','wind_shelters','combustible_objects','initial_burning_actors','fire_zones','ignite_missiles','smash_objects','rust_objects','environment_zones','environment_boundaries','weather_hazards','miscast_hazard','miscast_small_objects','arcane_spills','feared_foes','food_stocks','unnatural_weather','miscast_recast_targets','daemon_rifts','fascinating_rifts','earth_spirit_orders','crystal_columns','shimmering_beasts','shimmering_twins','shimmering_beast_actions','friendly_faces','fools_gold','glamours','social_illusion_checks','social_illusion_inspections','apparitions','apparition_help','throw_voices','necromancy_corpses','raise_dead_orders','blood_vials','age_facts','initial_ageing','initial_stolen_voices','seances','spectral_steeds','thinking_skulls','skull_orders','skull_strikes','raise_dead_corruption','bilocations','undead_creatures','spring_sites','water_needs','pit_death_after_rounds','initial_pit_burials','runtime_dispel_access','casting_help','mixing_winds','casting_abandonments','medical_help','surgery_attempts','reload_help','aim_help','distract_help','scrutiny_help','insight_help','perception_help','spite_bargain_help','hold_line_help','arcane_observation_help','move_quietly_help','control_help','action_help'}):
        raise error_type(Code.INVALID_INPUT, 'Battlefield requires its complete scene ranges', path=path)
    return build_value(error_type, path, PcBattlefieldSpec,
        RangedWeaponRange(raw['initial_range']), RangedWeaponRange(raw['two_handed_max_range']),
        airspace=parse_airspace(raw.get('airspace'),path=path+'/airspace',error_type=error_type),
        **parse_scene_features(raw,path=path,error_type=error_type))


def parse_music_acoustics(raw, *, path, error_type):
    if raw is None:
        return None
    if (type(raw) is not dict or set(raw) != {'audible_confirmed', 'blocked_zone_pairs'}
            or type(raw['blocked_zone_pairs']) is not list
            or any(type(pair) is not list for pair in raw['blocked_zone_pairs'])):
        raise error_type(Code.INVALID_INPUT, 'Music acoustics require complete GM hearing facts and Zone pairs', path=path)
    return build_value(error_type, path, BattlefieldMusicAcoustics, raw['audible_confirmed'],
        tuple(tuple(pair) for pair in raw['blocked_zone_pairs']))


def _distract_opportunity(row):
    from towr.adapters._faith_miracle_json import _patient_source
    from towr.domain.distraction_models import DistractAudienceMember, DistractOpportunity, GroupDistractOpportunity
    skill = Skill(row['skill'])
    if 'audience' in row:
        return GroupDistractOpportunity(**dict(row,skill=skill,
            audience=tuple(DistractAudienceMember(**member) for member in row['audience'])))
    return DistractOpportunity(row['id'],row['actor_id'],row.get('target_id'),skill,row['round_number'],
        target_source=_patient_source(row['target_source']) if 'target_source' in row else None,
        bribe_confirmed=row.get('bribe_confirmed',False))


def _parse_whistleblower_call(row, *, path, error_type):
    from towr.adapters._faith_reinforcement_json import _npc
    from towr.domain.pc_whistleblower_models import WhistleblowerCall, WhistleblowerReinforcement
    from towr.domain.faith_miracle_reinforcement_models import MiraclePortalSide
    from towr.domain.faith_undead_prayer_models import PortalSide
    reinforcements=tuple(build_value(error_type,f'{path}/reinforcements/{index}',WhistleblowerReinforcement,
        spec['id'],_npc(spec['npc'],path=f'{path}/reinforcements/{index}/npc',error_type=error_type),
        spec['zone_id'],spec['shallya_merciful'],tuple(spec.get('close_actor_ids',())),
        tuple(MiraclePortalSide(side['boundary_id'],PortalSide(side['side'])) for side in spec.get('portal_sides',())))
        for index,spec in enumerate(row['reinforcements']))
    return build_value(error_type,path,WhistleblowerCall,row['id'],row['gm_confirmation_id'],row['actor_id'],
        row['round_number'],reinforcements,NpcDefeatDisposition(row['profile_defeat_disposition']))


def _whistleblower_document(call):
    from towr.adapters._faith_reinforcement_json import _npc_document
    return dict(id=call.id,gm_confirmation_id=call.gm_confirmation_id,actor_id=call.actor_id,
        round_number=call.round_number,profile_defeat_disposition=call.profile_defeat_disposition.value,
        reinforcements=[dict(id=row.id,npc=_npc_document(row.npc),zone_id=row.zone_id,
            shallya_merciful=row.shallya_merciful,close_actor_ids=list(row.close_actor_ids),
            portal_sides=[_plain(asdict(side)) for side in row.portal_sides]) for row in call.reinforcements])


def parse_group_retreat(raw,*,path,error_type):
    if raw is None:return None
    from towr.domain.pc_group_retreat_models import PcGroupRetreatDeclaration,PcRetreatEscapeChoice,PcRetreatAllyFate
    from towr.domain.retreat_models import RetreatAlternativePrice,RetreatMarginalChoice
    from towr.domain.pc_platter_models import PlatterArrivalKind,PlatterArrivalSource
    values=dict(raw)
    for key in ('consenting_pc_ids','pursuer_ids','watch_call_ids'):
        values[key]=tuple(raw.get(key,()))
    values['escape_choices']=tuple(build_value(error_type,path+'/escape_choices/'+str(i),PcRetreatEscapeChoice,
        **dict(row,marginal_choice=RetreatMarginalChoice(row.get('marginal_choice','continue_without_complication')),
            opponent_arrival=None if row.get('opponent_arrival') is None else build_value(error_type,path+'/escape_choices/'+str(i)+'/opponent_arrival',PlatterArrivalSource,
                **dict(row['opponent_arrival'],kind=PlatterArrivalKind(row['opponent_arrival']['kind'])))))
        for i,row in enumerate(raw.get('escape_choices',())))
    values['ally_fates']=tuple(build_value(error_type,path+'/ally_fates/'+str(i),PcRetreatAllyFate,**row)
        for i,row in enumerate(raw.get('ally_fates',())))
    values['arrival_pursuers']=tuple(build_value(error_type,path+'/arrival_pursuers/'+str(i),PlatterArrivalSource,
        **dict(row,kind=PlatterArrivalKind(row['kind']))) for i,row in enumerate(raw.get('arrival_pursuers',())))
    values['alternative_price']=None if raw.get('alternative_price') is None else RetreatAlternativePrice(raw['alternative_price'])
    return build_value(error_type,path,PcGroupRetreatDeclaration,**values)


def _theft_actor_values(row, roles, *, path, error_type):
    from towr.adapters._enchanted_item_json import parse_platter_arrival_source
    values = dict(row)
    for role in roles:
        identifier, selector = role + '_id', role + '_arrival_source'
        values[identifier] = row.get(identifier)
        values[selector] = None if row.get(selector) is None else parse_platter_arrival_source(
            row[selector], path=path+'/'+selector, error_type=error_type)
    return values


def _parse_thievable_item(row, *, path, error_type):
    from towr.domain.pc_thieving_blighter_models import (
        PcThievableItem, ThievableItemKind, PcThievablePhysicalItem, ThievablePhysicalKind,
    )
    values = _theft_actor_values(row, ('owner',), path=path, error_type=error_type)
    values['kind'] = build_value(error_type,path+'/kind',ThievableItemKind,row['kind'])
    physical = row.get('physical')
    values['physical'] = None if physical is None else build_value(error_type,path+'/physical',PcThievablePhysicalItem,
        **dict(physical,kind=build_value(error_type,path+'/physical/kind',ThievablePhysicalKind,physical['kind'])))
    return build_value(error_type,path,PcThievableItem,**values)


def _theft_scene_document(battlefield):
    """Keep the established wire shapes and emit explicit arrival selectors."""
    from towr.adapters._enchanted_item_json import _source_document
    for item in battlefield.get('thievable_items', ()):
        if item['owner_id'] is None:
            del item['owner_id']
        if item['owner_arrival_source'] is None:
            del item['owner_arrival_source']
        else:
            item['owner_arrival_source'] = _source_document(item['owner_arrival_source'])
        physical = item['physical']
        if physical is not None:
            for key in ('unit_id', 'source_item_id'):
                if physical[key] is None:
                    del physical[key]
            if physical['unit_index'] == 0:
                del physical['unit_index']
    for key, roles in (('thieving_blighter_attempts', ('thief','owner')), ('stolen_item_pickups', ('actor',))):
        for row in battlefield.get(key, ()):
            for role in roles:
                identifier, selector = role + '_id', role + '_arrival_source'
                if row[identifier] is None:
                    del row[identifier]
                if row[selector] is None:
                    del row[selector]
                else:
                    row[selector] = _source_document(row[selector])
    if not battlefield['stolen_item_pickups']:
        del battlefield['stolen_item_pickups']


def parse_scene_features(raw,*,path,error_type):
    from towr.domain.npc_support_models import NobleServiceLink
    from towr.domain.pc_cooler_heads_models import CoolerHeadsUse,CoolerHeadsBodyTarget
    from towr.domain.pc_battle_howl_models import BattleHowlDeclaration
    from towr.domain.pc_cunning_plan_models import CunningPlanDeclaration
    from towr.domain.giant_models import GiantThrowDeclaration
    from towr.domain.pc_charging_bull_models import ChargingBullDeclaration
    from towr.domain.ogre_models import OgreThrowDeclaration
    from towr.domain.pc_thieving_blighter_models import PcThievingBlighterAttempt,PcStolenItemPickup
    from towr.domain.pc_trained_pet_models import TrainedPet,TrainedPetKind
    from towr.domain.pc_bilocation_models import BilocationBody
    from towr.domain.pc_prebattle_people_models import PcPrebattleSpot,PcPrebattlePickpocket,PcPrebattleBarter,BarterHiddenCost
    from towr.domain.pc_persuade_models import PcPersuadeOpportunity,PersuadeOutcome
    from towr.domain.pc_professional_pride_models import PcProfessionalPridePurchase
    from towr.domain.pc_vehicle_models import PcCombatVehicleSource,PcVehicleDrive,PcVehicleAttack,PcVehicleLuggageFact,CombatVehicleKind,VehicleDriveMode
    from towr.domain.pc_vehicle_source_models import VehicleTractionAnimal
    from towr.domain.pc_vehicle_boarding_models import PcVehicleBoarding,PcVehicleDouse,VehicleBoardingMode
    from towr.domain.pc_vehicle_traction_models import PcVehicleAnimalAttack,PcVehicleTractionLoss,PcVehicleSkittish,PcVehicleTractionRecovery
    from towr.domain.minion_defeat_models import NpcDefeatDisposition
    from towr.domain.pc_brayhorn_models import BrayhornUse,BrayhornRecipient,BrayhornChoice
    from towr.domain.pc_swarm_environment_models import PcSwarmEnvironmentalTest
    from towr.domain.pc_taal_priest_models import PcWildernessZone,PcInnateTanglefoot
    from towr.domain.pc_npc_dwellers_models import NpcDwellersHazard
    from towr.domain.pc_vampire_weakness_models import VampireSunlight,VampireWeaknessExposure,VampireDarkMasterChoice,VampireWeaknessKind
    from towr.domain.pc_improvised_spell_models import PettyHazardTrigger
    from towr.domain.faith_favour_models import FaithFavourTestPurpose
    from towr.domain.short_size_models import ShortSizePassage, ShortSizeHidingSpot
    from towr.domain.pc_chariot_models import ChariotCrossing
    from towr.domain.pc_social_expectation_models import ExpectationResponse, PcSocialEncounter
    from towr.domain.pc_social_identity_models import PcQuickChangePreparation
    from towr.domain.pc_investigation_models import InvestigationKind, PcInvestigationOpportunity
    from towr.domain.pc_casting_help_models import PcCastingHelp
    from towr.domain.pc_casting_choice_models import PcCastingAbandonment, PcMixingWinds
    from towr.domain.pc_bilocation_models import BilocationBody
    from towr.domain.pc_medical_help_models import MedicalHelpTest, PcMedicalHelp
    from towr.domain.pc_reload_help_models import PcReloadHelp
    from towr.domain.pc_aim_help_models import PcAimHelp
    from towr.domain.pc_distract_help_models import PcDistractHelp
    from towr.domain.pc_scrutiny_help_models import PcScrutinyHelp
    from towr.domain.pc_insight_help_models import PcInsightHelp
    from towr.domain.pc_perception_help_models import PcPerceptionHelp
    from towr.domain.pc_spite_bargain_help_models import PcSpiteBargainHelp
    from towr.domain.pc_hold_line_help_models import PcHoldLineHelp
    from towr.domain.pc_arcane_observation_help_models import PcArcaneObservationHelp
    from towr.domain.pc_move_quietly_help_models import PcMoveQuietlyHelp
    from towr.domain.pc_control_help_models import ControlCheck, PcControlHelp
    from towr.domain.pc_action_help_models import AssistedAction, PcActionHelp
    from towr.domain.pc_medical_tactics import PcSurgeryAttempt
    from towr.domain.talent_catalog import TalentStatusTier
    social_encounters=tuple(build_value(error_type,f'{path}/social_encounters/{index}',PcSocialEncounter,
        **{key: TalentStatusTier(value) if key=='status' else ExpectationResponse(value)
            if key in ('status_response','longbeard_response','bloodline_response') else value for key,value in row.items()})
        for index,row in enumerate(raw.get('social_encounters',())))
    from towr.domain.pc_monster_breath_models import MonsterBreathDeclaration
    from towr.domain.pc_wyvern_stench_models import PcWyvernStenchDrop
    return dict(zone_features=tuple(build_value(error_type,f'{path}/zone_features/{index}',
            PcZoneFeatures,**feature) for index,feature in enumerate(raw.get('zone_features',()))),
        physical_obstacles=tuple(build_value(error_type,f'{path}/physical_obstacles/{index}',
            PcPhysicalObstacle,**row) for index,row in enumerate(raw.get('physical_obstacles',()))),
        monster_breaths=tuple(build_value(error_type,f'{path}/monster_breaths/{index}',MonsterBreathDeclaration,**row)
            for index,row in enumerate(raw.get('monster_breaths',()))),
        wyvern_stench_drops=tuple(build_value(error_type,f'{path}/wyvern_stench_drops/{index}',PcWyvernStenchDrop,**row)
            for index,row in enumerate(raw.get('wyvern_stench_drops',()))),
        visibility=tuple(build_value(error_type,f'{path}/visibility/{index}',PcVisibilityFact,**fact)
            for index,fact in enumerate(raw.get('visibility',()))),darkness=raw.get('darkness',False),
        enemy_zone_blocking=raw.get('enemy_zone_blocking',False),
        ambushing_side=None if raw.get('ambush','none') == 'none' else CombatSide(raw['ambush']),
        short_size_passages=tuple(build_value(error_type,f'{path}/short_size_passages/{index}',
            ShortSizePassage,**row) for index,row in enumerate(raw.get('short_size_passages',()))),
        short_size_hiding=tuple(build_value(error_type,f'{path}/short_size_hiding/{index}',
            ShortSizeHidingSpot,**row) for index,row in enumerate(raw.get('short_size_hiding',()))),
        wilderness_zones=tuple(build_value(error_type,f'{path}/wilderness_zones/{index}',PcWildernessZone,**row)
            for index,row in enumerate(raw.get('wilderness_zones',()))),
        innate_tanglefoot=tuple(build_value(error_type,f'{path}/innate_tanglefoot/{index}',PcInnateTanglefoot,**row)
            for index,row in enumerate(raw.get('innate_tanglefoot',()))),
        vampire_sunlight=tuple(build_value(error_type,f'{path}/vampire_sunlight/{index}',VampireSunlight,
            **dict(row,zones=tuple(row['zones']),rounds=tuple(row['rounds']))) for index,row in enumerate(raw.get('vampire_sunlight',()))),
        vampire_weaknesses=tuple(build_value(error_type,f'{path}/vampire_weaknesses/{index}',VampireWeaknessExposure,
            **dict(row,kind=VampireWeaknessKind(row['kind']))) for index,row in enumerate(raw.get('vampire_weaknesses',()))),
        vampire_dark_master_choices=tuple(build_value(error_type,f'{path}/vampire_dark_master_choices/{index}',VampireDarkMasterChoice,
            **dict(row,kind=VampireWeaknessKind(row['kind']))) for index,row in enumerate(raw.get('vampire_dark_master_choices',()))),
        npc_dwellers_hazards=tuple(build_value(error_type,f'{path}/npc_dwellers_hazards/{index}',NpcDwellersHazard,
            **dict(row,triggers=tuple(PettyHazardTrigger(value) for value in row['triggers']),
                profile_defeat_disposition=NpcDefeatDisposition(row['profile_defeat_disposition'])))
            for index,row in enumerate(raw.get('npc_dwellers_hazards',()))),
        swarm_environmental_tests=tuple(build_value(error_type,f'{path}/swarm_environmental_tests/{index}',
            PcSwarmEnvironmentalTest,**dict(row,skill=Skill(row['skill']))) for index,row in enumerate(raw.get('swarm_environmental_tests',()))),
        brayhorn_uses=tuple(build_value(error_type,f'{path}/brayhorn_uses/{index}',BrayhornUse,
            **dict(row,recipients=tuple(build_value(error_type,f'{path}/brayhorn_uses/{index}/recipients/{number}',
                BrayhornRecipient,**dict(item,choice=BrayhornChoice(item['choice']),
                    body=None if item.get('body') is None else BilocationBody(item['body'])))
                for number,item in enumerate(row['recipients'])))) for index,row in enumerate(raw.get('brayhorn_uses',()))),
        charging_bulls=tuple(build_value(error_type,f'{path}/charging_bulls/{index}',ChargingBullDeclaration,**row)
            for index,row in enumerate(raw.get('charging_bulls',()))),
        trained_pets=tuple(build_value(error_type,f'{path}/trained_pets/{index}',TrainedPet,**dict(row,kind=TrainedPetKind(row['kind']),body=None if row.get('body') is None else BilocationBody(row['body']))) for index,row in enumerate(raw.get('trained_pets',()))),
        prebattle_spots=tuple(build_value(error_type,f'{path}/prebattle_spots/{index}',PcPrebattleSpot,**row) for index,row in enumerate(raw.get('prebattle_spots',()))),
        prebattle_pickpockets=tuple(build_value(error_type,f'{path}/prebattle_pickpockets/{index}',PcPrebattlePickpocket,**row) for index,row in enumerate(raw.get('prebattle_pickpockets',()))),
        prebattle_barters=tuple(build_value(error_type,f'{path}/prebattle_barters/{index}',PcPrebattleBarter,**dict(row,
            buyer_status=TalentStatusTier(row['buyer_status']),price_status=TalentStatusTier(row['price_status']),hidden_cost=BarterHiddenCost(row['hidden_cost']))) for index,row in enumerate(raw.get('prebattle_barters',()))),
        persuade_opportunities=tuple(build_value(error_type,f'{path}/persuade_opportunities/{index}',PcPersuadeOpportunity,**dict(row,
            skill=Skill(row['skill']),outcome=PersuadeOutcome(row.get('outcome','agreement')))) for index,row in enumerate(raw.get('persuade_opportunities',()))),
        professional_pride_purchases=tuple(build_value(error_type,f'{path}/professional_pride_purchases/{index}',PcProfessionalPridePurchase,**row) for index,row in enumerate(raw.get('professional_pride_purchases',()))),
        combat_vehicles=tuple(build_value(error_type,f'{path}/combat_vehicles/{index}',PcCombatVehicleSource,**dict(row,
            kind=CombatVehicleKind(row['kind']),passenger_ids=tuple(row.get('passenger_ids',())),secure_passenger_ids=tuple(row.get('secure_passenger_ids',())),
            profile_defeat_disposition=NpcDefeatDisposition(row.get('profile_defeat_disposition','knocked_out')),
            traction_animals=tuple(VehicleTractionAnimal(**dict(item,kind=CombatMount(item['kind']))) for item in row.get('traction_animals',())))) for index,row in enumerate(raw.get('combat_vehicles',()))),
        vehicle_drives=tuple(build_value(error_type,f'{path}/vehicle_drives/{index}',PcVehicleDrive,**dict(row,mode=VehicleDriveMode(row['mode']))) for index,row in enumerate(raw.get('vehicle_drives',()))),
        vehicle_attacks=tuple(build_value(error_type,f'{path}/vehicle_attacks/{index}',PcVehicleAttack,**row) for index,row in enumerate(raw.get('vehicle_attacks',()))),
        vehicle_luggage=tuple(build_value(error_type,f'{path}/vehicle_luggage/{index}',PcVehicleLuggageFact,**row) for index,row in enumerate(raw.get('vehicle_luggage',()))),
        vehicle_boardings=tuple(build_value(error_type,f'{path}/vehicle_boardings/{index}',PcVehicleBoarding,**dict(row,mode=VehicleBoardingMode(row['mode']))) for index,row in enumerate(raw.get('vehicle_boardings',()))),
        vehicle_douses=tuple(build_value(error_type,f'{path}/vehicle_douses/{index}',PcVehicleDouse,**row) for index,row in enumerate(raw.get('vehicle_douses',()))),
        vehicle_animal_attacks=tuple(build_value(error_type,f'{path}/vehicle_animal_attacks/{index}',PcVehicleAnimalAttack,**row) for index,row in enumerate(raw.get('vehicle_animal_attacks',()))),
        vehicle_traction_losses=tuple(build_value(error_type,f'{path}/vehicle_traction_losses/{index}',PcVehicleTractionLoss,**row) for index,row in enumerate(raw.get('vehicle_traction_losses',()))),
        vehicle_skittish=tuple(build_value(error_type,f'{path}/vehicle_skittish/{index}',PcVehicleSkittish,**dict(row,animal_ids=tuple(row['animal_ids']))) for index,row in enumerate(raw.get('vehicle_skittish',()))),
        vehicle_traction_recoveries=tuple(build_value(error_type,f'{path}/vehicle_traction_recoveries/{index}',PcVehicleTractionRecovery,**dict(row,condition=Condition(row.get('condition','staggered')))) for index,row in enumerate(raw.get('vehicle_traction_recoveries',()))),
        thievable_items=tuple(_parse_thievable_item(row,path=f'{path}/thievable_items/{index}',error_type=error_type)
            for index,row in enumerate(raw.get('thievable_items',()))),
        thieving_blighter_attempts=tuple(build_value(error_type,f'{path}/thieving_blighter_attempts/{index}',PcThievingBlighterAttempt,
            **_theft_actor_values(row,('thief','owner'),path=f'{path}/thieving_blighter_attempts/{index}',error_type=error_type))
            for index,row in enumerate(raw.get('thieving_blighter_attempts',()))),
        stolen_item_pickups=tuple(build_value(error_type,f'{path}/stolen_item_pickups/{index}',PcStolenItemPickup,
            **_theft_actor_values(row,('actor',),path=f'{path}/stolen_item_pickups/{index}',error_type=error_type))
            for index,row in enumerate(raw.get('stolen_item_pickups',()))),
        npc_grudge_policies=tuple(build_value(error_type,f'{path}/npc_grudge_policies/{index}',PcNpcGrudgePolicy,**row) for index,row in enumerate(raw.get('npc_grudge_policies',()))),
        group_retreat=parse_group_retreat(raw.get('group_retreat'),path=path+'/group_retreat',error_type=error_type),
        ogre_throws=tuple(build_value(error_type,f'{path}/ogre_throws/{index}',OgreThrowDeclaration,**row) for index,row in enumerate(raw.get('ogre_throws',()))),
        giant_throws=tuple(build_value(error_type,f'{path}/giant_throws/{index}',GiantThrowDeclaration,**dict(row,on_top_body=None if row.get('on_top_body') is None else BilocationBody(row['on_top_body'])))
            for index,row in enumerate(raw.get('giant_throws',()))),
        cunning_plans=tuple(build_value(error_type,f'{path}/cunning_plans/{index}',CunningPlanDeclaration,**row)
            for index,row in enumerate(raw.get('cunning_plans',()))),
        battle_howls=tuple(build_value(error_type,f'{path}/battle_howls/{index}',BattleHowlDeclaration,
            **dict(row,listener_ids=tuple(row['listener_ids']))) for index,row in enumerate(raw.get('battle_howls',()))),
        whistleblower_calls=tuple(_parse_whistleblower_call(row,path=f'{path}/whistleblower_calls/{index}',error_type=error_type)
            for index,row in enumerate(raw.get('whistleblower_calls',()))),
        cooler_heads_uses=tuple(build_value(error_type,f'{path}/cooler_heads_uses/{index}',CoolerHeadsUse,
            **dict(row,target_ids=tuple(row['target_ids']),target_bodies=tuple(build_value(error_type,f'{path}/cooler_heads_uses/{index}/target_bodies/{body_index}',CoolerHeadsBodyTarget,**dict(body,body=BilocationBody(body['body'])))
                for body_index,body in enumerate(row.get('target_bodies',()))))) for index,row in enumerate(raw.get('cooler_heads_uses',()))),
        noble_service_links=tuple(build_value(error_type,f'{path}/noble_service_links/{index}',NobleServiceLink,**row)
            for index,row in enumerate(raw.get('noble_service_links',()))),
        distract_opportunities=tuple(build_value(error_type,f'{path}/distract_opportunities/{index}',
            _distract_opportunity,row)
            for index,row in enumerate(raw.get('distract_opportunities',()))),
        beasts_and_monsters=tuple(raw.get('beasts_and_monsters',())),
        aftermath=parse_aftermath(raw.get('aftermath',()),path=path+'/aftermath',error_type=error_type),
        pit_death_after_rounds=raw.get('pit_death_after_rounds'),
        **parse_arcane_scene(raw,path=path,error_type=error_type),
        casting_help=tuple(build_value(error_type,f'{path}/casting_help/{index}',PcCastingHelp,
            **dict(row,skill=Skill(row['skill']))) for index,row in enumerate(raw.get('casting_help',()))),
        mixing_winds=tuple(build_value(error_type,f'{path}/mixing_winds/{index}',PcMixingWinds,
            **dict(row,body=None if row.get('body') is None else BilocationBody(row['body'])))
            for index,row in enumerate(raw.get('mixing_winds',()))),
        casting_abandonments=tuple(build_value(error_type,f'{path}/casting_abandonments/{index}',PcCastingAbandonment,
            **dict(row,body=None if row.get('body') is None else BilocationBody(row['body'])))
            for index,row in enumerate(raw.get('casting_abandonments',()))),
        medical_help=tuple(build_value(error_type,f'{path}/medical_help/{index}',PcMedicalHelp,
            **dict(row,skill=Skill(row['skill']),test=MedicalHelpTest(row['test'])))
            for index,row in enumerate(raw.get('medical_help',()))),
        reload_help=tuple(build_value(error_type,f'{path}/reload_help/{index}',PcReloadHelp,
            **dict(row,skill=Skill(row['skill']))) for index,row in enumerate(raw.get('reload_help',()))),
        aim_help=tuple(build_value(error_type,f'{path}/aim_help/{index}',PcAimHelp,
            **dict(row,skill=Skill(row['skill']))) for index,row in enumerate(raw.get('aim_help',()))),
        distract_help=tuple(build_value(error_type,f'{path}/distract_help/{index}',PcDistractHelp,
            **dict(row,skill=Skill(row['skill']))) for index,row in enumerate(raw.get('distract_help',()))),
        scrutiny_help=tuple(build_value(error_type,f'{path}/scrutiny_help/{index}',PcScrutinyHelp,
            **dict(row,skill=Skill(row['skill']))) for index,row in enumerate(raw.get('scrutiny_help',()))),
        insight_help=tuple(build_value(error_type,f'{path}/insight_help/{index}',PcInsightHelp,
            **dict(row,skill=Skill(row['skill']))) for index,row in enumerate(raw.get('insight_help',()))),
        perception_help=tuple(build_value(error_type,f'{path}/perception_help/{index}',PcPerceptionHelp,
            **dict(row,skill=Skill(row['skill']))) for index,row in enumerate(raw.get('perception_help',()))),
        spite_bargain_help=tuple(build_value(error_type,f'{path}/spite_bargain_help/{index}',PcSpiteBargainHelp,
            **dict(row,skill=Skill(row['skill']))) for index,row in enumerate(raw.get('spite_bargain_help',()))),
        hold_line_help=tuple(build_value(error_type,f'{path}/hold_line_help/{index}',PcHoldLineHelp,
            **dict(row,skill=Skill(row['skill']))) for index,row in enumerate(raw.get('hold_line_help',()))),
        arcane_observation_help=tuple(build_value(error_type,f'{path}/arcane_observation_help/{index}',
            PcArcaneObservationHelp, **dict(row,skill=Skill(row['skill'])))
            for index,row in enumerate(raw.get('arcane_observation_help',()))),
        move_quietly_help=tuple(build_value(error_type,f'{path}/move_quietly_help/{index}',PcMoveQuietlyHelp,
            **dict(row,skill=Skill(row['skill']))) for index,row in enumerate(raw.get('move_quietly_help',()))),
        control_help=tuple(build_value(error_type,f'{path}/control_help/{index}',PcControlHelp,
            **dict(row,skill=Skill(row['skill']),control=ControlCheck(row['control'])))
            for index,row in enumerate(raw.get('control_help',()))),
        action_help=tuple(build_value(error_type,f'{path}/action_help/{index}',PcActionHelp,
            **dict(row,skill=Skill(row['skill']),action=AssistedAction(row['action'])))
            for index,row in enumerate(raw.get('action_help',()))),
        surgery_attempts=tuple(build_value(error_type,f'{path}/surgery_attempts/{index}',PcSurgeryAttempt,**row)
            for index,row in enumerate(raw.get('surgery_attempts',()))),
        social_encounters=social_encounters,
        quick_changes=tuple(build_value(error_type,f'{path}/quick_changes/{index}',PcQuickChangePreparation,
            **dict(row,apparent_status=TalentStatusTier(row['apparent_status'])))
            for index,row in enumerate(raw.get('quick_changes',()))),
        investigation_opportunities=tuple(build_value(error_type,f'{path}/investigation_opportunities/{index}',
            PcInvestigationOpportunity, **dict(row,kind=InvestigationKind(row['kind']),
                skill=Skill(row['skill']) if 'skill' in row else None,
                applicable_lore_ids=tuple(row.get('applicable_lore_ids',())),
                **({'wilderness_purpose':FaithFavourTestPurpose(row['wilderness_purpose'])} if 'wilderness_purpose' in row else {})))
            for index,row in enumerate(raw.get('investigation_opportunities',()))),
        chariot_crossings=tuple(build_value(error_type,f'{path}/chariot_crossings/{index}',ChariotCrossing,
            **dict(row,passenger_ids=tuple(row['passenger_ids'])))
            for index,row in enumerate(raw.get('chariot_crossings',()))),
        dismounted_mount_policy=DismountedMountPolicy(raw.get('dismounted_mount_policy','wait_and_recover')),
        dismounted_mounts_are_combatants=raw.get('dismounted_mounts_are_combatants',False),
        faith_context=build_value(error_type,path+'/faith_context',parse_faith_scene_context,raw.get('faith_context')),
        water=build_value(error_type,path+'/water',parse_water_scene,raw.get('water')),
        toxin_exposures=parse_toxin_exposures(raw.get('toxin_exposures',[]),path=path+'/toxin_exposures',error_type=error_type),
        platter_of_peace=parse_platter(raw.get('platter_of_peace'),path=path+'/platter_of_peace',error_type=error_type))


def parse_airspace(raw,*,path,error_type):
    if raw is None:
        return None
    if type(raw) is not dict or set(raw)!={'open_sky_confirmed','fall_hazard_rating'}:
        raise error_type(Code.INVALID_INPUT,'Airspace requires explicit open sky and falling Hazard facts',path=path)
    return build_value(error_type,path,PcAirspaceSpec,**raw)


def _parse_blunderbuss_nearby(data, *, path_prefix, error_type):
    name = 'blunderbuss_nearby'
    if name not in data:
        return None
    raw = data[name]
    path = path_prefix + '/' + name
    if (type(raw) is not dict or set(raw) != {'initial_npc_clustered_confirmed','target_priority'}
            or type(raw['target_priority']) is not list):
        raise error_type(Code.INVALID_INPUT, 'Blunderbuss nearby requires its complete closed source', path=path)
    return build_value(error_type,path,PcBlunderbussNearby,
        raw['initial_npc_clustered_confirmed'],tuple(raw['target_priority']))


def _parse_combat_equipment(raw,*,path,error_type):
    if raw is None:
        return None
    return tuple(build_value(error_type,f'{path}/{index}',PcWeaponItem,
        item['id'],PcMeleeWeapon(item['weapon']),PcItemLocation(item['location']),
        None if item['hand'] is None else PcTwoHandedGrip.BOTH if item['hand']=='both'
        else PcWeaponHand(item['hand']),initially_loaded=item.get('initially_loaded'),quantity=item.get('quantity',1),
        initial_charges=item.get('initial_charges',0),gm_fit_confirmed=item.get('gm_fit_confirmed'))
        for index,item in enumerate(raw))


def _parse_participant(data, *, path_prefix, error_type):
    build = partial(build_value, error_type)
    close_shooting_protection_skill = None
    if 'close_shooting_protection_skill' in data:
        raw = data['close_shooting_protection_skill']
        if type(raw) is not str or raw not in ('melee', 'athletics'):
            raise error_type(Code.INVALID_INPUT, 'PC Close Shooting Protection requires Melee or Athletics',
                path=path_prefix + '/close_shooting_protection_skill')
        close_shooting_protection_skill = Skill(raw)
    backup = data['backup_weapon_policy']
    if backup is not None and (type(backup) is not dict or set(backup) != {'weapon','preferred_hand'}):
        raise error_type(Code.INVALID_INPUT,'backup requires its complete closed weapon and preferred hand',
            path=path_prefix + '/backup_weapon_policy')
    shield = None
    if 'shield' in data:
        raw = data['shield']
        if type(raw) is not dict or set(raw) != {'initial_hand', 'hand_conflict_policy', 'recovery_policy'}:
            raise error_type(Code.INVALID_INPUT, 'shield requires its complete closed loadout',
                path=path_prefix + '/shield')
        shield = build(path_prefix + '/shield', PcShieldLoadout,
            PcWeaponHand(raw['initial_hand']), PcShieldHandConflictPolicy(raw['hand_conflict_policy']),
            PcShieldRecoveryPolicy(raw['recovery_policy']))
    aim_second_action_policy = None
    if 'aim_second_action_policy' in data:
        raw = data['aim_second_action_policy']
        if type(raw) is not dict or set(raw) != {'minimum_remaining_session_spends'}:
            raise error_type(Code.INVALID_INPUT, 'Aim Second Action requires its complete closed policy',
                path=path_prefix + '/aim_second_action_policy')
        aim_second_action_policy = build(path_prefix + '/aim_second_action_policy', PcAimSecondActionPolicy, **raw)
    combat_equipment=_parse_combat_equipment(data.get('combat_equipment'),
        path=path_prefix+'/combat_equipment',error_type=error_type)
    requirements=weapon_ranged_requirements(tuple(item.weapon for item in combat_equipment or ()))
    pc_raw = dict(data["pc"])
    if 'medical' in pc_raw:
        pc_raw['medical']=parse_medical_preparation(pc_raw['medical'],path=path_prefix+'/pc/medical',error_type=error_type)
    pc_raw['tools'] = parse_tool_item_sources(pc_raw.get('tools', []),
        path_prefix=path_prefix+'/pc/tools', error_type=error_type)
    pc_raw["weapon"] = PcMeleeWeapon(pc_raw["weapon"])
    if 'pistol' in pc_raw:
        raise error_type(Code.INVALID_INPUT, 'PC pistol profile key was replaced by ranged',
            path=path_prefix + '/pc/pistol')
    if pc_raw['weapon'] in PC_RANGED_WEAPONS and combat_equipment is None:
        raise error_type(Code.INVALID_INPUT,'Shooting requires its complete physical weapon inventory',
            path=path_prefix+'/combat_equipment')
    if requirements is not None and 'ranged' not in pc_raw:
        raise error_type(Code.INVALID_INPUT,'Shooting inventory requires its complete actor ranged profile',
            path=path_prefix+'/pc/ranged')
    if 'ranged' in pc_raw:
        raw = pc_raw['ranged']
        if requirements is None or type(raw) is not dict:
            raise error_type(Code.INVALID_INPUT,'ranged requires an actual Shooting inventory',
                path=path_prefix+'/pc/ranged')
        fields = {'ballistic_skill', 'shooting', 'ammunition_supply_confirmed'}
        if requirements.exacting:
            fields.add('reload_hand_policy')
        if requirements.firearm:
            fields.update(('has_blackpowder_lore', 'has_blackpowder_kit'))
        if requirements.repeater:
            fields.add('repeater_bonus_policy')
        if set(raw) != fields:
            raise error_type(Code.INVALID_INPUT, 'ranged requires the complete closed profile for its whole inventory',
                path=path_prefix + '/pc/ranged')
        options = dict(raw)
        if 'reload_hand_policy' in raw:
            options['reload_hand_policy'] = PcRangedReloadHandPolicy(raw['reload_hand_policy'])
        if 'repeater_bonus_policy' in raw:
            options['repeater_bonus_policy'] = PcRepeaterBonusPolicy(raw['repeater_bonus_policy'])
        pc_raw['ranged'] = build(path_prefix + '/pc/ranged', PcRangedProfile, **options)
    pc = build(path_prefix + "/pc", PcMeleeDefinition, **pc_raw)
    fate_raw = dict(data["fate"])
    fate_raw["spends"] = tuple(build(f"{path_prefix}/fate/spends/{index}", FateSpendRecord,
        **dict(record, kind=FateSpendKind(record["kind"]), funding=FateSpendFunding(record["funding"])))
        for index, record in enumerate(fate_raw["spends"]))
    fate_raw["refreshes"] = tuple(build(f"{path_prefix}/fate/refreshes/{index}", FateRefreshRecord, **record)
        for index, record in enumerate(fate_raw["refreshes"]))
    fate_raw["burns"] = tuple(build(f"{path_prefix}/fate/burns/{index}", FateBurnRecord,
        **dict(record, kind=FateBurnKind(record["kind"]))) for index, record in enumerate(fate_raw["burns"]))
    fate_raw["resource_event_ids"] = tuple(fate_raw["resource_event_ids"])
    fate_raw['temporary_credits'] = tuple(build(f'{path_prefix}/fate/temporary_credits/{index}',
        FateTemporaryCredit, **dict(record,kind=FateTemporaryCreditKind(record['kind'])))
        for index,record in enumerate(fate_raw.get('temporary_credits',())))
    fate = build(path_prefix + "/fate", FateSessionState, **fate_raw)
    near_miss = (None if data["near_miss_policy"] is None else
        build(path_prefix + "/near_miss_policy", PcNearMissPolicy, **data["near_miss_policy"]))
    glorious = (None if data["glorious_policy"] is None else
        build(path_prefix + "/glorious_policy", PcGloriousPolicy,
            **dict(data["glorious_policy"],skills=tuple(Skill(value)
                for value in data["glorious_policy"]["skills"]))))
    help_policy = (None if data["help_policy"] is None else
        build(path_prefix + "/help_policy", PcHelpPolicy,
            **dict(data["help_policy"],target=PcHelpTarget(data["help_policy"]["target"]),
                skill=Skill(data["help_policy"]["skill"]))))
    ally_recover_policy = (None if data["ally_recover_policy"] is None else
        build(path_prefix + "/ally_recover_policy",PcAllyRecoverPolicy,**data["ally_recover_policy"]))
    backup_weapon_policy = (None if data["backup_weapon_policy"] is None else
        build(path_prefix + "/backup_weapon_policy", PcBackupWeaponPolicy,
            **dict(data["backup_weapon_policy"],
                weapon=PcMeleeWeapon(data["backup_weapon_policy"]["weapon"]),
                preferred_hand=PcWeaponHand(data["backup_weapon_policy"]["preferred_hand"]))))
    wizard = parse_wizard_profile(data.get('wizard'),path=path_prefix+'/wizard',error_type=error_type)
    return build(path_prefix, PcMeleeParticipant, data["actor_id"], pc, fate,
        PcMeleePolicy(data["policy"]), PcFatePolicy(data["fate_policy"]),
        PcRandomSidePolicy(data["random_side_policy"]), PcHeavyWoundPolicy(data["heavy_wound_policy"]),
        (None if data["initial_weapon_hand"] is None else PcTwoHandedGrip.BOTH
            if data["initial_weapon_hand"] == "both" else PcWeaponHand(data["initial_weapon_hand"])),
        tuple(data["target_priority"]),
        tuple(build(f"{path_prefix}/defeat_decisions/{index}", MinionDefeatDecision,
            **dict(record, disposition=NpcDefeatDisposition(record["disposition"])))
            for index, record in enumerate(data["defeat_decisions"])),
        near_miss_policy=near_miss,glorious_policy=glorious,help_policy=help_policy,
        aim_second_action_policy=aim_second_action_policy,
        wizard=wizard, armour_worn=data.get('armour_worn'),
        armour=None if 'armour' not in data else parse_armour_loadout(data['armour'],
            path_prefix=path_prefix+'/armour', error_type=error_type),
        rider_kind=None if data.get('rider_kind') is None else RiderKind(data['rider_kind']),
        agilulf_code_confirmed=data.get('agilulf_code_confirmed'),
        mount=None if data.get('mount') is None else CombatMount(data['mount']),
        combat_equipment=combat_equipment,
        talents=parse_acquired_talents(data.get('talents',[]),path=path_prefix+'/talents',error_type=error_type),
        oath_context=parse_oath_context(data.get('oath_context'),path=path_prefix+'/oath_context',error_type=error_type),
        faith=build_value(error_type,path_prefix+'/faith',parse_faith_battle_source,data.get('faith')),
        familiar=parse_familiar_source(data.get('familiar'),path_prefix=path_prefix+'/familiar',error_type=error_type),
        voice=parse_golden_voice(data.get('voice'),path=path_prefix+'/voice',error_type=error_type),
        groups=parse_groups(data.get('groups',[]),path=path_prefix+'/groups',error_type=error_type),
        scrutiny=parse_scrutiny(data.get('scrutiny'),path=path_prefix+'/scrutiny',error_type=error_type),
        perception=parse_perception(data.get('perception'),path=path_prefix+'/perception',error_type=error_type),
        talisman=parse_talisman(data.get('talisman'),path=path_prefix+'/talisman',error_type=error_type),
        enchanted_items=parse_enchanted_items(data.get('enchanted_items'),path=path_prefix+'/enchanted_items',error_type=error_type),
        talent_facts=None if data.get('talent_facts') is None else parse_talent_owner_facts(
            data['talent_facts'],path=path_prefix+'/talent_facts',error_type=error_type),
        consumables=tuple(build(f'{path_prefix}/consumables/{index}', ConsumableItem,
            **dict(item, kind=ConsumableKind(item['kind'])))
            for index,item in enumerate(data.get('consumables', []))),
        ally_recover_policy=ally_recover_policy,backup_weapon_policy=backup_weapon_policy,shield=shield,
        close_shooting_protection_skill=close_shooting_protection_skill)


def _parse_attack_effect(data, *, path_prefix, error_type):
    kind=data['kind']
    if type(kind) is not str:
        raise error_type(Code.INVALID_INPUT,'PC Melee attack effect kind must be an exact string',path=path_prefix+'/kind')
    raw=dict(data)
    del raw['kind']
    if kind=='prone_before_give_ground':
        if set(raw)!={'rule_id','affects_monstrosities'}:
            raise error_type(Code.INVALID_INPUT,'pre-Stagger Prone requires its closed complete source',path=path_prefix)
        return build_value(error_type,path_prefix,ProneBeforeGiveGroundSpec,**raw)
    if kind!='condition_on_hit':
        raise error_type(Code.INVALID_INPUT,'unsupported PC Melee attack effect kind',path=path_prefix+'/kind')
    raw['condition']=Condition(raw['condition'])
    raw['classification']=EffectClassification(raw['classification'])
    return build_value(error_type,path_prefix,ConditionOnHitSpec,**raw)


def _attack_effect_document(effect):
    if type(effect) is ProneBeforeGiveGroundSpec:
        return {'kind':'prone_before_give_ground','rule_id':effect.rule_id,
            'affects_monstrosities':effect.affects_monstrosities}
    if type(effect) is ConditionOnHitSpec:
        return {'kind':'condition_on_hit','condition':effect.condition.value,
            'rule_id':effect.rule_id,'classification':effect.classification.value}
    raise TypeError('unsupported PC Melee attack effect type')


def _parse_npc_attack(data, *, skill, path_prefix, error_type, shooting=False):
    if shooting:
        required = {'id','source_rule_id','skill','test_profile','damage','range_min',
            'range_max','hands','secondary_effects','ignores_armour'}
        if (set(data) != required or type(data['skill']) is not str or data['skill'] != 'shooting'
                or type(data['range_min']) is not str
                or type(data['ignores_armour']) is not bool):
            raise error_type(Code.INVALID_INPUT,'NPC ranged source requires its complete closed Shooting profile',path=path_prefix)
    elif any(name in data for name in ('range_min', 'ignores_armour')) or (
            'skill' in data and skill is Skill.MELEE):
        raise error_type(Code.INVALID_INPUT,'explicit Shooting fields belong only to a complete NPC ranged source',path=path_prefix)
    return build_value(error_type,path_prefix,NpcAttackProfile,
        data['id'],data['source_rule_id'],skill,
        InlineProfile(**data['test_profile']),None if data.get('gullet_impact',False) or data.get('giant_throw_impact',False) else DamageProfile(**data['damage']),
        RangedWeaponRange(data['range_min']) if shooting else RangedWeaponRange.CLOSE,RangedWeaponRange(data['range_max']),
        None if data['hands'] is None else RangedWeaponHands(data['hands']),
        ignores_armour=data['ignores_armour'] if shooting else False,gullet_impact=data.get('gullet_impact',False),giant_throw_impact=data.get('giant_throw_impact',False),
        secondary_effects=tuple(_parse_attack_effect(effect,
            path_prefix=f'{path_prefix}/secondary_effects/{index}',error_type=error_type)
            for index,effect in enumerate(data['secondary_effects'])))


def _npc_attack_document(attack):
    if attack.skill is Skill.BRAWN:
        document = {'id':attack.id,'source_rule_id':attack.source_rule_id,'skill':'brawn',
            'test_profile':asdict(attack.test_profile),'range_min':attack.range_min.value,
            'range_max':attack.range_max.value,'hands':None if attack.hands is None else attack.hands.value}
        if attack.condition_impact is not None:
            impact=attack.condition_impact
            document['impact']={'kind':'condition','condition':impact.condition.value,
                'rule_id':impact.rule_id,'classification':impact.classification.value}
        else:
            document.update(damage=asdict(attack.damage),secondary_effects=[
                _attack_effect_document(effect) for effect in attack.secondary_effects])
        return document
    if attack.skill is Skill.THROWING:
        return _throwing_attack_document(attack)
    document = {'id':attack.id,'source_rule_id':attack.source_rule_id,
        'test_profile':asdict(attack.test_profile),'damage':None if attack.gullet_impact or attack.giant_throw_impact else asdict(attack.damage),
        'range_max':attack.range_max.value,'hands':None if attack.hands is None else attack.hands.value,
        'secondary_effects':[_attack_effect_document(effect) for effect in attack.secondary_effects]}
    if attack.gullet_impact:document['gullet_impact']=True
    if attack.giant_throw_impact:document['giant_throw_impact']=True
    if attack.skill is Skill.SHOOTING:
        document.update(skill=attack.skill.value,range_min=attack.range_min.value,
            ignores_armour=attack.ignores_armour)
    return document


def _parse_net_attack(data, *, path_prefix, error_type):
    if set(data)!={'id','source_rule_id','skill','test_profile','range_min','range_max','hands','impact'}:
        raise error_type(Code.INVALID_INPUT,'Net requires its closed complete explicit profile',path=path_prefix)
    impact = data['impact']
    if set(impact)!={'kind','condition','rule_id','classification'} or impact['kind']!='condition':
        raise error_type(Code.INVALID_INPUT,'Net requires its complete primary Condition impact',path=path_prefix+'/impact')
    return build_value(error_type,path_prefix,NpcAttackProfile,
        data['id'],data['source_rule_id'],Skill(data['skill']),InlineProfile(**data['test_profile']),
        None,RangedWeaponRange(data['range_min']),RangedWeaponRange(data['range_max']),
        RangedWeaponHands(data['hands']),condition_impact=ConditionImpactSpec(
            Condition(impact['condition']),impact['rule_id'],EffectClassification(impact['classification'])))


def _net_attack_document(attack):
    impact = attack.condition_impact
    return {'id':attack.id,'source_rule_id':attack.source_rule_id,'skill':attack.skill.value,
        'test_profile':asdict(attack.test_profile),'range_min':attack.range_min.value,
        'range_max':attack.range_max.value,'hands':attack.hands.value,
        'impact':{'kind':'condition','condition':impact.condition.value,
            'rule_id':impact.rule_id,'classification':impact.classification.value}}


def _throwing_attack_document(attack):
    document = {'id':attack.id,'source_rule_id':attack.source_rule_id,'skill':'throwing',
        'test_profile':asdict(attack.test_profile),'range_min':attack.range_min.value,
        'range_max':attack.range_max.value,'hands':None if attack.hands is None else attack.hands.value}
    if attack.condition_impact is not None:
        document['impact']=dict(kind='condition',**_plain(asdict(attack.condition_impact)))
    elif attack.hazard_impact is not None:
        document['impact']=dict(kind='hazard',**_plain(asdict(attack.hazard_impact)))
    else:
        document.update(damage=asdict(attack.damage),secondary_effects=[
            _attack_effect_document(effect) for effect in attack.secondary_effects])
    return document


def _parse_throwing_attack(data, *, path_prefix, error_type):
    common={'id','source_rule_id','skill','test_profile','range_min','range_max','hands'}
    expected=common | ({'impact'} if 'impact' in data else {'damage','secondary_effects'})
    if set(data)!=expected or data['skill']!='throwing':
        raise error_type(Code.INVALID_INPUT,'Throwing requires its complete physical impact profile',path=path_prefix)
    condition=hazard=None
    if 'impact' in data:
        raw=data['impact']
        if raw.get('kind')=='condition' and set(raw)=={'kind','condition','rule_id','classification'}:
            condition=ConditionImpactSpec(Condition(raw['condition']),raw['rule_id'],EffectClassification(raw['classification']))
        elif (raw.get('kind')=='hazard' and set(raw)=={'kind','rating','avoidance_skill','rule_id','inflicts_wound',
                'failure_conditions','classification','repeated_condition_replacements'}
                and raw['repeated_condition_replacements']==[]):
            hazard=HazardImpactSpec(raw['rating'],Skill(raw['avoidance_skill']),raw['rule_id'],
                raw['inflicts_wound'],tuple(Condition(value) for value in raw['failure_conditions']),
                EffectClassification(raw['classification']))
        else:
            raise error_type(Code.INVALID_INPUT,'Throwing requires its complete Condition or Hazard source',path=path_prefix+'/impact')
    return build_value(error_type,path_prefix,NpcAttackProfile,data['id'],data['source_rule_id'],Skill.THROWING,
        InlineProfile(**data['test_profile']),None if 'impact' in data else DamageProfile(**data['damage']),
        RangedWeaponRange(data['range_min']),RangedWeaponRange(data['range_max']),
        None if data['hands'] is None else RangedWeaponHands(data['hands']),condition_impact=condition,hazard_impact=hazard,
        secondary_effects=tuple(_parse_attack_effect(effect,path_prefix=f'{path_prefix}/secondary_effects/{index}',
            error_type=error_type) for index,effect in enumerate(data.get('secondary_effects',()))))


def _parse_brawn_attack(data, *, path_prefix, error_type):
    common={'id','source_rule_id','skill','test_profile','range_min','range_max','hands'}
    expected=common | ({'impact'} if 'impact' in data else {'damage','secondary_effects'})
    if set(data)!=expected or data['skill']!='brawn':
        raise error_type(Code.INVALID_INPUT,'Brawn requires its complete physical or Unarmed profile',path=path_prefix)
    impact=None
    if 'impact' in data:
        raw=data['impact']
        if set(raw)!={'kind','condition','rule_id','classification'} or raw['kind']!='condition':
            raise error_type(Code.INVALID_INPUT,'Unarmed requires its complete primary Condition impact',path=path_prefix+'/impact')
        impact=ConditionImpactSpec(Condition(raw['condition']),raw['rule_id'],EffectClassification(raw['classification']))
    return build_value(error_type,path_prefix,NpcAttackProfile,data['id'],data['source_rule_id'],Skill.BRAWN,
        InlineProfile(**data['test_profile']),None if impact is not None else DamageProfile(**data['damage']),
        RangedWeaponRange(data['range_min']),RangedWeaponRange(data['range_max']),
        None if data['hands'] is None else RangedWeaponHands(data['hands']),condition_impact=impact,
        secondary_effects=tuple(_parse_attack_effect(effect,path_prefix=f'{path_prefix}/secondary_effects/{index}',
            error_type=error_type) for index,effect in enumerate(data.get('secondary_effects',()))))


def _parse_scenario(data, *, path_prefix, error_type):
    build = partial(build_value, error_type)
    party = tuple(_parse_participant(member, path_prefix=f"{path_prefix}/party/{index}", error_type=error_type)
                  for index, member in enumerate(data["party"]))
    enemies = []
    net_policies = []
    ranged_policies = []
    for index, enemy in enumerate(data["enemies"]):
        path = f"{path_prefix}/enemies/{index}"
        definition_raw = enemy["definition"]
        generated_source='generated_components' in definition_raw
        if generated_source:
            if 'attack' in definition_raw or not definition_raw.get('attacks'):
                raise error_type(Code.INVALID_INPUT,'generated NPC requires its complete attacks array',path=path+'/definition')
            raw_attacks=definition_raw['attacks']
        else:
            if 'attacks' in definition_raw:
                raise error_type(Code.INVALID_INPUT,'attacks array belongs only to generated equipment',path=path+'/definition/attacks')
            raw_attacks=(definition_raw['attack'],)
        attack_raw = raw_attacks[0]
        protection_raw = definition_raw["protection"]
        shooting = any(raw.get('skill') == 'shooting' for raw in raw_attacks)
        if ('ranged' in enemy) != shooting:
            raise error_type(Code.INVALID_INPUT,'ranged source is required exactly for NPC Shooting',path=path+'/ranged')
        if shooting:
            raw = enemy['ranged']
            if type(raw) is not dict or not set(_NPC_RANGED_FIELDS) <= raw.keys() or raw.keys()-set(_NPC_RANGED_FIELDS)-{'initial_weapon'}:
                raise error_type(Code.INVALID_INPUT,'NPC ranged requires its complete closed source facts',path=path+'/ranged')
            ranged_policies.append(build(path+'/ranged',PcNpcRangedPolicy,
                enemy['actor_id'],raw['has_blackpowder_lore'],
                raw['has_blackpowder_kit'],raw['ammunition_supply_confirmed'],
                None if raw['reload_hand_policy'] is None else PcNpcRangedReloadHandPolicy(raw['reload_hand_policy']),
                initial_weapon=None if raw.get('initial_weapon') is None else parse_weapon_item_source(
                    raw['initial_weapon'],path_prefix=path+'/ranged/initial_weapon',error_type=error_type)))
        attacks=tuple(_parse_brawn_attack(raw,path_prefix=path+f'/definition/attacks/{i}',error_type=error_type)
            if raw.get('skill')=='brawn' else _parse_throwing_attack(raw,path_prefix=path+f'/definition/attacks/{i}',error_type=error_type)
            if raw.get('skill')=='throwing' else _parse_npc_attack(raw,
                skill=Skill.SHOOTING if raw.get('skill')=='shooting' else Skill.MELEE,
                path_prefix=path+f'/definition/attacks/{i}' if generated_source else path+'/definition/attack',
                error_type=error_type,shooting=raw.get('skill')=='shooting') for i,raw in enumerate(raw_attacks))
        attack=attacks[0]
        has_trample = 'trample_attack' in definition_raw
        if has_trample != (definition_raw['id']=='pc-book-npc:great_stag'):
            raise error_type(Code.INVALID_INPUT,'trample_attack is required only for canonical Great Stag',
                path=path+'/definition/trample_attack')
        net_goblin = definition_raw['id']==NET_DEFINITION_ID
        if ('net_attack' in definition_raw)!=net_goblin or ('net_policy' in enemy)!=net_goblin:
            raise error_type(Code.INVALID_INPUT,'net_attack and net_policy are required only for canonical Net loadouts',path=path)
        has_armoured = 'armoured' in definition_raw['resilience']
        if (net_goblin and not has_armoured or definition_raw['id'].startswith('pc-book-npc:')
                and not net_goblin and has_armoured):
            raise error_type(Code.INVALID_INPUT,'canonical armoured metadata is required only for Net loadouts',
                path=path+'/definition/resilience')
        if has_armoured and type(definition_raw['resilience']['armoured']) is not bool:
            raise error_type(Code.INVALID_INPUT,'explicit armoured metadata must be an exact boolean',
                path=path+'/definition/resilience/armoured')
        if net_goblin:
            attacks = (*attacks,_parse_net_attack(definition_raw['net_attack'],
                path_prefix=path+'/definition/net_attack',error_type=error_type))
            raw_policy = enemy['net_policy']
            if set(raw_policy)!={'initial_count','mode'}:
                raise error_type(Code.INVALID_INPUT,'Net policy requires complete closed stock and mode',path=path+'/net_policy')
            net_policies.append(build(path+'/net_policy',PcNpcNetPolicy,enemy['actor_id'],
                raw_policy['initial_count'],PcNpcNetMode(raw_policy['mode'])))
        if has_trample:
            trample_raw = definition_raw['trample_attack']
            if set(trample_raw)!={'id','source_rule_id','skill','test_profile','damage','range_max','hands','secondary_effects'}:
                raise error_type(Code.INVALID_INPUT,'Trample requires its closed complete explicit profile',
                    path=path+'/definition/trample_attack')
            trample = _parse_npc_attack(trample_raw,skill=Skill(trample_raw['skill']),
                path_prefix=path+'/definition/trample_attack',error_type=error_type)
            attacks = (*attacks,trample)
        resilience = build(path + "/definition/resilience", ResilienceProfile, **definition_raw["resilience"])
        generated = None
        protection_profiles = (NpcProtectionProfile(protection_raw["source_rule_id"],
            Skill(protection_raw["skill"]), InlineProfile(**protection_raw["test_profile"])),)
        if 'generated_components' in definition_raw:
            raw = definition_raw['generated_components']
            generated = parse_generated_components(raw,
                path_prefix=path+'/definition/generated_components', error_type=error_type)
            if 'alternate_protection' in definition_raw:
                alternate = definition_raw['alternate_protection']
                protection_profiles += (NpcProtectionProfile(alternate['source_rule_id'],
                    Skill(alternate['skill']), InlineProfile(**alternate['test_profile'])),)
            if 'endurance_protection' in definition_raw:
                endurance=definition_raw['endurance_protection']
                protection_profiles += (NpcProtectionProfile(endurance['source_rule_id'],
                    Skill(endurance['skill']),InlineProfile(**endurance['test_profile'])),)
            if 'stealth_protection' in definition_raw:
                stealth=definition_raw['stealth_protection']
                protection_profiles += (NpcProtectionProfile(stealth['source_rule_id'],Skill(stealth['skill']),InlineProfile(**stealth['test_profile'])),)
        definition = build(path + "/definition", NpcDefinition,
            definition_raw["id"], definition_raw["source_rule_id"],
            TargetInjuryPolicy(definition_raw["injury_policy"]), definition_raw["wound_limit"],
            resilience, attacks, protection_profiles, generated_components=generated,
            monstrosity=parse_monstrosity(definition_raw.get('monstrosity'),path_prefix=path+'/definition/monstrosity',error_type=error_type),
            brute_wounds=parse_brute_wounds(definition_raw.get('brute_wounds'),path_prefix=path+'/definition/brute_wounds',error_type=error_type),
            support=parse_npc_support(definition_raw.get('support'),path_prefix=path+'/definition/support',error_type=error_type),
            swarm=parse_swarm(definition_raw.get('swarm'),path_prefix=path+'/definition/swarm',error_type=error_type),
            natural_combat=parse_natural_combat(definition_raw.get('natural_combat'),path_prefix=path+'/definition/natural_combat',error_type=error_type),
            talents=parse_acquired_talents(definition_raw.get('talents', []),
                path=path+'/definition/talents', error_type=error_type),
            groups=parse_groups(definition_raw.get('groups',[]),path=path+'/definition/groups',error_type=error_type),
            scrutiny=parse_scrutiny(definition_raw.get('scrutiny'),path=path+'/definition/scrutiny',error_type=error_type),
            perception=parse_perception(definition_raw.get('perception'),path=path+'/definition/perception',error_type=error_type),
            talent_facts=(None if definition_raw.get('talent_facts') is None else parse_talent_owner_facts(
                definition_raw['talent_facts'], path=path+'/definition/talent_facts', error_type=error_type)))
        from towr.domain.armour_models import armour_burden_sources
        from towr.domain.talent_vow_models import initial_vow_conditions
        initial_conditions=initial_vow_conditions(ConditionState(),definition.talents,definition)
        if generated is not None and armour_burden_sources(generated.armour,generated.strength):
            initial_conditions=initial_conditions.with_condition(Condition.BURDENED)
        from towr.domain.injury_models import CharacterInjuryState
        initial_injury=(CharacterInjuryState(conditions=initial_conditions)
            if definition.injury_policy is TargetInjuryPolicy.CHAMPION else
            ProfileInjuryState(0, definition.wound_limit,initial_conditions))
        if definition.swarm is not None:
            from towr.domain.swarm_models import initial_profile_swarm_state
            initial_injury=initial_profile_swarm_state(enemy["actor_id"],definition.swarm)
        state = build(path, NpcParticipantState, enemy["actor_id"], definition.id,
            CombatSide.OPPOSITION, initial_injury, tuple(profile.id for profile in attacks),
            resilience, generated.participant(enemy['actor_id']).state.wields_weapon
                if generated is not None else attack.hands is not None, enemy["holds_shield"],
            tool_inventory=initial_tool_inventory(enemy['actor_id'], () if generated is None else generated.tools))
        enemies.append(NpcParticipantSnapshot(definition, state))
    allies=parse_npc_allies(data.get('npc_allies',[]),path_prefix=path_prefix+'/npc_allies',error_type=error_type)
    from towr.domain.pc_npc_ranged_source_models import pc_npc_ranged_policy_for_generated
    ranged_policies.extend(pc_npc_ranged_policy_for_generated(ally.definition.generated_components,ally.state.actor_id)
        for ally in allies if ally.definition.generated_components.ranged is not None)
    scenario=build(path_prefix, PcMeleeScenario, data["id"], party,
        data["day_id"], tuple(enemies), build(path_prefix + "/facts", PcMeleeFacts, **data["facts"]),
        tuple(data["pc_activation_order"]), tuple(data["enemy_activation_order"]),
        tuple(data["enemy_target_priority"]), data["max_rounds"],
        None if data['npc_broken_exit_policy'] is None else build(path_prefix+'/npc_broken_exit_policy',
            PcAdjacentNpcExitPolicy,**data['npc_broken_exit_policy']),
        tuple(build(f'{path_prefix}/npc_help_policies/{index}',PcNpcHelpPolicy,**policy)
            for index,policy in enumerate(data['npc_help_policies'])),
        npc_extra_attack_actor_ids=tuple(data['npc_extra_attack_actor_ids']),
        npc_defeat_decisions=tuple(build(f'{path_prefix}/npc_defeat_decisions/{index}',
            MinionDefeatDecision,**dict(decision,disposition=NpcDefeatDisposition(decision['disposition'])))
            for index,decision in enumerate(data.get('npc_defeat_decisions',()))),
        monstrosity_reactions=tuple(parse_monstrosity_choice(row,path_prefix=path_prefix+'/monstrosity_reactions',error_type=error_type)
            for row in data.get('monstrosity_reactions',())),
        mounted_monster_targets=parse_mounted_monster_targets(data.get('mounted_monster_targets',()),path=path_prefix+'/mounted_monster_targets',error_type=error_type),
        npc_allies=allies,player_side_activation_order=(None if data.get('player_side_activation_order') is None
            else tuple(data['player_side_activation_order'])),
        short_range_opening=_parse_short_range_opening(data,path_prefix=path_prefix,error_type=error_type),
        battlefield=_parse_battlefield(data,path_prefix=path_prefix,error_type=error_type),
        music_acoustics=parse_music_acoustics(data.get('music_acoustics'),
            path=path_prefix+'/music_acoustics', error_type=error_type),
        surgery_risk=parse_surgery_risk(data.get('surgery_risk'),path=path_prefix+'/surgery_risk',error_type=error_type),
        single_combat_pairs=tuple(build(f'{path_prefix}/single_combat_pairs/{index}',
            PcSingleCombatPair,**pair) for index,pair in enumerate(data.get('single_combat_pairs',()))),
        blunderbuss_nearby=_parse_blunderbuss_nearby(data,path_prefix=path_prefix,error_type=error_type),
        npc_close_shooting_protection_policies=_parse_close_shooting_policies(data,
            path_prefix=path_prefix,error_type=error_type),
        npc_net_policies=tuple(net_policies),
        npc_ranged_policies=tuple(ranged_policies),
        npc_grudge_policies=tuple(build(f'{path_prefix}/npc_grudge_policies/{index}',PcNpcGrudgePolicy,**policy)
            for index,policy in enumerate(data['npc_grudge_policies'])),
        npc_blood_rage_actor_ids=tuple(data['npc_blood_rage_actor_ids']),
        npc_flagellant_policies=tuple(build(f'{path_prefix}/npc_flagellant_policies/{index}',
            PcFlagellantPolicy,policy['actor_id'],PcFeelNoPainPolicy(policy['feel_no_pain']),
            policy['recover_when_wounded']) for index,policy in enumerate(data['npc_flagellant_policies'])),
        npc_warped_form_policies=tuple(build(f'{path_prefix}/npc_warped_form_policies/{index}',
            PcWarpedFormPolicy,policy['actor_id'],tuple(policy['close_actor_ids']),
            tuple(build(f'{path_prefix}/npc_warped_form_policies/{index}/npc_defeat_decisions/{decision_index}',
                MinionDefeatDecision,**dict(decision,disposition=NpcDefeatDisposition(decision['disposition'])))
                for decision_index,decision in enumerate(policy['npc_defeat_decisions'])))
            for index,policy in enumerate(data['npc_warped_form_policies'])))
    if data.get('ongoing_spells'):
        from towr.adapters._ongoing_spell_json import parse_initial_ongoing_spells
        rows=parse_initial_ongoing_spells(data['ongoing_spells'],scenario,
            path=path_prefix+'/ongoing_spells',error_type=error_type)
        scenario=build(path_prefix,replace,scenario,ongoing_spells=rows)
    from towr.domain.pc_bilocation_models import validate_bound_initial_bodies
    build(path_prefix,validate_bound_initial_bodies,scenario)
    return scenario


def scenario_document(scenario: PcMeleeScenario) -> dict:
    validate_pc_melee_scenario_source(scenario)
    party = _plain([asdict(member) for member in scenario.party])
    for member, source in zip(party, scenario.party, strict=True):
        items=enchanted_items_document(source.enchanted_items)
        if items:member['enchanted_items']=items
        else:del member['enchanted_items']
        if source.talisman is None:
            del member['talisman']
        else:
            member['talisman']=talisman_document(source.talisman)
        if not source.fate.temporary_credits:
            del member['fate']['temporary_credits']
        else:
            member['fate']['temporary_credits'] = [dict(id=credit.id, session_id=credit.session_id,
                actor_id=credit.actor_id, kind=credit.kind.value) for credit in source.fate.temporary_credits]
        for record in member['fate']['spends']:
            if record['temporary_credit_id'] is None:
                del record['temporary_credit_id']
        if source.pc.tools:
            member['pc']['tools'] = tool_item_sources_document(source.pc.tools)
        else:
            del member['pc']['tools']
        for name in ('armour','rider_kind','agilulf_code_confirmed'):
            if member[name] is None:
                del member[name]
        for name in ('throwing','brawn','ballistic_skill','fellowship','leadership','charm','stealth',
                'initiative','awareness','willpower','medical'):
            if member['pc'][name] is None:
                del member['pc'][name]
        if member['mount'] is None:
            del member['mount']
        if member['combat_equipment'] is None:
            del member['combat_equipment']
        else:
            for item in member['combat_equipment']:
                if item['quantity'] == 1:
                    del item['quantity']
                if item['weapon'] != WeaponKind.SCARAB_KNIFE.value:
                    del item['initial_charges']
                if item['gm_fit_confirmed'] is None:
                    del item['gm_fit_confirmed']
        if not member['talents']:
            del member['talents']
        if member['talent_facts'] is None:
            del member['talent_facts']
        if source.groups:
            member['groups']=groups_document(source.groups)
        else:
            del member['groups']
        if source.familiar is None:
            del member['familiar']
        else:
            member['familiar']=familiar_source_document(source.familiar)
        if source.scrutiny is None:member.pop('scrutiny',None)
        else:member['scrutiny']=scrutiny_document(source.scrutiny)
        if source.perception is None:member.pop('perception',None)
        else:member['perception']=perception_document(source.perception)
        if source.voice is None:member.pop('voice',None)
        else:member['voice']=golden_voice_document(source.voice)
        if source.oath_context is None:
            del member['oath_context']
        else:
            member['oath_context']=oath_context_document(source.oath_context)
        if source.faith is None:
            del member['faith']
        else:
            member['faith']=faith_battle_source_document(source.faith)
        if member['armour_worn'] is None:
            del member['armour_worn']
        if member['wizard'] is None:
            del member['wizard']
        else:
            member['wizard'] = wizard_profile_document(source.wizard)
        if not member['consumables']:
            del member['consumables']
        if member['aim_second_action_policy'] is None:
            del member['aim_second_action_policy']
        if member['close_shooting_protection_skill'] is None:
            del member['close_shooting_protection_skill']
        if member['shield'] is None:
            del member['shield']
        if member['pc']['ranged'] is None:
            del member['pc']['ranged']
        else:
            for name in tuple(member['pc']['ranged']):
                if member['pc']['ranged'][name] is None:
                    del member['pc']['ranged'][name]
    enemies = []
    for enemy in scenario.enemies:
        definition = enemy.definition
        attack, protection = definition.attacks[0], definition.protection[0]
        enemies.append({"actor_id": enemy.state.actor_id, "holds_shield": enemy.state.holds_shield, "definition": {
            "id": definition.id, "source_rule_id": definition.source_rule_id,
            "injury_policy": definition.injury_policy.value, "wound_limit": definition.wound_limit,
            "resilience": resilience_document(definition.resilience),
            "attack": _npc_attack_document(attack),
            "protection": {"source_rule_id": protection.source_rule_id,
                "skill": protection.skill.value,"test_profile": asdict(protection.test_profile)}}})
        if definition.brute_wounds is not None:
            enemies[-1]['definition']['brute_wounds']=_plain(asdict(definition.brute_wounds))
        if definition.support is not None:
            enemies[-1]['definition']['support']=_plain(asdict(definition.support))
        if definition.swarm is not None:
            enemies[-1]['definition']['swarm']=_plain(asdict(definition.swarm))
        if definition.natural_combat is not None:
            enemies[-1]['definition']['natural_combat']=_plain(asdict(definition.natural_combat))
        if definition.monstrosity is not None:
            enemies[-1]['definition']['monstrosity']=_plain(asdict(definition.monstrosity))
        owned_talents = acquired_talents_document(definition.talents)
        if owned_talents:
            enemies[-1]['definition']['talents'] = owned_talents
        if definition.groups:
            enemies[-1]['definition']['groups']=groups_document(definition.groups)
        if definition.scrutiny is not None:enemies[-1]['definition']['scrutiny']=scrutiny_document(definition.scrutiny)
        if definition.perception is not None:enemies[-1]['definition']['perception']=perception_document(definition.perception)
        if definition.talent_facts is not None:
            enemies[-1]['definition']['talent_facts'] = talent_owner_facts_document(definition.talent_facts)
        if definition.generated_components is not None:
            del enemies[-1]['definition']['attack']
            enemies[-1]['definition']['attacks']=[_npc_attack_document(profile) for profile in definition.attacks]
            enemies[-1]['definition']['generated_components'] = generated_components_document(definition.generated_components)
            if len(definition.protection)>1:
                alternate = definition.protection[1]
                enemies[-1]['definition']['alternate_protection'] = {
                    'source_rule_id':alternate.source_rule_id,'skill':alternate.skill.value,
                    'test_profile':asdict(alternate.test_profile)}
            endurance=next((row for row in definition.protection if row.skill is Skill.ENDURANCE),None)
            if endurance is not None:
                enemies[-1]['definition']['endurance_protection']={
                    'source_rule_id':endurance.source_rule_id,'skill':endurance.skill.value,
                    'test_profile':asdict(endurance.test_profile)}
            stealth=next((row for row in definition.protection if row.skill is Skill.STEALTH),None)
            if stealth is not None:
                enemies[-1]['definition']['stealth_protection']={'source_rule_id':stealth.source_rule_id,'skill':stealth.skill.value,'test_profile':asdict(stealth.test_profile)}
        if definition.id==NET_DEFINITION_ID:
            enemies[-1]['definition']['net_attack'] = _net_attack_document(definition.attacks[1])
            policy = next(policy for policy in scenario.npc_net_policies if policy.actor_id==enemy.state.actor_id)
            enemies[-1]['net_policy'] = {'initial_count':policy.initial_count,'mode':policy.mode.value}
        if any(profile.skill is Skill.SHOOTING for profile in definition.attacks):
            policy = next(policy for policy in scenario.npc_ranged_policies if policy.actor_id==enemy.state.actor_id)
            enemies[-1]['ranged'] = _plain({name:getattr(policy,name) for name in _NPC_RANGED_FIELDS})
            if policy.initial_weapon is not None:
                enemies[-1]['ranged']['initial_weapon']=weapon_item_source_document(policy.initial_weapon)
        elif definition.generated_components is None and len(definition.attacks)==2 and definition.id!=NET_DEFINITION_ID:
            trample = definition.attacks[1]
            document = _npc_attack_document(trample)
            document.pop('range_min')
            enemies[-1]['definition']['trample_attack'] = document
    document = {"id": scenario.id, "party": party,
        "day_id": scenario.day_id, "enemies": enemies,
        "facts": facts_document(scenario.facts),
        "pc_activation_order": list(scenario.pc_activation_order),
        "enemy_activation_order": list(scenario.enemy_activation_order),
        "enemy_target_priority": list(scenario.enemy_target_priority),
        "max_rounds": scenario.max_rounds,
        "npc_help_policies": [asdict(policy) for policy in scenario.npc_help_policies],
        "npc_extra_attack_actor_ids": list(scenario.npc_extra_attack_actor_ids),
        "npc_grudge_policies": [asdict(policy) for policy in scenario.npc_grudge_policies],
        "npc_blood_rage_actor_ids": list(scenario.npc_blood_rage_actor_ids),
        "npc_flagellant_policies": _plain([asdict(policy) for policy in scenario.npc_flagellant_policies]),
        "npc_warped_form_policies": _plain([asdict(policy) for policy in scenario.npc_warped_form_policies]),
        "npc_broken_exit_policy": None if scenario.npc_broken_exit_policy is None else asdict(scenario.npc_broken_exit_policy)}
    if scenario.monstrosity_reactions:
        from towr.adapters._enchanted_item_json import _source_document
        document['monstrosity_reactions']=[_source_document(asdict(row)) for row in scenario.monstrosity_reactions]
    if scenario.mounted_monster_targets:
        document['mounted_monster_targets']=[asdict(row) for row in scenario.mounted_monster_targets]
    if scenario.npc_defeat_decisions:
        document['npc_defeat_decisions']=_plain([asdict(decision) for decision in scenario.npc_defeat_decisions])
    if scenario.ongoing_spells:
        from towr.adapters._ongoing_spell_json import initial_ongoing_spells_document
        document['ongoing_spells']=initial_ongoing_spells_document(scenario.ongoing_spells)
    if scenario.npc_allies:
        document['npc_allies']=npc_allies_document(scenario.npc_allies)
    if scenario.player_side_activation_order is not None:
        document['player_side_activation_order']=list(scenario.player_side_activation_order)
    if scenario.npc_close_shooting_protection_policies is not None:
        document['npc_close_shooting_protection_policies'] = _plain([
            asdict(policy) for policy in scenario.npc_close_shooting_protection_policies])
    if scenario.single_combat_pairs:
        document['single_combat_pairs']=[asdict(pair) for pair in scenario.single_combat_pairs]
    if scenario.short_range_opening is not None:
        document['short_range_opening'] = asdict(scenario.short_range_opening)
    if scenario.battlefield is not None:
        document['battlefield'] = _plain(asdict(scenario.battlefield))
        _theft_scene_document(document['battlefield'])
        retreat=document['battlefield'].get('group_retreat')
        if retreat is not None:
            from towr.adapters._enchanted_item_json import _source_document
            retreat['arrival_pursuers']=[_source_document(row) for row in retreat['arrival_pursuers']]
            for choice in retreat['escape_choices']:
                if choice['opponent_arrival'] is not None:
                    choice['opponent_arrival']=_source_document(choice['opponent_arrival'])
        ambushing_side = document['battlefield'].pop('ambushing_side')
        if ambushing_side is not None:
            document['battlefield']['ambush'] = ambushing_side
        for key in ('physical_obstacles', 'monster_breaths', 'wyvern_stench_drops', 'short_size_passages', 'short_size_hiding', 'distract_opportunities', 'noble_service_links', 'cooler_heads_uses', 'beasts_and_monsters', 'chariot_crossings', 'social_encounters', 'quick_changes', 'investigation_opportunities'):
            if not document['battlefield'][key]:
                del document['battlefield'][key]
        for row in document['battlefield'].get('social_encounters',()):
            for name in ('status','status_response','longbeard_response','voucher_id','revealed_bloodline_id',
                    'bloodline_response','quick_change_id','knows_actor_well'):
                if row[name] is None:
                    del row[name]
        for row in document['battlefield'].get('investigation_opportunities',()):
            for name in ('skill','gm_confirmation_id','obstacle_confirmation_id','wilderness_purpose'):
                if name in row and row[name] is None:
                    del row[name]
        for opportunity in document['battlefield'].get('distract_opportunities',()):
            if 'audience' in opportunity:
                continue
            for name in ('target_id','target_source'):
                if opportunity[name] is None:
                    del opportunity[name]
            if 'target_source' in opportunity:
                opportunity['target_source'] = {key: value for key,value in opportunity['target_source'].items()
                    if value is not None}
        for key, _ in ARCANE_SCENE_FIELDS:
            del document['battlefield'][key]
        del document['battlefield']['miscast_hazard']
        del document['battlefield']['daemon_rifts']
        del document['battlefield']['whistleblower_calls']
        if scenario.battlefield.whistleblower_calls:
            document['battlefield']['whistleblower_calls']=[_whistleblower_document(row) for row in scenario.battlefield.whistleblower_calls]
        del document['battlefield']['fascinating_rifts']
        document['battlefield'].update(_plain(arcane_scene_document(scenario.battlefield)))
        if scenario.battlefield.pit_death_after_rounds is None:
            del document['battlefield']['pit_death_after_rounds']
        for key in ('mixing_winds', 'casting_abandonments'):
            for row in document['battlefield'][key]:
                if row['body'] is None:
                    del row['body']
        for key in ('casting_help', 'mixing_winds', 'casting_abandonments', 'medical_help', 'surgery_attempts', 'reload_help', 'aim_help', 'distract_help',
                'scrutiny_help', 'insight_help', 'perception_help', 'spite_bargain_help', 'hold_line_help',
                'arcane_observation_help', 'move_quietly_help', 'control_help', 'action_help'):
            if not document['battlefield'][key]:
                del document['battlefield'][key]
        del document['battlefield']['aftermath']
        if scenario.battlefield.aftermath:
            document['battlefield']['aftermath'] = _plain(aftermath_document(scenario.battlefield.aftermath))
        if scenario.battlefield.water is None:
            del document['battlefield']['water']
        else:
            document['battlefield']['water']=water_scene_document(scenario.battlefield.water)
        if scenario.battlefield.platter_of_peace is not None:
            document['battlefield']['platter_of_peace']=platter_document(scenario.battlefield.platter_of_peace)
        else:document['battlefield'].pop('platter_of_peace',None)
        if scenario.battlefield.toxin_exposures:
            document['battlefield']['toxin_exposures']=toxin_exposures_document(scenario.battlefield.toxin_exposures)
        else:document['battlefield'].pop('toxin_exposures',None)
        if scenario.battlefield.faith_context is None:
            del document['battlefield']['faith_context']
        else:
            document['battlefield']['faith_context']=faith_scene_context_document(scenario.battlefield.faith_context)
    if scenario.music_acoustics is not None:
        document['music_acoustics'] = _plain(asdict(scenario.music_acoustics))
    if scenario.surgery_risk is not None:
        document['surgery_risk'] = _plain(asdict(scenario.surgery_risk))
    if scenario.blunderbuss_nearby is not None:
        document['blunderbuss_nearby'] = {
            'initial_npc_clustered_confirmed':scenario.blunderbuss_nearby.initial_npc_clustered_confirmed,
            'target_priority':list(scenario.blunderbuss_nearby.target_priority)}
    return document
