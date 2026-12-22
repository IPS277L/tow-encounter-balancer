"""Typed NPC Distracted sources and confirmed-focus-death expiry (M42/M43)."""
from towr.domain.injury_models import injury_is_defeated
from towr.domain.pc_demigryph_models import pc_kernel_attack_types
from dataclasses import dataclass,replace

from towr.domain.condition_models import Condition
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState,ProfileStateChangeRequest
from towr.domain.pc_npc_catalog import validate_pc_book_npc_definition
from towr.domain.pc_npc_wound_models import crosses_first_wound
from towr.domain.test_models import DiceModifier
from towr.domain.pc_npc_grudge_models import (PcNpcGrudgeDistractionSource,PcNpcGrudgeEncounterProof,
    grudge_distraction_from_encounter,expected_pc_npc_grudge_encounter)
from towr.domain.pc_npc_grudge_policy_models import MINER_DEFINITION_ID,npc_has_grudges
from towr.domain.minion_defeat_models import MinionDefeatDecision, NpcDefeatDisposition
from towr.domain.bilocation_impact_models import BilocationImpactTarget


BREWGUARD_DEFINITION_ID = 'pc-book-npc:dwarf_brewguard_warhammer'
BREWGUARD_DISTRACTED_RULE_ID = 'RULE-PROFILE-PEOPLES-003:first-wound-distracted'
DISTRACTED_TEST_RULE_ID = 'RULE-HEALTH-008:distracted'


def _distracts_on_wound(definition):
    from towr.domain.brute_wound_models import brute_wound_source
    source = brute_wound_source(definition)
    return source is not None and source.distract_attacker


@dataclass(frozen=True,slots=True)
class PcNpcDistractionSource:
    """Brewguard's actual first-Wound attacker source, distinct from an encounter."""

    actor_id: str
    focus_actor_id: str
    attack_id: str
    profile_change: ProfileStateChangeRequest

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in
                (self.actor_id,self.focus_actor_id,self.attack_id)):
            raise TypeError('NPC distraction requires exact nonempty source/focus IDs')
        if self.actor_id==self.focus_actor_id or not crosses_first_wound(self.profile_change):
            raise ValueError('NPC distraction requires another attacker and exact first Brute Wound')


@dataclass(frozen=True,slots=True)
class PcNpcWaveDistractionSource:
    """Brewguard W1 caused by a real non-Attack Warped Form wave."""

    actor_id: str
    focus_actor_id: str
    wave_id: str
    profile_change: ProfileStateChangeRequest

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in
                (self.actor_id,self.focus_actor_id,self.wave_id)):
            raise TypeError('wave distraction requires exact nonempty source/focus IDs')
        if self.actor_id==self.focus_actor_id or not crosses_first_wound(self.profile_change):
            raise ValueError('wave distraction requires another causer and exact first Brute Wound')
        replace(self.profile_change)


@dataclass(frozen=True,slots=True)
class PcNpcCleavingDistractionSource:
    """Brewguard's first Wound from an actual enemy Cleaving Blow wave."""
    actor_id: str
    focus_actor_id: str
    wave_id: str
    profile_change: ProfileStateChangeRequest

    def __post_init__(self):
        if any(type(v) is not str or not v.strip() for v in (self.actor_id,self.focus_actor_id,self.wave_id)):
            raise TypeError('Cleaving distraction retains its actual owner, focus and wave')
        if self.actor_id==self.focus_actor_id or not crosses_first_wound(self.profile_change):
            raise ValueError('Cleaving distraction requires another causer and the actual first Wound')
        replace(self.profile_change)


@dataclass(frozen=True,slots=True)
class PcNpcPortalPriceDistractionSource:
    """The actual fallback-price W1 retains its original impact's inflictor."""
    actor_id: str
    focus_actor_id: str
    price_id: str
    profile_change: ProfileStateChangeRequest

    def __post_init__(self):
        if any(type(v) is not str or not v.strip() for v in (self.actor_id,self.focus_actor_id,self.price_id)):
            raise TypeError('Portal price distraction retains exact owner, focus and price IDs')
        if not crosses_first_wound(self.profile_change):
            raise ValueError('Portal price distraction requires its actual living first Brute Wound')
        replace(self.profile_change)


@dataclass(frozen=True,slots=True)
class PcNpcDrownedDistractionSource:
    """First Wound from this actual paid Drowned Prayer and its health ACK."""
    prayer: 'PcPrayerEffectProof'
    ack: 'PcDrownedProfileProof'

    def __post_init__(self):
        from towr.domain.pc_drowned_prayer_models import PcDrownedProfileProof,drowned_profile_receipt
        from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
        from towr.domain.faith_prayer_test_models import _same
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        if type(self.prayer) is not PcPrayerEffectProof or type(self.ack) is not PcDrownedProfileProof:
            raise TypeError('Drowned distraction retains its exact paid Prayer and actual profile ACK')
        paid,wound=drowned_profile_receipt(self.ack.source.history,self.ack)
        if not _same(paid,self.prayer) or not crosses_first_wound(wound.state_change):
            raise ValueError('Drowned distraction requires its actual paid first Brute Wound')
        definition=pc_actor_npc_snapshot(self.ack.source,self.actor_id).definition
        if not _distracts_on_wound(definition) or self.actor_id==self.focus_actor_id:
            raise ValueError('Drowned distraction belongs to its actual Brewguard and another caster')
        validate_pc_book_npc_definition(definition)

    @property
    def actor_id(self):return self.ack.target_id
    @property
    def focus_actor_id(self):return self.prayer.action.source_request.actor_id
    @property
    def profile_change(self):return self.ack.change
    @property
    def source_id(self):return self.prayer.id


def drowned_distraction_from_ack(source,prayer,ack,*,state):
    enemy=_distraction_target(source,ack.target_id,state)
    if enemy is None or not _distracts_on_wound(enemy.definition) or not crosses_first_wound(ack.change):return None
    return PcNpcDrownedDistractionSource(prayer,ack)


