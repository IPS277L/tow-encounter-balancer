"""Native, source-bound ongoing effects and paid Dispeller continuations.

PG1.4 VIII163 Oaken Shield is the first executable ongoing-effect dependency.
Initial spells are explicit GM facts, never fabricated pre-combat action rolls.
"""
from __future__ import annotations
from dataclasses import dataclass,replace,field
from typing import TYPE_CHECKING

from towr.domain.pc_bilocation_models import PcInitialSpellBody
from towr.domain.magic_models import IdentifiedSpellTarget, SpellDuration, SpellTargetKind
from towr.domain.pc_magic_source_models import ENVIRONMENT_SPELLS, NECROMANCY_ITEMS, OAKEN_SHIELD, PcSpellId, pc_spell_definition
from towr.domain.ongoing_spell_models import (OngoingSpellInstance,OngoingSpellStatus,
    OngoingSpellLifetimeSnapshot,OngoingDispelRequest,OngoingDispelResult,DISPELLER_RULE_ID)
from towr.domain.magic_willpower_models import (MagicWillpowerTestRequest,MagicWillpowerTestResult,
    MagicWillpowerPurpose,guarded_magic_willpower_test)
from towr.domain.magic_models import MiscastPreparationResult,MiscastPoolResolutionResult
from towr.domain.action_execution_models import SkippedCastingTestAfterActionResult
from towr.domain.turn_models import CombatRoundState,CombatActionKind,ImproviseKind
from towr.domain.test_models import Skill

if TYPE_CHECKING:
    from towr.domain.pc_bound_object_source import PcBoundWeaponSeed
    from towr.domain.pc_melee_result_models import PcFateDecline
    from towr.domain.fate_models import FateGloriousSpendResult

INITIAL_SINGLE_ZONE_SPELLS = (
    PcSpellId.THE_DWELLERS_BELOW, PcSpellId.SHIMMERING_BEAST, PcSpellId.SUMMON_EARTH_SPIRIT,
)

INITIAL_PHYSICAL_TARGET_SPELLS = (*NECROMANCY_ITEMS, PcSpellId.RAISE_THE_DEAD, PcSpellId.SPECTRAL_STEED)


def active_hammerhand_effect(state, actor_id):
    from towr.domain.pc_ongoing_lifetime_models import active_hammerhand_effect as active
    return active(state, actor_id)


def _initial_spell_id(definition):
    if definition.rule_id == pc_spell_definition(PcSpellId.SHIMMERING_BEAST).rule_id:
        from towr.domain.pc_spatial_illusion_models import ShimmeringBeastSize, shimmering_beast_definition
        if any(definition == shimmering_beast_definition(size) for size in ShimmeringBeastSize):
            return PcSpellId.SHIMMERING_BEAST
    for spell in (PcSpellId.OAKEN_SHIELD, PcSpellId.HAMMERHAND, PcSpellId.GLITTERING_ROBE,
            PcSpellId.FLEETFOOT, PcSpellId.RALLY, PcSpellId.FIERY_AEGIS, PcSpellId.VANHELS_DANSE_MACABRE,
            PcSpellId.FLAMING_SWORD, PcSpellId.IGNITE_MISSILES, PcSpellId.COLUMN_OF_CRYSTAL,
            PcSpellId.THE_DWELLERS_BELOW, PcSpellId.SUMMON_EARTH_SPIRIT, PcSpellId.FACE_OF_DEATH, PcSpellId.GLAMOUR,
            PcSpellId.FRIENDLY_FACE, PcSpellId.FOOLS_GOLD, PcSpellId.BILOCATION, PcSpellId.MORRS_APPARITION,
            *INITIAL_PHYSICAL_TARGET_SPELLS, *ENVIRONMENT_SPELLS):
        if definition == pc_spell_definition(spell):
            return spell
    raise ValueError('initial spell requires a supported canonical definition')


def validate_initial_spell_facts(definition, caster_id, targets, potency, remaining_turns, cast_zone_id,
        weapon_source_item_id=None, ammunition_batch_id=None, target_zone_ids=(),
        target_item_ids=(), remaining_days=None):
    spell = _initial_spell_id(definition)
    for identifier, required, label in (
            (weapon_source_item_id, spell is PcSpellId.FLAMING_SWORD, 'weapon_source_item_id'),
            (ammunition_batch_id, spell is PcSpellId.IGNITE_MISSILES, 'ammunition_batch_id')):
        if required and (type(identifier) is not str or not identifier.strip()):
            raise ValueError(f'initial {spell.value} requires its actual {label}')
        if not required and identifier is not None:
            raise ValueError(f'{label} does not apply to initial {spell.value}')
    if type(target_item_ids) is not tuple or any(type(item) is not str or not item.strip() for item in target_item_ids):
        raise TypeError('initial spell items require immutable distinct identifiers')
    if spell in INITIAL_PHYSICAL_TARGET_SPELLS:
        quota = 1 if spell is PcSpellId.INVIGORATING_VITAE else potency
        if targets or not 1 <= len(target_item_ids) <= quota or len(set(target_item_ids)) != len(target_item_ids):
            raise ValueError('initial spell needs distinct physical targets within its quota and no actor recipients')
    elif target_item_ids:
        raise ValueError('target_item_ids require a supported initial physical-target spell')
    if definition.duration is SpellDuration.POTENCY_DAYS:
        if type(remaining_days) is not int or not 1 <= remaining_days <= potency or remaining_turns is not None:
            raise ValueError('remaining_days must be between 1 and the original Potency')
    elif remaining_days is not None:
        raise ValueError('remaining_days requires a Potency Days spell')
    if spell is PcSpellId.FOOLS_GOLD:
        if targets:
            raise ValueError("initial Fool's Gold targets a scene object, without actor recipients")
    elif definition.target_kind is SpellTargetKind.OBJECT and spell not in INITIAL_PHYSICAL_TARGET_SPELLS and len(targets) != 1:
        raise ValueError('initial item spell requires one actual recipient')
    if type(target_zone_ids) is not tuple or any(type(zone) is not str or not zone.strip() for zone in target_zone_ids):
        raise TypeError('initial spell zones require immutable distinct identifiers')
    if spell in ENVIRONMENT_SPELLS:
        limit = 1 if spell is PcSpellId.CREATE_SPRING else potency
        if not 1 <= len(target_zone_ids) <= limit or len(set(target_zone_ids)) != len(target_zone_ids):
            raise ValueError('initial environment spell requires distinct target zones within its quota')
        if targets or cast_zone_id is not None or remaining_turns is not None:
            raise ValueError('initial environment spell uses target_zone_ids and the scene calendar')
        return
    if target_zone_ids:
        raise ValueError('target_zone_ids apply only to initial environment spells')
    if definition.target_kind is SpellTargetKind.ZONE:
        if type(cast_zone_id) is not str or not cast_zone_id.strip():
            raise ValueError(f'initial {spell.value} needs its GM-confirmed cast_zone_id')
        if spell in INITIAL_SINGLE_ZONE_SPELLS:
            if targets:
                raise ValueError(f'initial {spell.value} targets a ground Zone with no declared recipients')
        elif not 1 <= len(targets) <= potency:
            raise ValueError('initial Fleetfoot or Rally affects one to Potency recipients in its cast zone')
    elif cast_zone_id is not None:
        raise ValueError('cast_zone_id is only valid for an initial Zone spell')
    if spell is PcSpellId.OAKEN_SHIELD:
        if caster_id not in targets or len(targets) > potency + 1:
            raise ValueError('Oaken Shield affects its caster and at most Potency allies')
    if spell in (PcSpellId.FIERY_AEGIS,PcSpellId.GLAMOUR,PcSpellId.FRIENDLY_FACE,PcSpellId.MORRS_APPARITION) and len(targets) != 1:
        raise ValueError(f'initial {spell.value} requires exactly one recipient')
    if spell is PcSpellId.VANHELS_DANSE_MACABRE and not 1 <= len(targets) <= potency:
        raise ValueError('initial Vanhel’s Danse Macabre affects one to Potency Skeletons or Zombies')
    if spell in (PcSpellId.HAMMERHAND,PcSpellId.GLITTERING_ROBE,PcSpellId.COLUMN_OF_CRYSTAL,
            PcSpellId.FACE_OF_DEATH,PcSpellId.BILOCATION) and targets != (caster_id,):
        raise ValueError(f'initial {spell.value} must target its caster')
    if definition.duration in (SpellDuration.BATTLE, SpellDuration.PERMANENT, SpellDuration.POTENCY_DAYS, SpellDuration.OTHER):
        if remaining_turns is not None:
            raise ValueError(f'{definition.duration.value} duration does not take remaining_turns')
        return
    if type(remaining_turns) is not int or not 1 <= remaining_turns <= potency:
        raise ValueError('remaining_turns must be between 1 and the original Potency')


def validate_initial_spell_recipients(definition, scene, targets, caster_side_actors, roster):
    spell = _initial_spell_id(definition)
    if not set(targets) <= set(roster):
        raise ValueError('initial spell recipients must belong to the actual roster')
    if (definition.target_kind not in (SpellTargetKind.CREATURE,SpellTargetKind.OBJECT)
            and not set(targets) <= set(caster_side_actors)):
        raise ValueError('initial spell requires allied recipients')
    if spell is PcSpellId.VANHELS_DANSE_MACABRE:
        from towr.domain.pc_necromancy_models import scene_undead_creature
        if any((fact := scene_undead_creature(scene, target)) is None or fact.form is None for target in targets):
            raise ValueError('initial Vanhel’s Danse Macabre needs a confirmed Skeleton or Zombie for each recipient')


