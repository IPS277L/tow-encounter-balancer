"""Finite scene subjects for Spiteseer and Touched by the Winds."""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill, TestProfile
from towr.domain.pc_truthbound_models import PcSpeechIntent, allowed_spoken_words, validate_speech_intent

SPITESEER_RULE_ID = 'RULE-TALENT-002:spiteseer'
INSTINCTIVE_SPITE_PREFIX = SPITESEER_RULE_ID + ':instinct:'


class ArcaneObservationKind(str, Enum):
    SPITE = 'spite'
    BARGAIN = 'bargain'
    SPELL = 'spell'
    ITEM = 'item'


@dataclass(frozen=True, slots=True)
class PcSpite:
    id: str
    zone: int
    illusory_concealment: bool = False
    willpower: TestProfile | None = None

    def __post_init__(self):
        if type(self.id) is not str or not self.id.strip() or type(self.zone) is not int:
            raise ValueError('a declared spite needs its identity and ground Zone')
        if type(self.illusory_concealment) is not bool:
            raise TypeError('a spite requires its actual illusion fact')
        if self.willpower is not None:
            if type(self.willpower) is not TestProfile:
                raise TypeError('opposing spites require an exact real Willpower profile')
            replace(self.willpower)


@dataclass(frozen=True, slots=True)
class SpiteBargain:
    reason: str
    payment: str
    help: str
    payment_confirmed: bool
    opposed: bool = False
    difficulty: int = 0
    speech_intent: PcSpeechIntent | None = None

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.reason, self.payment, self.help)):
            raise ValueError('a spite bargain needs the actual credible reason, price and requested help')
        if type(self.payment_confirmed) is not bool or type(self.opposed) is not bool:
            raise TypeError('a spite bargain requires explicit GM decisions')
        if type(self.difficulty) is not int:
            raise TypeError('Persuade difficulty requires an exact dice modifier')
        validate_speech_intent(self.speech_intent,self.reason)


@dataclass(frozen=True, slots=True)
class PcArcaneObservation:
    id: str
    actor_id: str
    round_number: int
    kind: ArcaneObservationKind
    target_id: str
    gm_confirmation_id: str
    skill: Skill | None = None
    bargain: SpiteBargain | None = None
    item_illusion: bool = False
    contact_confirmed: bool = False
    observe_casting: bool = False

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in
                (self.id, self.actor_id, self.target_id, self.gm_confirmation_id)):
            raise ValueError('arcane observation requires actual actor, subject and GM facts')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('arcane observation requires an actual round')
        if type(self.kind) is not ArcaneObservationKind or any(type(value) is not bool for value in (
                self.item_illusion, self.contact_confirmed, self.observe_casting)):
            raise TypeError('arcane observation requires exact observation facts')
        if self.kind is ArcaneObservationKind.BARGAIN:
            if (type(self.bargain) is not SpiteBargain or type(self.skill) is not Skill
                    or self.skill not in (Skill.CHARM, Skill.LEADERSHIP)):
                raise ValueError('a spite bargain requires Charm or Leadership and GM bargain facts')
            replace(self.bargain)
        elif self.bargain is not None or self.skill is not None:
            raise ValueError('only Persuade supplies the selected social skill and price')
        if (self.item_illusion or self.contact_confirmed) and self.kind is not ArcaneObservationKind.ITEM:
            raise ValueError('item concealment and contact belong to a magical item observation')
        if self.observe_casting and (self.kind is not ArcaneObservationKind.SPELL or self.actor_id == self.target_id):
            raise ValueError('off-turn observation requires a different actual caster')


def validate_arcane_scene(scene, last_zone):
    from towr.domain.pc_improvised_spell_models import PcImprovisedSpell
    for rows, cls in ((scene.spites, PcSpite), (scene.arcane_observations, PcArcaneObservation),
            (scene.improvised_spells, PcImprovisedSpell)):
        if type(rows) is not tuple or any(type(row) is not cls for row in rows):
            raise TypeError('arcane scene sources must retain immutable typed facts')
        for row in rows:
            replace(row)
        if len({row.id for row in rows}) != len(rows):
            raise ValueError('arcane scene sources require unique IDs')
    if any(not -3 <= spite.zone <= last_zone for spite in scene.spites):
        raise ValueError('a spite must occupy an actual ground Zone')
    if any(not -3 <= zone <= last_zone for spell in scene.improvised_spells for zone in spell.extra_zones):
        raise ValueError('an extended Improvised Spell must name actual ground Zones')
    spites = {spite.id: spite for spite in scene.spites}
    for observation in scene.arcane_observations:
        if observation.kind in (ArcaneObservationKind.SPITE, ArcaneObservationKind.BARGAIN):
            spite = spites.get(observation.target_id)
            if spite is None or observation.bargain is not None and observation.bargain.opposed and spite.willpower is None:
                raise ValueError('observation requires its declared spite and actual opposing profile')
    if {row.id for row in scene.arcane_observations} & {row.id for row in scene.investigation_opportunities}:
        raise ValueError('arcane and ordinary opportunities must have distinct IDs')
    if any(row.id.startswith(INSTINCTIVE_SPITE_PREFIX)
            for row in (*scene.arcane_observations, *scene.investigation_opportunities)):
        raise ValueError('observation ID is reserved for instinctive awareness')
    attempts = [(row.actor_id,row.target_id,row.round_number) for row in scene.arcane_observations
        if row.observe_casting]
    if len(set(attempts)) != len(attempts):
        raise ValueError('one off-turn observation per observer, caster and round')


