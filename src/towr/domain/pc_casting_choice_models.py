"""Explicit pre-Test Mixing and voluntary pre-action Casting abandonment."""
from dataclasses import dataclass, replace

from towr.domain.magic_models import MIXING_WINDS_RULE_ID,NPC_SPELLCASTER_EXTRA_DICE_RULE_ID
from towr.domain.pc_bilocation_models import BilocationBody
from towr.domain.test_models import DiceModifier


@dataclass(frozen=True, slots=True)
class PcCastingAbandonment:
    actor_id: str
    round_number: int
    body: BilocationBody | None = None
    cast_before_miscast: bool = False

    def __post_init__(self):
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise TypeError('Casting choice requires its actual actor')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Casting choice requires its actual round')
        if self.body is not None and type(self.body) is not BilocationBody:
            raise TypeError('Casting choice requires its exact physical body')
        if type(self.cast_before_miscast) is not bool:
            raise TypeError('pre-Miscast release requires an explicit bool choice')


@dataclass(frozen=True, slots=True)
class PcMixingWinds:
    actor_id: str
    round_number: int
    dice: int
    body: BilocationBody | None = None

    def __post_init__(self):
        PcCastingAbandonment(self.actor_id, self.round_number, self.body)
        if type(self.dice) is not int or self.dice < 0:
            raise ValueError('Mixing the Winds requires a nonnegative exact number of dice')


def validate_casting_choices(scene):
    for rows, cls in ((scene.mixing_winds, PcMixingWinds),
                      (scene.casting_abandonments, PcCastingAbandonment)):
        if type(rows) is not tuple or any(type(row) is not cls for row in rows):
            raise TypeError('Casting choices require immutable typed scene declarations')
        keys = set()
        for row in rows:
            replace(row)
            key = row.actor_id, row.round_number, row.body
            if key in keys:
                raise ValueError('Casting choice cannot repeat for the same body and turn')
            keys.add(key)
            if row.body is not None and not any(
                    source.caster_id == row.actor_id for source in scene.bilocations):
                raise ValueError('Casting choice physical body requires a declared Bilocation')


def choice_wizard_compatible(wizard, *, human_required=False):
    return (wizard is not None and wizard.arcane_paraphernalia
            and (not human_required or wizard.origin == 'human' or _npc_spellcaster_source(wizard)))


def _npc_spellcaster_source(wizard):
    from towr.domain.npc_spellcasting_models import NpcSpellcastingProfile,NpcSpellcastingKind
    return type(wizard) is NpcSpellcastingProfile and wizard.kind in (NpcSpellcastingKind.NECROMANCER,NpcSpellcastingKind.COURT_ASTRONOMER,NpcSpellcastingKind.HERMIT_WITCH,NpcSpellcastingKind.DAEMONOLOGIST)


def abandonment_touched_lores(scene, actor):
    from towr.domain.pc_improvised_spell_models import ImprovisedTier
    return frozenset(spell.lore_id for spell in scene.improvised_spells
        if spell.actor_id == actor and spell.tier is ImprovisedTier.PETTY and spell.arcane_paraphernalia)


def casting_choice_compatible(wizard, talents, *, human_required=False, touched_lores=frozenset()):
    from towr.domain.touched_by_winds_models import touched_magic_lore
    return choice_wizard_compatible(wizard, human_required=human_required) or (
        not human_required and touched_magic_lore(talents) in touched_lores)


def validate_casting_choice_actors(scene, ids, max_rounds, sources, npc_definitions):
    """Source map omits generated positions until their complete scenario exists."""
    if scene is None:
        return
    for row in (*scene.mixing_winds, *scene.casting_abandonments):
        if row.actor_id not in ids or row.round_number > max_rounds:
            raise ValueError('Casting choice requires an actual source actor and round')
        if row.actor_id not in sources:
            continue
        member = sources[row.actor_id]
        wizard = getattr(member, 'wizard', None)
        if wizard is None:
            from towr.domain.npc_spellcasting_models import npc_spellcasting_profile
            from towr.domain.npc_support_models import npc_support_source
            supplied=npc_definitions.get(row.actor_id)
            wizard=npc_spellcasting_profile(getattr(member,'support',None) if supplied is None
                else npc_support_source(supplied))
        if type(row) is PcMixingWinds:
            if not choice_wizard_compatible(wizard, human_required=True):
                raise ValueError('Extra Casting dice require a Human Wizard or actual inherent Spellcaster')
        else:
            definition = npc_definitions.get(row.actor_id, member)
            if not casting_choice_compatible(wizard, getattr(definition, 'talents', ()),
                    touched_lores=abandonment_touched_lores(scene, row.actor_id)):
                raise ValueError('Casting abandonment requires a source able to cast')