def validate_initial_social_illusion(spell, scene, caster_id, recipients, seen=None):
    from towr.domain.pc_social_illusion_models import (
        FACE, GOLD, SOCIAL_ILLUSIONS, confirmed_skeleton, social_illusion_declaration,
    )

    if spell not in SOCIAL_ILLUSIONS:
        return None
    fact = social_illusion_declaration(scene, spell, caster_id)
    if fact is None or spell is not GOLD and (fact.target_id,) != recipients:
        raise ValueError(f'initial {spell.value} requires its matching scene declaration')
    if spell is FACE and confirmed_skeleton(scene, fact.target_id):
        raise ValueError('initial Friendly Face cannot affect an immune Skeleton')
    if seen is not None:
        key = (spell, caster_id)
        if key in seen:
            raise ValueError(f'initial {spell.value} allows one active instance per declared caster')
        seen.add(key)
    return fact


def initial_shimmering_beast_definition(scene, arena_id, caster_id, zone_id):
    from towr.domain.pc_spatial_illusion_models import shimmering_beast_declaration, shimmering_beast_definition

    fact = shimmering_beast_declaration(scene, caster_id)
    if fact is None or zone_id != f'{arena_id}:zone:{fact.zone}':
        raise ValueError('initial Shimmering Beast requires its declared caster and ground Zone')
    return shimmering_beast_definition(fact.size)


@dataclass(frozen=True,slots=True)
class PcInitialOngoingSpell:
    instance: OngoingSpellInstance
    gm_confirmation_id: str
    accessible_actor_ids: tuple[str,...]
    bound_object: PcBoundWeaponSeed | None = field(default=None,kw_only=True)
    remaining_turns: int | None = field(default=None, kw_only=True)
    remaining_days: int | None = field(default=None, kw_only=True)
    item_recipient_id: str | None = field(default=None, kw_only=True)
    weapon_source_item_id: str | None = field(default=None, kw_only=True)
    ammunition_batch_id: str | None = field(default=None, kw_only=True)
    recipient_bodies: tuple[PcInitialSpellBody, ...] = field(default=(), kw_only=True)
    ring_cast: bool = field(default=False,kw_only=True)

    @property
    def spell_id(self):
        return _initial_spell_id(self.instance.preflight.definition)

    @property
    def creation_history_index(self) -> int:
        return -1

    @property
    def recipient_ids(self):
        if self.item_recipient_id is not None:
            return (self.item_recipient_id,)
        if self.spell_id in (*INITIAL_SINGLE_ZONE_SPELLS,PcSpellId.FOOLS_GOLD,*INITIAL_PHYSICAL_TARGET_SPELLS,*ENVIRONMENT_SPELLS):
            return ()
        return tuple(target.target_id for target in self.instance.preflight.affected_targets)

    @property
    def environment_zone_ids(self):
        if self.spell_id not in ENVIRONMENT_SPELLS:
            return ()
        return tuple(target.target_id for target in self.instance.preflight.affected_targets)

    @property
    def target_item_ids(self):
        if self.spell_id not in INITIAL_PHYSICAL_TARGET_SPELLS:
            return ()
        return tuple(target.target_id for target in self.instance.preflight.affected_targets)

    def __post_init__(self):
        if type(self.instance) is not OngoingSpellInstance: raise TypeError('initial spell requires its full canonical instance')
        replace(self.instance)
        if type(self.gm_confirmation_id) is not str or not self.gm_confirmation_id.strip():
            raise TypeError('previously cast spell needs its actual GM confirmation')
        if (type(self.accessible_actor_ids) is not tuple or
                any(type(actor) is not str or not actor.strip() for actor in self.accessible_actor_ids)
                or len(set(self.accessible_actor_ids))!=len(self.accessible_actor_ids)):
            raise TypeError('dispel access needs distinct actual actor IDs')
        preflight=self.instance.preflight
        spell = self.spell_id
        from towr.domain.pc_initial_spell_models import validate_initial_spell_bodies
        validate_initial_spell_bodies(spell,self.recipient_ids,self.recipient_bodies)
        if type(self.ring_cast) is not bool or self.ring_cast and spell is not PcSpellId.OAKEN_SHIELD:
            raise ValueError('initial Ring of Taal source belongs to Oaken Shield')
        if spell is PcSpellId.FRIENDLY_FACE and self.accessible_actor_ids:
            raise ValueError('initial Friendly Face requires actual recognition before Dispelling')
        if (preflight.id!=self.instance.id+':preflight' or preflight.source.resolution_id!=self.instance.id+':cast'
                or preflight.source.rule_id!='RULE-MAGIC-004:cast-or-wait'
                or preflight.rule_id!='RULE-MAGIC-005:spell-schema'):
            raise ValueError('initial GM spell source must retain its canonical instance-derived source IDs')
        if self.bound_object is not None:
            from towr.domain.pc_bound_object_source import PcBoundWeaponSeed
            if type(self.bound_object) is not PcBoundWeaponSeed:
                raise TypeError('bound initial spell requires its exact semantic physical source')
            replace(self.bound_object)
        if (self.bound_object is None)!=(self.instance.bound_object is None):
            raise ValueError('bound spell reference and its complete GM physical source must occur together')
        object_spell = preflight.definition.target_kind is SpellTargetKind.OBJECT and spell not in (
            PcSpellId.FOOLS_GOLD,*INITIAL_PHYSICAL_TARGET_SPELLS)
        if object_spell:
            if type(self.item_recipient_id) is not str or not self.item_recipient_id.strip():
                raise ValueError('initial item spell requires its confirmed recipient')
        elif self.item_recipient_id is not None:
            raise ValueError('only initial item spells carry a separate physical recipient')
        zonal = preflight.definition.target_kind is SpellTargetKind.ZONE
        zones = self.environment_zone_ids
        validate_initial_spell_facts(preflight.definition, self.instance.caster_id, self.recipient_ids,
            preflight.source.base_potency, self.remaining_turns, preflight.selected_target_id if zonal and not zones else None,
            self.weapon_source_item_id, self.ammunition_batch_id,zones,self.target_item_ids,self.remaining_days)
        if object_spell:
            from towr.domain.weapon_inventory_models import weapon_unit_id
            identifier = self.ammunition_batch_id or weapon_unit_id(self.item_recipient_id,self.weapon_source_item_id,0)
            _same(preflight.affected_targets, (IdentifiedSpellTarget(identifier),))
            if preflight.selected_target_id != identifier:
                raise ValueError('initial item spell preflight changed its physical target')
        elif spell in (*INITIAL_SINGLE_ZONE_SPELLS, PcSpellId.FOOLS_GOLD):
            _same(preflight.affected_targets, (IdentifiedSpellTarget(preflight.selected_target_id),))
        elif self.target_item_ids:
            _same(preflight.affected_targets,tuple(IdentifiedSpellTarget(item) for item in self.target_item_ids))
            if preflight.selected_target_id != self.target_item_ids[0]:
                raise ValueError('initial physical-target spell must anchor on its first declared object')
        elif zones:
            _same(preflight.affected_targets, tuple(IdentifiedSpellTarget(zone) for zone in zones))
            if preflight.selected_target_id != zones[0]:
                raise ValueError('initial environment spell must anchor on its first declared Zone')
        elif not zonal:
            subject = self.recipient_ids[0] if preflight.definition.target_kind is SpellTargetKind.CREATURE else self.instance.caster_id
            if preflight.selected_target_id != subject:
                raise ValueError('initial spell preflight changed its declared subject')


