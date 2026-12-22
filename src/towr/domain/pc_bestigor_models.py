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
    charge_id: str | None = None

    def __post_init__(self):
        if any(type(v) is not str or not v.strip() for v in (self.actor_id, self.action_id)):
            raise TypeError('Blood Rage requires exact actor and Attack action IDs')
        from towr.domain.pc_weapon_intent_models import PcAttackWeaponIntent
        if (type(self.weapon_intent) is not PcAttackWeaponIntent
                or self.weapon_intent.actor_id != self.actor_id or self.weapon_intent.action_id != self.action_id):
            raise TypeError('Blood Rage requires its exact pre-price weapon intent')
        replace(self.weapon_intent)
        if self.charge_id is not None and (type(self.charge_id) is not str or not self.charge_id.strip()):
            raise TypeError('Blood Rage Charge price retains its exact movement identity')


def pending_blood_rage(state):
    from towr.domain.pc_melee_result_models import PcAttackProof, pc_melee_action_id,pc_melee_proof_event
    turn = state.round_state.active_turn
    if turn is None:
        return None
    action = pc_melee_action_id(state, turn.actor_id)
    if len(turn.action_slots)>1:action+=f':attack{len(turn.action_slots)}'
    for row in reversed(state.history):
        proof=pc_melee_proof_event(row)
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
                or type(change.current_wounds) is not int or change.current_wounds < 1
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
        from towr.domain.pc_npc_wound_models import crosses_first_wound
        if not crosses_first_wound(self.profile_change):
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
        from towr.domain.pc_npc_wound_models import crosses_first_wound
        if not crosses_first_wound(self.profile_change):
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
        from towr.domain.pc_npc_wound_models import crosses_first_wound
        if type(self.prayer) is not PcPrayerEffectProof or type(self.ack) is not PcDrownedProfileProof:
            raise TypeError('Drowned Bestigor source retains its exact paid Prayer and actual profile ACK')
        paid,wound=drowned_profile_receipt(self.ack.source.history,self.ack)
        if not _same(paid,self.prayer) or not crosses_first_wound(wound.state_change):
            raise ValueError('Drowned Bestigor source requires its actual paid first Brute Wound')
        definition=pc_actor_npc_snapshot(self.ack.source,self.actor_id).definition
        if not _glorious_band(definition):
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
    if (turn is None or turn.actor_id in state.source.pc_activation_order
            or state.pending or state.pending_wound is not None or not turn.action_slots
            or turn.action_slots[-1].closed
            or not state.live_party or not state.live_enemies):
        return None
    from towr.domain.turn_models import ManoeuvreKind
    from towr.domain.pc_battlefield_manoeuvre_models import current_pc_charge
    slot=turn.action_slots[-1]
    if slot.declaration.kind is not CombatActionKind.ATTACK and (slot.declaration.manoeuvre is not ManoeuvreKind.CHARGE
            or current_pc_charge(state,turn.actor_id) is None):return None
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    from towr.domain.npc_support_models import npc_support_source
    enemy = pc_actor_npc_snapshot(state,turn.actor_id)
    source=npc_support_source(enemy.definition)
    selected=turn.actor_id in state.source.npc_blood_rage_actor_ids
    generated=enemy.definition.support is not None and (source.blood_rage or source.foe_render)
    if not selected and not generated:return None
    from towr.domain.pc_warped_form_models import current_warped_form
    from towr.domain.pc_drunken_rampage_models import expected_drunken_rampage,expected_drunken_abandonment
    from towr.domain.pc_quickening_storm_models import expected_quickening_storm_activation,expected_quickening_storm_charge_abandonment
    if (current_warped_form(state) is not None or expected_drunken_rampage(state) is not None
            or expected_drunken_abandonment(state) is not None or expected_quickening_storm_activation(state) is not None
            or expected_quickening_storm_charge_abandonment(state) is not None):return None
    validate_pc_book_npc_definition(enemy.definition)
    if not generated and enemy.definition.id not in (BESTIGOR_DEFINITION_ID,SKIN_WOLF_DEFINITION_ID):
        raise ValueError('Blood Rage choice requires its canonical Bestigor or Skin Wolf')
    if injury_is_defeated(enemy.state.injury) or enemy.state.injury.conditions.has(Condition.STAGGERED):
        return None
    if generated and enemy.state.injury.conditions.has(Condition.DRAINED):return None
    if generated and not selected:
        from towr.domain.brute_wound_models import brute_wound_source,BruteRegenerationKind
        from towr.domain.pc_monster_regeneration_models import regeneration_bank
        bands=brute_wound_source(enemy.definition)
        if (bands is not None and bands.regeneration is BruteRegenerationKind.WARPED_FORM
                and any(not wound.fire for wound in regeneration_bank(state,turn.actor_id).wounds)):
            # Keep the actual un-Staggered end-phase healing opportunity.
            return None
    from towr.domain.pc_weapon_intent_models import build_pc_attack_weapon_intent
    intent=build_pc_attack_weapon_intent(state)
    from towr.domain.test_models import Skill
    if generated and (intent.mount_attack or intent.attack_skill is not Skill.MELEE):return None
    charge=current_pc_charge(state,turn.actor_id)
    return PcNpcBloodRageProof(turn.actor_id,intent.action_id,intent,
        None if charge is None else charge.source_request.id)


