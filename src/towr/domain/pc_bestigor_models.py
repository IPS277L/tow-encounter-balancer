"""Source-bound Bestigor choices and one next-Attack entitlement from actual W1."""
from __future__ import annotations

from towr.domain.injury_models import injury_is_defeated
from towr.domain.pc_demigryph_models import pc_kernel_attack_types

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_weapon_intent_models import PcAttackWeaponIntent

from towr.domain.condition_models import Condition
from towr.domain.injury_models import ProfileNpcType, ProfileStateChangeRequest
from towr.domain.pc_npc_blood_rage_policy_models import (
    BESTIGOR_DEFINITION_ID, SKIN_WOLF_DEFINITION_ID, BESTIGOR_WOUND_GLORIOUS_RULE_ID,
)
from towr.domain.pc_npc_catalog import validate_pc_book_npc_definition
from towr.domain.test_models import QualityModifier, TestQuality
from towr.domain.turn_models import CombatActionKind


@dataclass(frozen=True, slots=True)
class PcNpcBloodRageProof:
    actor_id: str
    action_id: str
    weapon_intent: PcAttackWeaponIntent

    def __post_init__(self):
        if any(type(v) is not str or not v.strip() for v in (self.actor_id, self.action_id)):
            raise TypeError('Blood Rage requires exact actor and Attack action IDs')
        from towr.domain.pc_weapon_intent_models import PcAttackWeaponIntent
        if (type(self.weapon_intent) is not PcAttackWeaponIntent
                or self.weapon_intent.actor_id != self.actor_id or self.weapon_intent.action_id != self.action_id):
            raise TypeError('Blood Rage requires its exact pre-price weapon intent')
        replace(self.weapon_intent)


def pending_blood_rage(state):
    from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_action_id
    turn = state.round_state.active_turn
    if turn is None:
        return None
    action = pc_melee_action_id(state, turn.actor_id)
    for proof in reversed(state.history):
        if type(proof) is PcAttackProof and proof.request.actor_id == turn.actor_id:
            return None
        if type(proof) is PcNpcBloodRageProof and (proof.actor_id, proof.action_id) == (turn.actor_id, action):
            return proof
    return None


@dataclass(frozen=True, slots=True)
class PcBestigorGloriousSource:
    actor_id: str
    wound_attack_id: str
    profile_change: ProfileStateChangeRequest

    def __post_init__(self):
        if any(type(v) is not str or not v.strip() for v in (self.actor_id, self.wound_attack_id)):
            raise TypeError('Bestigor Glorious requires exact actor and Wounding Attack IDs')
        change = self.profile_change
        if type(change) is not ProfileStateChangeRequest:
            raise TypeError('Bestigor Glorious requires its actual profile change')
        replace(change)
        if (type(change.npc_type) is not ProfileNpcType or change.npc_type is not ProfileNpcType.BRUTE
                or type(change.previous_wounds) is not int or change.previous_wounds != 0
                or type(change.current_wounds) is not int or change.current_wounds != 1
                or type(change.defeated) is not bool or change.defeated):
            raise ValueError('Bestigor Glorious requires the living Brute0-to-1 change')


@dataclass(frozen=True, slots=True)
class PcBestigorWaveGloriousSource:
    """One next-Attack entitlement from an actual non-Attack wave W1."""

    actor_id: str
    wave_id: str
    profile_change: ProfileStateChangeRequest

    def __post_init__(self):
        if any(type(v) is not str or not v.strip() for v in (self.actor_id,self.wave_id)):
            raise TypeError('Bestigor wave Glorious requires exact actor and wave IDs')
        from towr.domain.pc_npc_wound_models import _first_wound
        if not _first_wound(self.profile_change):
            raise ValueError('Bestigor wave Glorious requires its living Brute0-to-1 change')
        replace(self.profile_change)


@dataclass(frozen=True,slots=True)
class PcBestigorPortalPriceGloriousSource:
    actor_id: str
    price_id: str
    profile_change: ProfileStateChangeRequest

    def __post_init__(self):
        if any(type(v) is not str or not v.strip() for v in (self.actor_id,self.price_id)):
            raise TypeError('Bestigor price Glorious retains its exact actor and actual price ID')
        from towr.domain.pc_npc_wound_models import _first_wound
        if not _first_wound(self.profile_change):
            raise ValueError('Bestigor price Glorious requires its actual living first Brute Wound')
        replace(self.profile_change)


@dataclass(frozen=True,slots=True)
class PcBestigorDrownedGloriousSource:
    prayer: 'PcPrayerEffectProof'
    ack: 'PcDrownedProfileProof'

    def __post_init__(self):
        from towr.domain.pc_drowned_prayer_models import PcDrownedProfileProof,drowned_profile_receipt
        from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
        from towr.domain.faith_prayer_test_models import _same
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        from towr.domain.pc_npc_wound_models import _first_wound
        if type(self.prayer) is not PcPrayerEffectProof or type(self.ack) is not PcDrownedProfileProof:
            raise TypeError('Drowned Bestigor source retains its exact paid Prayer and actual profile ACK')
        paid,wound=drowned_profile_receipt(self.ack.source.history,self.ack)
        if not _same(paid,self.prayer) or not _first_wound(wound.state_change):
            raise ValueError('Drowned Bestigor source requires its actual paid first Brute Wound')
        definition=pc_actor_npc_snapshot(self.ack.source,self.actor_id).definition
        if definition.id!=BESTIGOR_DEFINITION_ID:
            raise ValueError('Drowned next-Attack Glorious belongs to its actual Bestigor')
        validate_pc_book_npc_definition(definition)

    @property
    def actor_id(self):return self.ack.target_id
    @property
    def profile_change(self):return self.ack.change
    @property
    def source_id(self):return self.prayer.id