def _distraction_target(source,actor,state):
    if state is None:return source.enemy(actor)
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids, pc_npc_source
    if state.source is not source:raise ValueError('distraction requires its actual encounter source')
    return pc_npc_source(state,actor) if actor in pc_npc_actor_ids(state) else None


def portal_price_distraction_from_ack(source,price,ack,*,state=None):
    from towr.domain.pc_portal_give_ground_models import (PcPortalGiveGroundProof,
        PcPortalGiveGroundProfileAck,pc_portal_give_ground_profile_receipt)
    if type(price) is not PcPortalGiveGroundProof or type(ack) is not PcPortalGiveGroundProfileAck:
        raise TypeError('Portal price distraction requires its actual impact-price and ACK')
    actual,wound=pc_portal_give_ground_profile_receipt(ack.source.history,ack)
    from towr.domain.faith_prayer_test_models import _same
    if not _same(actual,price):raise ValueError('Portal price distraction replaced its actual preceding price')
    enemy=_distraction_target(source,ack.target_id,state)
    if enemy is None or not _distracts_on_wound(enemy.definition) or not crosses_first_wound(ack.change):return None
    validate_pc_book_npc_definition(enemy.definition)
    if wound.wounds_inflicted<1:raise ValueError('Brewguard price focus requires one actual first Wound')
    return PcNpcPortalPriceDistractionSource(ack.target_id,price.request.pending.inflictor_id,price.id,ack.change)


def cleaving_distraction_from_profile_wound(source,wave,ack,*,state=None):
    from towr.domain.pc_cleaving_blow_models import PcCleavingStartProof,PcCleavingProfileProof
    if type(wave) is not PcCleavingStartProof or type(ack) is not PcCleavingProfileProof:
        raise TypeError('Cleaving distraction requires its exact actual wave and acknowledgement')
    enemy=_distraction_target(source,ack.target_id,state)
    if enemy is None or not _distracts_on_wound(enemy.definition) or not crosses_first_wound(ack.source): return None
    validate_pc_book_npc_definition(enemy.definition)
    if ack.wave_id!=wave.wave_id or ack.target_id not in wave.target_ids:
        raise ValueError('Cleaving distraction lost its source wave')
    return PcNpcCleavingDistractionSource(ack.target_id,wave.trigger.actor_id,wave.wave_id,ack.source)


@dataclass(frozen=True,slots=True)
class PcNpcDistractionExpiredProof:
    source: PcNpcDistractionSource | PcNpcGrudgeDistractionSource | PcNpcWaveDistractionSource | PcNpcCleavingDistractionSource | PcNpcPortalPriceDistractionSource | PcNpcDrownedDistractionSource
    death_source_id: str
    body: BilocationImpactTarget | None = None
    injury: CharacterInjuryState | ProfileInjuryState | None = None

    def __post_init__(self):
        if type(self.source) not in (PcNpcDistractionSource,PcNpcGrudgeDistractionSource,PcNpcWaveDistractionSource,PcNpcCleavingDistractionSource,PcNpcPortalPriceDistractionSource,PcNpcDrownedDistractionSource):
            raise TypeError('distraction expiry requires its exact typed source')
        replace(self.source)
        if type(self.death_source_id) is not str or not self.death_source_id.strip():
            raise TypeError('distraction expiry requires its confirmed death source')
        if self.body is not None and (type(self.body) is not BilocationImpactTarget
                or self.body.effect.caster_id!=self.source.actor_id):
            raise TypeError('NPC focus expiry retains its actual physical owner')
        if self.body is not None and type(self.injury) not in (CharacterInjuryState,ProfileInjuryState):
            raise TypeError('NPC focus expiry retains the actual body condition result')
        if self.injury is not None and type(self.injury) not in (CharacterInjuryState,ProfileInjuryState):
            raise TypeError('NPC focus expiry requires its exact retained injury result')


def distraction_from_profile_wound(source,attack,change,*,target_source=None,state=None):
    """Source IDs supplement the actual Attack/profile receipt, never replace it."""
    if state is not None:
        from towr.domain.pc_npc_source_registry import pc_npc_actor_ids, pc_npc_source
        from towr.domain.pc_actor_models import pc_actor_side
        from towr.domain.faith_prayer_test_models import _same
        if state.source is not source:raise ValueError('distraction requires its actual encounter source')
        pc_actor_side(state,attack.request.actor_id)
        if attack.request.target_id not in pc_npc_actor_ids(state):
            return None
        actual=pc_npc_source(state,attack.request.target_id)
        if target_source is not None and not _same(target_source,actual):
            raise ValueError('distraction replaced the actual arrived target source')
        enemy=actual
    else:
        enemy=source.enemy(attack.request.target_id)
        if target_source is not None and target_source!=enemy:
            raise ValueError('new distraction target requires its actual current actor registry')
    if enemy is None or not _distracts_on_wound(enemy.definition) or not crosses_first_wound(change):
        return None
    validate_pc_book_npc_definition(enemy.definition)
    from towr.domain.pc_demigryph_models import pc_kernel_resolution
    result=pc_kernel_resolution(attack).profile_wound
    allowed=(*source.pc_activation_order,*source.npc_activation_order)
    if (state is None and attack.request.actor_id not in allowed or result is None
            or result.state_change!=change or attack.request.target_id!=enemy.state.actor_id):
        raise ValueError('Brewguard distraction requires its actual attacker/profile Wound')
    return PcNpcDistractionSource(enemy.state.actor_id,attack.request.actor_id,
        attack.request.id,change)


def _warped_source(definition):
    from towr.domain.brute_wound_models import brute_wound_source,BruteRegenerationKind
    source = brute_wound_source(definition)
    return source is not None and source.regeneration is BruteRegenerationKind.WARPED_FORM


