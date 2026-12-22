"""Closed PC hit effects: early Prone and independent post-Damage Drained."""
from __future__ import annotations

from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.attack_models import (AttackOutcome,ConditionOnHitSpec,ProneBeforeGiveGroundSpec,
    NearbyTargetsStaggerSpec,ConditionAfterGiveGroundSpec,ConditionOnGiveGroundOrWoundSpec)
from towr.domain.condition_models import Condition,ConditionApplicationResult,ConditionState,EffectClassification
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.pc_mount_models import (HORSE_NOBLE_STEED_RULE_ID,PEGASUS_KNIGHTS_RULE_ID,
    DEMIGRYPH_FEARSOME_RULE_ID,SKELETAL_STEED_FRIGHTENING_RULE_ID,GREAT_STAG_FEARSOME_RULE_ID,
    GREAT_STAG_KNIGHTS_RULE_ID)

if TYPE_CHECKING:
    from towr.domain.action_execution_models import AttackActionExecutionRequest
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.resolution_models import KernelAttackRequest,ResolutionResult


CRUSHING_WEIGHT_PRONE_RULE_ID = 'RULE-PROFILE-CREATURE-010:crushing-weight-prone'


def validate_pc_hit_effects(effects: tuple[ConditionOnHitSpec | ProneBeforeGiveGroundSpec,...]) -> None:
    if (type(effects) is not tuple or len(set(effects))!=len(effects)
            or sum(type(effect) is ProneBeforeGiveGroundSpec for effect in effects)>1):
        raise ValueError('hit effects require distinct complete Condition sources and one early Prone')
    for effect in effects:
        if type(effect) not in (ConditionOnHitSpec,ProneBeforeGiveGroundSpec):
            raise TypeError('PC hit effect must retain its exact admitted type')
        replace(effect)
        if type(effect.rule_id) is not str or not effect.rule_id.strip():
            raise TypeError('PC hit effect requires its exact source Rule ID')
        if type(effect) is ProneBeforeGiveGroundSpec:
            from towr.domain.monstrosity_models import MONSTROSITY_PRONE_RULE_ID
            from towr.domain.ogre_models import OGRE_THROW_RULE_ID
            from towr.domain.giant_models import GIANT_THROW_RULE_ID
            from towr.domain.pc_crown_models import MIGHTY_ANTLERS_CHARGE_RULE_ID
            if type(effect.affects_monstrosities) is not bool:
                raise TypeError('pre-Stagger Prone requires its exact bool flag')
            if not ((effect.rule_id in (CRUSHING_WEIGHT_PRONE_RULE_ID,MONSTROSITY_PRONE_RULE_ID,GIANT_THROW_RULE_ID,OGRE_THROW_RULE_ID,MIGHTY_ANTLERS_CHARGE_RULE_ID) and effect.affects_monstrosities)
                    or (effect.rule_id==HORSE_NOBLE_STEED_RULE_ID and not effect.affects_monstrosities)
                    or (effect.rule_id in (PEGASUS_KNIGHTS_RULE_ID,GREAT_STAG_KNIGHTS_RULE_ID) and effect.affects_monstrosities)):
                raise ValueError('pre-Stagger Prone requires its complete Crushing Weight or Noble Steed source')
        elif (type(effect.condition) is not Condition
                or (effect.condition is not Condition.DRAINED and not (
                    effect.condition is Condition.ABLAZE and effect.rule_id in (
                        'RULE-MAGIC-ITEM-003:dragon-fire-arrow','RULE-FAITH-003:hammer-of-sigmar-first-hit')))
                or type(effect.classification) is not EffectClassification
                or effect.classification is not EffectClassification.UNCLASSIFIED):
            raise ValueError('on-hit effect requires its admitted Drained or Dragon fire source')


