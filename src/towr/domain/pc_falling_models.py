"""Source-bound forced landing and the scene's explicit falling Hazard.

The GM supplies the Hazard rating. This is not a distance-to-damage formula.
Landing spends no voluntary movement; avoidance, Wounds and Fate remain real.
"""
from __future__ import annotations
from towr.domain.injury_models import injury_is_defeated

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING
from towr.domain.bilocation_impact_models import BilocationImpactTarget

from towr.domain.condition_models import Condition,ConditionApplicationResult
from towr.domain.injury_models import (
    CharacterInjuryState,CharacterWoundRequest,ProfileInjuryState,ProfileNpcType,
    ProfileStateChangeRequest,ProfileWoundResult,WoundDiceModifier,WoundNegationOption,
    ProfileWoundRequest,_expected_profile_wound_result,
)
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_battlefield_models import (
    PcBattlefieldState,battlefield_is_midair,battlefield_ground_below,with_actor_placement,
)
from towr.domain.pc_mount_models import PcDismountProof,CombatMount,CarpetMount
from towr.domain.resolution_models import (
    HazardExposureRequest,HazardResolutionRequest,HazardResolutionResult,TargetInjuryPolicy,
    ConsumeWoundNegationRequest,
)
from towr.domain.test_models import Skill,TestRequest,TestResult
from towr.domain.wound_lifecycle_models import (
    CharacterWoundLifecycleRollRequest,CharacterWoundLifecycleCompletionResult,
)

if TYPE_CHECKING:
    from towr.domain.pc_bilocation_combat import PcBilocationAppearance
    from towr.domain.pc_spatial_miscast_models import PcMiscastTransport
    from towr.domain.pc_spectral_steed_models import PcSpectralEnd
    from towr.domain.pc_melee_result_models import PcFateDecline,PcMeleeState
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.pc_portal_forced_movement_models import PcPortalForcedMovementProof
    from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
    from towr.domain.pc_trained_pet_models import PcPetState


FALLING_RULE_ID='RULE-HAZARD-001:scene-falling'


def _identifier(value):
    if type(value) is not str or not value.strip():
        raise TypeError('falling source requires an exact nonempty identifier')


def _same(actual,expected,message):
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    if actual!=expected:
        raise ValueError(message)
    validate_pc_melee_source_types(actual,expected)


def _injury(state,actor):
    if actor in state.source.pc_activation_order:
        return state.participant(actor).injury
    if actor in state.source.npc_activation_order:
        return state.enemy(actor).state.injury
    from towr.domain.pc_actor_models import pc_actor_injury
    return pc_actor_injury(state,actor)


def falling_npc_disposition(source,actor):
    decisions=(*(decision for member in source.party for decision in member.defeat_decisions),
        *getattr(source,'npc_defeat_decisions',()))
    dispositions={decision.disposition for decision in decisions
        if decision.target_id==actor and decision.gm_approved}
    if len(dispositions)!=1:
        raise ValueError('a falling NPC requires one unambiguous GM-approved defeat disposition')
    return next(iter(dispositions))


def falling_forced_hazard(request):
    """The concrete GM fact belongs to this actual forced Hazard, not an attacker."""
    if type(request) is not PcFallingRequest:
        raise TypeError('falling mortality retains its exact actual Hazard preparation')
    forced=request.forced_movement
    if forced is None or forced.outcome is None or forced.outcome.hazard is None:return None
    from towr.domain.faith_portal_forced_models import PortalForcedHazardFact
    hazard=forced.outcome.hazard
    if type(hazard) is not PortalForcedHazardFact:
        raise TypeError('falling mortality retains its complete concrete GM Hazard fact')
    replace(hazard)
    if (forced.actor_id!=request.actor_id or request.exposure.rule_id!=hazard.id
            or request.exposure.inflicts_wound is not hazard.failure_causes_wound
            or request.exposure.failure_conditions!=hazard.failure_conditions):
        raise ValueError('falling mortality changed the actual forced Hazard source')
    return hazard


def falling_profile_disposition(state,actor,result,*,request=None):
    """Only an actual newly inflicted profile defeat needs its GM outcome."""
    from towr.domain.pc_actor_models import pc_companion
    if request is not None and (type(request) is not PcFallingRequest or request.actor_id!=actor):
        raise ValueError('falling disposition must retain the actual affected body')
    hazard=None if request is None else falling_forced_hazard(request)
    wound=result.profile_wound
    if wound is None or wound.wounds_inflicted<=0 or not wound.state.defeated:return None
    if hazard is not None and hazard.profile_defeat_disposition is not None:
        return forced_hazard_profile_disposition(hazard,wound)
    if hazard is not None:
        raise ValueError('actual concrete Hazard profile defeat requires its own GM outcome')
    from towr.domain.pc_trained_pet_models import pc_pet
    if pc_pet(state,actor) is not None:return None
    if pc_companion(state,actor) is not None:return None
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    if pc_reinforcement(state,actor) is not None:
        from towr.domain.pc_summon_defeat_models import _outcome
        return _outcome(state,actor,actor)
    return falling_npc_disposition(state.source,actor)