def expected_pc_npc_blood_rage(state):
    """Only a selected actor's reserved, unexecuted Attack may acquire Staggered."""
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    turn = state.round_state.active_turn
    if (turn is None or turn.actor_id not in state.source.npc_blood_rage_actor_ids
            or state.pending or state.pending_wound is not None or not turn.action_slots
            or turn.action_slots[-1].closed
            or turn.action_slots[-1].declaration.kind is not CombatActionKind.ATTACK
            or not state.live_party):
        return None
    enemy = state.enemy(turn.actor_id)
    validate_pc_book_npc_definition(enemy.definition)
    if enemy.definition.id not in (BESTIGOR_DEFINITION_ID,SKIN_WOLF_DEFINITION_ID):
        raise ValueError('Blood Rage choice requires its canonical Bestigor or Skin Wolf')
    if injury_is_defeated(enemy.state.injury) or enemy.state.injury.conditions.has(Condition.STAGGERED):
        return None
    from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
    return PcNpcBloodRageProof(turn.actor_id, pc_melee_action_id(state, turn.actor_id),
        build_pc_attack_weapon_intent(state))


def pc_bestigor_glorious_source(state, actor_id):
    """Replay the ACK/Attack prefix; remaining W1 alone never grants a new charge."""
    from towr.domain.pc_melee_result_models import PcAttackProof, PcProfileWoundProof
    from towr.domain.pc_demigryph_models import PcDemigryphStrikeProof,pc_kernel_resolution
    from towr.domain.pc_warped_form_models import PcWarpedFormProfileProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingProfileProof,cleaving_wave_receipt
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProfileAck,pc_portal_give_ground_profile_receipt
    from towr.domain.pc_drowned_prayer_models import PcDrownedProfileProof,drowned_profile_receipt
    if actor_id not in state.source.npc_activation_order:
        return None
    enemy = state.enemy(actor_id)
    if enemy.definition.id != BESTIGOR_DEFINITION_ID:
        return None
    validate_pc_book_npc_definition(enemy.definition)
    if injury_is_defeated(enemy.state.injury):
        return None
    last_attack = None
    entitlement = None
    for index,proof in enumerate(state.history):
        if type(proof) in pc_kernel_attack_types():
            last_attack = proof
            if proof.request.actor_id == actor_id:
                entitlement = None
        elif (type(proof) is PcProfileWoundProof and last_attack is not None
                and last_attack.request.target_id == actor_id
                and proof.source.previous_wounds == 0 and proof.source.current_wounds == 1):
            wound = pc_kernel_resolution(last_attack).profile_wound
            if wound is None or proof.source != wound.state_change:
                raise ValueError('Bestigor Glorious detached from its actual profile-Wound ACK')
            entitlement = PcBestigorGloriousSource(actor_id, last_attack.request.id, proof.source)
        elif (type(proof) is PcWarpedFormProfileProof and proof.target_id==actor_id
                and proof.source.previous_wounds==0 and proof.source.current_wounds==1):
            from towr.domain.pc_npc_distraction_models import _wave_receipt
            activation,_=_wave_receipt(state.history[:index],proof)
            if proof.decision is not None:
                raise ValueError('living Bestigor W1 cannot carry a defeat disposition')
            entitlement=PcBestigorWaveGloriousSource(actor_id,activation.activation_id,proof.source)
        elif (type(proof) is PcCleavingProfileProof and proof.target_id==actor_id
                and proof.source.previous_wounds==0 and proof.source.current_wounds==1):
            wave,_=cleaving_wave_receipt(state.history[:index],proof)
            if proof.decision is not None:
                raise ValueError('living Bestigor W1 cannot carry a defeat disposition')
            entitlement=PcBestigorWaveGloriousSource(actor_id,wave.wave_id,proof.source)
        elif (type(proof) is PcPortalGiveGroundProfileAck and proof.target_id==actor_id
                and proof.change.previous_wounds==0 and proof.change.current_wounds==1):
            price,wound=pc_portal_give_ground_profile_receipt(state.history[:index],proof)
            if proof.decision is not None or not wound.wounds_inflicted:
                raise ValueError('living Bestigor price W1 cannot invent defeat or a negated Wound')
            entitlement=PcBestigorPortalPriceGloriousSource(actor_id,price.id,proof.change)
        elif (type(proof) is PcDrownedProfileProof and proof.target_id==actor_id
                and proof.change.previous_wounds==0 and proof.change.current_wounds==1):
            paid,_=drowned_profile_receipt(state.history[:index],proof)
            entitlement=PcBestigorDrownedGloriousSource(paid,proof)
    return entitlement


def pc_bestigor_attack_quality(state, actor_id):
    if pc_bestigor_glorious_source(state, actor_id) is None:
        return ()
    return (QualityModifier(BESTIGOR_WOUND_GLORIOUS_RULE_ID, TestQuality.GLORIOUS),)