def validate_initial_ongoing_spells(source):
    from towr.domain.pc_initial_spell_models import initial_spell_item_requirements, matches_initial_spell_item
    from towr.domain.pc_magic_actor_models import source_actor_wizard
    from towr.domain.turn_models import CombatSide
    if type(source.ongoing_spells) is not tuple: raise TypeError('initial ongoing spells must retain their full ordered sources')
    actors=(*source.pc_activation_order,*source.npc_activation_order)
    seen=set(); effects=set(); batches=set()
    columns=set()
    beasts=set()
    bilocators=set()
    social_illusions=set()
    necromantic_items=set()
    raised_corpses=set()
    raised_counts={}
    spectral_riders=set()
    spectral_casters=set()
    apparition_targets=set()
    field=None
    def side(actor):
        return CombatSide.PLAYERS_AND_ALLIES if actor in source.pc_activation_order else source.enemy(actor).state.side
    for row in source.ongoing_spells:
        if type(row) is not PcInitialOngoingSpell: raise TypeError('ongoing effects need typed GM/cast sources')
        replace(row); instance=row.instance
        if instance.battle_id!=source.id or instance.id in seen: raise ValueError('initial spell belongs to a foreign or repeated instance')
        seen.add(instance.id)
        if row.bound_object is not None:
            permission=row.bound_object.bind(source,instance.id)
            _same(instance.bound_object,permission.object_source.reference)
        if instance.caster_id not in actors: raise ValueError('initial caster must belong to the actual roster')
        wizard=source_actor_wizard(source,instance.caster_id)
        from towr.domain.pc_taal_ring_models import initial_ring_available
        description=(source.participant(instance.caster_id) if instance.caster_id in source.pc_activation_order
            else source.enemy(instance.caster_id).definition.generated_components)
        if row.ring_cast:
            if not initial_ring_available(description):
                raise ValueError('initial Ring of Taal requires its actual observant owner')
        elif wizard is None or instance.preflight.definition.lore_id not in wizard.lores:
            raise ValueError('initial caster requires the actual Magic Lore of the declared spell')
        spell = row.spell_id
        armour_spell = spell is PcSpellId.OAKEN_SHIELD
        if not set(row.accessible_actor_ids)<=set(actors): raise ValueError('GM access names an absent actor')
        caster_side = side(instance.caster_id)
        validate_initial_spell_recipients(instance.preflight.definition, source.battlefield,
            row.recipient_ids, (actor for actor in actors if side(actor) is caster_side), actors)
        social_fact = validate_initial_social_illusion(spell, source.battlefield,
            instance.caster_id, row.recipient_ids, social_illusions)
        if spell is PcSpellId.FOOLS_GOLD and instance.preflight.selected_target_id != social_fact.object_id:
            raise ValueError("initial Fool's Gold must retain its declared scene object")
        if spell in NECROMANCY_ITEMS:
            from towr.domain.pc_necromancy_item_models import validate_initial_necromancy_items
            validate_initial_necromancy_items(source.battlefield,spell,instance.caster_id,row.target_item_ids,
                actors,necromantic_items)
        if spell is PcSpellId.RAISE_THE_DEAD:
            from towr.domain.pc_raise_dead_models import validate_initial_raise_dead
            validate_initial_raise_dead(source.battlefield,source.facts.zone_id,instance.caster_id,row.target_item_ids,
                actors,tuple(actor for actor in actors if side(actor) is caster_side),raised_corpses)
            raised_counts[instance.caster_id] = raised_counts.get(instance.caster_id,0) + len(row.target_item_ids)
            if raised_counts[instance.caster_id] > wizard.wizard_level:
                raise ValueError('initial Raise the Dead exceeds the caster’s Wizard Level')
        if spell is PcSpellId.MORRS_APPARITION:
            from towr.domain.pc_apparition_models import validate_initial_apparition
            validate_initial_apparition(source.battlefield,instance.caster_id,row.recipient_ids,
                source.pc_activation_order,apparition_targets,active_bilocators={
                    initial.instance.caster_id for initial in source.ongoing_spells
                    if initial.spell_id is PcSpellId.BILOCATION and initial.instance.execution.follow_ups})
        if spell is PcSpellId.SPECTRAL_STEED:
            from towr.domain.pc_spectral_steed_models import validate_initial_spectral_targets, validate_initial_spectral_rider, validate_initial_spectral_placement
            from towr.domain.pc_battlefield_models import build_pc_battlefield
            if source.battlefield is None:
                raise ValueError('initial Spectral Steed requires its spatial scene')
            if field is None:
                field = build_pc_battlefield(source.battlefield,source.player_activation_order,
                    source.enemy_activation_order,source.facts.zone_id)
            for steed in validate_initial_spectral_targets(source.battlefield,instance.caster_id,
                    row.target_item_ids,spectral_riders,spectral_casters):
                member = source.participant(steed.rider_id) if steed.rider_id in source.pc_activation_order else source.enemy(steed.rider_id).definition.generated_components
                validate_initial_spectral_rider(steed,member)
                validate_initial_spectral_placement(source,field,steed)
        if spell in ENVIRONMENT_SPELLS:
            from towr.domain.pc_elemental_weather_models import validate_initial_environment_zones
            validate_initial_environment_zones(source,spell,row.environment_zone_ids)
        if spell is PcSpellId.COLUMN_OF_CRYSTAL:
            if source.battlefield is None or not any(fact.caster_id == instance.caster_id
                    for fact in source.battlefield.crystal_columns):
                raise ValueError('initial Column of Crystal requires its caster’s declared scene edge')
            if instance.caster_id in columns:
                raise ValueError('initial Column of Crystal requires one active edge instance per caster')
            columns.add(instance.caster_id)
        if spell in (*INITIAL_SINGLE_ZONE_SPELLS,PcSpellId.BILOCATION):
            from towr.domain.pc_battlefield_models import build_pc_battlefield
            if source.battlefield is None:
                raise ValueError(f'initial {spell.value} requires a spatial battlefield')
            if field is None:
                field = build_pc_battlefield(source.battlefield,source.player_activation_order,
                    source.enemy_activation_order,source.facts.zone_id)
        if spell in INITIAL_SINGLE_ZONE_SPELLS:
            from towr.domain.pc_battlefield_models import battlefield_is_midair
            zone = instance.preflight.selected_target_id
            if not field.spatial.graph.contains(zone) or battlefield_is_midair(field,zone,zone=True):
                raise ValueError(f'initial {spell.value} requires an existing ground Zone')
            if spell is PcSpellId.SHIMMERING_BEAST:
                _same(instance.preflight.definition, initial_shimmering_beast_definition(
                    source.battlefield, source.facts.zone_id, instance.caster_id, zone))
                if instance.caster_id in beasts:
                    raise ValueError('initial Shimmering Beast allows one instance per declared caster')
                beasts.add(instance.caster_id)
        if spell is PcSpellId.BILOCATION:
            from towr.domain.pc_bilocation_models import bilocation_declaration, place_bilocation_body
            fact = bilocation_declaration(source.battlefield,instance.caster_id)
            if fact is None or instance.caster_id in bilocators:
                raise ValueError('initial Bilocation requires one instance per declared caster')
            place_bilocation_body(field,fact,instance.preflight.source.resolution_id+':bilocation-body')
            bilocators.add(instance.caster_id)
        if row.item_recipient_id is not None:
            actor = row.item_recipient_id
            if actor in source.pc_activation_order:
                from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
                inventory = initial_pc_weapon_inventory(source.participant(actor))
            else:
                from towr.domain.pc_npc_ranged_models import initial_pc_npc_weapon_inventories
                inventory = next(npc.state.weapon_inventory for npc in initial_pc_npc_weapon_inventories(source)
                    if npc.state.actor_id == actor)
            requirement = initial_spell_item_requirements(spell, source.battlefield, actor,
                row.weapon_source_item_id,row.ammunition_batch_id)
            if inventory is None or not matches_initial_spell_item((item.source for item in inventory.items),requirement):
                raise ValueError('initial item spell recipient lacks the declared compatible physical weapon')
            if row.ammunition_batch_id is not None:
                if row.ammunition_batch_id in batches:
                    raise ValueError('initial Ignite Missiles cannot enchant the same physical batch twice')
                batches.add(row.ammunition_batch_id)
        for target in instance.preflight.affected_targets if row.item_recipient_id is None and row.recipient_ids else ():
            actor=target.target_id
            if armour_spell and actor not in source.pc_activation_order and source.enemy(actor).definition.generated_components is None:
                raise ValueError('initial spell armour requires a real physical armour source for each NPC')
            _same(target.potency_modifiers,initial_spell_potency_modifiers(source,actor))
            if (armour_spell and actor in source.pc_activation_order and source.participant(actor).armour is None
                    and source.participant(actor).armour_worn is None):
                raise ValueError('Oaken Shield needs an explicit physical wearing fact for a legacy PC')
        for effect in instance.execution.follow_ups:
            if effect.resolution_id in effects: raise ValueError('ongoing effects cannot alias another instance source')
            effects.add(effect.resolution_id)
    from towr.domain.pc_initial_spell_models import validate_initial_spell_body_sources
    initial_bilocators = {row.instance.caster_id
        for row in source.ongoing_spells if row.spell_id is PcSpellId.BILOCATION
        and row.instance.execution.follow_ups}
    validate_initial_spell_body_sources(source.ongoing_spells,initial_bilocators)
    from towr.domain.pc_apparition_models import validate_apparition_body_sources
    if source.ongoing_spells:
        validate_apparition_body_sources(source.battlefield,{row.instance.caster_id
            for row in source.ongoing_spells if row.spell_id is PcSpellId.MORRS_APPARITION},initial_bilocators)
        from towr.domain.pc_social_illusion_models import validate_social_illusion_body_sources
        validate_social_illusion_body_sources(source.battlefield,social_illusions,initial_bilocators)


def initial_spell_potency_modifiers(source,actor):
    from towr.domain.pc_magic_models import talent_spell_potency_modifiers
    from towr.domain.talisman_models import talisman_potency_modifiers
    from towr.domain.pc_brute_ability_models import brute_spell_potency_modifiers
    innate = ()
    if actor in source.pc_activation_order:
        owner = source.participant(actor)
        talents = owner.talents
    else:
        owner = source.enemy(actor).definition.generated_components
        talents = source.enemy(actor).definition.talents
        innate = brute_spell_potency_modifiers(source.enemy(actor).definition)
    from towr.domain.npc_support_models import npc_support_source
    from towr.domain.pc_npc_command_models import innate_magic_resistance
    support = None if actor in source.pc_activation_order else npc_support_source(source.enemy(actor).definition)
    resistance=tuple(dict.fromkeys((*talent_spell_potency_modifiers(talents),*innate_magic_resistance(support))))
    return (*resistance,*talisman_potency_modifiers(getattr(owner,'talisman',None)),*innate)