def forced_hazard_profile_disposition(hazard,wound):
    """Query a concrete GM outcome only after an actual accepted Profile defeat.

    The actual Wound request/result is admitted by its owner, not inferred from
    this conditional GM policy or from a raw defeated snapshot.
    """
    from towr.domain.faith_portal_forced_models import PortalForcedHazardFact
    if type(hazard) is not PortalForcedHazardFact or type(wound) is not ProfileWoundResult:
        raise TypeError('forced Hazard disposition retains its exact GM fact and actual Profile Wound')
    replace(hazard)
    if (type(wound.wounds_inflicted) is not int or wound.wounds_inflicted<0
            or type(wound.state) is not ProfileInjuryState):
        raise TypeError('forced Hazard disposition retains the actual Profile Wound outcome')
    replace(wound.state)
    return hazard.profile_defeat_disposition if wound.wounds_inflicted>0 and wound.state.defeated else None


def validate_falling_companion_mortality(state,actor,rating,inflicts_wound,*,hazard=None,stagger_price=False):
    """No fabricated GM killing decision for a protected retained animal."""
    from towr.domain.pc_actor_models import pc_companion,pc_actor_injury
    if type(stagger_price) is not bool:raise TypeError('Hazard price phase must be an exact boolean')
    if hazard is not None:
        from towr.domain.faith_portal_forced_models import PortalForcedHazardFact
        if type(hazard) is not PortalForcedHazardFact:
            raise TypeError('companion mortality retains its actual concrete GM Hazard')
        replace(hazard)
        if not stagger_price and hazard.failure_causes_wound is not inflicts_wound:
            raise ValueError('companion mortality changed the actual Hazard Wound consequence')
        if stagger_price and Condition.STAGGERED not in hazard.failure_conditions:
            raise ValueError('Hazard price must retain its actual Staggered source')
    body=pc_companion(state,actor)
    if body is None or not inflicts_wound or rating<=0:return
    ledger=next((row for row in getattr(state,'morr_protections',()) if row.target_id==actor and not row.dead),None)
    if ledger is None:return
    injury=pc_actor_injury(state,actor)
    if stagger_price:
        from towr.domain.pc_undead_minion_models import pc_undead_minion_source
        if (not injury.conditions.has(Condition.STAGGERED)
                or pc_undead_minion_source(state,actor) is not None):return
        # A paid ordinary Wound removes the previous Staggered. If that first
        # Wound is negated, the separate repeated price can inflict one Wound.
        rating=1
    if rating>=max(1,injury.wound_limit-injury.wounds):
        if hazard is not None and hazard.profile_defeat_disposition is not None:return
        raise ValueError('a possibly fatal protected companion Hazard needs its actual GM mortality source; unsupported before RNG')


def validate_concrete_hazard_mortality(state,actor,hazard,rating):
    """An environmental defeat does not borrow an unrelated Attack decision."""
    if hazard is None or rating<=0:return
    from towr.domain.pc_actor_models import pc_actor_injury
    injury=pc_actor_injury(state,actor)
    if type(injury) is not ProfileInjuryState or hazard.profile_defeat_disposition is not None:return
    direct=hazard.failure_causes_wound and rating>=max(1,injury.wound_limit-injury.wounds)
    price=(Condition.STAGGERED in hazard.failure_conditions and injury.conditions.has(Condition.STAGGERED)
        and 1>=max(1,injury.wound_limit-injury.wounds))
    if price:
        from towr.domain.pc_undead_minion_models import pc_undead_minion_source
        price=pc_undead_minion_source(state,actor) is None
    if direct or price:
        raise ValueError('a possibly defeating concrete Hazard requires its own GM profile outcome before RNG')


def validate_pc_falling_scene(source):
    if source.battlefield is None or source.battlefield.airspace is None:
        return
    for enemy in source.npc_sources:
        components=enemy.definition.generated_components
        if (components is not None and (components.mount is CombatMount.PEGASUS or components.enchanted_items.flying_carpet)
                and enemy.definition.injury_policy is not TargetInjuryPolicy.CHAMPION):
            falling_npc_disposition(source,enemy.state.actor_id)


def prepare_hazard_avoidance(state,actor,exposure,*,environmental=False):
    """The concrete Hazard delegates only actual actor/Test preparation."""
    if type(exposure) is not HazardExposureRequest:
        raise TypeError('Hazard preparation needs its exact concrete exposure')
    replace(exposure)
    return prepare_physical_test(state,actor,exposure.test_id,exposure.avoidance_skill,environmental=environmental)


