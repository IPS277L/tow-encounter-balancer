"""Individual character files reuse the current dynamic JSON source fragments."""
from functools import lru_cache
from towr.adapters._oath_json import parse_oath_context
from towr.domain.oath_context_models import validate_oath_context

from towr.adapters._json_common import read_request, build_value
from towr.adapters.dynamic_encounter_json import DynamicEncounterInputError, _party_talent_facts, _validator
from towr.adapters._talent_json import parse_acquired_talents
from towr.adapters._tool_json import parse_tool_item_sources
from towr.adapters._talisman_json import parse_talisman
from towr.adapters._enchanted_item_json import parse_enchanted_items, parse_consumables
from towr.adapters.ranged_json_errors import RangedInputErrorCode as Code
from towr.adapters._pc_melee_scenario_json import parse_generated_components
from towr.domain.tool_inventory_models import initial_tool_inventory
from towr.domain.weapon_inventory_models import WeaponGrip


@lru_cache(maxsize=2)
def _character_validator(kind):
    fragment = {'player': 'party_member', 'npc': 'candidate/properties/npcs/items'}
    if kind not in fragment:
        raise ValueError('unknown character kind')
    return _validator('request').evolve(schema={
        '$ref': 'urn:towr:dynamic-encounter:common:1#/$defs/' + fragment[kind]})