def validate_arcane_actors(scene, ids, max_rounds, descriptions, definitions, player_ids):
    from towr.domain.pc_distraction_models import distract_skill_profile
    if scene is None:
        return
    spites = {spite.id: spite for spite in scene.spites}
    for row in scene.arcane_observations:
        if row.actor_id not in ids or row.round_number > max_rounds:
            raise ValueError('arcane observation requires an actual actor and round')
        skill = row.skill
        if row.kind is ArcaneObservationKind.SPELL:
            if row.target_id not in ids:
                raise ValueError('spell observation requires an actual caster or subject')
            skill = Skill.AWARENESS
        elif row.kind is ArcaneObservationKind.SPITE and spites[row.target_id].illusory_concealment:
            skill = Skill.AWARENESS
        if skill is not None and row.actor_id in descriptions:
            distract_skill_profile(descriptions[row.actor_id], skill)
    from towr.domain.pc_spite_bargain_help_models import validate_spite_bargain_help_actors
    from towr.domain.pc_arcane_observation_help_models import validate_arcane_observation_help_actors
    validate_spite_bargain_help_actors(scene, ids, player_ids, descriptions)
    validate_arcane_observation_help_actors(scene, ids, player_ids, descriptions)
    for row in scene.improvised_spells:
        if row.actor_id not in ids or row.target_id not in ids:
            raise ValueError('an Improvised Spell requires actual caster and target participants')
        if row.duration is not None and not set(row.duration.accessible_actor_ids) <= set(ids):
            raise ValueError('spell dispelling access must refer to actual participants')
        if row.actor_id in descriptions:
            distract_skill_profile(descriptions[row.actor_id], Skill.WILLPOWER)
        if row.hazard is not None:
            targets = (tuple(actor for actor in descriptions
                if row.affects_side(row.actor_id in player_ids,actor in player_ids))
                if row.area_effect else (row.target_id,))
            for target in targets:
                if target not in descriptions:
                    continue
                skill = row.hazard.avoidance_skill
                definition = definitions.get(target)
                if definition is not None and any(option.skill is skill for option in definition.protection):
                    continue
                distract_skill_profile(descriptions[target], skill, definition=definition)


def _spite_near(state, actor, spite):
    spatial = state.battlefield.spatial
    from towr.domain.pc_battlefield_models import _zone_distance
    zone = f'{state.source.facts.zone_id}:zone:{spite.zone}'
    return _zone_distance(spatial.graph, spatial.placement_for(actor).zone_id, zone) <= 1


def instinctive_spite_observation(state, actor, discovered):
    from towr.domain.talent_actor_models import actor_has_talent
    if not state.source.battlefield.spites or not actor_has_talent(state, actor, TalentId.SPITESEER):
        return None
    for spite in state.source.battlefield.spites:
        if not spite.illusory_concealment and spite.id not in discovered and _spite_near(state, actor, spite):
            identifier = f'{INSTINCTIVE_SPITE_PREFIX}{len(actor)}:{actor}:{spite.id}'
            return PcArcaneObservation(identifier, actor, state.round_state.round_number,
                ArcaneObservationKind.SPITE, spite.id, spite.id)
    return None


def _spell_present(state, actor):
    from towr.domain.pc_ongoing_spell_models import ongoing_armour_sources
    from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
    from towr.domain.pc_magic_actor_models import actor_magic_capable, actor_magic_state
    if actor_magic_capable(state, actor):
        magic = actor_magic_state(state, actor)
        if magic.casting_lore_id is not None or magic.ring_casting_active:
            return True
    return bool(ongoing_armour_sources(state, actor) or any(effect.target_id == actor
        for row in pc_cast_spell_lifetimes(state) for effect in row.active_effects))