def wave_distraction_from_profile_wound(source,activation,ack,*,state=None):
    """Called only for the actual target-scoped wave profile acknowledgement."""
    from towr.domain.pc_warped_form_models import STAGGER_WAVE_ACTIVATION_TYPES,PcWarpedFormProfileProof
    if type(activation) not in STAGGER_WAVE_ACTIVATION_TYPES or type(ack) is not PcWarpedFormProfileProof:
        raise TypeError('wave distraction requires exact activation and profile proofs')
    replace(activation)
    replace(ack)
    enemy=_distraction_target(source,ack.target_id,state)
    if enemy is None or not _distracts_on_wound(enemy.definition) or not crosses_first_wound(ack.source):
        return None
    validate_pc_book_npc_definition(enemy.definition)
    causer=_distraction_target(source,activation.actor_id,state)
    if causer is None:
        raise ValueError('wave distraction requires its actual Brute source')
    validate_pc_book_npc_definition(causer.definition)
    from towr.domain.brute_wound_models import brute_wound_source
    bands = brute_wound_source(causer.definition)
    from towr.domain.pc_charging_bull_models import PcChargingBullProof
    from towr.domain.pc_giant_models import PcGiantLandingProof
    from towr.domain.pc_drunken_rampage_models import PcDrunkenRampageProof
    from towr.domain.pc_daemonologist_magic_models import PcDaemonVesselPriceProof
    if (not (_warped_source(causer.definition) or bands is not None and bands.quickening_storm
            or type(activation) in (PcChargingBullProof,PcGiantLandingProof,PcDrunkenRampageProof,PcDaemonVesselPriceProof)) or ack.activation_id!=activation.activation_id
            or ack.target_id not in (*activation.target_ids,*(body.effect.caster_id for _,body in activation.body_targets)) or ack.decision is not None):
        raise ValueError('Brewguard wave distraction changed its actual causer or first Wound')
    return PcNpcWaveDistractionSource(ack.target_id,activation.actor_id,activation.activation_id,ack.source)


def _wave_receipt(history,ack):
    """Find the real activation/target receipt immediately preceding this ACK."""
    from towr.domain.pc_warped_form_models import (
        STAGGER_WAVE_ACTIVATION_TYPES,PcWarpedFormTargetProof,PcWarpedFormProfileProof,PcWarpedFormEndProof,
    )
    if type(ack) is not PcWarpedFormProfileProof:
        raise TypeError('wave profile source requires its exact acknowledgement')
    replace(ack)
    activation=None
    target=None
    acknowledged=False
    for proof in history:
        if type(proof) in STAGGER_WAVE_ACTIVATION_TYPES:
            activation=proof
            target=None
            acknowledged=False
        elif type(proof) is PcWarpedFormTargetProof:
            target=proof
            acknowledged=False
        elif type(proof) is PcWarpedFormProfileProof:
            acknowledged=True
        elif type(proof) is PcWarpedFormEndProof:
            activation=None
            target=None
    if (activation is None or target is None or acknowledged
            or ack.activation_id!=activation.activation_id or target.activation_id!=activation.activation_id
            or target.request.target_id!=ack.target_id or target.request.id not in tuple(activation.activation_id+':target:'+placement for placement in activation.target_ids)
            or target.result.profile_wound is None or target.result.profile_wound.state_change!=ack.source):
        raise ValueError('wave profile ACK lacks its actual activation/target/Wound receipt')
    replace(activation)
    replace(target)
    return activation,target


def nearby_wound_distraction(state, history, proof):
    from towr.domain.pc_riposte_models import PcRiposteProfileAck,PcRiposteProof
    from towr.domain.pc_blunderbuss_models import PcBlunderbussProfileProof
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.injury_models import ProfileWoundResult
    if type(proof) is PcMagicEffectProof:
        from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
        if proof.task.kind not in (PcMagicTaskKind.DAMAGE,PcMagicTaskKind.STAGGER,PcMagicTaskKind.RANDOM_WOUND):
            return None
        profile = proof.result if type(proof.result) is ProfileWoundResult else getattr(proof.result,'profile_wound',None)
        if profile is None or not crosses_first_wound(profile.state_change):
            return None
        from towr.domain.pc_countercasting_models import completed_casting_proofs
        target = proof.task.target_id
        cast = next((row for row in reversed(completed_casting_proofs(history))
            if row.targets is not None and any(effect.resolution_id==(proof.task.spell_effect_id or proof.task.id)
                and effect.target_id==target for effect in row.targets.follow_ups)),None)
        if cast is None:
            return None
        actor,source,change = cast.actor_id,proof.task.id,profile.state_change
    elif type(proof) is PcRiposteProfileAck:
        target = proof.target_id
        impact = next(row for row in reversed(history) if type(row) is PcRiposteProof and row.id==proof.impact_id)
        actor,source,change = impact.defender_id,impact.id,impact.result.profile_wound.state_change
    elif type(proof) is PcBlunderbussProfileProof:
        target = proof.target_id
        attack=next(row for row in reversed(history) if type(row) in pc_kernel_attack_types()
            and row.request.kernel_request.id==proof.resolution_id)
        actor,source,change = attack.request.actor_id,proof.resolution_id,proof.source
    else:
        return None
    if actor == target or not crosses_first_wound(change):
        return None
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids, pc_npc_source
    if target not in pc_npc_actor_ids(state) or not _distracts_on_wound(pc_npc_source(state,target).definition):
        return None
    return PcNpcDistractionSource(target,actor,source,change)


def apply_nearby_wound_distraction(state,proof,injury,updates):
    cause = nearby_wound_distraction(state,state.history,proof)
    if cause is None:
        return injury
    updates['npc_distractions'] = replace_npc_distraction(state,state.npc_distractions,cause)
    return replace(injury,conditions=injury.conditions.with_condition(Condition.DISTRACTED))


def replace_npc_distraction(state,causes,cause):
    retained = tuple(row for row in causes if row.actor_id != cause.actor_id)
    return ordered_npc_distractions(state.source,(*retained,cause),state=state)


def npc_focus_source_id(source):
    if type(source) is PcNpcGrudgeDistractionSource:return source.encounter_id
    if type(source) is PcNpcDistractionSource:return source.attack_id
    if type(source) in (PcNpcWaveDistractionSource,PcNpcCleavingDistractionSource):return source.wave_id
    if type(source) is PcNpcPortalPriceDistractionSource:return source.price_id
    if type(source) is PcNpcDrownedDistractionSource:return source.source_id
    return None