def prepare_physical_test(state,actor,test_id,skill,*,environmental=False):
    """Prepare one actual physical Test from its own body, Skill and equipment."""
    from towr.domain.pc_armour_models import actor_armour_test_modifiers
    from towr.domain.armour_models import ITHILMAR_ENVIRONMENT_RULE_ID
    from towr.domain.test_models import Skill
    if type(test_id) is not str or not test_id.strip() or type(skill) is not Skill or type(environmental) is not bool:
        raise TypeError('physical Test preparation retains its exact identity, Skill and environmental source')
    if actor in state.source.pc_activation_order:
        from towr.domain.pc_melee_result_models import _pc_test
        try:request=_pc_test(state,actor,test_id,skill)
        except KeyError as error:
            raise ValueError('physical Test needs an explicit supported PC Skill profile: '+skill.value) from error
        # _pc_test already includes ordinary armour penalties. Only the extra
        # environmental benefit is added here, exactly once.
        environmental_bonus=tuple(modifier for modifier in actor_armour_test_modifiers(
            state,actor,skill,environmental=environmental)
            if modifier.rule_id==ITHILMAR_ENVIRONMENT_RULE_ID)
        if state.participant(actor).injury.conditions.has(Condition.DRAINED):
            environmental_bonus=()
        from towr.domain.pc_luckstone_models import prepare_luckstone_test
        return prepare_luckstone_test(state,actor,replace(request,dice_modifiers=(*request.dice_modifiers,*environmental_bonus)))
    from towr.domain.pc_actor_models import pc_companion
    if pc_companion(state,actor) is not None:
        from towr.domain.pc_companion_effect_models import companion_test_request
        return companion_test_request(state,actor,test_id,skill)
    from towr.domain.pc_trained_pet_models import pc_pet,pet_physical_test
    pet=pc_pet(state,actor)
    if pet is not None:return pet_physical_test(state,pet,test_id,skill)
    from towr.domain.pc_summon_registry_models import pc_summon
    if pc_summon(state,actor) is not None:
        from towr.domain.pc_summon_tactics_models import summon_test_request
        return summon_test_request(state,actor,test_id,skill)
    enemy=state.enemy(actor)
    profile=next((option.test_profile for option in enemy.definition.protection
        if option.skill is skill),None)
    if profile is None:
        from towr.domain.pc_npc_source_registry import pc_npc_creature_source
        from towr.domain.faith_creature_source_models import FullCreatureSource
        from towr.domain.test_models import Skill,TestProfile
        creature=pc_npc_creature_source(state,actor)
        if type(creature) is FullCreatureSource:
            profile=TestProfile(creature.characteristic_for_skill(skill),
                creature.skill_rating(skill))
        elif creature is not None:
            properties={Skill.ENDURANCE:'endurance_profile',Skill.WILLPOWER:'willpower_profile',
                Skill.RECALL:'recall_profile',Skill.DEXTERITY:'dexterity_profile',
                Skill.LEADERSHIP:'leadership_profile',Skill.AWARENESS:'awareness_profile'}
            name=properties.get(skill)
            if name is not None:profile=getattr(creature,name,None)
            else:
                ranged=creature.ranged
                ratings={Skill.ATHLETICS:(creature.agility,creature.athletics),
                    Skill.BRAWN:(creature.strength,creature.brawn),
                    Skill.MELEE:(creature.weapon_skill,creature.melee),
                    Skill.DEFENCE:(creature.weapon_skill,creature.defence),
                    Skill.SHOOTING:(None,None) if ranged is None else (ranged.ballistic_skill,ranged.shooting),
                    Skill.THROWING:(creature.ballistic_skill if creature.ballistic_skill is not None
                        else None if ranged is None else ranged.ballistic_skill,creature.throwing)}
                selected=ratings.get(skill)
                if selected is not None and all(value is not None for value in selected):
                    profile=TestProfile(*selected)
        elif skill is Skill.ENDURANCE:
            from towr.domain.pc_book_npc_test_sources import book_prayer_endurance_profile
            profile=book_prayer_endurance_profile(enemy.definition)
        elif skill is Skill.WILLPOWER:
            from towr.domain.pc_book_npc_test_sources import book_distract_profile
            profile=book_distract_profile(enemy.definition,skill)
    if profile is None:
        raise ValueError('Hazard avoidance needs an explicit NPC Skill profile')
    from towr.domain.pc_ongoing_test_models import pc_ongoing_test_modifiers
    dice,qualities=pc_ongoing_test_modifiers(state,actor,skill)
    from towr.domain.pc_npc_champion_models import npc_champion_test_modifiers
    wound,wound_qualities=npc_champion_test_modifiers(state,actor,skill)
    qualities=(*qualities,*wound_qualities)
    modifiers=(*dice,*wound,*actor_armour_test_modifiers(state,actor,skill,
        environmental=environmental))
    from towr.domain.pc_hatred_models import pc_hatred_distraction_modifiers
    modifiers=(*modifiers,*pc_hatred_distraction_modifiers(state,actor))
    if enemy.state.injury.conditions.has(Condition.DRAINED):
        modifiers=tuple(modifier for modifier in modifiers if modifier.amount<=0)
    from towr.domain.pc_luckstone_models import prepare_luckstone_test
    from towr.domain.pc_npc_potion_models import npc_enhanced_profile
    return prepare_luckstone_test(state,actor,TestRequest(test_id,npc_enhanced_profile(state,actor,skill,profile),modifiers,qualities))


