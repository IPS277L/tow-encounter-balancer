"""Sword of Justice: an accepted physical sword Wound and living battle defeat.

The immutable GM judgement permits the consequence; it never proves a crime,
an Attack, a Wound, unconsciousness or death. The physical body and its own
periodic consequences remain separate from participation in this battle.
"""
from __future__ import annotations

from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_test_models import _same
from towr.domain.faith_weapon_prayer_models import (
    SwordJusticeWoundEffect,SwordJusticeOutcome,SwordJusticeCriminalJudgement,
)
from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleOutcome

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


def pc_justice_defeats(state):
    return tuple(proof for proof in state.history if type(proof) is PcJusticeDefeatProof)


def pc_justice_defeated_actor_ids(state):
    return tuple(proof.target_id for proof in pc_justice_defeats(state))


def pc_justice_empty_turn(state):
    turn=state.round_state.active_turn
    return (turn is not None and not turn.action_slots
        and turn.actor_id in pc_justice_defeated_actor_ids(state))


def pc_justice_conditions(state,actor):
    return (frozenset((Condition.DEFENCELESS,)) if any(proof.target_id==actor
        and proof.effect.judgement.outcome is SwordJusticeOutcome.DEFENCELESS
        for proof in pc_justice_defeats(state)) else frozenset())


def _judgements(state):
    field=state.source.battlefield
    context=None if field is None else field.faith_context
    world=None if context is None else context.world
    return () if world is None else tuple(SwordJusticeCriminalJudgement(
        fact.gm_confirmation_id,state.source.id,fact.target_id,fact.outcome)
        for fact in getattr(world,'justice_judgements',()))


def _attack_effect(state,attack):
    """Use the committed implements, current observance and original K1 Wound."""
    from towr.domain.pc_demigryph_models import pc_kernel_resolution
    from towr.domain.pc_melee_result_models import PcWoundCompletionProof
    from towr.domain.pc_prayer_effect_models import pc_prayer_weapon_effects
    from towr.domain.faith_attack_source_models import FaithWeaponAttackWitness
    from towr.rules.kernel import profile_wound_request_for_kernel
    use=None if attack.weapon_intent is None else attack.weapon_intent.attack_use
    if use is None or use.primary is None:return None
    target=attack.request.target_id
    judgement=next((row for row in _judgements(state) if row.target_id==target),None)
    if judgement is None:return None
    source=next((row for row in pc_prayer_weapon_effects(state,use).sources
        if row.source.active and row.source.activation.prayer_id is PrayerId.SWORD_OF_JUSTICE),None)
    if source is None:return None
    # A later blessing cannot retroactively turn an old Wound into Justice.
    # The current observance is checked above; the original Attack must also
    # have had this exact paid invocation in its admitted preceding prefix.
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.domain.pc_faith_models import fold_pc_faith_actors
    index=next(i for i,proof in enumerate(state.history) if proof is attack)
    prefix=state.history[:index]
    previous=MorrPhysicalView(state,{'history':prefix,
        'faith_actors':fold_pc_faith_actors(state.source,prefix)})
    originally_active=any(row.source.active
        and row.source.activation==source.source.activation
        for row in pc_prayer_weapon_effects(previous,use).sources)
    if not originally_active:return None
    result=pc_kernel_resolution(attack)
    kernel=attack.request.kernel_request
    if result.profile_wound is not None:
        wound=result.profile_wound
        if wound.wounds_inflicted<1:return None
        request=profile_wound_request_for_kernel(kernel,result)
    elif result.pending_character_wound is not None:
        pending=result.pending_character_wound
        completion=next((proof.completion for proof in state.history
            if type(proof) is PcWoundCompletionProof
            and proof.completion.source_request.roll.request_id==pending.request_id),None)
        if completion is None:return None
        if not _same(completion.source_request.roll,pending):
            raise ValueError('Sword of Justice replaced its actual pending weapon Wound')
        if completion.outcome is not CharacterWoundLifecycleOutcome.ACCEPTED:return None
        wound,request=completion,None
    else:return None
    # Admission proves the physical Test and impact, not an identifier match.
    FaithWeaponAttackWitness(state.source.id,use,use.skill,kernel,result)
    return SwordJusticeWoundEffect(source,judgement,wound,request)