def ordered_npc_distractions(source,causes,*,state=None):
    if state is not None:
        from towr.domain.pc_npc_source_registry import pc_npc_source_snapshots
        if state.source is not source:raise ValueError('distraction order requires its actual encounter registry')
        sources=pc_npc_source_snapshots(state)
    else:sources=source.npc_sources
    actors={enemy.state.actor_id for enemy in sources}
    for cause in causes:
        if type(cause) not in (PcNpcDistractionSource,PcNpcGrudgeDistractionSource,PcNpcWaveDistractionSource,PcNpcCleavingDistractionSource,PcNpcPortalPriceDistractionSource,PcNpcDrownedDistractionSource):
            raise TypeError('NPC distraction requires an exact typed cause')
        replace(cause)
        focus_ids=(actors if type(cause) is PcNpcWaveDistractionSource else
            (*actors,*source.pc_activation_order))
        if cause.actor_id not in actors or cause.focus_actor_id not in focus_ids:
            raise ValueError('NPC distraction source/focus must belong to the complete scenario')
    by_actor={cause.actor_id:cause for cause in causes}
    if len(by_actor) != len(causes):
        raise ValueError('NPC distraction sources must be unique by actor')
    return tuple(by_actor[enemy.state.actor_id] for enemy in sources
        if enemy.state.actor_id in by_actor)


def npc_distraction_for_body(state,actor,body):
    """Reconstruct the current single focus on an actual body.

    An inherited Grudge or Wound focus is replaced by the next genuine
    application to this body; an unrelated body's application cannot revive
    the previous one. Persistent non-focus conditions retain their owners.
    """
    from towr.domain.pc_bilocation_combat import bilocation_body_history
    from towr.domain.pc_melee_result_models import PcProfileWoundProof,pc_melee_proof_event
    from towr.domain.pc_warped_form_models import PcWarpedFormProfileProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingProfileProof,cleaving_wave_receipt
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProfileAck,pc_portal_give_ground_profile_receipt
    from towr.domain.pc_drowned_prayer_models import PcDrownedProfileProof,drowned_profile_receipt
    from towr.domain.pc_cooler_heads_models import PcCoolerHeadsActionProof
    from towr.domain.pc_distraction_models import PcDistractProof,PcDistractRecovery
    from towr.domain.pc_group_distraction_models import PcGroupDistractProof
    from towr.domain.pc_wyvern_stench_models import PcWyvernStenchProof
    from towr.domain.pc_investigation_models import PcInvestigationProof,clue_restarted_attention
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_troll_hag_models import PcBigSmartz
    from towr.domain.pc_npc_source_registry import pc_npc_source
    definition=pc_npc_source(state,actor).definition
    if not (_distracts_on_wound(definition) or npc_has_grudges(definition)):return None
    cause=None
    history=tuple(pc_melee_proof_event(row) for row in state.history)
    for index,proof in bilocation_body_history(state,actor,body=body):
        if type(proof) is PcNpcGrudgeEncounterProof and proof.policy.actor_id==actor:
            if state.source.npc(actor).state.injury.conditions.immunity(Condition.DISTRACTED) is None:
                cause=grudge_distraction_from_encounter(state.source,proof)
            continue
        if (type(proof) is PcNpcDistractionExpiredProof and proof.source==cause
              or type(proof) is PcCoolerHeadsActionProof and actor in proof.target_ids
              or type(proof) is PcDistractProof and proof.offer.target_id==actor and proof.condition is not None
                    and not proof.condition.application.blocked
              or type(proof) is PcGroupDistractProof and any(effect.target_id==actor and not effect.application.blocked
                    for effect in proof.effects)
              or type(proof) is PcWyvernStenchProof and proof.target_id==actor and proof.result.condition_application is not None
                    and not proof.result.condition_application.blocked
              or type(proof) is PcInvestigationProof and proof.actor_id==actor and clue_restarted_attention(state,proof,actor)
              or type(proof) is PcMagicEffectProof and type(proof.result) is PcBigSmartz and proof.result.target_id==actor
              or type(proof) is PcDistractRecovery and proof.actor_id==actor and proof.result.resolution.removed):
            cause=None
            continue
        if not _distracts_on_wound(definition):continue
        new=None
        prefix=history[:index]
        if type(proof) is PcProfileWoundProof:
            attack=next((row for row in reversed(prefix) if type(row) in pc_kernel_attack_types()),None)
            if attack is not None and attack.request.target_id==actor:
                new=distraction_from_profile_wound(state.source,attack,proof.source,state=state)
        elif type(proof) is PcWarpedFormProfileProof and proof.target_id==actor:
            activation,_=_wave_receipt(prefix,proof)
            new=wave_distraction_from_profile_wound(state.source,activation,proof,state=state)
        elif type(proof) is PcCleavingProfileProof and proof.target_id==actor:
            wave,_=cleaving_wave_receipt(prefix,proof)
            new=cleaving_distraction_from_profile_wound(state.source,wave,proof,state=state)
        elif type(proof) is PcPortalGiveGroundProfileAck and proof.target_id==actor:
            price,_=pc_portal_give_ground_profile_receipt(prefix,proof)
            new=portal_price_distraction_from_ack(state.source,price,proof,state=state)
        elif type(proof) is PcDrownedProfileProof and proof.target_id==actor:
            paid,_=drowned_profile_receipt(prefix,proof)
            new=drowned_distraction_from_ack(state.source,paid,proof,state=state)
        elif (type(proof) is PcMagicEffectProof and proof.task.target_id==actor
                or getattr(proof,'target_id',None)==actor):
            new=nearby_wound_distraction(state,prefix,proof)
        if new is not None and new.actor_id==actor:cause=new
    return cause


