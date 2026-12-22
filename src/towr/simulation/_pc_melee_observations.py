"""Collect ordinary counters once from the caller's admitted native journal.

This is transient aggregation, not admission or a cache of trusted battle frames.
Full result replay and request/source/seed binding remain with the trial runner.
"""
from towr.domain.pc_melee_result_models import pc_melee_proof_event
from collections import Counter
from dataclasses import dataclass,field

from towr.domain.pc_melee_result_models import PcAttackProof,PcHelpProof,PcRecoverProof,PcNpcHelpProof
from towr.domain.pc_aim_models import PcAimProof
from towr.domain.pc_npc_aim_models import PcNpcAimProof
from towr.domain.pc_potion_models import PcPotionRecoverProof
from towr.domain.pc_npc_potion_models import PcNpcPotionRecoverProof
from towr.domain.pc_enchanted_drinks_models import PcWhisperRecoverProof
from towr.domain.pc_gauntlet_models import PcGauntletPickupProof
from towr.domain.pc_magic_models import PcCastingProof,PcMiscastRollProof,PcNpcMagicRecoverProof,PcMagicInterruptionProof
from towr.domain.pc_countercasting_models import PcCastingTestProof,PcCastingCommitProof
from towr.domain.pc_flagellant_models import PcNpcRecoverProof
from towr.domain.pc_npc_champion_models import PcNpcChampionRecoverProof
from towr.domain.pc_medical_models import PcMedicalTreatmentProof
from towr.domain.pc_medical_equipment_models import PcMedicalToolRecoverProof
from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
from towr.domain.pc_extinguish_models import PcExtinguishProof
from towr.domain.pc_npc_shield_models import PcNpcShieldRecoverProof
from towr.domain.pc_briarroot_models import PcBriarrootReleaseProof
from towr.domain.pc_briarroot_weapon_models import PcBriarrootWeaponPickupProof
from towr.domain.pc_battlefield_movement_models import PcBattlefieldRecoverProof
from towr.domain.pc_weighted_net_models import PcNetReleaseProof,PcNetPickupProof
from towr.domain.pc_warped_form_models import PcWarpedFormActivationProof
from towr.domain.pc_scarab_recover_models import PcScarabHealingProof
from towr.domain.pc_hammer_recover_models import PcHammerRetrievalProof
from towr.domain.pc_ranged_models import PcRangedReloadProof
from towr.domain.pc_npc_ranged_models import PcNpcRangedReloadProof
from towr.domain.pc_weapon_inventory import PcWeaponSwapProof
from towr.domain.talent_fight_as_one_models import FightAsOneGrant,FightAsOneThirdActionGrant,MountedCrownGrant
from towr.simulation.pc_ranged_statistics import pc_ranged_count_actors


@dataclass(slots=True)
class PcJournalCounts:
    """Private actor/item totals; external observation dataclasses stay unchanged."""
    aim:Counter=field(default_factory=Counter)
    npc_aim:Counter=field(default_factory=Counter)
    potion:Counter=field(default_factory=Counter)
    casting_starts:Counter=field(default_factory=Counter)
    casting_completions:Counter=field(default_factory=Counter)
    miscasts:Counter=field(default_factory=Counter)
    pc_help:Counter=field(default_factory=Counter)
    ally_recover:Counter=field(default_factory=Counter)
    npc_help:Counter=field(default_factory=Counter)
    npc_extra:Counter=field(default_factory=Counter)
    npc_recover:Counter=field(default_factory=Counter)
    warped_form:Counter=field(default_factory=Counter)
    pc_extra:Counter=field(default_factory=Counter)
    pc_shots:Counter=field(default_factory=Counter)
    pc_bonus_shots:Counter=field(default_factory=Counter)
    pc_ranged_help:Counter=field(default_factory=Counter)
    pc_bonus_help:Counter=field(default_factory=Counter)
    pc_reload:Counter=field(default_factory=Counter)
    pc_swaps:Counter=field(default_factory=Counter)
    npc_shots:Counter=field(default_factory=Counter)
    npc_bonus_shots:Counter=field(default_factory=Counter)
    npc_reload:Counter=field(default_factory=Counter)


_NPC_RECOVER_PROOFS=(PcMedicalToolRecoverProof,PcNpcChampionRecoverProof,PcMedicalTreatmentProof,
    PcNpcRecoverProof,PcNpcMagicRecoverProof,PcExtinguishProof,PcConditionRecoverProof,PcBattlefieldRecoverProof,
    PcNetReleaseProof,PcNetPickupProof,PcNpcShieldRecoverProof,PcBriarrootReleaseProof,
    PcBriarrootWeaponPickupProof,PcScarabHealingProof,PcHammerRetrievalProof,PcWhisperRecoverProof,PcNpcPotionRecoverProof,PcGauntletPickupProof)