def _touching_magic_item(state, actor, item_id, *, contact_confirmed):
    from towr.domain.pc_actor_models import pc_actor_inventory
    from towr.domain.weapon_catalog import weapon_profile
    from towr.domain.weapon_inventory_models import WeaponItemLocation
    from towr.domain.pc_arcane_casting_models import is_staff_of_power, actor_arcane_items
    inventory = pc_actor_inventory(state, actor)
    if inventory is not None and any((row.id == item_id or
            row.initial_actor_id == actor and row.source_item_id == item_id and row.source.quantity == 1)
            and (weapon_profile(row.kind).magical or is_staff_of_power(state,row))
            and (row.location is WeaponItemLocation.HELD
                or contact_confirmed and row.location is WeaponItemLocation.CARRIED) for row in inventory.items):
        return True
    from towr.domain.armour_models import MAGICAL_BODY_ARMOUR, HelmetKind, ShieldKind
    from towr.domain.pc_armour_models import actor_armour
    loadout = actor_armour(state,actor)
    if loadout is not None and loadout.shield is ShieldKind.BRIARROOT and item_id == ShieldKind.BRIARROOT.value:
        if actor in state.source.pc_activation_order:
            from towr.domain.pc_shield_models import pc_has_working_shield
            return pc_has_working_shield(state.participant(actor))
        from towr.domain.pc_npc_weapon_inventory import npc_has_working_shield
        return npc_has_working_shield(state,actor)
    if not contact_confirmed:
        return False
    if actor in state.source.pc_activation_order:
        stock = state.participant(actor).potions
    else:
        from towr.domain.pc_npc_potion_models import npc_potion_stock
        stock = npc_potion_stock(state,actor)
    if any(row.id == item_id for row in stock):
        return True
    from towr.domain.pc_magic_actor_models import source_actor_wizard
    from towr.domain.pc_tool_models import actor_tools
    from towr.domain.tool_inventory_models import ToolKind
    for book in actor_tools(state,actor).items:
        if (book.kind is not ToolKind.GRIMOIRE or book.id!=item_id
                or book.location not in (WeaponItemLocation.HELD,WeaponItemLocation.CARRIED)
                or book.initial_actor_id not in (*state.source.pc_activation_order,*state.source.npc_activation_order)):
            continue
        wizard=source_actor_wizard(state.source,book.initial_actor_id)
        if wizard is not None and wizard.arcane_items.book_of_ashur==book.source_item_id:
            return True
    from towr.domain.pc_dispel_scroll_models import used_dispel_scroll_ids
    arcane = actor_arcane_items(state,actor)
    if arcane is not None:
        if item_id == arcane.book_of_ashur:
            from towr.domain.pc_grimoire_models import _book_item
            book = _book_item(state,actor,item_id)
            if book is not None and book.location in (WeaponItemLocation.HELD,WeaponItemLocation.CARRIED):
                return True
        if item_id in arcane.dispel_scrolls and item_id not in used_dispel_scroll_ids(state,actor):
            return True
    return loadout is not None and (
        any(item_id == armour.value for armour in loadout.body if armour in MAGICAL_BODY_ARMOUR)
        or loadout.helmet is HelmetKind.HUNT and item_id == HelmetKind.HUNT.value)


def arcane_observation_skill(state, observation):
    """False denotes a missing prerequisite; None denotes an incidental discovery."""
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_investigation_models import PcInvestigationProof
    from towr.domain.talent_actor_models import actor_has_talent
    actor = observation.actor_id
    if observation.kind in (ArcaneObservationKind.SPITE, ArcaneObservationKind.BARGAIN):
        if not actor_has_talent(state, actor, TalentId.SPITESEER):
            return False
        spite = next(row for row in state.source.battlefield.spites if row.id == observation.target_id)
        if not _spite_near(state, actor, spite):
            return False
        if observation.kind is ArcaneObservationKind.SPITE:
            return Skill.AWARENESS if spite.illusory_concealment else None
        known = not spite.illusory_concealment or any(
            type(proof := pc_melee_proof_event(entry)) is PcInvestigationProof and proof.discovered
            and type(proof.opportunity) is PcArcaneObservation and proof.opportunity.kind is ArcaneObservationKind.SPITE
            and proof.actor_id == actor and proof.opportunity.target_id == spite.id for entry in state.history)
        return observation.skill if known and spoken_bargain_reason(state,observation) is not None else False
    if not actor_has_talent(state, actor, TalentId.TOUCHED_BY_THE_WINDS):
        from towr.domain.pc_arcane_sight_models import pc_arcane_sight
        if observation.kind is not ArcaneObservationKind.SPELL or pc_arcane_sight(state,actor) is None:
            return False
    if observation.observe_casting:
        window = state.casting_window
        return Skill.AWARENESS if window is not None and window.start.actor_id == observation.target_id else False
    if observation.kind is ArcaneObservationKind.ITEM:
        return None if not observation.item_illusion and _touching_magic_item(state, actor, observation.target_id,
            contact_confirmed=observation.contact_confirmed) else False
    if observation.target_id not in {row.entity_id for row in state.battlefield.spatial.placements}:
        return False
    return Skill.AWARENESS if _spell_present(state, observation.target_id) else False


def spoken_bargain_reason(state, observation):
    bargain = observation.bargain
    if bargain is None:
        return None
    return allowed_spoken_words(state,observation.actor_id,bargain.reason,bargain.speech_intent)
