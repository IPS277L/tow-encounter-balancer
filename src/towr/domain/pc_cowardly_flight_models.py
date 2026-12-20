"""The native retreat and resistance phases of PG1.4 VIII162."""
from dataclasses import replace

from towr.domain.condition_models import Condition, EffectApplicationRequest, EffectClassification
from towr.domain.magic_models import COWARDLY_FLIGHT_SPELL_DEFINITION
from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition, wizard_knows_spell
from towr.domain.pc_magic_miscast_plan import PcMagicTask, PcMagicTaskKind
from towr.domain.resolution_models import CowardlyFlightWillpowerRequest, GiveGroundRequest
from towr.domain.test_models import Skill, TestResult
from towr.rules.cowardly_flight_resolution import complete_cowardly_flight_willpower
from towr.rules.effect_resolution import resolve_effect_application


CURSE_RULE_ID = COWARDLY_FLIGHT_SPELL_DEFINITION.rule_id


def curse_application(state, target, identifier):
    from towr.domain.pc_undead_minion_models import pc_undead_psychological_immunities
    return resolve_effect_application(EffectApplicationRequest(identifier+':source', CURSE_RULE_ID,
        EffectClassification.PSYCHOLOGICAL,
        pc_undead_psychological_immunities(state,target)))


def cowardly_flight_plan(state, caster, enemies, potency, maximum_targets):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_give_ground_models import pc_give_ground_context
    from towr.domain.pc_magic_models import SpellChoice, spell_effect_potency, _magic_body_view
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange

    spell = PcSpellId.CURSE_OF_COWARDLY_FLIGHT
    definition = pc_spell_definition(spell)
    field = state.battlefield
    groups = {}
    for target in enemies:
        if field is not None and battlefield_range(field, caster, target) is RangedWeaponRange.EXTREME:
            continue
        zone = state.source.facts.zone_id if field is None else field.spatial.placement_for(target).zone_id
        value = 0.0
        view, recipient = _magic_body_view(state,target)
        effective = spell_effect_potency(view, recipient, definition, potency)
        if effective and not curse_application(view, recipient, 'tactics:curse').blocked:
            injury = pc_actor_injury(view, recipient)
            if not injury.conditions.has(Condition.BROKEN) and injury.conditions.immunity(Condition.BROKEN) is None:
                value += 0.8 * effective
            if pc_give_ground_context(view, recipient, None, allow_friendly_source=True).can_leave:
                value += 0.5
        groups.setdefault(zone, []).append((target, value))
    eligible = (group for group in groups.values() if maximum_targets is None or len(group) <= maximum_targets)
    selected = max(eligible, key=lambda group: sum(value for _, value in group), default=())
    return SpellChoice(spell, tuple(target for target, _ in selected),
        sum(value for _, value in selected)) if selected else SpellChoice()


def cowardly_flight_tasks(state, effects):
    from towr.domain.pc_bilocation_combat import bilocation_body_owners
    owners = bilocation_body_owners(state)
    affected = tuple(effect for effect in effects
        if not curse_application(state, owners.get(effect.target_id,effect.target_id), effect.resolution_id).blocked)
    return (
        *(PcMagicTask(effect.resolution_id+':give-ground', PcMagicTaskKind.CURSE_RETREAT, effect.target_id)
            for effect in affected),
        *(PcMagicTask(effect.resolution_id, PcMagicTaskKind.CURSE_RESISTANCE, effect.target_id, effect.potency)
            for effect in affected),
    )


def curse_retreat(state, task):
    from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_character_body
    from towr.domain.pc_give_ground_models import pc_give_ground_context
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_terminal_body_models import terminal_body_allows_movement
    actor = task.target_id
    if (type(pc_actor_injury(state, actor)) is CharacterInjuryState
            and not terminal_body_allows_movement(pc_actor_character_body(state, actor))):
        return None
    if pc_give_ground_context(state, task.target_id, None, allow_friendly_source=True).can_leave:
        return GiveGroundRequest(task.id, rule_id=CURSE_RULE_ID)
    return None


def curse_resistance(state, task):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.pc_scrutiny_models import _social_test

    actor = task.target_id
    injury = pc_actor_injury(state, actor)
    if _confirmed_dead(state, actor, injury):
        return None
    identifier = task.id+':willpower'
    test = _social_test(state, actor, identifier, Skill.WILLPOWER, state.magic_pending.caster_id,
        sight_required=False, honour=False)
    return CowardlyFlightWillpowerRequest(identifier, actor, task.value, test, injury,
        curse_application(state, actor, task.id), CURSE_RULE_ID)


def project_curse_resistance(state, proof):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_morr_body_models import MorrPhysicalView

    request = curse_resistance(state, proof.task)
    if request is None:
        if proof != PcMagicEffectProof(proof.task):
            raise ValueError('a dead creature cannot resist Cowardly Flight')
        return {}
    if (type(proof.result) is not TestResult or proof.result.honour_bound is not None
            or proof.previous_injury is not None or proof.decision is not None or proof.gm_disposition is not None):
        raise ValueError('Cowardly Flight needs the actual recipient’s Willpower result')
    updates = {}
    test = project_distract_test(state, updates, request.target_id, Skill.WILLPOWER,
        request.test, proof.result, proof.fate_decline, proof.glorious)
    body = pc_actor_injury(MorrPhysicalView(state, updates), request.target_id)
    result = complete_cowardly_flight_willpower(replace(request, test=test, target_state=body), proof.result)
    _put_injury(state, updates, request.target_id, result.state)
    return updates


def validate_formal_willpower_profiles(party, allies, enemies, *, opposing_wizards=()):
    from towr.domain.pc_book_npc_test_sources import book_beast_distract_profile

    def knows(wizard):
        return any(wizard_knows_spell(wizard,spell)
            for spell in (PcSpellId.CURSE_OF_COWARDLY_FLIGHT,PcSpellId.MIND_RAZOR))

    def components(rows):
        return (row.definition.generated_components for row in rows)

    def check(rows):
        for row in rows:
            owner = row.definition.generated_components
            if owner is not None:
                try:
                    owner.willpower_profile
                except ValueError as error:
                    raise ValueError('formal spell target requires actual NPC Reason and Willpower') from error
            elif book_beast_distract_profile(row.definition, Skill.WILLPOWER) is None:
                raise ValueError('formal spell target requires an actual NPC Willpower profile')

    if any(knows(row.wizard) for row in party) or any(
            knows(owner.wizard) for owner in components(allies) if owner is not None):
        check(enemies)
    if any(knows(wizard) for wizard in (*opposing_wizards,
            *(owner.wizard for owner in components(enemies) if owner is not None))):
        for row in party:
            try:
                row.willpower_profile
            except ValueError as error:
                raise ValueError('formal spell target requires actual PC Reason and Willpower') from error
        check(allies)