def _spell_ended_ids(source,history):
    from towr.domain.pc_bound_object_models import PcBoundSpellCompletionProof
    from towr.domain.pc_spatial_illusion_models import PcCrystalColumnCrossing
    from towr.domain.pc_apparition_models import PcApparitionDiscovery, PcApparitionReassurance
    from towr.domain.pc_bilocation_combat import PcBilocationRevealProof
    from towr.domain.bilocation_impact_models import BILOCATION_RULE_ID
    initial_bilocations = {row.instance.preflight.source.resolution_id:row.instance.id
        for row in getattr(source,'ongoing_spells',()) if row.instance.preflight.definition.rule_id == BILOCATION_RULE_ID}
    ended=set()
    for proof in history:
        if type(proof) is PcOngoingDispelCommitProof and proof.result.end_request is not None:
            ended.add(proof.result.source.instance.id)
        elif type(proof) is PcOngoingBattleEndProof:
            ended.update(proof.instance_ids)
        elif type(proof) is PcBoundSpellCompletionProof:
            ended.add(proof.result.source.instance.id)
        elif type(proof) is PcCrystalColumnCrossing:
            ended.add(proof.instance_id)
        elif type(proof) in (PcApparitionDiscovery,PcApparitionReassurance) and proof.ended and proof.body is None:
            ended.add(proof.instance_id)
        elif type(proof) is PcBilocationRevealProof:
            identifier = initial_bilocations.get(proof.impact.target.effect.source_cast_id)
            if identifier is not None:
                ended.add(identifier)
    return ended


def ongoing_armour_sources(state,actor_id,*,history=None):
    from towr.domain.pc_formal_buff_models import active_formal_sources
    view = state if history is None else _OngoingView(state,history)
    return tuple(dict.fromkeys(row if type(row) is PcInitialOngoingSpell else row.instance
        for row,_ in active_formal_sources(view,PcSpellId.OAKEN_SHIELD,actor_id)))


def armour_spell_instance(source):
    if type(source) is PcInitialOngoingSpell:
        return source.instance
    if type(source) is OngoingSpellInstance and source.preflight.definition==OAKEN_SHIELD:
        return source
    raise TypeError('spell armour requires its complete Oaken Shield source')


def ongoing_armour_resilience_from_sources(base,sources,*,worn):
    from towr.domain.attack_models import ResilienceProfile
    if type(base) is not ResilienceProfile or type(worn) is not bool or type(sources) is not tuple:
        raise TypeError('spell armour requires actual resilience, worn fact and ordered full sources')
    replace(base)
    for row in sources:replace(row)
    if len({armour_spell_instance(row).id for row in sources})!=len(sources):
        raise ValueError('spell armour cannot duplicate an instance')
    # C29: independent instances, maximum same-spell bonus, not their sum.
    bonus=(1 if worn else 2) if sources else 0
    return replace(base,bonus=base.bonus+bonus,armoured=True) if bonus else base


def ongoing_armour_resilience(state,actor_id,base):
    from towr.domain.pc_armour_models import actor_armour
    from towr.domain.armour_models import armour_is_worn
    sources=ongoing_armour_sources(state,actor_id)
    if not sources:return base
    equipment=actor_armour(state,actor_id)
    if equipment is not None:
        worn = armour_is_worn(equipment)
    elif actor_id in state.source.pc_activation_order:
        member = state.source.participant(actor_id)
        worn = member.armour_worn is True or member.pc.armour_bonus > 0
    else:
        from towr.domain.pc_npc_source_registry import pc_npc_actor_ids, pc_npc_current_source
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        original = (pc_npc_current_source(state, actor_id) if actor_id in pc_npc_actor_ids(state)
            else pc_actor_npc_snapshot(state, actor_id))
        profile = original.definition.resilience
        # A supplied numeric profile describes single-bonus Shield protection
        # separately via the original held-Shield fact.
        worn = profile.is_armoured and (not original.state.holds_shield
            or profile.bonus - profile.non_armour_bonus > 1)
    return ongoing_armour_resilience_from_sources(base,sources,worn=worn)


def initial_ongoing_npc_snapshots(source,snapshots):
    from towr.domain.armour_models import armour_is_worn
    rows=[]
    for enemy in snapshots:
        actor=enemy.state.actor_id
        effects=tuple(row for row in source.ongoing_spells if row.instance.preflight.definition == OAKEN_SHIELD
            and any(effect.target_id==actor for effect in row.instance.execution.follow_ups)
            and not any(fact.actor_id == actor and fact.body.value == 'second' for fact in row.recipient_bodies))
        if effects:
            worn=armour_is_worn(enemy.definition.generated_components.armour)
            resilience=ongoing_armour_resilience_from_sources(enemy.state.current_resilience,effects,worn=worn)
            enemy=replace(enemy,state=replace(enemy.state,current_resilience=resilience))
        rows.append(enemy)
    return tuple(rows)


@dataclass(frozen=True,slots=True)
class PcOngoingDispelTestProof:
    instance_id: str
    round_state: CombatRoundState
    slot_index: int
    request: MagicWillpowerTestRequest
    result: MagicWillpowerTestResult
    fate_decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None

    @property
    def actor_id(self):return self.request.actor_id


@dataclass(frozen=True,slots=True)
class PcOngoingMaintenanceProof:
    request: MagicWillpowerTestRequest
    result: MagicWillpowerTestResult
    fate_decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None

    @property
    def actor_id(self):return self.request.actor_id


@dataclass(frozen=True,slots=True)
class PcOngoingDispelWindow:
    start: PcOngoingDispelTestProof
    maintenance: PcOngoingMaintenanceProof | None = None


@dataclass(frozen=True,slots=True)
class PcOngoingDispelCommitProof:
    result: OngoingDispelResult
    live_effect_target_ids:tuple[str,...]=()
    skipped_casting:SkippedCastingTestAfterActionResult | None=None
    dispelling_pool:MiscastPoolResolutionResult | None=None
    physical_recipient_owners: tuple[tuple[str,str], ...] = ()

    def __post_init__(self):
        if type(self.result) is not OngoingDispelResult:raise TypeError('dispel commit requires its actual complete result')
        _same(self.result,replace(self.result))
        from towr.domain.pc_initial_spell_models import BODY_SCOPED_INITIAL_SPELLS
        physical_spell = any(self.result.source.instance.preflight.definition == pc_spell_definition(spell)
            for spell in (*BODY_SCOPED_INITIAL_SPELLS,PcSpellId.MORRS_APPARITION,
                PcSpellId.FRIENDLY_FACE,PcSpellId.GLAMOUR))
        if (type(self.physical_recipient_owners) is not tuple or any(type(pair) is not tuple or len(pair) != 2
                or any(type(value) is not str or not value for value in pair)
                or not pair[0].endswith(':bilocation-body') or pair[0] == pair[1]
                for pair in self.physical_recipient_owners)
                or self.physical_recipient_owners and not physical_spell):
            raise ValueError('dispel requires exact physical spell recipient ownership')
        recipient_ids = {effect.target_id for effect in self.result.source.instance.execution.follow_ups}
        if (len(dict(self.physical_recipient_owners)) != len(self.physical_recipient_owners)
                or not set(dict(self.physical_recipient_owners)) <= recipient_ids):
            raise ValueError('dispel physical recipient ownership changed its release targets')
        recipient_ids.update(dict(self.physical_recipient_owners).values())
        if (type(self.live_effect_target_ids) is not tuple
                or any(type(actor) is not str for actor in self.live_effect_target_ids)
                or len(set(self.live_effect_target_ids))!=len(self.live_effect_target_ids)
                or (self.result.source.instance.preflight.definition.target_kind is not SpellTargetKind.OBJECT
                    and self.result.source.instance.preflight.definition.rule_id != pc_spell_definition(PcSpellId.THE_DWELLERS_BELOW).rule_id
                    and all(self.result.source.instance.preflight.definition != pc_spell_definition(spell)
                        for spell in ENVIRONMENT_SPELLS)
                    and not set(self.live_effect_target_ids)<=recipient_ids)):
            raise ValueError('dispel intervention must retain actual distinct spell recipients')
        source=self.result.source
        start=PcOngoingDispelTestProof(source.instance.id,source.round_state,source.slot_index,
            source.dispelling.source,source.dispelling)
        consumed=() if self.skipped_casting is None else self.skipped_casting.previous_consumed_action_execution_ids
        skipped,pool=_dispel_action_pool(start,self.result,consumed)
        _same(self.skipped_casting,skipped);_same(self.dispelling_pool,pool)

    @property
    def actor_id(self):return self.result.source.dispelling.source.actor_id


@dataclass(frozen=True,slots=True)
class PcOngoingMiscastProof:
    action_id: str
    actor_id: str
    preparation: MiscastPreparationResult


@dataclass(frozen=True,slots=True)
class PcOngoingBattleEndProof:
    round_state:CombatRoundState
    instance_ids:tuple[str,...]
    effect_ids:tuple[str,...]
    reason:str='no_opposing_active_side'
    feared_foe_task_ids:tuple[str,...]=()
    weather_task_ids:tuple[str,...]=()


ONGOING_PROOFS=(PcOngoingDispelTestProof,PcOngoingMaintenanceProof,PcOngoingDispelCommitProof,
    PcOngoingMiscastProof,PcOngoingBattleEndProof)


def _same(actual,expected):
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    if actual!=expected:raise ValueError('ongoing spell transition changed its actual source, Test or action')
    validate_pc_melee_source_types(actual,expected)


def _has_runtime_dispel_access(scene):
    return scene is not None and (bool(scene.runtime_dispel_access or scene.social_illusion_inspections)
        or any(spell.duration is not None and spell.duration.accessible_actor_ids for spell in scene.improvised_spells))


