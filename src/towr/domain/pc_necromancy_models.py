"""Creature eligibility and combat effects for PG1.4 VIII172–173."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.faith_undead_prayer_models import UndeadMind
from towr.domain.movement_models import MovementSpeed
from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition
from towr.domain.test_models import DiceModifier

if TYPE_CHECKING:
    from towr.domain.pc_spell_recast_models import PcRecastSpellRelease
    from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState
    from towr.domain.pc_magic_miscast_plan import PcMagicTask
    from towr.domain.pc_magic_models import PcCastingProof


DESTROY_UNDEAD_RULE_ID = 'RULE-SPELL-005:destroy-undead'
VANHEL_RULE_ID = 'RULE-SPELL-005:vanhels-danse-macabre'
VANHEL_MELEE_DIE = DiceModifier(VANHEL_RULE_ID, 1)


def scene_undead_creature(scene, actor):
    return None if scene is None else next((row for row in scene.undead_creatures if row.actor_id == actor), None)


def validate_undead_creatures(scene, actors, creature_sources=()):
    if scene is None:
        return
    from towr.domain.faith_creature_source_models import FullCreatureSource
    from towr.domain.pc_mount_models import RiderKind
    sources = dict(creature_sources)
    from towr.domain.pc_vampire_models import vampire_source
    context = scene.faith_context
    portal = None if context is None else context.portal_scene
    minds = {} if portal is None else {row.actor_id: row.mind for row in portal.undead_minds}
    for actor,source in sources.items():
        bands = getattr(source,'brute_wounds',None)
        if bands is not None and bands.undead_warlord:
            if (context is not None and context.undead_status(actor) is False
                    or minds.get(actor,UndeadMind.SENTIENT) is not UndeadMind.SENTIENT):
                raise ValueError('Undead Warlord requires its actual sentient undeath')
        support = getattr(source,'support',None)
        if type(source) is FullCreatureSource:
            from towr.domain.npc_support_models import npc_support_source
            support = npc_support_source(source.definition)
        if (vampire_source(support) or any(getattr(support,flag,False) for flag in ('my_will_be_done','nehekharan_immortal','curse_of_necropolis'))
                or getattr(source,'rider_kind',None) in (RiderKind.TOMB_KING,RiderKind.LICHE)) and (
                context is not None and context.undead_status(actor) is False
                or minds.get(actor,UndeadMind.SENTIENT) is not UndeadMind.SENTIENT):
            raise ValueError('Nehekharan Immortal requires its actual sentient undeath')
    for row in scene.undead_creatures:
        if row.actor_id not in actors:
            raise ValueError('undeath must name an actual guaranteed participant')
        if (context is not None and context.undead_status(row.actor_id) is False
                or minds.get(row.actor_id, row.mind) is not row.mind):
            raise ValueError('undeath cannot contradict the confirmed Faith creature')
        source = sources.get(row.actor_id)
        if getattr(getattr(source,'brute_wounds',None),'undead_warlord',False) and row.mind is not UndeadMind.SENTIENT:
            raise ValueError('Undead Warlord is a sentient undead creature')
        support = getattr(source,'support',None)
        if type(source) is FullCreatureSource:
            from towr.domain.npc_support_models import npc_support_source
            support = npc_support_source(source.definition)
        if (vampire_source(support) or any(getattr(support,flag,False) for flag in ('my_will_be_done','nehekharan_immortal','curse_of_necropolis'))
                or getattr(source,'rider_kind',None) in (RiderKind.TOMB_KING,RiderKind.LICHE)) and (
                row.mind is not UndeadMind.SENTIENT or row.form is not None):
            raise ValueError('Nehekharan Immortal is a sentient undead ruler')
        if type(source) is FullCreatureSource and (not source.undead
                or row.speed is not None and row.speed is not source.speed):
            raise ValueError('undeath cannot contradict the complete creature source')


def _undead_identity(state, actor):
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    from towr.domain.pc_summon_registry_models import pc_creature_undead_status
    from towr.domain.pc_undead_minion_models import pc_undead_minion_source
    from towr.domain.pc_brute_ability_models import actor_is_undead_warlord
    from towr.domain.pc_nehekharan_models import nehekharan_immortal
    from towr.domain.pc_vampire_models import actor_vampire
    if actor_is_undead_warlord(state,actor) or nehekharan_immortal(state,actor) or actor_vampire(state,actor):
        return True, UndeadMind.SENTIENT, None
    arrival = pc_reinforcement(state, actor)
    if arrival is not None and arrival.source.undead_mind is not None:
        return True, arrival.source.undead_mind, arrival.source.undead_form
    from towr.domain.pc_monstrosity_models import undead_monstrosity
    if undead_monstrosity(state, actor):
        return True, UndeadMind.MINDLESS, None
    if pc_undead_minion_source(state, actor) is not None:
        return True, UndeadMind.MINDLESS, None  # The steed is an Undead Minion, not a Skeleton profile.
    scene = state.source.battlefield
    fact = scene_undead_creature(scene, actor)
    if fact is not None:
        return True, fact.mind, fact.form
    status = pc_creature_undead_status(state, actor)
    if status is not True:
        return status, None, None
    arrival = pc_reinforcement(state, actor)
    if arrival is not None:
        return True, arrival.source.undead_mind, arrival.source.undead_form
    context = None if scene is None else scene.faith_context
    portal = None if context is None else context.portal_scene
    mind = None if portal is None else next((row.mind for row in portal.undead_minds if row.actor_id == actor), None)
    return True, mind, None


def destroy_undead_kind(state, actor):
    from towr.domain.pc_magic_models import _is_monstrosity
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    status, mind, _ = _undead_identity(state, actor)
    if status is not True:
        return None
    if mind is UndeadMind.SENTIENT or _is_monstrosity(state, actor):
        return PcMagicTaskKind.DAMAGE
    if mind is UndeadMind.MINDLESS:
        return PcMagicTaskKind.DESTROY_UNDEAD
    return None


def destroy_undead_cast(history, task):
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    return next((cast for cast in reversed(completed_casting_proofs(history))
        if cast.spell_id is PcSpellId.DESTROY_UNDEAD and cast.targets is not None
        and any(effect.resolution_id == task.id and (effect.target_id == task.target_id
                or task.bilocation_target is not None
                and task.bilocation_target.effect.caster_id == task.target_id)
            for effect in cast.targets.follow_ups)), None)


def destroyed_undead_injury(injury, task):
    from towr.domain.injury_models import CharacterInjuryState, ProfileDirectDeathCause
    if type(injury) is CharacterInjuryState:
        return replace(injury, dead=True)
    return replace(injury, defeated=True, defeat_cause=ProfileDirectDeathCause(task.id, DESTROY_UNDEAD_RULE_ID))


@dataclass(frozen=True, slots=True)
class MorrNecromanticDestruction:
    battle_id: str
    cast: PcCastingProof | PcRecastSpellRelease
    task: PcMagicTask
    previous_state: CharacterInjuryState | ProfileInjuryState

    def __post_init__(self):
        from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState, injury_is_defeated
        from towr.domain.pc_magic_miscast_plan import PcMagicTask, PcMagicTaskKind
        from towr.domain.pc_magic_models import PcCastingProof
        from towr.domain.pc_spell_recast_models import PcRecastSpellRelease
        if (type(self.battle_id) is not str or not self.battle_id.strip()
                or type(self.cast) not in (PcCastingProof, PcRecastSpellRelease) or type(self.task) is not PcMagicTask
                or self.task.kind is not PcMagicTaskKind.DESTROY_UNDEAD
                or destroy_undead_cast((self.cast,), self.task) is not self.cast
                or type(self.previous_state) not in (CharacterInjuryState, ProfileInjuryState)
                or injury_is_defeated(self.previous_state)):
            raise ValueError('Morr protection needs the actual released destruction and live body')

    @property
    def target_id(self):
        return self.task.target_id

    @property
    def source_id(self):
        return self.task.id

    @property
    def cause_key(self):
        return ('destroy-undead', self.source_id)

    @property
    def state(self):
        return destroyed_undead_injury(self.previous_state, self.task)

    @property
    def fatal(self):
        return True


def necromancy_plan(state, caster, spell, potency, priority, maximum_targets, *, recast=False):
    from towr.domain.injury_models import injury_is_defeated
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_injury, pc_actor_side
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_bilocation_combat import bilocation_body_owners, physical_spell_targets
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_magic_models import SpellChoice, _damage_value, _spell_target_ids, spell_effect_potency
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.pc_water_movement_models import water_physical_subjects
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange

    destructive = spell is PcSpellId.DESTROY_UNDEAD
    definition = pc_spell_definition(spell)
    side = pc_actor_side(state, caster)
    allies = pc_active_actor_ids(state, side)
    roster = pc_active_actor_ids(state) if recast and spell is PcSpellId.NPC_VANHELS_DANSE_MACABRE else allies
    if destructive:
        roster = pc_active_actor_ids(state) if recast else _spell_target_ids(state, caster)
    owners = bilocation_body_owners(state)
    positions = {body: body for body in physical_spell_targets(state, roster)}
    if state.battlefield is not None:
        for anchor in roster:
            positions.update((actor, anchor) for actor in water_physical_subjects(state, anchor) if actor != anchor)
    bands = tuple(RangedWeaponRange)
    limit = bands.index(RangedWeaponRange(definition.range.value))
    candidates = []
    for body in positions if priority is None else priority:
        if body not in positions:
            continue
        from towr.domain.pc_gullet_models import gullet_area_target_allowed
        if (body!=caster or destructive) and not gullet_area_target_allowed(state,caster,body):
            continue
        actor = owners.get(body, body)
        from towr.domain.pc_platter_models import platter_prevents_violence
        if destructive and platter_prevents_violence(state,caster,body):
            continue
        if injury_is_defeated(pc_actor_injury(state, actor)):
            continue
        if state.battlefield is not None:
            distance = battlefield_range(state.battlefield, caster, positions[body])
        elif destructive:
            distance = pc_enemy_range(state, caster, positions[body])
        else:
            distance = RangedWeaponRange.CLOSE
        if bands.index(distance) > limit:
            continue
        effective = spell_effect_potency(state, actor, definition, potency)
        if destructive:
            kind = destroy_undead_kind(state, actor)
            if kind is None:
                continue
            value = (0.0 if not effective else 1.25 if kind is PcMagicTaskKind.DESTROY_UNDEAD
                else _damage_value(state, spell, actor, effective))
        else:
            undead, _, form = _undead_identity(state, actor)
            if undead is not True or spell is PcSpellId.VANHELS_DANSE_MACABRE and form is None:
                continue
            sources = vanhel_effects(state, body)
            own_active = any(row.instance.caster_id == caster for row, _ in sources)
            value = (0.0 if own_active else 0.05 if sources else 0.65) if effective else 0.0
        candidates.append((body, value))
    if priority is None:
        candidates.sort(key=lambda row: -row[1])
    quota = potency if maximum_targets is None else min(potency, maximum_targets)
    chosen = candidates[:quota]
    return SpellChoice(spell, tuple(body for body, _ in chosen), sum(value for _, value in chosen)) if chosen else SpellChoice()


def vanhel_effects(state, actor):
    from towr.domain.pc_formal_buff_models import active_formal_sources
    return (*active_formal_sources(state,PcSpellId.VANHELS_DANSE_MACABRE,actor),
        *active_formal_sources(state,PcSpellId.NPC_VANHELS_DANSE_MACABRE,actor))


def vanhel_speed(state, actor, speed):
    if speed is MovementSpeed.FAST or not vanhel_effects(state, actor):
        return speed
    return MovementSpeed.NORMAL if speed is MovementSpeed.SLOW else MovementSpeed.FAST


def vanhel_melee_test(state, actor, test):
    from towr.domain.condition_models import Condition
    from towr.domain.pc_actor_models import pc_actor_injury
    if pc_actor_injury(state, actor).conditions.has(Condition.DRAINED):
        return test
    from towr.domain.pc_npc_necromancy_models import djaf_melee_modifiers
    modifiers=(*((VANHEL_MELEE_DIE,) if vanhel_effects(state,actor) else ()),*djaf_melee_modifiers(state,actor))
    return replace(test,dice_modifiers=(*test.dice_modifiers,*modifiers)) if modifiers else test