@dataclass(frozen=True,slots=True)
class PcFallingRequest:
    id: str
    actor_id: str
    dismount_history_index: int|None
    source_dismount: PcDismountProof|PcSpectralEnd|PcMiscastTransport|PcBilocationAppearance|None
    previous_battlefield: PcBattlefieldState
    battlefield: PcBattlefieldState
    exposure: HazardExposureRequest
    avoidance_test: TestRequest | None
    previous_injury: CharacterInjuryState | ProfileInjuryState
    target_injury: CharacterInjuryState | ProfileInjuryState
    target_policy: TargetInjuryPolicy
    wound_dice_modifiers: tuple[WoundDiceModifier,...] = field(default=(),kw_only=True)
    wound_negation_options: tuple[WoundNegationOption,...] = field(default=(),kw_only=True)
    forced_movement: PcPortalForcedMovementProof|None = field(default=None,kw_only=True)
    living_profile_harm: MorrProfileHarmPermission|None = field(default=None,kw_only=True)
    bilocation_target: BilocationImpactTarget | None = field(default=None,kw_only=True)
    pet: PcPetState | None = field(default=None,kw_only=True)

    def __post_init__(self):
        _identifier(self.id);_identifier(self.actor_id)
        if self.living_profile_harm is not None:
            from towr.domain.morr_profile_harm_models import validate_living_profile_harm
            validate_living_profile_harm(self.living_profile_harm,target_id=self.actor_id,
                state=self.target_injury,source_id=self.id+':wound')
        if self.forced_movement is None:
            if type(self.dismount_history_index) is not int or self.dismount_history_index<0:
                raise ValueError('falling requires its actual dismount history index')
            from towr.domain.pc_spectral_steed_models import PcSpectralEnd
            from towr.domain.pc_spatial_miscast_models import PcMiscastTransport
            from towr.domain.pc_bilocation_combat import PcBilocationAppearance
            spectral = (type(self.source_dismount) in (PcSpectralEnd, PcMiscastTransport)
                and self.source_dismount.falling_actor_id == self.actor_id)
            appearance=(type(self.source_dismount) is PcBilocationAppearance
                and self.source_dismount.falling_body is not None
                and self.source_dismount.falling_body==self.bilocation_target)
            from towr.domain.pc_trained_pet_models import PcPetState
            pet_fall=(type(self.pet) is PcPetState and self.pet.actor_id==self.actor_id
                and self.pet.fall_source_index==self.dismount_history_index
                and self.source_dismount is None and self.pet.zone_id in dict(self.previous_battlefield.air_to_ground)
                and self.battlefield==self.previous_battlefield)
            if self.pet is not None and not pet_fall:
                raise ValueError('pet fall changed its actual airborne incident')
            if not spectral and not appearance and not pet_fall and (type(self.source_dismount) is not PcDismountProof
                    or self.source_dismount.actor_id!=self.actor_id):
                raise ValueError('falling must retain this actor\'s actual forced incident')
        else:
            from towr.domain.pc_portal_forced_movement_models import PcPortalForcedMovementProof
            from towr.domain.faith_portal_forced_models import PortalForcedPhase
            proof=self.forced_movement
            if type(proof) is not PcPortalForcedMovementProof or proof.actor_id!=self.actor_id:
                raise TypeError('forced-route Hazard retains its actual admitted physical movement')
            if proof.phase is PortalForcedPhase.FALL:
                if self.source_dismount is not proof.producer or self.dismount_history_index!=proof.producer_index:
                    raise ValueError('forced-route Hazard changed the original real dismount')
            elif (self.source_dismount is not None or self.dismount_history_index is not None
                    or proof.outcome is None or proof.outcome.hazard is None):
                raise ValueError('ordinary Pegasus landing cannot invent a dismount or automatic Hazard')
        for item,kind in ((self.previous_battlefield,PcBattlefieldState),
                (self.battlefield,PcBattlefieldState),(self.exposure,HazardExposureRequest)):
            if type(item) is not kind:
                raise TypeError('falling requires exact battlefield and exposure sources')
            replace(item)
        if (self.exposure.acrobatic_fall is not None
                and self.exposure.acrobatic_fall.source.actor_id!=self.actor_id):
            raise ValueError('falling Acrobatic source belongs to another actor')
        if self.exposure.ranald_fall is not None and self.exposure.ranald_fall.observance.source.actor_id!=self.actor_id:
            raise ValueError('falling Ranald source belongs to another actor')
        if self.avoidance_test is not None:
            if type(self.avoidance_test) is not TestRequest or self.avoidance_test.id!=self.exposure.test_id:
                raise ValueError('falling avoidance must preserve the exposure Test')
            replace(self.avoidance_test)
        if (type(self.previous_injury) not in (CharacterInjuryState,ProfileInjuryState)
                or type(self.target_injury) is not type(self.previous_injury)):
            raise TypeError('falling injury states must retain their exact body type')
        replace(self.previous_injury);replace(self.target_injury)
        if type(self.target_policy) is not TargetInjuryPolicy:
            raise TypeError('falling keeps its actual Character or profile injury policy')
        character=self.target_policy in (TargetInjuryPolicy.PLAYER,TargetInjuryPolicy.CHAMPION)
        if character!=(type(self.target_injury) is CharacterInjuryState):
            raise ValueError('falling cannot replace a Champion with a profile or grant NPC Fate')
        if type(self.wound_dice_modifiers) is not tuple or any(
                type(modifier) is not WoundDiceModifier for modifier in self.wound_dice_modifiers):
            raise TypeError('falling requires exact typed Wounds Table modifiers')
        for modifier in self.wound_dice_modifiers:
            replace(modifier)
        if self.wound_dice_modifiers and not character:
            raise ValueError('profile falling does not roll the character Wounds Table')
        if type(self.wound_negation_options) is not tuple or any(
                type(option) is not WoundNegationOption for option in self.wound_negation_options):
            raise TypeError('falling retains exact current-owner Wound negation options')
        for option in self.wound_negation_options:
            replace(option)


