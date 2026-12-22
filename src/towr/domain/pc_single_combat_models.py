"""Explicit GM-confirmed single-combat source, ADR-0140D."""
from towr.domain.pc_demigryph_models import pc_kernel_attack_types
from dataclasses import dataclass


@dataclass(frozen=True,slots=True)
class PcSingleCombatPair:
    actor_id: str
    target_id: str

    def __post_init__(self):
        for name in ('actor_id','target_id'):
            value=getattr(self,name)
            if type(value) is not str or not value.strip():
                raise TypeError('single combat needs exact nonempty actor identifiers')
        if self.actor_id==self.target_id:
            raise ValueError('single combat requires two different actors')


def single_combat_active(state,actor,target):
    """Observe a complete isolated duel or an uninterrupted explicit GM pair."""
    from towr.domain.pc_gauntlet_models import gauntlet_pair_active
    if gauntlet_pair_active(state,actor,target):
        return True
    from towr.domain.pc_actor_models import pc_active_actor_ids
    live=set(pc_active_actor_ids(state))
    pair={actor,target}
    if not pair<=live:
        return False
    from towr.domain.pc_melee_result_models import PcAttackProof,PcHelpProof,PcNpcHelpProof,PcRecoverProof
    from towr.domain.pc_demigryph_models import PcDemigryphStrikeProof
    from towr.domain.pc_magic_models import PcCastingProof
    from towr.domain.pc_medical_models import PcMedicalSuppressionProof, PcMedicalSurgeryProof, PcMedicalTreatmentProof
    from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
    from towr.domain.pc_ranged_models import PcRangedReloadProof
    from towr.domain.pc_aim_models import PcAimProof
    from towr.domain.pc_npc_aim_models import PcNpcAimProof
    from towr.domain.pc_distraction_models import PcDistractProof
    from towr.domain.pc_group_distraction_models import PcGroupDistractProof
    from towr.domain.pc_cooler_heads_models import PcCoolerHeadsActionProof
    from towr.domain.pc_scrutiny_models import PcScrutinyProof, scrutiny_test_participants
    from towr.domain.pc_investigation_models import PcInvestigationProof
    from towr.domain.pc_hold_line_models import PcHoldLineProof
    from towr.domain.pc_short_size_hiding import PcShortSizeHidingProof
    from towr.domain.pc_hold_line_help_models import hold_line_test_id
    from towr.domain.pc_chariot_models import PcChariotControlProof
    from towr.domain.pc_terrain_models import PcTerrainTraversalProof
    from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof, PcBattlefieldRunProof
    from towr.domain.pc_portal_manoeuvre_models import PcPortalManoeuvreProof
    from towr.domain.pc_water_manoeuvre_models import PcWaterManoeuvreCompletionProof
    from towr.domain.pc_musician_effect_models import PcMusicianActionProof
    from towr.domain.pc_ongoing_spell_models import PcOngoingDispelTestProof
    from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
    from towr.domain.pc_distraction_models import PcDistractRecovery
    from towr.domain.pc_extinguish_models import PcExtinguishProof
    from towr.domain.pc_briarroot_models import PcBriarrootReleaseProof
    from towr.domain.pc_weighted_net_models import PcNetReleaseProof
    from towr.domain.pc_perception_models import PcPerceptionProof, perception_test_participants
    from towr.domain.pc_spell_recast_models import PcRecastSpellRelease, PcSpellRecast
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_countercasting_models import PcCastingCommitProof,PcCastingTestProof,PcCountercastingProof
    from towr.domain.pc_ongoing_spell_models import PcOngoingDispelCommitProof,armour_spell_instance,ongoing_armour_sources
    from towr.domain.pc_warped_form_models import STAGGER_WAVE_ACTIVATION_TYPES
    explicit=any({fact.actor_id,fact.target_id}==pair for fact in state.source.single_combat_pairs)
    if not explicit:
        if len(live)!=2 or state.pending or state.pending_wound is not None or state.magic_pending is not None:
            return False
        if any(armour_spell_instance(source).caster_id not in pair
                for member in pair for source in ongoing_armour_sources(state,member)):
            return False
        # A helper's death does not erase its already committed future Test
        # bonus. Do not label that still-funded attack an isolated duel.
        tested=set()
        for proof in state.history:
            if type(proof) in (PcCastingProof,PcCastingTestProof):
                tested.add(proof.request.casting_request.test.id)
            if type(proof) is PcMedicalTreatmentProof and proof.request.test is not None:
                tested.add(proof.request.test.id)
            if type(proof) is PcMedicalSuppressionProof:
                tested.add(proof.request.recall_test.id)
            if type(proof) in (PcMedicalSurgeryProof, PcRangedReloadProof, PcNpcRangedReloadProof):
                tested.add(proof.request.dexterity_test.id)
            if type(proof) in (PcAimProof,PcNpcAimProof):
                tested.add(proof.request.awareness_test.id)
            if type(proof) in (PcDistractProof,PcGroupDistractProof,PcCoolerHeadsActionProof):
                tested.update(test.id for _,test,_ in proof.tests)
            if type(proof) is PcScrutinyProof:
                tested.update(test.id for _,test,_ in scrutiny_test_participants(proof))
            if type(proof) is PcInvestigationProof and proof.test is not None:
                tested.add(proof.test.id)
            if type(proof) is PcHoldLineProof:
                tested.add(hold_line_test_id(proof.source,proof.actor_id,proof.slot_index))
            if type(proof) is PcShortSizeHidingProof:
                tested.update(test.id for _,test,_ in proof.tests)
            if type(proof) is PcChariotControlProof:
                tested.add(proof.test.id)
            if type(proof) is PcTerrainTraversalProof:
                tested.add(proof.request.athletics_test.id)
            if type(proof) is PcBattlefieldChargeProof and proof.request.athletics_test is not None:
                tested.add(proof.request.athletics_test.id)
            if type(proof) is PcBattlefieldRunProof and proof.extension_request is not None:
                tested.add(proof.extension_request.athletics_test.id)
            if type(proof) is PcPortalManoeuvreProof:
                tested.update(receipt.base.id for receipt in proof.athletics_fates)
            if type(proof) is PcWaterManoeuvreCompletionProof and proof.athletics is not None:
                tested.add(proof.athletics.base.id)
            if type(proof) is PcMusicianActionProof:
                tested.add(proof.result.source_request.leadership_test.id)
            if type(proof) is PcOngoingDispelTestProof:
                tested.add(proof.request.test.id)
            if type(proof) in (PcConditionRecoverProof,PcDistractRecovery,PcExtinguishProof,
                    PcBriarrootReleaseProof,PcNetReleaseProof):
                tested.add(proof.request.choice.test.id)
            if type(proof) is PcPerceptionProof:
                tested.update(test.id for _,test,_ in perception_test_participants(proof))
            if type(proof) in pc_kernel_attack_types():
                attack=proof.request.kernel_request.attack
                tested.add(attack.attacker_test.id)
                if attack.defender_test is not None:
                    tested.add(attack.defender_test.id)
        for proof in state.history:
            if type(proof) not in (PcHelpProof,PcNpcHelpProof):
                continue
            bonus=proof.execution.bonus
            if (proof.request.actor_id not in pair and bonus.beneficiary_id in pair
                    and bonus.beneficiary_test_id.startswith(
                        f'{state.source.id}:r{state.round_state.round_number}:')
                    and bonus.beneficiary_test_id not in tested):
                return False
        return True
    for index,proof in enumerate(state.history):
        if type(proof) is PcCastingCommitProof:
            proof=proof.casting
        elif type(proof) is PcMagicEffectProof and type(proof.result) is PcSpellRecast:
            proof = proof.result.release
        if type(proof) in pc_kernel_attack_types():
            actors={proof.request.actor_id,proof.request.target_id}
            if actors&pair and not actors<=pair:
                return False
            area=getattr(proof,'weapon_area',None)
            if area is not None:
                bodies = dict(area.bodies)
                actors={proof.request.actor_id,*(bodies[target].effect.caster_id if target in bodies else target
                    for target in area.target_ids)}
                if actors&pair and not actors<=pair:
                    return False
            nearby=getattr(proof,'nearby_snapshot',None)
            if nearby is not None:
                # A real nearby wave is external intervention even if the
                # primary opposed Test happened within the declared pair.
                actors={proof.request.actor_id,*(target.target_id for target in nearby.request.targets)}
                if actors&pair and not actors<=pair:
                    return False
        elif type(proof) in (PcHelpProof,PcNpcHelpProof):
            if {proof.request.actor_id,proof.request.beneficiary_id}&pair:
                return False
        elif type(proof) is PcRecoverProof:
            actors={proof.result.source_request.actor_id,*[
                change.entity_id for change in proof.result.resolution.condition_changes]}
            if actors&pair and not actors<=pair:
                return False
        elif type(proof) in (PcCastingProof, PcRecastSpellRelease) and proof.targets is not None:
            from towr.domain.pc_magic_source_models import PcSpellId
            targets = {victim.target_id for victim in proof.targets.targets}
            if proof.spell_id is PcSpellId.IGNITE_MISSILES:
                targets = {batch.recipient_id for batch in state.source.battlefield.ignite_missiles
                    if batch.id in targets}
            elif proof.spell_id is PcSpellId.SMASH:
                targets = {row.owner_id for row in state.source.battlefield.smash_objects
                    if row.id in targets and row.owner_id is not None}
            elif proof.spell_id is PcSpellId.PLAGUE_OF_RUST:
                targets = {row.owner_id for row in state.source.battlefield.rust_objects
                    if row.id in targets and row.owner_id is not None}
            from towr.domain.pc_bilocation_combat import spell_recipient_owner
            actors={proof.actor_id,*(spell_recipient_owner(state,target,history=state.history[:index]) for target in targets)}
            if actors&pair and not actors<=pair:
                return False
        elif type(proof) is PcOngoingDispelCommitProof:
            actors={proof.actor_id,*proof.live_effect_target_ids}
            if proof.result.source.maintaining is not None:
                actors.add(proof.result.source.maintaining.source.actor_id)
            if actors&pair and not actors<=pair:
                return False
        elif type(proof) is PcCountercastingProof:
            actors={proof.actor_id,proof.comparison.source.casting_source.caster_id}
            if actors&pair and not actors<=pair:
                return False
        elif type(proof) in STAGGER_WAVE_ACTIVATION_TYPES:
            actors={proof.actor_id,*proof.target_ids}
            if actors&pair and not actors<=pair:
                return False
    return True