def observe_pc_journal_step(totals, ranged_actors, step):
    """Accumulate one canonical transition; retain counters rather than frames."""
    proof=pc_melee_proof_event(step.proof)
    kind=type(proof)
    if kind is PcAimProof:
        totals.aim[proof.request.actor_id]+=1
    if kind is PcNpcAimProof:
        totals.npc_aim[proof.request.actor_id]+=1
    if kind in (PcPotionRecoverProof,PcNpcPotionRecoverProof):
        totals.potion[proof.actor_id,proof.item_id]+=1
    if kind in (PcCastingProof,PcCastingTestProof):
        totals.casting_starts[proof.actor_id]+=1
    if kind in (PcCastingProof,PcCastingCommitProof,PcMagicInterruptionProof):
        casting=proof.casting if kind is PcCastingCommitProof else proof
        if casting.spell_id is not None:
            totals.casting_completions[casting.actor_id]+=1
    if kind is PcMiscastRollProof:
        totals.miscasts[proof.actor_id]+=1
    if isinstance(proof,PcHelpProof):
        totals.pc_help[proof.request.actor_id]+=1
    if isinstance(proof,(PcNpcHelpProof,PcHelpProof)):
        totals.npc_help[proof.request.actor_id]+=1
    if isinstance(proof,PcRecoverProof):
        actor=proof.result.source_request.actor_id
        if any(change.entity_id!=actor for change in proof.result.resolution.condition_changes):
            totals.ally_recover[actor]+=1
    if kind in _NPC_RECOVER_PROOFS:
        actor=proof.actor_id if kind is PcMedicalToolRecoverProof else proof.request.actor_id
        totals.npc_recover[actor]+=1
    if kind is PcWarpedFormActivationProof:
        totals.warped_form[proof.actor_id]+=1
    if isinstance(proof,PcAttackProof):
        actor=proof.request.actor_id
        slot=proof.execution.slot
        if (proof.execution.slot_index==2 and slot.rapid_reload is None and slot.quick_throw is None
                and type(slot.fight_as_one) not in (FightAsOneGrant,FightAsOneThirdActionGrant)
                and type(slot.crown_of_antlers) is not MountedCrownGrant):
            totals.npc_extra[actor]+=1
    if kind is PcAttackProof:
        actor=proof.request.actor_id
        if proof.execution.slot.duellist_blades is not None or proof.execution.slot.furious_charge is not None:
            totals.pc_extra[actor]+=1
        if proof.ranged_shot is not None:
            totals.pc_shots[actor]+=1
            totals.pc_bonus_shots[actor]+=int(proof.ranged_shot.execution.source_request.uses_optional_reload_bonus)
        if proof.npc_ranged_shot is not None:
            totals.npc_shots[actor]+=1
            totals.npc_bonus_shots[actor]+=int(proof.npc_ranged_shot.execution.source_request.uses_optional_reload_bonus)
    if kind is PcHelpProof and proof.ranged_use is not None:
        actor=proof.request.actor_id
        totals.pc_ranged_help[actor]+=1
        totals.pc_bonus_help[actor]+=int(proof.ranged_use.uses_optional_reload_bonus)
    if kind is PcRangedReloadProof:
        totals.pc_reload[proof.request.actor_id]+=1
    if kind is PcNpcRangedReloadProof:
        totals.npc_reload[proof.request.actor_id]+=1
    if kind is PcWeaponSwapProof:
        totals.pc_swaps[proof.actor_id]+=1
    if kind is PcRecoverProof:
        # One Recover may change another participant's active inventory;
        # retain the actual before/after comparison for each ranged owner.
        for actor in ranged_actors:
            before=step.source.participant(actor).weapon_inventory
            if (before is not None and before.active_item_id
                    !=step.state.participant(actor).weapon_inventory.active_item_id):
                totals.pc_swaps[actor]+=1


def collect_pc_journal_counts(result):
    """Read actual typed proof receipts in one pass, retaining actor/item keys."""
    totals=PcJournalCounts()
    ranged_actors=pc_ranged_count_actors(result.source)
    for step in result.steps:
        observe_pc_journal_step(totals,ranged_actors,step)
    return totals
