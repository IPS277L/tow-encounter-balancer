"""One declared Dispel Scroll use belongs to one actual magical Willpower Test.

The Wizard's immutable source enumerates available scrolls by intended Test
identity. Only a paid or reactive Test receipt consumes that scroll.
"""
from dataclasses import replace

from towr.domain.condition_models import Condition
from towr.domain.magic_willpower_models import DISPEL_SCROLL_RULE_ID, MagicWillpowerPurpose
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import QualityModifier, TestQuality


def declared_dispel_scrolls(wizard):
    return () if wizard is None else wizard.arcane_items.dispel_scrolls


def used_dispel_scroll_ids(state, actor):
    from towr.domain.pc_countercasting_models import PcCountercastingProof
    from towr.domain.pc_ongoing_spell_models import PcOngoingDispelTestProof, PcOngoingMaintenanceProof
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    return frozenset(proof.request.test.id for row in state.history
        if type(proof := pc_melee_proof_event(row)) in (
            PcCountercastingProof, PcOngoingDispelTestProof, PcOngoingMaintenanceProof)
        and proof.request.actor_id == actor and proof.request.dispel_scroll)


def available_dispel_scroll(state, actor, test_id, purpose):
    from towr.domain.pc_magic_actor_models import actor_wizard
    from towr.domain.talent_actor_models import actor_has_talent
    declarations = declared_dispel_scrolls(actor_wizard(state, actor))
    if test_id not in declarations:
        return False
    if purpose is MagicWillpowerPurpose.MAINTAINING and not actor_has_talent(state, actor, TalentId.DISPELLER):
        # Maintenance is already available to the original caster. The
        # scroll grants no additional ability unless they know Dispeller.
        return False
    return test_id not in used_dispel_scroll_ids(state, actor)


def prepare_dispel_scroll(state, actor, test, purpose):
    if not available_dispel_scroll(state, actor, test.id, purpose):
        return test, False
    from towr.domain.pc_medical_models import effective_medical_injury
    from towr.domain.talent_actor_models import actor_has_talent
    if actor_has_talent(state, actor, TalentId.DISPELLER) and not effective_medical_injury(
            state, actor).conditions.has(Condition.DRAINED):
        test = replace(test, quality_modifiers=(*test.quality_modifiers,
            QualityModifier(DISPEL_SCROLL_RULE_ID, TestQuality.GLORIOUS)))
    return test, True


def declared_ongoing_scrolls(wizard, actor, round_number):
    """Admission shared by paid Help, generation and physical bindings."""
    prefix = f'r{round_number}:{actor}'
    prefixes = tuple(f'{prefix}{suffix}:dispelling:' for suffix in (
        '', ':bilocation:first', ':bilocation:second'))
    return tuple(identifier for identifier in declared_dispel_scrolls(wizard)
        if identifier.endswith(':willpower') and any(
            identifier.startswith(start) or f':{start}' in identifier for start in prefixes))


def future_scroll_for_instance(state, actor, instance_id):
    from towr.domain.pc_magic_actor_models import actor_wizard
    wizard = actor_wizard(state,actor)
    wanted = f':dispelling:{len(instance_id)}:{instance_id}:willpower'
    used = used_dispel_scroll_ids(state,actor)
    return any(identifier.endswith(wanted) and identifier not in used
        for number in range(state.round_state.round_number,state.source.max_rounds+1)
        for identifier in declared_ongoing_scrolls(wizard,actor,number))