def parse_character_file(text: str | bytes, kind: str) -> dict:
    """Validate a draft, without compiling a loadout or starting a simulation."""
    validator = _character_validator(kind)
    if isinstance(text, bytes):
        text = text.removeprefix(b'\xef\xbb\xbf')
    elif isinstance(text, str):
        text = text.removeprefix('\ufeff')
    document = read_request(text, DynamicEncounterInputError,
        lambda value, _kind: validator.validate(value))
    if kind == 'player':
        from towr.domain.pc_mount_models import BARDING_MOUNTS
        equipment = document['equipment']
        if document.get('mount') not in BARDING_MOUNTS and any(
                row['kind']=='barding' and row['location']=='worn' for row in equipment['armour']):
            raise DynamicEncounterInputError(Code.INVALID_INPUT,
                'Конская броня (Barding) требует лошадь (Horse), демигрифа (Demigryph) или пегаса (Pegasus).',
                path='/equipment/armour')
        enchanted=parse_enchanted_items(equipment.get('enchanted_items'),path='/equipment/enchanted_items',error_type=DynamicEncounterInputError)
        if enchanted.hail_arrows or enchanted.flying_carpet:
            from towr.domain.enchanted_item_models import validate_enchanted_equipment
            from towr.domain.weapon_catalog import WeaponKind
            from towr.domain.weapon_inventory_models import WeaponItemSource,WeaponItemLocation
            # The draft checks named bow ownership independently of active hands.
            bows=tuple(WeaponItemSource(row['id'],WeaponKind(row['weapon']),WeaponItemLocation.CARRIED,None)
                for row in equipment['weapons'] if row['weapon'] in ('warbow','longbow','dragon_bow','shortbow'))
            build_value(DynamicEncounterInputError,'/equipment/enchanted_items',validate_enchanted_equipment,
                enchanted,bows,mount=document.get('mount'),barding=any(
                    row['kind']=='barding' and row['location']!='carried' for row in equipment['armour']))
        parse_consumables(document['consumables'],path='/consumables',error_type=DynamicEncounterInputError)
        parse_talisman(equipment.get('talisman'),path='/equipment/talisman',
            error_type=DynamicEncounterInputError)
        tools = parse_tool_item_sources(equipment.get('tools', []),
            path_prefix='/equipment/tools', error_type=DynamicEncounterInputError)
        ids = [item['id'] for item in (*equipment['weapons'], *equipment['armour'],
            *document['consumables'], *equipment.get('tools', []))]
        if len(ids) != len(set(ids)):
            raise DynamicEncounterInputError(Code.INVALID_INPUT,
                'IDs предметов персонажа должны быть уникальны.', path='/equipment')
        tool_hands = initial_tool_inventory(document['actor_id'], tools).occupied_hands
        hands = {'left_hand': (WeaponGrip.LEFT,), 'right_hand': (WeaponGrip.RIGHT,),
            'both_hands': (WeaponGrip.LEFT, WeaponGrip.RIGHT)}
        occupied = {hand for item in (*equipment['weapons'], *equipment['armour'])
            for hand in hands.get(item['location'], ())}
        if any(hand in occupied for hand in tool_hands):
            raise DynamicEncounterInputError(Code.INVALID_INPUT,
                'Tools, weapons and Shield cannot share an occupied hand.', path='/equipment/tools')
        talents=parse_acquired_talents(document['talents'],path='/talents',error_type=DynamicEncounterInputError)
        if 'magic' in document:
            from towr.adapters._pc_melee_scenario_json import parse_wizard_profile
            from towr.domain.arcane_item_models import validate_arcane_inventory
            from towr.domain.weapon_catalog import WeaponKind
            from towr.domain.weapon_inventory_models import WeaponItemSource, WeaponItemLocation
            wizard=parse_wizard_profile(document['magic'],path='/magic',error_type=DynamicEncounterInputError)
            if wizard is not None and (wizard.arcane_items.book_of_ashur is not None or wizard.arcane_items.staff_of_power is not None):
                # Character draft validation uses the declared sources only.
                weapons=tuple(WeaponItemSource(row['id'],WeaponKind.STAFF,WeaponItemLocation.CARRIED,None)
                    for row in equipment['weapons'] if row['weapon']=='staff' and row.get('quantity',1)==1)
                build_value(DynamicEncounterInputError,'/magic/arcane_items',validate_arcane_inventory,wizard,tools,weapons)

        context=parse_oath_context(document.get('oath_context'),path='/oath_context',error_type=DynamicEncounterInputError)
        build_value(DynamicEncounterInputError,'/oath_context',validate_oath_context,talents,context)
        facts=_party_talent_facts(document, '')
        from towr.domain.enchanted_item_models import validate_silver_horn_owner
        build_value(DynamicEncounterInputError,'/equipment/enchanted_items',validate_silver_horn_owner,
            enchanted,facts,document['characteristics'].get('fellowship'),document['skills'].get('leadership'))
        from towr.adapters._golden_voice_json import parse_golden_voice
        from towr.domain.golden_voice_models import validate_golden_voice_source
        from towr.adapters._hatred_json import parse_groups
        from towr.adapters._scrutiny_json import parse_scrutiny
        from towr.domain.scrutiny_models import validate_scrutiny_source
        parse_groups(document.get('groups',[]),path='/groups',error_type=DynamicEncounterInputError)
        scrutiny=parse_scrutiny(document.get('scrutiny'),path='/scrutiny',error_type=DynamicEncounterInputError)
        build_value(DynamicEncounterInputError,'/scrutiny',validate_scrutiny_source,talents,facts,scrutiny)
        from towr.adapters._perception_json import parse_perception
        from towr.domain.perception_models import validate_perception_source
        perception=parse_perception(document.get('perception'),path='/perception',error_type=DynamicEncounterInputError)
        build_value(DynamicEncounterInputError,'/perception',validate_perception_source,talents,facts,perception)
        voice=parse_golden_voice(document.get('voice'),path='/voice',error_type=DynamicEncounterInputError)
        build_value(DynamicEncounterInputError,'/voice',validate_golden_voice_source,talents,facts,voice)
    else:
        try:
            parse_generated_components(document, path_prefix='/', error_type=DynamicEncounterInputError)
        except DynamicEncounterInputError:
            raise
        except (ValueError, TypeError) as error:
            raise DynamicEncounterInputError(Code.INVALID_INPUT, str(error), path='/') from error
    return document