def _primary_hit_effects(effects):
    # Nearby has a separate ordered target owner; it never modifies primary again.
    from towr.domain.ranged_weapon_attack_preparation_models import BLUNDERBUSS_NEARBY_STAGGER_RULE_ID
    from towr.domain.faith_summon_models import WHITE_WOLF_SOURCE
    from towr.domain.pc_frightening_models import FRIGHTENING_RULE_ID
    from towr.domain.pc_necromancy_battlefield_models import FACE_OF_DEATH_RULE_ID
    from towr.domain.pc_raise_dead_models import SKELETON_FEARSOME
    from towr.domain.pc_brute_ability_models import BRUTE_FEARSOME_RULE_ID
    from towr.domain.pc_nehekharan_models import NEHEKHARAN_FEARSOME_RULE_ID
    from towr.domain.pc_vampire_models import VAMPIRE_FEARSOME_RULE_ID
    if type(effects) is not tuple or len(set(effects))!=len(effects):
        raise ValueError('primary hit effects require unique complete typed sources')
    primary=[]
    for effect in effects:
        if type(effect) is NearbyTargetsStaggerSpec:
            replace(effect)
            if effect.rule_id!=BLUNDERBUSS_NEARBY_STAGGER_RULE_ID:
                raise ValueError('nearby effect lost its actual Blunderbuss source')
        elif type(effect) is ConditionAfterGiveGroundSpec:
            replace(effect)
            if (effect.condition is not Condition.BROKEN or effect.rule_id not in
                    (DEMIGRYPH_FEARSOME_RULE_ID,GREAT_STAG_FEARSOME_RULE_ID,SKELETAL_STEED_FRIGHTENING_RULE_ID,
                        WHITE_WOLF_SOURCE+':fearsome',FRIGHTENING_RULE_ID,FACE_OF_DEATH_RULE_ID,SKELETON_FEARSOME,
                        BRUTE_FEARSOME_RULE_ID,NEHEKHARAN_FEARSOME_RULE_ID,VAMPIRE_FEARSOME_RULE_ID)
                    or effect.rule_id != FACE_OF_DEATH_RULE_ID and effect.broken_recovery_threshold != 1):
                raise ValueError('after-Give-Ground Condition lost its actual creature ability')
            # This conditional reaction is validated against the actual
            # Stagger receipt; it is not an unconditional on-hit effect.
        elif type(effect) is ConditionOnGiveGroundOrWoundSpec:
            from towr.domain.pc_night_dweller_models import NIGHT_DWELLER_RULE_ID
            from towr.domain.pc_monstrosity_models import TERRIFYING_RULE_ID
            from towr.domain.pc_ignite_missiles_models import IGNITE_MISSILES_ABLAZE
            from towr.domain.pc_fire_spell_models import FLAMING_SWORD_ABLAZE
            replace(effect)
            if effect not in (IGNITE_MISSILES_ABLAZE, FLAMING_SWORD_ABLAZE, ConditionOnGiveGroundOrWoundSpec(
                    Condition.BROKEN, NIGHT_DWELLER_RULE_ID, EffectClassification.PSYCHOLOGICAL),
                    ConditionOnGiveGroundOrWoundSpec(Condition.BROKEN,TERRIFYING_RULE_ID,EffectClassification.PSYCHOLOGICAL)):
                raise ValueError('conditional hit effect lost its actual source')
        else:
            primary.append(effect)
    result=tuple(primary)
    validate_pc_hit_effects(result)
    return result


def pc_pre_stagger_target(kernel: KernelAttackRequest,outcome: AttackOutcome):
    """Project early Prone before the Stagger/Wound branch, without a late receipt."""
    effects = _primary_hit_effects(kernel.attack.secondary_effects)
    before = kernel.target_state
    effect=next((effect for effect in effects if type(effect) is ProneBeforeGiveGroundSpec),None)
    if outcome is not AttackOutcome.HIT or effect is None:
        return before,()
    if kernel.target_policy is TargetInjuryPolicy.MONSTROSITY and not effect.affects_monstrosities:
        return before,()
    return replace(before,conditions=before.conditions.with_condition(Condition.PRONE)),(effect.rule_id,)


@dataclass(frozen=True,slots=True)
class PcHitConditionSource:
    attack_id: str
    attacker_id: str
    target_id: str
    application_id: str
    rule_id: str
    condition: Condition

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in
                (self.attack_id,self.attacker_id,self.target_id,self.application_id,self.rule_id)):
            raise TypeError('hit Condition source IDs must be exact nonempty strings')
        if self.attacker_id==self.target_id:
            raise ValueError('hit Condition source cannot target its own attacker')
        if type(self.condition) is not Condition or self.condition is not Condition.DRAINED:
            raise TypeError('hit Condition source must retain exact Drained')


def expected_pc_hit_target(kernel: KernelAttackRequest,outcome: AttackOutcome,base):
    """Project K1's single post-damage application without executing a rule or RNG."""
    effects = _primary_hit_effects(kernel.attack.secondary_effects)
    if outcome is not AttackOutcome.HIT or not effects:
        return base,(),()
    early_rules=tuple(effect.rule_id for effect in effects if type(effect) is ProneBeforeGiveGroundSpec)
    post_effects=tuple(effect for effect in effects if type(effect) is ConditionOnHitSpec)
    if not post_effects:
        return base,(),early_rules
    # The admitted post-hit sources above are UNCLASSIFIED. A psychological
    # immunity does not block these effects or the physical early Prone.
    conditions,applications,rules=base.conditions,[],list(early_rules)
    for effect in post_effects:
        previous=conditions
        from towr.domain.condition_models import magical_ignition
        conditions=conditions.with_condition(effect.condition,magical_fire=magical_ignition(effect.rule_id))
        applications.append(ConditionApplicationResult(kernel.id+':'+effect.rule_id+':on-hit-condition',conditions,
            effect.condition,previous.has(effect.condition),False,effect.rule_id,None,(effect.rule_id,)))
        rules.append(effect.rule_id)
    return replace(base,conditions=conditions),tuple(applications),tuple(rules)