@dataclass(frozen=True,slots=True)
class PcFallingProof:
    request: PcFallingRequest
    test: TestResult | None
    result: HazardResolutionResult | None
    fate_decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None
    npc_disposition: NpcDefeatDisposition | None = None

    @property
    def actor_id(self):
        return self.request.actor_id


@dataclass(frozen=True,slots=True)
class PcFallingAcknowledgementProof:
    source_id: str
    completion: CharacterWoundLifecycleCompletionResult
    result: HazardResolutionResult


def falling_hazard_rating(state,actor,hazard):
    """The same actual fall reductions for preflight and eventual Hazard."""
    from towr.domain.pc_acrobatic_models import actor_acrobatic_source
    from towr.domain.talent_acrobatic_models import AcrobaticFallReduction
    base_rating=state.source.battlefield.airspace.fall_hazard_rating if hazard is None else hazard.rating
    acrobatic=actor_acrobatic_source(state,actor)
    reduction=AcrobaticFallReduction(acrobatic,base_rating) if acrobatic is not None else None
    rating=base_rating if reduction is None else reduction.rating
    ranald=None
    if getattr(state,'faith_actors',()):
        from towr.domain.pc_faith_models import actor_faith
        from towr.domain.talent_models import DeityId
        from towr.domain.faith_ranald_fall_models import RanaldFallReduction
        owner=actor_faith(state,actor)
        if owner is not None and owner.observance.benefits_active and owner.observance.source.access.deity is DeityId.RANALD:
            ranald=RanaldFallReduction(owner.observance,rating);rating=ranald.rating
    # C48's alternate collision Hazard is its own actual environmental source;
    # only a genuine fall retains the fall-specific Talent/Favour reductions.
    from towr.domain.faith_portal_forced_models import PortalForcedHazardKind
    if hazard is not None and hazard.kind is not PortalForcedHazardKind.FALL:
        reduction=ranald=None;rating=hazard.rating
    return rating,reduction,ranald


def _prepare_falling_request(state,actor,identifier,index,dismount,battlefield,*,forced=None,pet=None):
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_snapshot
    from towr.domain.pc_npc_champion_models import is_npc_champion,npc_champion_after_test
    from towr.domain.pc_nehekharan_models import actor_wound_dice_modifiers
    from towr.domain.pc_oath_models import pc_oath_wound_options
    from towr.domain.pc_melee_result_models import pc_after_test
    hazard=None if forced is None or forced.outcome is None else forced.outcome.hazard
    rating,reduction,ranald=falling_hazard_rating(state,actor,hazard)
    exposure=HazardExposureRequest(identifier,identifier+':athletics',rating,Skill.ATHLETICS,
        FALLING_RULE_ID if hazard is None else hazard.id,
        True if hazard is None else hazard.failure_causes_wound,
        (Condition.PRONE,) if hazard is None else hazard.failure_conditions,
        acrobatic_fall=reduction,ranald_fall=ranald)
    validate_falling_companion_mortality(state,actor,rating,exposure.inflicts_wound,hazard=hazard)
    validate_concrete_hazard_mortality(state,actor,hazard,rating)
    if rating>0 and Condition.STAGGERED in exposure.failure_conditions:
        validate_falling_companion_mortality(state,actor,1,True,hazard=hazard,stagger_price=True)
    injury=pc_actor_injury(state,actor);pc=actor in state.source.pc_activation_order
    champion=False if pc else is_npc_champion(state,actor)
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    alive=(not injury_is_defeated(injury) if pet is not None else
        not _confirmed_dead(state,actor,injury) if getattr(state,'faith_actors',()) else not injury_is_defeated(injury))
    test=prepare_hazard_avoidance(state,actor,exposure,environmental=True) if alive else None
    target=(pc_after_test(state,actor) if pc else npc_champion_after_test(state,actor) if champion else injury) if alive else injury
    talents=(state.source.participant(actor).talents if pc else
        pc_actor_npc_snapshot(state,actor).definition.talents if champion else ())
    policy=TargetInjuryPolicy.PLAYER if pc else pc_actor_npc_snapshot(state,actor).definition.injury_policy
    permission=None
    if type(injury) is ProfileInjuryState and injury.defeated and alive:
        from towr.domain.morr_profile_harm_models import MorrProfileHarmPermission
        ledger=next((row for row in state.morr_protections if row.target_id==actor and not row.dead),None)
        if ledger is None:raise ValueError('further falling Hazard harm requires its actual living Profile permission')
        permission=MorrProfileHarmPermission(ledger,identifier+':wound')
    from towr.domain.pc_bilocation_combat import current_bilocation_target
    return PcFallingRequest(identifier,actor,index,dismount,state.battlefield,battlefield,exposure,test,
        injury,target,policy,wound_dice_modifiers=actor_wound_dice_modifiers(state,actor,talents),
        wound_negation_options=pc_oath_wound_options(state,actor),forced_movement=forced,living_profile_harm=permission,
        bilocation_target=current_bilocation_target(state,actor),pet=pet)