def _dispel_sources(state):
    has_runtime_access = _has_runtime_dispel_access(state.source.battlefield)
    if not state.source.ongoing_spells and not has_runtime_access:
        return ()
    from towr.domain.pc_ongoing_lifetime_models import active_initial_spell_effects
    ended = _spell_ended_ids(state.source,state.history)
    declared = tuple(row for row in state.source.ongoing_spells if row.instance.id not in ended
        and (row.instance.duration is SpellDuration.BATTLE or active_initial_spell_effects(state,row,ended_ids=ended)))
    if not has_runtime_access:
        return declared
    from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
    return (*declared,*(row for row in pc_cast_spell_lifetimes(state) if row.accessible_actor_ids and row.active))


def ongoing_dispel_access(state, row):
    if type(row) is PcInitialOngoingSpell and row.spell_id is PcSpellId.FRIENDLY_FACE:
        from towr.domain.pc_social_illusion_models import friendly_face_dispel_access
        return friendly_face_dispel_access(state, row.instance.id)
    return row.accessible_actor_ids


def _row(state,instance_id):
    row=next((row for row in _dispel_sources(state) if row.instance.id==instance_id),None)
    if row is None:
        raise ValueError('spell instance is absent or already ended')
    return row


def _attempts(state,instance_id):
    return tuple(proof.result for proof in state.history if type(proof) is PcOngoingDispelCommitProof
        and proof.result.source.instance.id==instance_id)


def _willpower_request(state,actor,identifier,purpose):
    from towr.domain.pc_magic_actor_models import actor_wizard,actor_magic_state,actor_willpower_test
    wizard=actor_wizard(state,actor)
    from towr.domain.pc_dispel_scroll_models import prepare_dispel_scroll
    test=actor_willpower_test(state,actor,identifier+':willpower',magical_reaction=True,magical_purpose=purpose)
    test,using_scroll=prepare_dispel_scroll(state,actor,test,purpose)
    return MagicWillpowerTestRequest(identifier,actor,purpose,test,actor_magic_state(state,actor),
        0 if wizard is None else wizard.wizard_level,dispel_scroll=using_scroll)


def ongoing_dispel_test_id(state,actor,instance_id):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    return pc_melee_action_id(state,actor)+':dispelling:'+str(len(instance_id))+':'+instance_id


def build_ongoing_dispel_test(state,instance_id):
    from towr.domain.talent_actor_models import actor_has_talent
    from towr.domain.talent_catalog import TalentId
    from towr.domain.pc_actor_models import pc_actor_injury,pc_active_actor_ids
    from towr.domain.condition_models import Condition
    row=_row(state,instance_id);turn=state.round_state.active_turn
    if turn is None:raise ValueError('Dispelling requires an actual active turn')
    actor=turn.actor_id
    identifier=ongoing_dispel_test_id(state,actor,instance_id)
    from towr.domain.pc_dispel_scroll_models import available_dispel_scroll
    using_scroll=available_dispel_scroll(state,actor,identifier+':willpower',MagicWillpowerPurpose.DISPELLING)
    from towr.domain.pc_bray_magic_models import devolved
    if (actor not in pc_active_actor_ids(state) or devolved(state,actor) or not (using_scroll or actor_has_talent(state,actor,TalentId.DISPELLER))
            or actor not in ongoing_dispel_access(state,row)
            or pc_actor_injury(state,actor).conditions.has(Condition.DEFENCELESS)):
        raise ValueError('Dispelling requires actual Talent, life, ability and access to the spell')
    if not turn.action_slots:raise ValueError('Dispelling requires its actually reserved Ability action')
    slot=turn.action_slots[-1];decl=slot.declaration
    if (slot.closed or decl.kind is not CombatActionKind.IMPROVISE
            or decl.improvise_kind is not ImproviseKind.ABILITY or decl.improvise_approach_id!=DISPELLER_RULE_ID):
        raise ValueError('Dispelling cannot borrow another action slot')
    previous=_attempts(state,instance_id)
    if previous and previous[-1].progress.completed:raise ValueError('completed Dispelling cannot be paid twice')
    if selected_ongoing_dispel(state)!=instance_id:
        raise ValueError('Dispelling must retain its actual pre-roll selected spell instance')
    request=_willpower_request(state,actor,identifier,MagicWillpowerPurpose.DISPELLING)
    from towr.domain.pc_action_help_models import AssistedAction, apply_action_help
    return replace(request,test=apply_action_help(state,actor,AssistedAction.DISPEL,Skill.WILLPOWER,request.test))


@dataclass(frozen=True,slots=True)
class PcOngoingDispelChoice:
    instance_id:str
    utility:float
    scroll_requested:bool=False


def _risk(request):
    from math import comb
    from towr.domain.test_models import _expected_initial_roll_parameters,TestQuality
    guarded=guarded_magic_willpower_test(request)
    dice,threshold=_expected_initial_roll_parameters(guarded)[5:7]
    qualities={value.quality for value in guarded.quality_modifiers}
    p=.1
    if qualities=={TestQuality.GRIM}:p+=.01*(threshold-int(9<=threshold))
    elif qualities=={TestQuality.GLORIOUS}:p+=.01*(10-threshold-int(9>threshold))
    capacity=request.wizard_level-request.state.miscast_dice
    return sum(comb(dice,n)*p**n*(1-p)**(dice-n) for n in range(capacity+1,dice+1))


def _caster_within_long(state,caster,dispeller):
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_side
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_short_opening_models import pc_enemy_range
    if caster==dispeller:return True
    if caster not in pc_active_actor_ids(state):return False
    return (battlefield_range(state.battlefield,caster,dispeller) is not RangedWeaponRange.EXTREME
        if state.battlefield is not None else True if pc_actor_side(state,caster) is pc_actor_side(state,dispeller)
        else pc_enemy_range(state,caster,dispeller) is not RangedWeaponRange.EXTREME)


def _maintenance_candidate(state,row,dispeller,identifier):
    from towr.domain.pc_actor_models import pc_active_actor_ids,pc_actor_injury
    from towr.domain.condition_models import Condition
    from towr.domain.pc_magic_actor_models import actor_wizard_level,actor_magic_capable,actor_magic_state
    actor=row.instance.caster_id
    from towr.domain.pc_bray_magic_models import devolved
    if actor==dispeller or actor not in pc_active_actor_ids(state) or devolved(state,actor):return None
    if pc_actor_injury(state,actor).conditions.has(Condition.DEFENCELESS):return None
    within=_caster_within_long(state,actor,dispeller)
    from towr.domain.pc_taal_ring_models import ring_observed,ring_casting_test,release_from_ring
    ring=(row.ring_cast if type(row) is PcInitialOngoingSpell
        else release_from_ring(state,row.creation_history_index))
    if not within or not actor_magic_capable(state,actor):return None
    if ring:
        if not ring_observed(state,actor) or actor_magic_state(state,actor).miscast_dice>2:return None
        return MagicWillpowerTestRequest(identifier,actor,MagicWillpowerPurpose.MAINTAINING,
            ring_casting_test(state,actor,identifier+':willpower',casting=False),actor_magic_state(state,actor),2)
    if actor_magic_state(state,actor).miscast_dice>actor_wizard_level(state,actor):return None
    return _willpower_request(state,actor,identifier,MagicWillpowerPurpose.MAINTAINING)


def _formal_dispel_placements(state,row,effects):
    from towr.domain.pc_bilocation_combat import formal_effect_placements
    initial = type(row) is PcInitialOngoingSpell
    return tuple(dict.fromkeys(placement for effect in effects for placement in formal_effect_placements(
        state,effect,initial=row if initial else None,
        creation_index=None if initial else row.creation_history_index)))