def pc_attack_wound_condition_effects(kernel):
    return tuple(effect for effect in kernel.attack.secondary_effects
        if type(effect) is ConditionOnGiveGroundOrWoundSpec)


def expected_pc_attack_wound_conditions(kernel, base, *, stagger=False, stagger_only=False):
    from towr.domain.condition_models import ConditionApplicationRequest
    from towr.rules.condition_effect_resolution import resolve_condition_application
    applications = []
    suffix = 'condition' if stagger else 'outcome-condition'
    for effect in pc_attack_wound_condition_effects(kernel):
        if stagger_only and not effect.also_when_staggered:
            continue
        application = resolve_condition_application(ConditionApplicationRequest(
            f'{kernel.id}:{effect.rule_id}:{suffix}', base.conditions, effect.condition,
            effect.rule_id, classification=effect.classification, immunities=kernel.target_effect_immunities))
        applications.append(application)
        base = replace(base, conditions=application.state)
    return base, tuple(applications)


def pc_committed_attack_wound_source(state, roll):
    """Find the direct strike for this roll, without borrowing a transferred or Hazard Wound."""
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types, pc_kernel_resolution
    from towr.domain.pc_martyr_models import PcMartyrWoundProof
    obligation = None
    for proof in reversed(state.history):
        if type(proof) is PcMartyrWoundProof and proof.result == roll:
            if proof.target_id != proof.obligation.target_id:
                return None
            obligation = proof.obligation
        if type(proof) in pc_kernel_attack_types():
            result = pc_kernel_resolution(proof)
            if (result.pending_character_wound == roll
                    or obligation is not None and result.deferred_character_wound == obligation):
                if not result.deferred_wound_conditions:
                    return None
                kernel = proof.request.kernel_request
                attack = kernel.attack
                for spend in (proof.glorious, getattr(proof,'defender_glorious',None)):
                    if spend is not None:
                        field = 'attacker_test' if spend.previous_state.actor_id == proof.request.actor_id else 'defender_test'
                        attack = replace(attack,**{field:spend.test})
                return replace(kernel,attack=attack), result
    return None


def pc_committed_wound_injury(state, completion):
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleOutcome
    if completion.outcome is not CharacterWoundLifecycleOutcome.ACCEPTED:
        return completion.state
    roll = completion.source_request.roll
    source = pc_committed_attack_wound_source(state, roll)
    blast = None if source is not None else pc_blast_wound_source(state,roll)
    kernel = source[0] if source is not None else blast[1] if blast is not None else None
    if kernel is None:
        return completion.state
    return expected_pc_attack_wound_conditions(kernel, completion.state)[0]


def pc_blast_wound_source(state, roll):
    from towr.domain.pc_weapon_area_models import PcWeaponHazardProof, weapon_hazard_attack_wound_source
    from towr.domain.pc_martyr_models import PcMartyrWoundProof
    obligation = None
    for proof in reversed(state.history):
        if type(proof) is PcMartyrWoundProof and proof.result == roll:
            if proof.target_id != proof.obligation.target_id:
                return None
            obligation = proof.obligation
        if type(proof) is PcWeaponHazardProof and (proof.result.pending_character_wound == roll
                or obligation is not None and proof.result.deferred_character_wound == obligation):
            kernel = weapon_hazard_attack_wound_source(state,proof)
            return (proof,kernel) if kernel is not None else None
    return None


def morr_attack_wound_sources(state, roll):
    attack = pc_committed_attack_wound_source(state,roll)
    if attack is not None:
        return {'attack_source':attack}
    blast = pc_blast_wound_source(state,roll)
    return {'blast_source':(state,blast[0])} if blast is not None else {}