def _glorious_band(definition):
    from towr.domain.brute_wound_models import brute_wound_source
    source = brute_wound_source(definition)
    return source is not None and source.glorious_next_attack


def pc_bestigor_glorious_source(state, actor_id):
    """Replay the ACK/Attack prefix; remaining W1 alone never grants a new charge."""
    from towr.domain.pc_melee_result_models import PcAttackProof, PcProfileWoundProof
    from towr.domain.pc_demigryph_models import PcDemigryphStrikeProof,pc_kernel_resolution
    from towr.domain.pc_warped_form_models import PcWarpedFormProfileProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingProfileProof,cleaving_wave_receipt
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProfileAck,pc_portal_give_ground_profile_receipt
    from towr.domain.pc_drowned_prayer_models import PcDrownedProfileProof,drowned_profile_receipt
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    if actor_id not in pc_npc_actor_ids(state):
        return None
    enemy = state.enemy(actor_id)
    if not _glorious_band(enemy.definition):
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
                and proof.source.previous_wounds == 0 and proof.source.current_wounds >= 1 and not proof.source.defeated):
            wound = pc_kernel_resolution(last_attack).profile_wound
            if wound is None or proof.source != wound.state_change:
                raise ValueError('Bestigor Glorious detached from its actual profile-Wound ACK')
            entitlement = PcBestigorGloriousSource(actor_id, last_attack.request.id, proof.source)
        elif (type(proof) is PcWarpedFormProfileProof and proof.target_id==actor_id
                and proof.source.previous_wounds==0 and proof.source.current_wounds>=1 and not proof.source.defeated):
            from towr.domain.pc_npc_distraction_models import _wave_receipt
            activation,_=_wave_receipt(state.history[:index],proof)
            if proof.decision is not None:
                raise ValueError('living Bestigor W1 cannot carry a defeat disposition')
            entitlement=PcBestigorWaveGloriousSource(actor_id,activation.activation_id,proof.source)
        elif (type(proof) is PcCleavingProfileProof and proof.target_id==actor_id
                and proof.source.previous_wounds==0 and proof.source.current_wounds>=1 and not proof.source.defeated):
            wave,_=cleaving_wave_receipt(state.history[:index],proof)
            if proof.decision is not None:
                raise ValueError('living Bestigor W1 cannot carry a defeat disposition')
            entitlement=PcBestigorWaveGloriousSource(actor_id,wave.wave_id,proof.source)
        elif (type(proof) is PcPortalGiveGroundProfileAck and proof.target_id==actor_id
                and proof.change.previous_wounds==0 and proof.change.current_wounds>=1 and not proof.change.defeated):
            price,wound=pc_portal_give_ground_profile_receipt(state.history[:index],proof)
            if proof.decision is not None or not wound.wounds_inflicted:
                raise ValueError('living Bestigor price W1 cannot invent defeat or a negated Wound')
            entitlement=PcBestigorPortalPriceGloriousSource(actor_id,price.id,proof.change)
        elif (type(proof) is PcDrownedProfileProof and proof.target_id==actor_id
                and proof.change.previous_wounds==0 and proof.change.current_wounds>=1 and not proof.change.defeated):
            paid,_=drowned_profile_receipt(state.history[:index],proof)
            entitlement=PcBestigorDrownedGloriousSource(paid,proof)
        else:
            from towr.domain.pc_npc_wound_models import acknowledged_brute_crossing,crosses_first_wound
            crossing = acknowledged_brute_crossing(state.history,index)
            if crossing is not None and crossing[0] == actor_id and crosses_first_wound(crossing[1]):
                entitlement = PcBestigorWaveGloriousSource(actor_id,crossing[2],crossing[1])
    return entitlement


def pc_bestigor_attack_quality(state, actor_id):
    if pc_bestigor_glorious_source(state, actor_id) is None:
        return ()
    return (QualityModifier(BESTIGOR_WOUND_GLORIOUS_RULE_ID, TestQuality.GLORIOUS),)


def foe_render_quality(state, actor, skill):
    from towr.domain.test_models import Skill
    if skill is not Skill.MELEE:return ()
    from towr.domain.pc_actor_models import pc_actor_injury
    conditions=pc_actor_injury(state,actor).conditions
    if not conditions.has(Condition.STAGGERED) or conditions.has(Condition.DRAINED):return ()
    from towr.domain.pc_npc_psychology_models import actor_npc_support
    if not getattr(actor_npc_support(state,actor),'foe_render',False):return ()
    return (QualityModifier('BOOK-GM-GUIDE:1.1:p152:foe-render',TestQuality.GLORIOUS),)