def selected_casting_choice(state, actor, rows):
    turn = state.round_state.active_turn
    if turn is None or turn.actor_id != actor:
        return None
    from towr.domain.pc_bilocation_combat import declared_bilocation_placement
    return next((row for row in rows if row.actor_id == actor
        and row.round_number == state.round_state.round_number
        and declared_bilocation_placement(state, actor, row.body) == actor), None)


def apply_mixing_winds(state, actor, test):
    scene = state.source.battlefield
    row = None if scene is None else selected_casting_choice(state, actor, scene.mixing_winds)
    if row is None or not row.dice or test.automatic_failure_rule_id is not None:
        return test
    from towr.domain.condition_models import Condition
    from towr.domain.pc_generated_talents import actor_conditions
    from towr.domain.pc_magic_actor_models import actor_wizard
    wizard=actor_wizard(state,actor)
    if not choice_wizard_compatible(wizard, human_required=True):
        raise ValueError('Extra Casting dice require the actual Human Wizard or inherent Spellcaster')
    if actor_conditions(state, actor).has(Condition.DRAINED):
        return test
    regular_dice = test.profile.base_dice + sum(mod.amount for mod in test.dice_modifiers
        if not mod.bypasses_pool_cap)
    dice = min(row.dice, max(0, test.profile.maximum_dice - regular_dice))
    if not dice:
        return test
    rule=NPC_SPELLCASTER_EXTRA_DICE_RULE_ID if _npc_spellcaster_source(wizard) else MIXING_WINDS_RULE_ID
    return replace(test, dice_modifiers=(*test.dice_modifiers, DiceModifier(rule, dice)))


def expected_casting_abandonment(state):
    scene = state.source.battlefield
    turn = state.round_state.active_turn
    if scene is None or turn is None or turn.action_slots:
        return None
    row = selected_casting_choice(state, turn.actor_id, scene.casting_abandonments)
    if row is None:
        return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    from towr.domain.pc_magic_models import (PcMagicInterruptionProof, SpellChoice, spell_plan,
        resolve_native_spell_release, spell_release_lifetime, magic_hand)
    from towr.domain.pc_magic_actor_models import actor_magic_state, actor_wizard_level
    from towr.domain.pc_bilocation_combat import portal_physical_body_id, bilocation_can_release
    from towr.domain.magic_models import CastingAbandonmentRequest, CastingSpellSelection, SpellCastRequest
    from towr.domain.pc_spatial_illusion_models import spatial_illusion_definition
    from towr.domain.ongoing_spell_lifetime_models import AbandonedCastingLifetimeSource
    from towr.domain.pc_generated_talents import actor_conditions
    from towr.domain.condition_models import Condition
    from towr.domain.pc_armour_models import actor_bound_to_chivalric_combat
    from towr.rules.casting_interruption_resolution import abandon_casting
    body = portal_physical_body_id(state, turn.actor_id)
    identifier = pc_melee_action_id(state, turn.actor_id) + ':abandon:' + body
    if any(type(proof) is PcMagicInterruptionProof and proof.source_action_id == identifier
            for proof in state.history):
        return None
    actor = turn.actor_id
    magic = actor_magic_state(state, actor)
    if magic.casting_lore_id is None:
        return None
    choice = SpellChoice()
    if (row.cast_before_miscast and magic.miscast_dice and bilocation_can_release(state, actor)
            and magic_hand(state, actor) is not None
            and not actor_conditions(state, actor).has(Condition.DEFENCELESS)
            and not actor_bound_to_chivalric_combat(state, actor)):
        choice = spell_plan(state, actor, magic.latest_casting_roll_successes,
            lore_id=magic.casting_lore_id, available_successes=magic.casting_successes)
    from towr.domain.pc_improvised_spell_models import PcImprovisedSpell
    from towr.domain.pc_grimoire_models import ashur_readable
    from towr.domain.pc_arcane_casting_models import staff_of_power_bonus
    definition = spatial_illusion_definition(state, actor, choice.spell,
        use_ashur=type(choice.spell) is PcImprovisedSpell and ashur_readable(state,actor)) if choice.spell is not None else None
    selection = (CastingSpellSelection(definition.rule_id, definition.lore_id, definition.casting_value,
        potency_bonus=staff_of_power_bonus(state, actor))
        if definition is not None else None)
    result = abandon_casting(CastingAbandonmentRequest(identifier, actor, magic,
        actor_wizard_level(state, actor), selection))
    if selection is None:
        return PcMagicInterruptionProof(actor, identifier, result, result.preparation)
    source = next(value for value in result.preparation.follow_ups if type(value) is SpellCastRequest)
    preflight, targets = resolve_native_spell_release(state, identifier, source, definition, choice)
    lifetime = spell_release_lifetime(state, choice.spell, preflight, targets,
        AbandonedCastingLifetimeSource(result, state.round_state), state.round_state)
    return PcMagicInterruptionProof(actor, identifier, result, result.preparation,
        spell_id=choice.spell, targets=targets, ongoing_origin=lifetime, wind_zones=choice.wind_zones)