@dataclass(frozen=True,slots=True)
class PcJusticeDefeatProof:
    source:PcMeleeState
    attack_id:str
    effect:SwordJusticeWoundEffect

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState
        from towr.domain.pc_demigryph_models import pc_kernel_attack_types
        if type(self.source) is not PcMeleeState:
            raise TypeError('Justice defeat retains its exact preceding native combat frame')
        if type(self.attack_id) is not str or not self.attack_id.strip():
            raise TypeError('Justice defeat retains its actual nonempty Attack identifier')
        if type(self.effect) is not SwordJusticeWoundEffect or not _same(self.effect,replace(self.effect)):
            raise TypeError('Justice defeat retains its complete canonical accepted Wound effect')
        attack=next((proof for proof in self.source.history if type(proof) in pc_kernel_attack_types()
            and proof.request.id==self.attack_id),None)
        if attack is None or not _same(_attack_effect(self.source,attack),self.effect):
            raise ValueError('Justice defeat changed its actual physical Attack, Wound or current GM permission')
        if self.target_id in pc_justice_defeated_actor_ids(self.source):
            raise ValueError('Justice defeat cannot apply twice to the same actual combatant')

    @property
    def target_id(self):return self.effect.judgement.target_id
    @property
    def id(self):return self.attack_id+':justice:'+self.target_id
    @property
    def battle_id(self):return self.source.source.id


def pc_justice_pending_effect(state):
    if (not getattr(state,'faith_actors',()) or not _judgements(state)
            or state.pending or state.pending_wound is not None or state.magic_pending is not None):return None
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    defeated=frozenset(pc_justice_defeated_actor_ids(state))
    for attack in state.history:
        if type(attack) not in pc_kernel_attack_types():continue
        target=attack.request.target_id
        if target in defeated or _confirmed_dead(state,target,pc_actor_injury(state,target)):continue
        effect=_attack_effect(state,attack)
        if effect is not None:return attack,effect
    return None


def expected_pc_justice_defeat(state):
    actual=pc_justice_pending_effect(state)
    return None if actual is None else PcJusticeDefeatProof(state,actual[0].request.id,actual[1])


def validate_pc_justice_defeat(before,proof):
    if (type(proof) is not PcJusticeDefeatProof
            or proof.source is not before and not _same(proof.source,before)):
        raise ValueError('Justice defeat replaced its exact preceding native frame')
    replace(proof)
    expected=expected_pc_justice_defeat(before)
    if (expected is None or expected.attack_id!=proof.attack_id
            or not _same(expected.effect,proof.effect)):
        raise ValueError('Justice defeat must consume the next actual accepted sword Wound once')


def pc_justice_morr_receipt(before,proof):
    if proof.effect.judgement.outcome is not SwordJusticeOutcome.DEFENCELESS:return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.faith_morr_justice_models import MorrJusticeDefenceless
    return MorrJusticeDefenceless(proof,pc_actor_injury(before,proof.target_id))


def apply_pc_justice_defeat(before,proof,updates):
    validate_pc_justice_defeat(before,proof)
    receipt=pc_justice_morr_receipt(before,proof)
    if receipt is None:return
    from towr.domain.pc_morr_body_models import put_morr_body
    from towr.domain.pc_actor_models import pc_actor_character_body,pc_actor_npc_update
    from towr.domain.injury_models import CharacterInjuryState
    if type(receipt.state) is CharacterInjuryState:
        body=pc_actor_character_body(before,proof.target_id)
        put_morr_body(before,updates,proof.target_id,injury=receipt.state,terminal_body=body.terminal_body)
    else:updates.update(pc_actor_npc_update(before,proof.target_id,injury=receipt.state))
    from towr.domain.faith_morr_death_models import append_morr_mortality
    protections=updates.get('morr_protections',before.morr_protections)
    if any(row.target_id==proof.target_id for row in protections):
        updates['morr_protections']=tuple(append_morr_mortality(row,receipt)
            if row.target_id==proof.target_id else row for row in protections)