def _affected_by_dispel(state,row,actor,alive):
    from towr.domain.pc_actor_models import pc_actor_side
    initial = type(row) is PcInitialOngoingSpell
    if initial:
        from towr.domain.pc_ongoing_lifetime_models import active_initial_spell_effects
        spell = row.spell_id
        effects = active_initial_spell_effects(state,row)
        starting_index = -1
    else:
        from towr.domain.pc_countercasting_models import completed_casting_proofs
        cast, = completed_casting_proofs((state.history[row.creation_history_index],))
        spell = cast.spell_id
        effects = row.active_effects
        starting_index = row.creation_history_index
    if spell is PcSpellId.DEVOLVE:
        from towr.domain.pc_bray_magic_models import devolved_placements
        from towr.domain.pc_bilocation_combat import bilocation_body_owners
        owners=bilocation_body_owners(state)
        return sum((owner:=owners.get(placement,placement)) in alive
            and pc_actor_side(state,owner) is pc_actor_side(state,actor)
            for placement in devolved_placements(state,row))
    from towr.domain.pc_initial_spell_models import BODY_SCOPED_INITIAL_SPELLS
    if spell in BODY_SCOPED_INITIAL_SPELLS:
        from towr.domain.pc_bilocation_combat import bilocation_body_owners
        owners = bilocation_body_owners(state)
        targets = tuple(placement for placement in _formal_dispel_placements(state,row,effects)
            if (owner := owners.get(placement,placement)) in alive
            and pc_actor_side(state,owner) is not pc_actor_side(state,actor))
        if spell is PcSpellId.OAKEN_SHIELD:
            return sum(1/len(ongoing_armour_sources(state,target)) for target in targets)
        return len(targets)
    if spell is PcSpellId.IGNITE_MISSILES:
        from towr.domain.pc_ignite_missiles_models import ignite_missiles_remaining
        batches = {batch.id: batch for batch in state.source.battlefield.ignite_missiles}
        return sum(
            batch.recipient_id in alive and pc_actor_side(state,batch.recipient_id) is not pc_actor_side(state,actor)
            and ignite_missiles_remaining(state,batch,effect,starting_index) > 0
            for effect in effects for batch in (batches[effect.target_id],))
    if spell is PcSpellId.FLAMING_SWORD:
        from towr.domain.pc_fire_spell_models import live_flaming_weapon_holders
        holders = live_flaming_weapon_holders(state,{effect.target_id for effect in effects},alive)
        return sum(pc_actor_side(state,holder) is not pc_actor_side(state,actor) for holder in holders)
    if spell is PcSpellId.THE_DWELLERS_BELOW:
        zone = row.instance.preflight.selected_target_id
        return float(bool(effects) and any(placement.zone_id == zone and placement.entity_id in alive
            and pc_actor_side(state, placement.entity_id) is pc_actor_side(state, actor)
            for placement in state.battlefield.spatial.placements))
    if spell in ENVIRONMENT_SPELLS:
        return float(bool(effects) and pc_actor_side(state,row.instance.caster_id) is not pc_actor_side(state,actor))
    if spell is PcSpellId.FRIENDLY_FACE:
        from towr.domain.pc_social_illusion_models import social_illusion_placements
        from towr.domain.pc_bilocation_combat import bilocation_body_owners
        owners = bilocation_body_owners(state)
        return sum(owners.get(placement,placement) in alive
            for effect in effects for placement in social_illusion_placements(state,row,effect))
    if spell in (PcSpellId.COLUMN_OF_CRYSTAL,PcSpellId.GLAMOUR,PcSpellId.FOOLS_GOLD,
            PcSpellId.SUMMON_EARTH_SPIRIT,PcSpellId.SHIMMERING_BEAST,PcSpellId.SHIMMERING_TWIN):
        return float(bool(effects) and pc_actor_side(state,row.instance.caster_id) is not pc_actor_side(state,actor))
    if spell is PcSpellId.BILOCATION:
        from towr.domain.pc_bilocation_combat import current_bilocation_target
        caster = row.instance.caster_id
        target = current_bilocation_target(state,caster)
        return float(target is not None and target.effect.source_cast_id == row.instance.preflight.source.resolution_id
            and caster in alive and pc_actor_side(state,caster) is not pc_actor_side(state,actor))
    if spell in NECROMANCY_ITEMS:
        from towr.domain.pc_necromancy_item_models import live_necromancy_items
        caster = row.instance.caster_id
        return float(caster in alive and pc_actor_side(state,caster) is not pc_actor_side(state,actor)
            and any(item.instance_id == row.instance.id for item in live_necromancy_items(state,spell)))
    if spell is PcSpellId.RAISE_THE_DEAD:
        from towr.domain.pc_raise_dead_models import RaisedSkeletonArrival
        return sum(arrival.cast_id == row.instance.id and arrival.actor_id in alive
            and pc_actor_side(state,arrival.actor_id) is not pc_actor_side(state,actor)
            for body in state.reinforcements if type(arrival := body.source.arrival) is RaisedSkeletonArrival)
    if spell is PcSpellId.SPECTRAL_STEED:
        from towr.domain.pc_spectral_steed_models import spectral_arrivals
        return sum(item.instance_id == row.instance.id and item.source.rider_id in alive
            and pc_actor_side(state,item.source.rider_id) is not pc_actor_side(state,actor)
            for item in spectral_arrivals(state))
    if spell is PcSpellId.MORRS_APPARITION:
        from towr.domain.pc_apparition_models import apparition_placements
        from towr.domain.pc_bilocation_combat import bilocation_body_owners
        owners = bilocation_body_owners(state)
        return sum((owner := owners.get(placement,placement)) in alive
            and pc_actor_side(state,owner) is pc_actor_side(state,actor)
            for effect in effects for placement in apparition_placements(state,row,effect))
    if initial:
        return sum(effect.target_id in alive and pc_actor_side(state,effect.target_id) is not pc_actor_side(state,actor)
            for effect in effects)
    from towr.domain.pc_improvised_spell_models import PcImprovisedSpell, PettyEffect
    if type(cast.spell_id) is PcImprovisedSpell and cast.spell_id.effect is PettyEffect.HAZARD:
        return float(pc_actor_side(state,row.instance.caster_id) is not pc_actor_side(state,actor))
    condition_ids = {source.lifetime_effect_id for source in state.magic_modifiers
        if source.target_id in alive and pc_actor_side(state,source.target_id) is pc_actor_side(state,actor)}
    return sum(effect.resolution_id in condition_ids for effect in row.active_effects)


def choose_ongoing_dispel(state,actor):
    """Pre-roll bounded value of removing actual enemy protection per action."""
    from towr.domain.pc_actor_models import pc_active_actor_ids,pc_actor_injury
    from towr.domain.talent_actor_models import actor_has_talent
    from towr.domain.talent_catalog import TalentId
    from towr.domain.condition_models import Condition
    from towr.domain.pc_tactical_models import _distribution
    from towr.domain.pc_countercasting_models import _countercasting_tie
    from towr.domain.test_models import OpposedSide
    from towr.domain.pc_dispel_scroll_models import available_dispel_scroll, declared_dispel_scrolls
    from towr.domain.pc_magic_actor_models import actor_wizard, actor_wizard_level, actor_magic_state
    from towr.domain.pc_bray_magic_models import devolved
    if (actor not in pc_active_actor_ids(state) or devolved(state,actor)
            or pc_actor_injury(state,actor).conditions.has(Condition.DEFENCELESS)):return None
    talent=actor_has_talent(state,actor,TalentId.DISPELLER)
    if not talent and not declared_dispel_scrolls(actor_wizard(state,actor)):return None
    if actor_magic_state(state,actor).miscast_dice>actor_wizard_level(state,actor):return None
    alive=set(pc_active_actor_ids(state));best=None
    for row in _dispel_sources(state):
        if actor not in ongoing_dispel_access(state,row):continue
        attempts=_attempts(state,row.instance.id)
        if attempts and attempts[-1].progress.completed:continue
        identifier=ongoing_dispel_test_id(state,actor,row.instance.id)
        if available_dispel_scroll(state,actor,identifier+':willpower',MagicWillpowerPurpose.DISPELLING):
            return PcOngoingDispelChoice(row.instance.id,0.,scroll_requested=True)
        if not talent:continue
        effective=_affected_by_dispel(state,row,actor,alive)
        if not effective:continue
        request=_willpower_request(state,actor,'tactics:dispelling:'+row.instance.id,MagicWillpowerPurpose.DISPELLING)
        if request.state.miscast_dice>request.wizard_level:continue
        own=_distribution(guarded_magic_willpower_test(request))
        maintenance=_maintenance_candidate(state,row,actor,'tactics:maintaining:'+row.instance.id)
        opposition=(1.,) if maintenance is None else _distribution(guarded_magic_willpower_test(maintenance))
        tie=_countercasting_tie(state,actor,row.instance.caster_id)
        mean=sum(p*q*((1 if tie.winner is OpposedSide.INITIATOR else 0) if a==b and a>0 else max(0,a-b))
            for a,p in enumerate(own) for b,q in enumerate(opposition))
        remaining=row.instance.casting_value-(attempts[-1].progress.accumulated_successes if attempts else 0)
        value=1.2*effective*min(1.,mean/remaining)-_risk(request)
        if value>0 and (best is None or value>best.utility+1e-12):best=PcOngoingDispelChoice(row.instance.id,value)
    return best


def selected_ongoing_dispel(state):
    turn=state.round_state.active_turn
    if turn is None or not _dispel_sources(state):return None
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    if turn.actor_id not in (*state.source.pc_activation_order,*pc_npc_actor_ids(state)):return None
    if turn.action_slots and not turn.action_slots[-1].closed:
        if turn.action_slots[-1].declaration.improvise_approach_id!=DISPELLER_RULE_ID:return None
        choice=choose_ongoing_dispel(state,turn.actor_id)
        return None if choice is None else choice.instance_id
    if turn.actor_id in state.source.pc_activation_order:
        from towr.domain.pc_tactical_models import select_pc_tactic
        return select_pc_tactic(state).dispel_instance_id
    from towr.domain.pc_magic_actor_models import npc_magic_tactic
    _,baseline=npc_magic_tactic(state,turn.actor_id,with_utility=True)
    choice=choose_ongoing_dispel(state,turn.actor_id)
    return choice.instance_id if choice is not None and (choice.scroll_requested or choice.utility>baseline+1e-12) else None


def is_ongoing_dispel_action(state):
    turn=state.round_state.active_turn
    if turn is None:return False
    if turn.action_slots and not turn.action_slots[-1].closed:
        declaration=turn.action_slots[-1].declaration
        return declaration.improvise_approach_id==DISPELLER_RULE_ID
    return selected_ongoing_dispel(state) is not None


def _complete_magic_test(state,request,test,decline,glorious):
    from towr.domain.pc_fate_test_models import validate_pc_test_fate
    if request.actor_id in state.source.pc_activation_order:
        effective,_=validate_pc_test_fate(state,request.actor_id,Skill.WILLPOWER,
            guarded_magic_willpower_test(request),test,decline,glorious)
    else:
        if decline is not None or glorious is not None or test.honour_bound is not None:
            raise ValueError('NPC magical Willpower cannot inherit PC Fate')
        effective=guarded_magic_willpower_test(request)
    funded=replace(request,test=replace(effective,reroll_locks=request.test.reroll_locks))
    return MagicWillpowerTestResult(funded,test)


def complete_ongoing_dispel_test(state,instance_id,test,decline=None,glorious=None):
    request=build_ongoing_dispel_test(state,instance_id)
    return PcOngoingDispelTestProof(instance_id,state.round_state,state.round_state.active_turn.action_slots[-1].index,
        request,_complete_magic_test(state,request,test,decline,glorious),decline,glorious)