def expected_pc_falling_request(state):
    if state.battlefield is None or state.source.battlefield.airspace is None:return None
    if state.pending or state.pending_wound is not None:return None
    for pet in state.pets:
        if pet.fall_source_index is not None:
            return _prepare_falling_request(state,pet.actor_id,
                state.source.id+':pet-fall:'+str(pet.fall_source_index)+':'+pet.actor_id,
                pet.fall_source_index,None,state.battlefield,pet=pet)
    from towr.domain.pc_portal_forced_movement_models import PcPortalForcedMovementProof
    from towr.domain.pc_spectral_steed_models import PcSpectralEnd
    from towr.domain.pc_spatial_miscast_models import miscast_transport_from_proof
    from towr.domain.pc_bilocation_combat import PcBilocationAppearance,current_bilocation_target
    from towr.domain.faith_portal_forced_models import PortalForcedPhase
    settled={proof.request.forced_movement.id for proof in state.history
        if type(proof) is PcFallingProof and proof.request.forced_movement is not None}
    for proof in state.history:
        if type(proof) is not PcPortalForcedMovementProof or proof.id in settled:continue
        if proof.phase is PortalForcedPhase.COMPULSORY_LANDING and (proof.outcome is None or proof.outcome.hazard is None):continue
        _same(proof.battlefield,state.battlefield,
            'forced-route Hazard must settle at its actual reached position before further movement')
        fall=proof.phase is PortalForcedPhase.FALL
        return _prepare_falling_request(state,proof.actor_id,proof.id+':hazard',
            proof.producer_index if fall else None,proof.producer if fall else None,state.battlefield,forced=proof)
    used={proof.request.dismount_history_index for proof in state.history if type(proof) is PcFallingProof
        and proof.request.pet is None}
    used.update(proof.producer_index for proof in state.history if type(proof) is PcPortalForcedMovementProof
        and proof.phase is PortalForcedPhase.FALL)
    for index,proof in enumerate(state.history):
        if index in used:continue
        transport = miscast_transport_from_proof(proof)
        if transport is not None:
            actor = transport.falling_actor_id
            if actor is None:continue
            proof = transport
        elif type(proof) is PcSpectralEnd:
            actor=proof.falling_actor_id
            if actor is None:continue
        elif type(proof) is PcDismountProof:
            actor=proof.actor_id
            if proof.state.mount is CarpetMount.FLYING_CARPET and not battlefield_is_midair(
                    state.battlefield,proof.state.carpet_zone_id,zone=True):continue
        elif type(proof) is PcBilocationAppearance and proof.falling_body is not None:
            actor=proof.bodies.source.caster_id
            if current_bilocation_target(state,actor)!=proof.falling_body:continue
        else:continue
        if not battlefield_is_midair(state.battlefield,actor):continue
        origin=state.battlefield.spatial.placement_for(actor).zone_id
        landing=battlefield_ground_below(state.battlefield,origin)
        from towr.domain.pc_portal_prayer_models import pc_portal_touches_route
        if pc_portal_touches_route(state,actor,(landing,)):
            raise ValueError('falling across a declared Portal route requires its actual ordered forced movement first')
        return _prepare_falling_request(state,actor,state.source.id+':fall:'+str(index)+':'+actor,
            index,proof,with_actor_placement(state.battlefield,actor,landing))
    return None


def falling_hazard_request(request,test):
    return HazardResolutionRequest(request.id,request.actor_id,request.exposure,test,
        request.target_policy,request.target_injury,wound_dice_modifiers=request.wound_dice_modifiers,
        wound_negation_options=request.wound_negation_options,living_profile_harm=request.living_profile_harm,
        bilocation_target=getattr(request,'bilocation_target',None))


def _prone_application(identifier,injury):
    return ConditionApplicationResult(identifier+':failure-condition:0:prone',
        injury.conditions.with_condition(Condition.PRONE),Condition.PRONE,
        injury.conditions.has(Condition.PRONE),False,FALLING_RULE_ID,None,(FALLING_RULE_ID,))