def _confirmed_death_source(history,actor):
    from towr.domain.pc_miracle_life_models import current_life_start
    from towr.domain.pc_miracle_end_models import PcMiracleBattleEndProof,MorrMiracleLifeEnd
    from towr.domain.faith_morr_hazard_models import hazard_profile_outcome_at
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProfileAck,pc_portal_give_ground_profile_receipt
    from towr.domain.pc_melee_result_models import (
        PcWoundCompletionProof,PcTurnEndProof,PcIncapacitatedTurnEndProof,PcProfileWoundProof,PcAttackProof,
    )
    from towr.domain.pc_warped_form_models import PcWarpedFormProfileProof
    from towr.domain.pc_demigryph_models import PcDemigryphStrikeProof,pc_kernel_resolution
    from towr.domain.pc_falling_models import PcFallingProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingProfileProof,cleaving_wave_receipt
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_drowned_prayer_models import (
        PcDrownedPrayerEffect,PcDrownedProfileProof,PcDrownedMinionDefeatProof,drowned_minion_receipt,
    )
    from towr.domain.pc_last_rites_models import PcLastRitesMinionAck,PcLastRitesProfileAck,PcLastRitesPrayerEffect
    from towr.domain.pc_bitter_stagger_models import PcBitterProfileAck,PcBitterStaggerProof,_paid_for_impact
    from towr.domain.pc_riposte_models import PcRiposteProfileAck
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.injury_models import ProfileInjuryState,injury_is_defeated
    first=current_life_start(history,actor)
    for index in range(len(history)-1,first-1,-1):
        proof=history[index]
        from towr.domain.pc_profile_critical_models import PcMountedProfileCriticalProof,profile_critical_death_receipt
        if type(proof) is PcMountedProfileCriticalProof and proof.request.actor_id==actor and proof.result.fatal:
            profile_critical_death_receipt(history,actor,proof.result.state.defeat_cause)
            return proof.request.id
        if type(proof) is PcMiracleBattleEndProof and actor in proof.targets:
            from towr.domain.faith_prayer_test_models import _same
            if not _same(proof.source.history,history[:index]) or not _same(proof,replace(proof)):
                raise ValueError('Miracle life end lost its exact actual terminal source prefix')
            return MorrMiracleLifeEnd(proof,actor).source_id
        from towr.domain.pc_martyr_models import pc_martyr_profile_outcome_at
        martyr=pc_martyr_profile_outcome_at(history,index,actor)
        if martyr is not None and martyr[0] is NpcDefeatDisposition.KILLED:return martyr[1]
        hazard=hazard_profile_outcome_at(history,index,actor)
        if hazard is not None and hazard[0] is NpcDefeatDisposition.KILLED:return hazard[1]
        if type(proof) is PcDrownedMinionDefeatProof and proof.target_id==actor:
            from towr.domain.injury_models import MinionStaggerDefeatOutcome
            _,defeat=drowned_minion_receipt(history[:index],proof)
            if defeat.cause.outcome is MinionStaggerDefeatOutcome.DESTROYED:
                return defeat.request_id
        if type(proof) is PcPortalGiveGroundProfileAck and proof.target_id==actor:
            price,result=pc_portal_give_ground_profile_receipt(history[:index],proof)
            if (proof.change.defeated and result.wounds_inflicted
                    and proof.disposition is NpcDefeatDisposition.KILLED):
                return proof.id+':defeat'
        if (type(proof) is PcRiposteProfileAck and proof.target_id == actor and proof.decision is not None
                and proof.decision.disposition is NpcDefeatDisposition.KILLED):
            return proof.id + ':defeat'
        if type(proof) in (PcLastRitesMinionAck,PcLastRitesProfileAck) and proof.target_id==actor:
            from towr.domain.faith_prayer_test_models import _same
            from towr.domain.pc_last_rites_models import validate_pc_last_rites_ack
            paid=next((row for row in reversed(history[:index]) if type(row) is PcPrayerEffectProof
                and row.id==proof.effect_id and type(row.effect) is PcLastRitesPrayerEffect),None)
            if paid is None or proof.source.history!=history[:index]:
                raise ValueError('Last Rites death lost its actual paid effect and prior history')
            from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
            validate_pc_melee_source_types(proof.source.history,history[:index])
            validate_pc_last_rites_ack(proof.source,proof)
            if type(proof) is PcLastRitesMinionAck:return proof.cause.source_id
            decision=proof.decision
            if (proof.change.defeated and type(decision) is MinionDefeatDecision
                    and decision.target_id==actor and decision.gm_approved is True
                    and decision.disposition is NpcDefeatDisposition.KILLED):return proof.id+':defeat'
        if type(proof) is PcBitterProfileAck and proof.target_id==actor:
            from towr.domain.faith_prayer_test_models import _same
            from towr.domain.pc_ailment_prayer_models import pc_bitter_treatment
            impact=next((row for row in reversed(history[:index]) if type(row) is PcBitterStaggerProof
                and row.id==proof.stagger_id),None)
            if impact is None or not _same(proof.source.history,history[:index]):
                raise ValueError('Bitter self-harm death lost its actual paid application and prior history')
            paid=_paid_for_impact(impact.source,impact);result=impact.result.profile_wound
            treatment=pc_bitter_treatment(impact.source,actor,paid.effect.result.patient.actor_id,
                paid.effect.result.selected_ids,paid.action.source_request.bitter_treatment_id)
            if (result is None or not _same(result.state_change,proof.change)
                    or impact.request.target_id!=actor):
                raise ValueError('Bitter self-harm disposition changed its actual accepted Profile Wound')
            if result.wounds_inflicted and proof.change.defeated and treatment.priest_defeat_disposition is NpcDefeatDisposition.KILLED:
                return proof.id+':defeat'
        if type(proof) is PcDrownedProfileProof:
            decision=proof.decision
            if (proof.target_id==actor and proof.change.defeated
                    and type(decision) is MinionDefeatDecision and decision.target_id==actor
                    and decision.gm_approved is True and decision.disposition is NpcDefeatDisposition.KILLED):
                from towr.domain.faith_prayer_test_models import _same
                paid=next((row for row in reversed(history[:index]) if type(row) is PcPrayerEffectProof
                    and row.id==proof.effect_id and type(row.effect) is PcDrownedPrayerEffect),None)
                if (paid is None or not _same(proof.source.history,history[:index])
                        or paid.effect.result.source.target_id!=actor
                        or paid.effect.source.activation.actor_id!=decision.attacker_id
                        or paid.effect.impact is None or paid.effect.impact.profile_wound is None
                        or paid.effect.impact.profile_wound.wounds_inflicted<1
                        or not _same(paid.effect.impact.profile_wound.state_change,proof.change)):
                    raise ValueError('Drowned death disposition lost its actual paid Wound and prior history')
                return proof.id+':defeat'
        if type(proof) is PcMagicEffectProof and proof.task.target_id==actor:
            if (proof.task.kind in (PcMagicTaskKind.DEATH, PcMagicTaskKind.DESTROY_UNDEAD)
                    and proof.result is None and proof.previous_injury is not None
                    and not injury_is_defeated(proof.previous_injury)):
                return proof.task.id
            result_state=getattr(proof.result,'state',None)
            if type(result_state) is ProfileInjuryState and result_state.defeated:
                decision=proof.decision
                approved=(proof.gm_disposition is NpcDefeatDisposition.KILLED or
                    type(decision) is MinionDefeatDecision and decision.target_id==actor
                    and decision.gm_approved is True and decision.disposition is NpcDefeatDisposition.KILLED)
                if approved:return proof.task.id+':defeat'
        if type(proof) is PcCleavingProfileProof:
            decision=proof.decision
            if (type(decision) is MinionDefeatDecision and decision.target_id==actor
                    and decision.gm_approved is True and decision.disposition is NpcDefeatDisposition.KILLED
                    and proof.source.defeated):
                wave,_=cleaving_wave_receipt(history[:index],proof)
                if decision.attacker_id!=wave.trigger.actor_id:
                    raise ValueError('Cleaving focus death changed its actual Wound causer')
                return wave.wave_id+':'+actor+':defeat'
        if type(proof) is PcFallingProof:
            decision=proof.npc_disposition
            if (proof.actor_id==actor and decision is NpcDefeatDisposition.KILLED
                    and proof.result is not None and proof.result.profile_wound is not None
                    and proof.result.state.defeated):
                # Falling's validated journal entry stores the agreed disposition
                # directly; it has no Attack/MinionDefeatDecision receipt.
                return proof.request.id+':defeat'
        if type(proof) in (PcProfileWoundProof,PcWarpedFormProfileProof):
            decision=proof.decision
            if (type(decision) is not MinionDefeatDecision or decision.target_id!=actor
                    or not proof.source.defeated or decision.disposition is not NpcDefeatDisposition.KILLED
                    or type(decision.gm_approved) is not bool or not decision.gm_approved):
                continue
            replace(decision)
            if type(proof) is PcWarpedFormProfileProof:
                activation,target=_wave_receipt(history[:index],proof)
                if decision.attacker_id!=activation.actor_id or proof.target_id!=actor:
                    raise ValueError('NPC focus death has a detached wave disposition')
                return activation.activation_id+':'+actor+':defeat'
            attack=next((item for item in reversed(history[:index])
                if type(item) in pc_kernel_attack_types()),None)
            from towr.domain.pc_monstrosity_models import PcMonstrosityReactionProof
            reaction=next((item for item in reversed(history[:index]) if type(item) in (*pc_kernel_attack_types(),PcMonstrosityReactionProof)),None)
            wound=(reaction.result.profile_wound if type(reaction) is PcMonstrosityReactionProof
                and attack is not None and reaction.request.source.resolution_id==attack.request.kernel_request.id
                else None if attack is None else pc_kernel_resolution(attack).profile_wound)
            if (attack is None or attack.request.actor_id!=decision.attacker_id
                    or attack.request.target_id!=actor or wound is None or wound.state_change!=proof.source):
                raise ValueError('NPC focus death has a detached Attack disposition')
            return attack.request.id+':defeat'

        if (type(proof) is PcWoundCompletionProof and proof.completion.state.dead
                and proof.completion.source_request.roll.source_request.target_id==actor):
            return proof.completion.request_id
        from towr.domain.pc_beast_command_models import PcBeastTurnEndProof
        from towr.domain.pc_companion_turn_models import PcCompanionWaitProof
        if (type(proof) in (PcTurnEndProof,PcIncapacitatedTurnEndProof,PcBeastTurnEndProof,PcCompanionWaitProof)
                and proof.critical is not None and proof.critical.result.source_request.actor_id==actor):
            from towr.domain.profile_critical_injury_models import ProfileCriticalInjuryTestResult
            if type(proof.critical.result) is ProfileCriticalInjuryTestResult:
                if proof.critical.result.fatal:
                    from towr.domain.pc_profile_critical_models import profile_critical_death_receipt
                    profile_critical_death_receipt(history,actor,proof.critical.result.state.defeat_cause)
                    return proof.critical.result.source_request.id
            elif proof.critical.result.state.dead:return proof.result.request_id
    return None