def next_ongoing_maintenance(state):
    window=state.ongoing_dispel_window
    if window is None or window.maintenance is not None:return None
    start=window.start;row=_row(state,start.instance_id);actor=row.instance.caster_id
    if start.result.test.effective_successes==0:return None
    request=_maintenance_candidate(state,row,start.actor_id,start.request.id+':maintaining')
    if request is None:return None
    if request.dispel_scroll:return request
    from towr.domain.pc_tactical_models import _distribution
    from towr.domain.pc_countercasting_models import _countercasting_tie
    from towr.domain.test_models import OpposedSide
    from towr.domain.pc_actor_models import pc_active_actor_ids
    raw=start.result.test.effective_successes
    previous=_attempts(state,start.instance_id)
    remaining=row.instance.casting_value-(previous[-1].progress.accumulated_successes if previous else 0)
    tie=_countercasting_tie(state,start.actor_id,actor)
    saved=sum(chance*(min(remaining,raw)-min(remaining,
        (1 if tie.winner is OpposedSide.INITIATOR else 0) if raw==successes and raw>0 else max(0,raw-successes)))/remaining
        for successes,chance in enumerate(_distribution(guarded_magic_willpower_test(request))))
    live=set(pc_active_actor_ids(state))
    benefit=_affected_by_dispel(state,row,start.actor_id,live)
    return request if 1.2*benefit*saved>_risk(request)+1e-12 else None


def complete_ongoing_maintenance(state,test,decline=None,glorious=None):
    request=next_ongoing_maintenance(state)
    if request is None:raise ValueError('there is no actual selected maintenance reaction')
    return PcOngoingMaintenanceProof(request,_complete_magic_test(state,request,test,decline,glorious),decline,glorious)


def build_ongoing_dispel_commit(state):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_countercasting_models import _countercasting_tie
    from towr.domain.test_models import TieBreak,OpposedSide
    window=state.ongoing_dispel_window
    if window is None or next_ongoing_maintenance(state) is not None:
        raise ValueError('actual pending maintenance must finish before dispel contribution')
    start=window.start;row=_row(state,start.instance_id)
    source=OngoingDispelRequest(start.request.id+':execute',row.instance,
        OngoingSpellLifetimeSnapshot(start.request.id+':active',row.instance.id,state.source.id,OngoingSpellStatus.ACTIVE),
        start.round_state,start.slot_index,pc_actor_injury(state,start.actor_id).conditions,
        start.result,_caster_within_long(state,row.instance.caster_id,start.actor_id),
        _countercasting_tie(state,start.actor_id,row.instance.caster_id) if window.maintenance is not None
            else TieBreak('RULE-TEST-006',OpposedSide.INITIATOR),
        window.maintenance.result if window.maintenance is not None else None,
        _attempts(state,start.instance_id))
    from towr.domain.pc_actor_models import pc_active_actor_ids
    live_order = pc_active_actor_ids(state)
    live = set(live_order)
    result=OngoingDispelResult(source)
    from towr.domain.pc_magic_models import PcMagicInterruptionProof
    consumed=tuple(p.source_action_id for p in state.history if type(p) is PcMagicInterruptionProof)
    consumed=(*consumed,*(p.result.action.id for p in state.history
        if type(p) is PcOngoingDispelCommitProof and p.skipped_casting is not None))
    skipped,pool=_dispel_action_pool(start,result,consumed)
    from towr.domain.pc_ongoing_lifetime_models import active_initial_spell_effects
    effects = active_initial_spell_effects(state,row) if type(row) is PcInitialOngoingSpell else row.active_effects
    physical_owners = ()
    from towr.domain.pc_initial_spell_models import BODY_SCOPED_INITIAL_SPELLS
    apparition = row.instance.preflight.definition == pc_spell_definition(PcSpellId.MORRS_APPARITION)
    social = any(row.instance.preflight.definition == pc_spell_definition(spell)
        for spell in (PcSpellId.FRIENDLY_FACE,PcSpellId.GLAMOUR))
    if apparition or social or any(row.instance.preflight.definition == pc_spell_definition(spell) for spell in BODY_SCOPED_INITIAL_SPELLS):
        from towr.domain.pc_bilocation_combat import bilocation_body_owners, spell_recipient_owner
        owners = bilocation_body_owners(state)
        if apparition:
            from towr.domain.pc_apparition_models import apparition_placements
            placements = tuple(placement for effect in effects for placement in apparition_placements(state,row,effect))
        elif social:
            from towr.domain.pc_social_illusion_models import social_illusion_placements
            placements = tuple(placement for effect in effects for placement in social_illusion_placements(state,row,effect))
        else:
            placements = _formal_dispel_placements(state,row,effects)
        targets = tuple(dict.fromkeys(owner for placement in placements
            if (owner := owners.get(placement,placement)) in live))
        if type(row) is not PcInitialOngoingSpell:
            physical_owners = tuple((effect.target_id,owner) for effect in row.instance.execution.follow_ups
                if (owner := spell_recipient_owner(state,effect.target_id,
                    history=state.history[:row.creation_history_index])) != effect.target_id)
    elif row.instance.preflight.definition.rule_id == pc_spell_definition(PcSpellId.FLAMING_SWORD).rule_id:
        from towr.domain.pc_fire_spell_models import live_flaming_weapon_holders
        holders = live_flaming_weapon_holders(state,{effect.target_id for effect in effects},live)
        targets = tuple(actor for actor in live_order if actor in holders)
    elif row.instance.preflight.definition.rule_id == pc_spell_definition(PcSpellId.IGNITE_MISSILES).rule_id:
        ids = {effect.target_id for effect in effects}
        targets = tuple(dict.fromkeys(batch.recipient_id for batch in state.source.battlefield.ignite_missiles
            if batch.id in ids and batch.recipient_id in live))
    elif row.instance.preflight.definition.rule_id == pc_spell_definition(PcSpellId.THE_DWELLERS_BELOW).rule_id:
        zone = row.instance.preflight.selected_target_id
        targets = tuple(placement.entity_id for placement in state.battlefield.spatial.placements
            if effects and placement.zone_id == zone and placement.entity_id in live)
    elif (spell := next((spell for spell in ENVIRONMENT_SPELLS
            if row.instance.preflight.definition == pc_spell_definition(spell)),None)) is not None:
        from towr.domain.pc_elemental_weather_models import environment_affected_actors
        targets = environment_affected_actors(state,spell,(effect.target_id for effect in effects))
    else:
        targets = tuple(effect.target_id for effect in effects if effect.target_id in live)
    return PcOngoingDispelCommitProof(result,targets,skipped,pool,physical_owners)


def _dispel_action_pool(start,result,consumed=()):
    """One final own pool, preserving both Nine and paid interruption sources.

    Finish the actual pair first (C28). When its own Willpower already
    overflowed, derive the whole action atomically from the original safe
    pool rather than adding to a pending Miscast or losing the skipped die.
    """
    original=start.request.state
    if original.casting_lore_id is None:return None,start.result.pool_resolution
    from towr.domain.action_execution_models import SkippedCastingTestAfterActionRequest
    from towr.rules.casting_interruption_resolution import resolve_skipped_casting_test_after_action
    from towr.domain.magic_models import MiscastPoolIncreaseRequest,MiscastPoolIncreaseSourceKind,MiscastPoolResolutionRequest
    from towr.rules.miscast_pool_resolution import resolve_miscast_pool_increase
    skipped=resolve_skipped_casting_test_after_action(SkippedCastingTestAfterActionRequest(
        result.action.id+':skipped-casting',start.actor_id,result.action,original,start.request.wizard_level,consumed))
    if not start.result.miscast_dice_added:return skipped,skipped.miscast_pool
    aggregate=MiscastPoolIncreaseRequest(result.action.id+':own-magic-increase',start.actor_id,
        start.result.miscast_dice_added+skipped.source.amount,MiscastPoolIncreaseSourceKind.ACTION,
        result.action.id,skipped.source.rule_id)
    pool=resolve_miscast_pool_increase(MiscastPoolResolutionRequest(result.action.id+':own-magic-pool',
        aggregate,original,start.request.wizard_level))
    return skipped,pool


def expected_ongoing_miscast(state):
    if not state.source.ongoing_spells and not _has_runtime_dispel_access(state.source.battlefield):
        return None
    if state.ongoing_dispel_window is not None or state.magic_pending is not None or state.pending or state.pending_wound is not None:
        return None
    from towr.domain.pc_magic_models import PcMagicCleanupProof
    from towr.domain.pc_magic_actor_models import actor_magic_state
    from towr.domain.magic_models import MiscastPreparationRequest
    from towr.rules.miscast_resolution import prepare_miscast
    cleaned={p.source_id for p in state.history if type(p) is PcMagicCleanupProof}
    for proof in state.history:
        if type(proof) is not PcOngoingDispelCommitProof:continue
        own=proof.result.source.dispelling
        requests=[(own.source.id,own.source.actor_id,
            None if proof.dispelling_pool is None else proof.dispelling_pool.roll_request)]
        maintenance=proof.result.source.maintaining
        if maintenance is not None:requests.append((maintenance.source.id,maintenance.source.actor_id,maintenance.roll_request))
        for source_id,actor_id,roll_request in requests:
            if roll_request is None:continue
            identifier=source_id+':mandatory-miscast'
            if identifier in cleaned:continue
            preparation=prepare_miscast(MiscastPreparationRequest(identifier+':prepare',roll_request,
                actor_magic_state(state,actor_id)))
            return PcOngoingMiscastProof(identifier,actor_id,preparation)
    return None