def _canonical_hazard(request,test,result):
    """Replay real Hazard arithmetic/Conditions without rolling another Wound."""
    from towr.domain.injury_models import CharacterWoundType
    from towr.rules.hazard_resolution import _apply_failure_conditions
    if type(result) is not HazardResolutionResult:raise TypeError('falling keeps its actual typed Hazard result')
    from towr.domain.swarm_models import is_swarm_injury
    if is_swarm_injury(request.target_injury):
        from towr.rules.hazard_resolution import resolve_hazard
        from towr.domain.pc_martyr_models import _NoNewDice
        _same(result,resolve_hazard(falling_hazard_request(request,test),_NoNewDice()),
            'Swarm Hazard changed its actual avoidance or defeat')
        return
    from towr.domain.talisman_protection_models import protection_receipt, canonical_protected_hazard
    if protection_receipt(result) is not None:
        canonical_protected_hazard(falling_hazard_request(request,test),result)
        return
    body = getattr(request,'bilocation_target',None)
    if result.bilocation_reveal is not None and body is None:
        raise ValueError('Hazard revelation requires its actual Bilocation body')
    if body is not None and request.exposure.inflicts_wound:
        from towr.domain.pc_martyr_models import _NoNewDice
        from towr.rules.hazard_resolution import resolve_hazard
        _same(result,resolve_hazard(falling_hazard_request(request,test),_NoNewDice()),
            'Hazard changed its actual impact on a Bilocation body')
        return
    if result.familiar_destruction is not None:
        if request.wound_negation_options:
            raise ValueError('selected automatic Wound cancellation precedes Familiar sacrifice')
        from towr.domain.familiar_wound_interception_models import canonical_familiar_hazard
        canonical_familiar_hazard(falling_hazard_request(request,test),result)
        return
    rating=request.exposure.rating;shortfall=max(0,rating-test.effective_successes)
    injury=request.target_injury;rule=request.exposure.rule_id
    selected=request.wound_negation_options[0].rule_id if request.wound_negation_options else None
    consumed=(ConsumeWoundNegationRequest(request.id,selected),) if selected is not None else ()
    if not shortfall:
        expected=HazardResolutionResult(request.id,injury,True,test.effective_successes,rating,0,
            None,None,None,(),(),(rule,))
    elif request.exposure.inflicts_wound and request.target_policy in (TargetInjuryPolicy.PLAYER,TargetInjuryPolicy.CHAMPION):
        source=CharacterWoundLifecycleRollRequest(request.id+':wound-lifecycle',request.actor_id,
            CharacterWoundRequest(request.id+':wound',injury,base_dice=shortfall,
                subject_type=CharacterWoundType.PLAYER if request.target_policy is TargetInjuryPolicy.PLAYER else CharacterWoundType.CHAMPION,
                dice_modifiers=request.wound_dice_modifiers,negation_options=request.wound_negation_options))
        if result.deferred_character_wound is not None:
            from towr.domain.wound_interception_models import DeferredCharacterWound
            marker=DeferredCharacterWound(source)
            expected=HazardResolutionResult(request.id,injury,False,test.effective_successes,
                rating,shortfall,None,None,None,(),(marker,),(rule,),
                deferred_character_wound=marker,deferred_failure_exposure=request.exposure)
            _same(result,expected,'falling Martyr changed its actual unrolled Hazard source')
            return
        pending=result.pending_character_wound
        if pending is None:raise ValueError('failed falling Hazard lost its real Character Wound lifecycle')
        replace(pending)
        _same(pending.source_request,source,'falling Wound changed its actual shortfall/body/type source')
        if pending.wound_result.negated_by_rule_id!=selected:raise ValueError('falling Wound changed automatic negation')
        expected=HazardResolutionResult(request.id,pending.wound_result.state,False,test.effective_successes,
            rating,shortfall,pending.wound_result,None,None,(),consumed,(rule,),
            pending_character_wound=pending,deferred_failure_exposure=request.exposure)
    else:
        profile=None;follow=()
        if request.exposure.inflicts_wound:
            source=ProfileWoundRequest(request.id+':wound',ProfileNpcType(request.target_policy.value),injury,
                base_wounds=shortfall,negation_options=request.wound_negation_options,
                target_id=request.actor_id,living_profile_harm=request.living_profile_harm)
            profile=_expected_profile_wound_result(source,selected);injury=profile.state
            follow=(*consumed,*((profile.state_change,) if profile.wounds_inflicted else ()))
        state,conditions,applications=_apply_failure_conditions(request.id,injury,
            request.exposure.failure_conditions,request.exposure.repeated_condition_replacements,
            rule,request.exposure.classification)
        rules=tuple(dict.fromkeys((rule,*(value for application in applications for value in application.applied_rule_ids))))
        expected=HazardResolutionResult(request.id,state,False,test.effective_successes,rating,shortfall,
            None,None,profile,conditions,follow,rules,condition_applications=applications)
    _same(result,expected,'falling Hazard changed its canonical Test/Wound/Condition outcome')


def falling_acknowledgement_source(state):
    from towr.domain.pc_melee_result_models import PcWoundCompletionProof
    acknowledged={proof.source_id for proof in state.history if type(proof) is PcFallingAcknowledgementProof}
    for proof in state.history:
        if type(proof) is PcFallingProof and proof.result is not None and proof.result.deferred_character_wound is not None:
            # The actual Martyr Return settles this tail; it is not an
            # original-target Character Wound completion requiring an ACK.
            from towr.domain.pc_martyr_hazard_models import pc_martyr_hazard_return
            pc_martyr_hazard_return(state,proof)
            continue
        if (type(proof) is not PcFallingProof or proof.result is None
                or proof.result.pending_character_wound is None or proof.request.id in acknowledged):
            continue
        completion=next((item.completion for item in state.history
            if type(item) is PcWoundCompletionProof
            and item.completion.source_request.roll==proof.result.pending_character_wound),None)
        if completion is not None:
            return proof,completion
    return None


def build_pc_falling_acknowledgement(state):
    from towr.rules.hazard_resolution import apply_hazard_character_wound_completion
    source=falling_acknowledgement_source(state)
    if source is None:
        raise ValueError('no actual falling Wound completion awaits acknowledgement')
    proof,completion=source
    return PcFallingAcknowledgementProof(proof.request.id,completion,
        apply_hazard_character_wound_completion(proof.result,completion))