def _living_morr_focus(state,actor):
    ledger=next((row for row in getattr(state,'morr_protections',()) if row.target_id==actor),None)
    return ledger is not None and not ledger.dead


def expected_pc_npc_distraction_expiry(state):
    """Wait for the real Wound/Fate queue; raw lethal injury is not a death proof."""
    if state.pending or state.pending_wound is not None:
        return None
    from towr.domain.pc_bilocation_combat import bilocation_body_targets,surviving_bilocation_target
    from towr.domain.pc_npc_source_registry import pc_npc_source_snapshots
    sources=[(cause,None) for cause in state.npc_distractions]
    for row in pc_npc_source_snapshots(state):
        actor=row.state.actor_id
        if not (_distracts_on_wound(row.definition) or npc_has_grudges(row.definition)):continue
        bodies=tuple(bilocation_body_targets(state,actor).values()) or (surviving_bilocation_target(state,actor),)
        if bodies==(None,):continue
        sources=[(cause,body) for cause,body in sources if cause.actor_id!=actor]
        for body in bodies:
            cause=npc_distraction_for_body(state,actor,body)
            if cause is not None:sources.append((cause,body))
    for cause,body in sources:
        if _living_morr_focus(state,cause.focus_actor_id):
            continue
        if cause.focus_actor_id not in state.source.pc_activation_order:
            # Defeat alone does not establish death: surrendered/knocked out lives.
            source_id=_confirmed_death_source(state.history,cause.focus_actor_id)
            if source_id is None:
                continue
            from towr.domain.pc_actor_models import pc_actor_injury
            if not injury_is_defeated(pc_actor_injury(state,cause.focus_actor_id)):
                raise ValueError('NPC focus death proof disagrees with its actual injury')
        else:
            if not state.participant(cause.focus_actor_id).injury.dead:
                continue
            source_id=_confirmed_death_source(state.history,cause.focus_actor_id)
            if source_id is None:
                raise ValueError('focus death must belong to this completed journal prefix')
        from towr.domain.pc_bilocation_combat import bilocation_body_view
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.pc_cooler_heads_models import _persistent_condition
        from towr.domain.pc_troll_stupidity_models import active_stupidity
        view=bilocation_body_view(state,body)
        injury=pc_actor_injury(view,cause.actor_id)
        retained=_persistent_condition(view,cause.actor_id,injury) or active_stupidity(view,cause.actor_id)
        if not retained:
            injury=replace(injury,conditions=injury.conditions.without_condition(Condition.DISTRACTED))
        return PcNpcDistractionExpiredProof(cause,source_id,body,injury if body is not None or retained else None)
    return None