def expected_ongoing_battle_end(state):
    scene = state.source.battlefield
    timed = scene is not None and any(spell.duration is not None and spell.duration.caster_turns is None
        for spell in scene.improvised_spells)
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    timed = timed or any(cast.spell_id in (PcSpellId.OAKEN_SHIELD,PcSpellId.FIERY_AEGIS,
        PcSpellId.SUMMON_EARTH_SPIRIT,PcSpellId.SHIMMERING_BEAST,PcSpellId.SHIMMERING_TWIN,PcSpellId.FOOLS_GOLD,PcSpellId.GLAMOUR,
        PcSpellId.BILOCATION,PcSpellId.VANHELS_DANSE_MACABRE,PcSpellId.NPC_VANHELS_DANSE_MACABRE,PcSpellId.DJAFS_INCANTATION_OF_CURSED_BLADES,
        PcSpellId.USEKHPS_INCANTATION_OF_DESICCATION,PcSpellId.FOETID_WHIRLPOOL,PcSpellId.FACE_OF_DEATH,PcSpellId.SCREAMING_SKULL)
        for cast in completed_casting_proofs(state.history))
    from towr.domain.pc_curse_of_years_models import ageing_history
    ageing = scene is not None and not any(type(row) is PcOngoingBattleEndProof for row in state.history) and any(
        history and not history[-1].permanent and any(not row.application.blocked for row in history)
        for fact in scene.age_facts
        for history in (ageing_history(state, fact.actor_id),))
    from towr.domain.pc_spatial_miscast_models import active_miscast_hazard_zones
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_miscast_environment_models import active_weather_task_ids
    hazards = active_miscast_hazard_zones(state)
    disguises = tuple(note.id for note in state.magic_notes if note.kind is PcMagicTaskKind.FEARED_FOE_ILLUSION)
    weather = active_weather_task_ids(state)
    if not state.source.ongoing_spells and not timed and not ageing and not hazards and not disguises and not weather:return None
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.ongoing_dispel_window is not None or state.casting_window is not None
            or expected_ongoing_miscast(state) is not None):return None
    from towr.domain.pc_countercasting_models import expected_countercasting_miscast
    if expected_countercasting_miscast(state) is not None:return None
    from towr.domain.pc_reinforcement_end_models import _outcome
    if _outcome(state) is None:return None
    ended=_spell_ended_ids(state.source,state.history)
    from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
    instances = (*tuple(row.instance for row in state.source.ongoing_spells
        if row.instance.id not in ended and row.instance.duration is SpellDuration.BATTLE),
        *tuple(row.origin.instance for row in pc_cast_spell_lifetimes(state) if timed
            if not row.ended and row.origin.instance.duration is SpellDuration.BATTLE))
    return (PcOngoingBattleEndProof(state.round_state,tuple(instance.id for instance in instances),
        tuple(effect for instance in instances for effect in instance.effect_ids),
        feared_foe_task_ids=disguises,weather_task_ids=weather)
        if instances or ageing or hazards or disguises or weather else None)


def _test_updates(state,proof):
    from towr.domain.pc_magic_actor_models import actor_magic_update
    from towr.domain.pc_fate_test_models import validate_pc_test_fate
    from towr.domain.pc_melee_result_models import _party_update,pc_after_test
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import CharacterInjuryState
    actor=proof.actor_id;updates=actor_magic_update(state,actor,proof.result.state)
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    injury=(pc_injury_after_hand_use(state,actor,CombatActionKind.IMPROVISE,())
        if type(proof) is PcOngoingDispelTestProof else pc_actor_injury(state,actor))
    if actor in state.source.pc_activation_order:
        _,fate=validate_pc_test_fate(state,actor,Skill.WILLPOWER,guarded_magic_willpower_test(proof.request),
            proof.result.test,proof.fate_decline,proof.glorious)
        updates['party']=_party_update(state,actor,injury=pc_after_test(state,actor,injury),fate=fate,magic=proof.result.state)
    elif type(pc_actor_injury(state,actor)) is CharacterInjuryState:
        from towr.domain.pc_npc_champion_models import npc_champion_after_test,npc_champion_updates
        updates.update(npc_champion_updates(state,actor,injury=npc_champion_after_test(state,actor,injury)))
    return updates


class _OngoingView:
    def __init__(self,state,history):self._state=state;self.history=history
    def __getattr__(self,name):return getattr(self._state,name)


def refresh_ongoing_npc_resilience(state,history):
    from towr.domain.pc_npc_resilience_models import npc_current_resilience
    view=_OngoingView(state,history)
    def body(snapshot):
        return replace(snapshot,state=replace(snapshot.state,
            current_resilience=npc_current_resilience(view,snapshot.state.actor_id)))
    return dict(enemies=tuple(body(row) for row in state.enemies),
        companions=tuple(replace(row,snapshot=body(row.snapshot)) for row in state.companions),
        summons=tuple(row if row.vanished else replace(row,snapshot=body(row.snapshot)) for row in state.summons),
        reinforcements=tuple(row if row.departed else replace(row,snapshot=body(row.snapshot)) for row in state.reinforcements))


def project_ongoing_step(state,proof):
    return replace(state,**project_ongoing_step_updates(state,proof))


def project_ongoing_step_updates(state,proof):
    from towr.domain.pc_melee_result_models import _ready
    from towr.domain.pc_magic_models import consume_magic_modifiers,PcMagicPending
    from towr.domain.pc_magic_actor_models import actor_magic_update
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:
        raise ValueError('mandatory real effects must finish before ongoing spell continuation')
    history=(*state.history,proof)
    if type(proof) is PcOngoingBattleEndProof:
        _same(proof,expected_ongoing_battle_end(state))
        from towr.domain.pc_curse_of_years_models import end_temporary_ageing
        expired = (*proof.feared_foe_task_ids,*proof.weather_task_ids)
        notes = tuple(note for note in state.magic_notes if note.id not in expired)
        return end_temporary_ageing(state, dict(history=history,magic_notes=notes,
            **refresh_ongoing_npc_resilience(state,history)))
    if type(proof) is PcOngoingDispelTestProof:
        _ready(state)
        _same(proof,complete_ongoing_dispel_test(state,proof.instance_id,proof.result.test,proof.fate_decline,proof.glorious))
        return dict(history=history,ongoing_dispel_window=PcOngoingDispelWindow(proof),
            magic_modifiers=consume_magic_modifiers(state.magic_modifiers,proof),**_test_updates(state,proof))
    if type(proof) is PcOngoingMaintenanceProof:
        _same(proof,complete_ongoing_maintenance(state,proof.result.test,proof.fate_decline,proof.glorious))
        return dict(history=history,ongoing_dispel_window=replace(state.ongoing_dispel_window,maintenance=proof),
            magic_modifiers=consume_magic_modifiers(state.magic_modifiers,proof),**_test_updates(state,proof))
    if type(proof) is PcOngoingDispelCommitProof:
        _same(proof,build_ongoing_dispel_commit(state))
        _same(state.round_state,state.ongoing_dispel_window.start.round_state)
        # Ending the instance first changes only its derived protection; all
        # other spell sources, physical equipment and actual Wounds survive.
        magic=(proof.result.source.dispelling.state if proof.dispelling_pool is None else proof.dispelling_pool.state)
        return dict(history=history,round_state=proof.result.round_state,ongoing_dispel_window=None,
            **refresh_ongoing_npc_resilience(state,history),**actor_magic_update(state,proof.actor_id,magic))
    if type(proof) is PcOngoingMiscastProof:
        _same(proof,expected_ongoing_miscast(state))
        return dict(history=history,magic_pending=PcMagicPending(proof.actor_id,proof.action_id,(),
            proof.preparation.follow_ups[-1]),**actor_magic_update(state,proof.actor_id,proof.preparation.state))
    raise TypeError('unknown ongoing spell proof')


def validate_ongoing_state(state):
    from towr.domain.pc_bound_object_models import validate_bound_object_history
    validate_bound_object_history(state)
    pending=None
    for proof in state.history:
        if type(proof) is PcOngoingDispelTestProof:
            if pending is not None:raise ValueError('another dispel attempt cannot replace the actual pending Test')
            pending=PcOngoingDispelWindow(proof)
        elif type(proof) is PcOngoingMaintenanceProof:
            if pending is None or pending.maintenance is not None:raise ValueError('maintenance is detached or repeated')
            pending=replace(pending,maintenance=proof)
        elif type(proof) is PcOngoingDispelCommitProof:
            if pending is None:raise ValueError('ongoing dispel commit lost its actual Test')
            _same(proof,replace(proof))
            _same(proof.result.source.dispelling,pending.start.result)
            _same(proof.result.source.maintaining,pending.maintenance.result if pending.maintenance is not None else None)
            _same(proof.result.source.round_state,pending.start.round_state)
            if proof.result.source.instance.id!=pending.start.instance_id:raise ValueError('dispel commit replaced its actual spell')
            pending=None
    _same(state.ongoing_dispel_window,pending)
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    if state.source.ongoing_spells or any(cast.spell_id is PcSpellId.OAKEN_SHIELD
            for cast in completed_casting_proofs(state.history)):
        from towr.domain.pc_npc_resilience_models import npc_current_resilience
        for enemy in state.enemies:_same(enemy.state.current_resilience,npc_current_resilience(state,enemy.state.actor_id))