def hit_condition_sources_from_attack(request: AttackActionExecutionRequest,result: ResolutionResult
        ) -> tuple[PcHitConditionSource,...]:
    from towr.domain.pc_net_models import is_net_impact
    if is_net_impact(request.kernel_request.attack.impact_spec) and result.attack.outcome is AttackOutcome.HIT:
        result=replace(result,condition_applications=result.condition_applications[1:])
    from towr.domain.weapon_impact_preparation import is_stagger_weapon_impact,is_oil_impact
    from towr.domain.attack_models import ConditionImpactSpec
    from towr.domain.ogre_models import OGRE_SHOVE_RULE_ID
    primary=request.kernel_request.attack.impact_spec
    if (is_stagger_weapon_impact(request.kernel_request.attack.impact_spec)
            or is_oil_impact(request.kernel_request.attack.impact_spec)
            or type(primary) is ConditionImpactSpec and primary.rule_id==OGRE_SHOVE_RULE_ID) and result.attack.outcome is AttackOutcome.HIT:
        # The primary application is authenticated by the impact owner; it is
        # not an additional ongoing Drained source or a second application.
        result=replace(result,condition_applications=result.condition_applications[1:])
    kernel = request.kernel_request
    effects = _primary_hit_effects(kernel.attack.secondary_effects)
    if result.profile_wound is not None and result.profile_wound.wounds_inflicted:
        wound_rules = {effect.rule_id for effect in pc_attack_wound_condition_effects(kernel)}
        if wound_rules:
            result = replace(result,condition_applications=tuple(item for item in result.condition_applications
                if item.source_rule_id not in wound_rules))
    if result.attack.outcome is not AttackOutcome.HIT or not effects:
        if result.condition_applications:
            raise ValueError('no successful source hit can invent a Condition application')
        return ()
    effects=tuple(effect for effect in effects if type(effect) is ConditionOnHitSpec)
    if not effects:
        if result.condition_applications:
            raise ValueError('pre-Stagger Prone cannot carry a post-Damage application')
        return ()
    if type(result.condition_applications) is not tuple or len(result.condition_applications)!=len(effects):
        raise ValueError('each actual successful on-hit effect requires its one application receipt')
    sources=[]
    for effect,application in zip(effects,result.condition_applications,strict=True):
        sources.extend(_hit_source(request,effect,application))
    return tuple(sources)


def _hit_source(request,effect,application):
    if type(application) is not ConditionApplicationResult:
        raise TypeError('hit Condition receipt must be its exact typed result')
    if (type(application.was_already_present) is not bool or type(application.blocked) is not bool
            or application.blocked or application.blocked_by_rule_id is not None
            or application.condition is not effect.condition
            or application.source_rule_id!=effect.rule_id
            or application.request_id!=request.kernel_request.id+':'+effect.rule_id+':on-hit-condition'
            or type(application.applied_rule_ids) is not tuple or application.applied_rule_ids!=(effect.rule_id,)
            or any(type(rule) is not str for rule in application.applied_rule_ids)
            or type(application.state) is not ConditionState
            or type(application.state.conditions) is not frozenset
            or any(type(condition) is not Condition for condition in application.state.conditions)
            or not application.state.has(effect.condition)):
        raise ValueError('hit Condition receipt changed its actual unblocked application source')
    if effect.condition is not Condition.DRAINED:
        return ()  # Ablaze has its own mandatory fire owner, not a Drained cause.
    return (PcHitConditionSource(request.id,request.actor_id,request.target_id,
        application.request_id,application.source_rule_id,application.condition),)


def retire_scarab_hit_conditions(sources, target):
    """Retire the actual knife applications without disturbing other hit sources."""
    from towr.domain.weapon_impact_preparation import SCARAB_DRAINED_RULE_ID
    return tuple(cause for cause in sources
        if cause.target_id != target or cause.rule_id != SCARAB_DRAINED_RULE_ID)


def active_hit_condition_sources(state, target_ids):
    from towr.domain.pc_condition_recover_models import PcConditionRecoverProof
    from towr.domain.pc_vitae_models import PcVitaeProof
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types, pc_kernel_resolution
    from towr.domain.pc_melee_result_models import pc_melee_proof_event

    active = ()
    attack_types = pc_kernel_attack_types()
    for entry in state.history:
        proof = pc_melee_proof_event(entry)
        if type(proof) in attack_types and proof.request.target_id in target_ids:
            active += hit_condition_sources_from_attack(proof.request,pc_kernel_resolution(proof))
        elif (type(proof) is PcConditionRecoverProof and proof.target_id in target_ids
                and proof.request.choice.condition is Condition.DRAINED and proof.result.resolution.removed):
            active = retire_scarab_hit_conditions(active,proof.target_id)
        elif type(proof) is PcVitaeProof and proof.item.caster_id in target_ids:
            active = retire_scarab_hit_conditions(active,proof.item.caster_id)
    return active


def retain_pc_hit_conditions(injury: CharacterInjuryState,sources: tuple[PcHitConditionSource,...]
        ) -> CharacterInjuryState:
    """Keep already validated independent causes after a legitimate projection/expiry."""
    if not sources:
        return injury
    for source in sources:
        if type(source) is not PcHitConditionSource:
            raise TypeError('hit Condition bank requires exact typed sources')
        replace(source)
    return replace(injury,conditions=injury.conditions.with_condition(Condition.DRAINED))