def pc_npc_distraction_test_modifiers(state,actor_id,target_id):
    from towr.domain.pc_troll_stupidity_models import active_stupidity
    if active_stupidity(state,actor_id):return ()
    if expected_pc_npc_grudge_encounter(state) is not None:
        raise ValueError('grudge encounter must precede Test preparation')
    if expected_pc_npc_distraction_expiry(state) is not None:
        raise ValueError('confirmed focus death must expire Distracted before Test preparation')
    from towr.domain.pc_distraction_models import distract_test_modifiers
    modifiers = distract_test_modifiers(state,actor_id,target_id)
    if modifiers is not None:
        return modifiers
    cause=next((cause for cause in state.npc_distractions if cause.actor_id==actor_id),None)
    if cause is None:
        from towr.domain.pc_hatred_models import pc_hatred_distraction_modifiers
        return pc_hatred_distraction_modifiers(state,actor_id,() if target_id is None else (target_id,))
    if cause.focus_actor_id==target_id:
        return ()
    return (DiceModifier(DISTRACTED_TEST_RULE_ID,-1),)


def validate_pc_npc_distractions(state):
    from towr.domain.pc_drowned_prayer_models import PcDrownedProfileProof,drowned_profile_receipt
    from towr.domain.pc_melee_result_models import PcAttackProof,PcProfileWoundProof
    from towr.domain.pc_demigryph_models import PcDemigryphStrikeProof
    from towr.domain.pc_warped_form_models import PcWarpedFormProfileProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingProfileProof,cleaving_wave_receipt
    from towr.domain.pc_portal_give_ground_models import PcPortalGiveGroundProfileAck,pc_portal_give_ground_profile_receipt
    if type(state.npc_distractions) is not tuple:
        raise TypeError('NPC distraction bank must be an exact tuple')
    from towr.domain.pc_npc_grudge_policy_models import npc_has_grudges
    supported=(BREWGUARD_DEFINITION_ID,MINER_DEFINITION_ID)
    from towr.domain.pc_npc_source_registry import pc_npc_source_snapshots
    if not any((enemy.definition.id in supported or _distracts_on_wound(enemy.definition) or npc_has_grudges(enemy.definition)) for enemy in pc_npc_source_snapshots(state)):
        if state.npc_distractions:
            raise ValueError('no admitted book source can own these distractions')
        return
    expected=[]
    attack=None
    encountered=[]
    selected={policy.actor_id for policy in state.source.npc_grudge_policies}
    encounter_order=tuple(enemy.state.actor_id for enemy in state.source.npc_sources if enemy.state.actor_id in selected)
    ordinary_started=False
    from towr.domain.pc_distraction_models import PcDistractProof,PcDistractRecovery,active_distract_source
    from towr.domain.pc_group_distraction_models import PcGroupDistractProof
    from towr.domain.pc_investigation_models import PcInvestigationProof, clue_restarted_attention
    from towr.domain.pc_cooler_heads_models import PcCoolerHeadsActionProof
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    for index,proof in enumerate(state.history):
        event = pc_melee_proof_event(proof)
        if (type(event) is PcDistractProof and event.condition is not None
                and not event.condition.application.blocked):
            expected = [row for row in expected if row.actor_id != event.offer.target_id]
        from towr.domain.pc_wyvern_stench_models import PcWyvernStenchProof
        if (type(event) is PcWyvernStenchProof and event.result.condition_application is not None
                and not event.result.condition_application.blocked):
            expected = [row for row in expected if row.actor_id != event.target_id]
        if type(event) is PcGroupDistractProof:
            targets = {effect.target_id for effect in event.effects if not effect.application.blocked}
            expected = [row for row in expected if row.actor_id not in targets]
        if type(event) is PcInvestigationProof and clue_restarted_attention(state,event,event.actor_id):
            expected = [row for row in expected if row.actor_id != event.actor_id]
        if type(event) is PcDistractRecovery and event.result.resolution.removed:
            expected=[row for row in expected if row.actor_id!=event.actor_id]
        if type(event) is PcCoolerHeadsActionProof:
            from towr.domain.pc_cooler_heads_models import cooler_heads_affects_focused_body
            from towr.domain.pc_morr_body_models import MorrPhysicalView
            historical=MorrPhysicalView(state,{'history':state.history[:index]})
            expected = [row for row in expected if not cooler_heads_affects_focused_body(historical,event,row.actor_id)]
        from towr.domain.pc_magic_models import PcMagicEffectProof
        from towr.domain.pc_troll_hag_models import PcBigSmartz
        if type(event) is PcMagicEffectProof and type(event.result) is PcBigSmartz:
            expected=[row for row in expected if row.actor_id!=event.result.target_id]
        if type(proof) is PcNpcGrudgeEncounterProof:
            if ordinary_started:
                raise ValueError('grudge encounter cannot be deferred into an ordinary combat phase')
            cause=grudge_distraction_from_encounter(state.source,proof)
            encountered.append(cause.actor_id)
            if tuple(encountered)!=encounter_order[:len(encountered)]:
                raise ValueError('grudge encounter changed its source order or was applied twice')
            if state.source.npc(cause.actor_id).state.injury.conditions.immunity(Condition.DISTRACTED) is None:
                expected.append(cause)
            continue
        from towr.domain.pc_turn_start_models import pc_turn_start_evidence
        if pc_turn_start_evidence(event) is not None and not ordinary_started and tuple(encountered)!=encounter_order:
            raise ValueError('ordinary combat cannot skip selected grudge encounters')
        ordinary_started=ordinary_started or pc_turn_start_evidence(event) is not None
        if type(proof) in pc_kernel_attack_types():
            attack=proof
        elif type(proof) is PcProfileWoundProof:
            if attack is None:
                raise ValueError('profile ACK has no source Attack')
            cause=distraction_from_profile_wound(state.source,attack,proof.source,state=state)
            if cause is not None:
                expected = [row for row in expected if row.actor_id != cause.actor_id]
                expected.append(cause)
        elif type(proof) is PcWarpedFormProfileProof:
            activation,_=_wave_receipt(state.history[:index],proof)
            cause=wave_distraction_from_profile_wound(state.source,activation,proof,state=state)
            if cause is not None:
                expected = [row for row in expected if row.actor_id != cause.actor_id]
                expected.append(cause)
        elif type(proof) is PcCleavingProfileProof:
            wave,_=cleaving_wave_receipt(state.history[:index],proof)
            cause=cleaving_distraction_from_profile_wound(state.source,wave,proof,state=state)
            if cause is not None:
                expected = [row for row in expected if row.actor_id != cause.actor_id]
                expected.append(cause)
        elif type(proof) is PcPortalGiveGroundProfileAck:
            price,_=pc_portal_give_ground_profile_receipt(state.history[:index],proof)
            cause=portal_price_distraction_from_ack(state.source,price,proof,state=state)
            if cause is not None:
                expected = [row for row in expected if row.actor_id != cause.actor_id]
                expected.append(cause)
        elif type(proof) is PcDrownedProfileProof:
            paid,_=drowned_profile_receipt(state.history[:index],proof)
            cause=drowned_distraction_from_ack(state.source,paid,proof,state=state)
            if cause is not None:
                expected = [row for row in expected if row.actor_id != cause.actor_id]
                expected.append(cause)
        elif type(proof) is PcNpcDistractionExpiredProof:
            replace(proof)
            if _living_morr_focus(state,proof.source.focus_actor_id):
                raise ValueError('a living Morr-protected focus cannot expire from its pending mortal cause')
            from towr.domain.pc_morr_body_models import MorrPhysicalView
            historical=MorrPhysicalView(state,{'history':state.history[:index]})
            owned=(proof.source in expected if proof.body is None else npc_distraction_for_body(
                historical,proof.source.actor_id,proof.body)==proof.source)
            if (not owned or proof.death_source_id!=
                    _confirmed_death_source(state.history[:index],proof.source.focus_actor_id)):
                raise ValueError('distraction expiry is detached, duplicated or lacks confirmed death')
            if proof.source in expected:expected.remove(proof.source)
        else:
            cause = nearby_wound_distraction(state,state.history[:index],proof)
            if cause is not None:
                expected = [row for row in expected if row.actor_id != cause.actor_id]
                expected.append(cause)
    from towr.domain.pc_bilocation_combat import current_bilocation_target,surviving_bilocation_target
    for row in pc_npc_source_snapshots(state):
        actor=row.state.actor_id
        if not (_distracts_on_wound(row.definition) or npc_has_grudges(row.definition)):continue
        body=current_bilocation_target(state,actor) or surviving_bilocation_target(state,actor)
        if body is None:continue
        expected=[row for row in expected if row.actor_id!=actor]
        cause=npc_distraction_for_body(state,actor,body)
        if cause is not None:expected.append(cause)
    expected=ordered_npc_distractions(state.source,expected,state=state)
    if state.npc_distractions!=expected:
        raise ValueError('NPC distraction bank changed its actual Wound/expiry history')
    for cause in state.npc_distractions:
        if type(cause) not in (PcNpcDistractionSource,PcNpcGrudgeDistractionSource,PcNpcWaveDistractionSource,PcNpcCleavingDistractionSource,PcNpcPortalPriceDistractionSource,PcNpcDrownedDistractionSource):
            raise TypeError('NPC distraction bank requires exact typed sources')
        replace(cause)
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    validate_pc_melee_source_types(state.npc_distractions,expected)
    actors={cause.actor_id for cause in expected}
    # A canonical printed Wound/Grudge source can coexist with a separately
    # acquired Hatred. Its passive owner authenticates that bank independently.
    actors.update(row.actor_id for row in state.hatred if row.owns_condition)
    from towr.domain.pc_cooler_heads_models import _persistent_condition
    from towr.domain.pc_troll_stupidity_models import PcTrollStupidityProof,active_stupidity
    for enemy in state.enemies:
        actor = enemy.state.actor_id
        if not (enemy.definition.id in supported or _distracts_on_wound(enemy.definition) or npc_has_grudges(enemy.definition)):
            continue
        has_focus=actor in actors or active_distract_source(state,actor) is not None
        has_condition=enemy.state.injury.conditions.has(Condition.DISTRACTED)
        if has_focus and not has_condition:
            raise ValueError('NPC Distracted flag differs from its source/focus bank')
        if has_condition and not has_focus and not (_persistent_condition(state,actor,enemy.state.injury)
                or active_stupidity(state,actor) and any(type(pc_melee_proof_event(raw)) is PcTrollStupidityProof
                    and pc_melee_proof_event(raw).actor_id==actor for raw in state.history)):
            raise ValueError('NPC Distracted flag differs from its source/focus bank')