def falling_condition_state(state,actor,result):
    """Materialize the completed Wound and only the paid Conditions prefix."""
    from towr.domain.hazard_condition_phase_models import HazardConditionPhase
    injury=HazardConditionPhase(result).state
    from towr.domain.pc_actor_models import pc_companion
    if pc_companion(state,actor) is not None:
        from towr.domain.pc_companion_effect_models import companion_profile,companion_wound_band_injury
        injury=companion_wound_band_injury(companion_profile(state,actor),injury)
    elif result.profile_wound is not None:
        from towr.domain.pc_npc_wound_models import actor_brute_profile_bands
        injury = actor_brute_profile_bands(state,actor,injury,result.profile_wound.state_change)
    return injury


def project_pc_falling_step(state,proof):
    if type(proof) is PcFallingAcknowledgementProof:
        source=falling_acknowledgement_source(state)
        if source is None:
            raise ValueError('falling acknowledgement is detached or repeated')
        previous,completion=source
        _same(proof.completion,completion,'falling acknowledgement replaced the actual Wound completion')
        from towr.rules.hazard_resolution import apply_hazard_character_wound_completion
        expected=apply_hazard_character_wound_completion(previous.result,completion)
        _same(proof,PcFallingAcknowledgementProof(previous.request.id,completion,expected),
            'falling acknowledgement changed its deferred failure effects')
        actor=previous.actor_id
        from towr.domain.pc_actor_models import pc_actor_npc_update
        injury=falling_condition_state(state,actor,expected)
        if actor in state.source.pc_activation_order:
            return dict(party=tuple(replace(item,injury=injury) if item.actor_id==actor else item for item in state.party))
        return pc_actor_npc_update(state,actor,injury=injury)
    if type(proof) is not PcFallingProof or type(proof.request) is not PcFallingRequest:
        raise TypeError('falling requires its exact source-bound proof')
    request=expected_pc_falling_request(state)
    _same(proof.request,request,'falling changed its actual dismount, position or GM Hazard facts')
    actor=request.actor_id
    updates=dict(battlefield=request.battlefield)
    if request.pet is not None:
        landing=battlefield_ground_below(state.battlefield,request.pet.zone_id)
        updates['pets']=tuple(replace(pet,zone_id=landing,fall_source_index=None,dry_position=False)
            if pet.actor_id==actor else pet for pet in state.pets)
    if request.avoidance_test is None:
        if any(value is not None for value in (proof.test,proof.result,proof.fate_decline,
                proof.glorious,proof.npc_disposition)):
            raise ValueError('a confirmed dead body cannot invent another avoidance Test or Wound')
        return updates
    if type(proof.test) is not TestResult:
        raise TypeError('a living falling participant must retain its real avoidance Test')
    is_pc=actor in state.source.pc_activation_order
    fate=None
    if is_pc:
        from towr.domain.pc_fate_test_models import validate_pc_test_fate
        _,fate=validate_pc_test_fate(state,actor,Skill.ATHLETICS,request.avoidance_test,
            proof.test,proof.fate_decline,proof.glorious)
        if proof.npc_disposition is not None:
            raise ValueError('a falling PC cannot carry an NPC defeat disposition')
    else:
        from towr.domain.pc_melee_result_models import _test_result
        if proof.fate_decline is not None or proof.glorious is not None:
            raise ValueError('NPC falling cannot invent PC Fate')
        _test_result(request.avoidance_test,proof.test)
    _canonical_hazard(request,proof.test,proof.result)
    from towr.domain.pc_martyr_hazard_models import validate_pc_martyr_hazard_interception
    validate_pc_martyr_hazard_interception(state,proof.result,request.actor_id)
    phase_injury=falling_condition_state(state,actor,proof.result)
    if is_pc:
        updates['party']=tuple(replace(member,injury=phase_injury,
            fate=member.fate if fate is None else fate) if member.actor_id==actor else member for member in state.party)
    else:
        from towr.domain.pc_actor_models import pc_actor_npc_update,pc_companion
        injury=phase_injury
        if pc_companion(state,actor) is not None:
            from towr.domain.pc_companion_effect_models import companion_profile,companion_wound_band_injury
            injury=companion_wound_band_injury(companion_profile(state,actor),injury)
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        updates.update(pc_actor_npc_update(MorrPhysicalView(state,updates),actor,injury=injury))
        disposition=falling_profile_disposition(state,actor,proof.result,request=request)
        if proof.npc_disposition is not disposition:
            raise ValueError('NPC falling must retain the actual agreed profile defeat disposition, without NPC Fate')
        if type(proof.result.state) is ProfileInjuryState and proof.result.state.defeated:
            clock=state.round_state
            if (actor in tuple(row.entity_id for row in clock.participants)
                    and actor not in (*clock.completed_turn_entity_ids,*clock.excluded_turn_entity_ids)):
                active=clock.active_turn
                updates['round_state']=replace(clock,
                    active_turn=None if active is not None and active.actor_id==actor else active,
                    excluded_turn_entity_ids=(*clock.excluded_turn_entity_ids,actor))
    if type(request.target_injury) is CharacterInjuryState:
        updates['pending_wound']=proof.result.pending_character_wound
        if proof.result.pending_character_wound is not None:updates['pending_actor_id']=actor
    if proof.result.deferred_character_wound is not None:
        updates['pending']=proof.result.follow_ups
        updates['pending_actor_id']=actor
    from towr.domain.pc_magic_models import consume_magic_modifiers
    updates['magic_modifiers']=consume_magic_modifiers(state.magic_modifiers,proof)
    return updates
