"""Concrete native Prayer effects bound to a real paid action and before frame.

Only explicitly connected effect families are admitted here. A bare action
payment is never a world effect. Whole Faith runner admission remains a
separate check until every applicable effect and tactic is connected.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_healing_prayer_models import ShallyaTearsAttempt,ShallyaHealingHistory,ShallyaTearsOutcome
from towr.domain.faith_terminal_wound_models import MorrTerminalPrayerRestoration
from towr.domain.faith_ongoing_prayer_models import VegetatedPrayerZone,tanglefoot_difficult
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource,validate_paid_prayer_effect_source
from towr.domain.faith_weapon_prayer_models import FaithWeaponPrayerSource
from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import CharacterInjuryState
from towr.domain.pc_prayer_rally_models import PcBeaconPrayerEffect
from towr.domain.pc_prayer_condition_models import PcBlazingPrayerEffect
from towr.domain.pc_prayer_world_models import PcWorldPrayerEffect
from towr.domain.pc_drowned_prayer_models import PcDrownedPrayerEffect
from towr.domain.pc_object_prayer_models import PcObjectPrayerEffect
from towr.domain.pc_last_rites_models import PcLastRitesPrayerEffect
from towr.domain.pc_ailment_prayer_models import PcBitterPrayerEffect
from towr.domain.pc_portal_prayer_models import PcPortalPrayerEffect
from towr.domain.pc_summon_models import PcSummonPrayerEffect
from towr.domain.pc_martyr_prayer_models import PcMartyrPrayerEffect
from towr.domain.pc_prayer_test_fate_models import (
    PcPrayerTestFate,effective_pc_prayer_test,validate_pc_prayer_effect_test_fates,
)

if TYPE_CHECKING:
    from towr.domain.pc_prayer_action_models import PcPrayerActionResult


_SELF_ONGOING=frozenset((PrayerId.STAGS_LEAP,PrayerId.SHIELD_OF_MYRMIDIA,
    PrayerId.HEED_NOT_THE_WITCH,PrayerId.WATERWALK,PrayerId.HOARFROSTS_CHILL))


@dataclass(frozen=True,slots=True)
class PcOngoingPrayerEffect:
    source:PaidPrayerEffectSource
    vegetation:VegetatedPrayerZone|None=None

    def __post_init__(self):
        validate_paid_prayer_effect_source(self.source)
        activation=self.source.activation
        if not self.source.active:raise ValueError('a new ongoing Prayer requires current Faith benefits')
        if activation.prayer_id in _SELF_ONGOING:
            if activation.target_ids!=(activation.actor_id,) or self.vegetation is not None:
                raise ValueError('this ongoing Prayer anchors its actual praying owner')
        elif activation.prayer_id is PrayerId.TANGLEFOOT:
            if type(self.vegetation) is not VegetatedPrayerZone:
                raise TypeError('Tanglefoot needs its actual selected Zone vegetation source')
            tanglefoot_difficult((self.source,),(self.vegetation,),activation.actor_id,
                self.vegetation.zone_id,battle_id=activation.battle_id,
                battlefield=self.source.activation_battlefield,current_observances=(self.source.observance,))
        else:raise ValueError('this Prayer requires its separate concrete native effect owner')


@dataclass(frozen=True,slots=True)
class PcTearsPrayerEffect:
    healing:ShallyaTearsAttempt
    restoration:MorrTerminalPrayerRestoration|None=None

    def __post_init__(self):
        if type(self.healing) is not ShallyaTearsAttempt or not _same(replace(self.healing),self.healing):
            raise TypeError('native Tears requires the real paid Test and actual injury outcome')
        if self.restoration is not None:
            if (type(self.restoration) is not MorrTerminalPrayerRestoration
                    or not _same(replace(self.restoration),self.restoration) or not _same(self.restoration.healing,self.healing)):
                raise ValueError('native restoration differs from its actual completed Prayer healing')

    @property
    def source(self):return self.healing.source


PcConnectedPrayerEffect=PcOngoingPrayerEffect|PcTearsPrayerEffect|FaithWeaponPrayerSource|PcBeaconPrayerEffect|PcBlazingPrayerEffect|PcWorldPrayerEffect|PcDrownedPrayerEffect|PcObjectPrayerEffect|PcLastRitesPrayerEffect|PcBitterPrayerEffect|PcPortalPrayerEffect|PcSummonPrayerEffect|PcMartyrPrayerEffect


def pc_prayer_effect_source(effect:PcConnectedPrayerEffect)->PaidPrayerEffectSource:
    if type(effect) not in (PcOngoingPrayerEffect,PcTearsPrayerEffect,FaithWeaponPrayerSource,PcBeaconPrayerEffect,PcBlazingPrayerEffect,PcWorldPrayerEffect,PcDrownedPrayerEffect,PcObjectPrayerEffect,PcLastRitesPrayerEffect,PcBitterPrayerEffect,PcPortalPrayerEffect,PcSummonPrayerEffect,PcMartyrPrayerEffect):
        raise TypeError('native Prayer requires an explicitly connected typed effect')
    if not _same(replace(effect),effect):raise ValueError('native Prayer effect differs from its actual complete sources')
    return effect.source


def pc_prayer_healing_history(state)->ShallyaHealingHistory:
    from towr.domain.pc_prayer_healing_lifecycle_models import pc_native_healing_history
    return pc_native_healing_history(state)


def _independent_conditions(state,target,*,include_hit_sources=True):
    from towr.domain.condition_models import Condition
    conditions=_independent_nonconscious_conditions(state,target,include_hit_sources=include_hit_sources)
    protection=next((row for row in state.morr_protections if row.target_id==target),None)
    if (protection is not None and protection.consciousness_fact is not None
            and not protection.consciousness_fact.conscious):conditions|=frozenset((Condition.DEFENCELESS,))
    return conditions


def pc_tears_test_request(before,action,injury,sequence,independent):
    from towr.domain.pc_actor_models import pc_actor_side
    from towr.domain.faith_favour_models import FaithFavourTestPurpose
    from towr.domain.faith_healing_prayer_models import _heal
    from towr.domain.pc_longbeard_models import longbeard_recovery_test
    from towr.domain.pc_prayer_action_models import _pc_prayer_test_request
    from towr.domain.pc_prayer_test_fate_models import pc_prayer_post_payment_view
    from towr.domain.talent_actor_models import actor_has_talent
    from towr.domain.talent_catalog import TalentId
    from towr.domain.test_models import Skill
    actor=action.source_request.actor_id
    view=pc_prayer_post_payment_view(action)
    request=_pc_prayer_test_request(view,actor,action.id+':willpower',Skill.WILLPOWER,
        purpose=FaithFavourTestPurpose.ALLEVIATE_INJURY_OR_ILLNESS)
    target=action.source_request.target_ids[0]
    if (actor_has_talent(before,actor,TalentId.LONGBEARD)
            and pc_actor_side(before,actor) is pc_actor_side(before,target)):
        after=_heal(injury,sequence,independent)
        if injury.conditions.conditions - after.conditions.conditions:
            request=replace(request,test=longbeard_recovery_test(view,actor,request.test))
    return request


def _independent_nonconscious_conditions(state,target,*,include_hit_sources=True):
    """Current causes other than the separately replaceable Morr GM observation."""
    from towr.domain.pc_magic_models import external_magic_conditions
    from towr.domain.pc_armour_models import external_armour_conditions
    from towr.domain.pc_briarroot_models import external_briarroot_conditions
    from towr.domain.pc_inventory_conditions import external_inventory_conditions
    from towr.domain.pc_actor_models import pc_actor_inventory
    from towr.domain.condition_models import Condition
    carrying=(external_inventory_conditions(state,target) if pc_actor_inventory(state,target) is not None else frozenset())
    conditions=(external_magic_conditions(state,target)|external_armour_conditions(state,target)
        |external_briarroot_conditions(state,target)|carrying)
    from towr.domain.pc_prayer_condition_models import pc_prayer_ongoing_conditions
    conditions|=pc_prayer_ongoing_conditions(state,target)
    from towr.domain.pc_ailment_prayer_models import pc_ailment_conditions
    from towr.domain.pc_justice_models import pc_justice_conditions
    from towr.domain.pc_weighted_net_models import weighted_net_condition_sources
    conditions|=pc_ailment_conditions(state,target)|pc_justice_conditions(state,target)
    if weighted_net_condition_sources(state,target):conditions|=frozenset((Condition.BURDENED,))
    if target in state.source.pc_activation_order:
        body=state.participant(target)
        if include_hit_sources and body.hit_condition_sources:conditions|=frozenset((Condition.DRAINED,))
        if body.net_condition_sources:conditions|=frozenset((Condition.BURDENED,))
    return conditions


def pc_prayer_injury_id(state,target,sequence):
    from towr.domain.pc_actor_models import pc_actor_character_body
    body=pc_actor_character_body(state,target)
    actual=next((receipt for receipt in body.daily_wounds.receipts if receipt.wound.sequence==sequence),None)
    if actual is None:raise ValueError('native healing requires the stable actual accepted injury receipt')
    return actual.id


@dataclass(frozen=True,slots=True)
class PcPrayerEffectProof:
    action:PcPrayerActionResult
    effect:PcConnectedPrayerEffect
    test_fates:tuple[PcPrayerTestFate,...]=field(default=(),kw_only=True)

    def __post_init__(self):
        from towr.domain.pc_prayer_action_models import PcPrayerActionResult
        from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.test_models import Skill
        if type(self.action) is not PcPrayerActionResult or replace(self.action)!=self.action:
            raise TypeError('a native Prayer effect retains its full actual paid action and before frame')
        paid=pc_prayer_effect_source(self.effect)
        before=self.action.source_request.source
        if (paid.payment!=self.action.prayer or paid.observance!=self.action.prayer.observance
                or paid.activation_battlefield!=before.battlefield):
            raise ValueError('native Prayer effect replaced its actual payment, observance or activation geometry')
        validate_pc_melee_source_types(paid.payment,self.action.prayer)
        if type(self.effect) is PcOngoingPrayerEffect and paid.activation.prayer_id is PrayerId.TANGLEFOOT:
            context=before.source.battlefield.faith_context
            world=None if context is None else context.world
            if world is None or self.effect.vegetation not in world.vegetation:
                raise ValueError('Tanglefoot requires the actual initial GM vegetation source for its selected Zone')
        if type(self.effect) is PcBeaconPrayerEffect:
            from towr.domain.pc_prayer_rally_models import validate_pc_beacon_effect
            validate_pc_beacon_effect(before,self.action,self.effect,test_fates=self.test_fates)
        if type(self.effect) is PcBlazingPrayerEffect:
            from towr.domain.pc_prayer_condition_models import validate_pc_blazing_effect
            validate_pc_blazing_effect(before,self.action,self.effect)
        if type(self.effect) is PcWorldPrayerEffect:
            from towr.domain.pc_prayer_world_models import validate_pc_world_effect
            validate_pc_world_effect(before,self.action,self.effect,test_fates=self.test_fates)
        if type(self.effect) is PcDrownedPrayerEffect:
            from towr.domain.pc_drowned_prayer_models import validate_pc_drowned_effect
            validate_pc_drowned_effect(before,self.action,self.effect,test_fates=self.test_fates)
        if type(self.effect) is PcObjectPrayerEffect:
            from towr.domain.pc_object_prayer_models import validate_pc_object_effect
            validate_pc_object_effect(before,self.action,self.effect)
        if type(self.effect) is PcLastRitesPrayerEffect:
            from towr.domain.pc_last_rites_models import validate_pc_last_rites_effect
            validate_pc_last_rites_effect(before,self.action,self.effect)
        if type(self.effect) is PcBitterPrayerEffect:
            from towr.domain.pc_ailment_prayer_models import validate_pc_bitter_effect
            validate_pc_bitter_effect(before,self.action,self.effect,test_fates=self.test_fates)
        if type(self.effect) is PcPortalPrayerEffect:
            from towr.domain.pc_portal_prayer_models import validate_pc_portal_effect
            validate_pc_portal_effect(before,self.action,self.effect)
        if type(self.effect) is PcMartyrPrayerEffect:
            from towr.domain.pc_martyr_prayer_models import validate_pc_martyr_effect
            validate_pc_martyr_effect(before,self.action,self.effect)
        if type(self.effect) is FaithWeaponPrayerSource:
            if self.effect.use!=paid.activation.weapon_use:
                raise ValueError('native blessing must start on the actual praying owner\'s selected held item')
            validate_pc_melee_source_types(self.effect.use,paid.activation.weapon_use)
        if type(self.effect) is PcTearsPrayerEffect:
            from towr.domain.pc_prayer_healing_lifecycle_models import pc_prayer_current_period
            healing=self.effect.healing
            actor=paid.activation.actor_id;target=healing.target_id
            body=self.action.actor_injury if actor==target else pc_actor_injury(before,target)
            if actor==target:
                from towr.domain.injury_models import WoundRestrictionEffect,WoundRestriction
                if any(type(row) is WoundRestrictionEffect and row.restriction is WoundRestriction.NEXT_TEST_IS_GRIM
                        for row in body.active_wound_effects):
                    from towr.domain.faith_morr_test_models import MorrTestConsumption
                    body=MorrTestConsumption(actor,body,healing.test.source.test,healing.test.test).state
            if (type(body) is not CharacterInjuryState or healing.before!=body
                    or healing.period_id!=pc_prayer_current_period(before)
                    or healing.injury_id!=pc_prayer_injury_id(before,target,healing.wound_sequence)
                    or healing.independent_conditions!=_independent_conditions(before,target)):
                raise ValueError('native Tears changed the actual patient, injury, period or independent Condition causes')
            expected=pc_tears_test_request(before,self.action,body,healing.wound_sequence,healing.independent_conditions)
            expected=effective_pc_prayer_test(expected,self.test_fates)
            if healing.test.source!=expected:raise ValueError('native Tears replaced its actual actor Test profile or modifiers')
            validate_pc_melee_source_types(healing.test.source,expected)
            previous=pc_prayer_healing_history(before)
            ShallyaHealingHistory((*previous.events,healing))
            if self.effect.restoration is not None:
                actual=next((application for row in before.morr_protections if row.target_id==target
                    for application in row.terminal_wounds if application.wound_sequence==healing.wound_sequence),None)
                if actual is None or actual.facts!=self.effect.restoration.original_facts:
                    raise ValueError('native Tears restoration lacks its actual C38 application')
                context=before.source.battlefield.faith_context
                if context is None or self.effect.restoration.outcome not in context.terminal_restorations:
                    raise ValueError('native Tears restoration requires its declared GM recovery outcome')
            elif healing.outcome is ShallyaTearsOutcome.IMMEDIATE and any(
                    application.wound_sequence==healing.wound_sequence for row in before.morr_protections
                    if row.target_id==target for application in row.terminal_wounds):
                raise ValueError('actual terminal healing requires the explicit C41 GM recovery outcome')
        validate_pc_prayer_effect_test_fates(self.action,self.effect,self.test_fates)

    @property
    def id(self):return self.action.source_request.id
    @property
    def source_request(self):return self.action.source_request


def pc_active_prayer_sources(state)->tuple[PaidPrayerEffectSource,...]:
    """Current observance views retain each immutable actual paid invocation."""
    if not getattr(state,'faith_actors',()):return ()
    from towr.domain.pc_faith_models import actor_faith
    from towr.domain.pc_faith_battle_end_models import pc_faith_prayer_source_current
    values=[]
    for proof in state.history:
        if (type(proof) is not PcPrayerEffectProof
                or type(proof.effect) not in (PcOngoingPrayerEffect,FaithWeaponPrayerSource)):continue
        source=pc_prayer_effect_source(proof.effect)
        if not pc_faith_prayer_source_current(state,source):continue
        owner=actor_faith(state,source.activation.actor_id)
        if owner is None:raise ValueError('an active Prayer lost its actual Faith owner')
        values.append(replace(source,observance=owner.observance))
    return tuple(values)


def pc_prayer_weapon_effects(state,use):
    from towr.domain.faith_weapon_prayer_models import FaithWeaponPrayerEffects
    if use is None:return FaithWeaponPrayerEffects(())
    sources=[]
    for source in pc_active_prayer_sources(state):
        original=source.activation.weapon_use
        if original is not None and original.primary_item_id in use.item_ids:
            sources.append(FaithWeaponPrayerSource(source,use))
    return FaithWeaponPrayerEffects(tuple(sources))


def pc_prayer_weapon_impact(state,use,impact):
    from towr.domain.attack_models import DamageImpactSpec,DamageModifier
    if type(impact) is not DamageImpactSpec or use is None or not getattr(state,'faith_actors',()):return impact
    effects=pc_prayer_weapon_effects(state,use)
    bonus=(() if not effects.damage_bonus else
        (DamageModifier('RULE-FAITH-003:winters-bite',effects.damage_bonus,magical_source=True),))
    return replace(impact,damage_modifiers=(*impact.damage_modifiers,*bonus),
        magical_source=impact.magical_source or use.primary_item_id in pc_prayer_enchanted_item_ids(state,use),
        ignores_armour=impact.ignores_armour or effects.ignores_armour,
        armour_ignoring_magical_source=impact.armour_ignoring_magical_source or effects.ignores_armour)


def pc_prayer_enchanted_item_ids(state,use):
    """A blessing enchants its own actual unit, not another primary weapon."""
    if use is None or not getattr(state,'faith_actors',()):return ()
    effects=pc_prayer_weapon_effects(state,use)
    enchanted={row.item_id for row in effects.sources if row.source.active
        and row.source.activation.prayer_id in (PrayerId.WINTERS_BITE,PrayerId.HAMMER_OF_SIGMAR)}
    return tuple(item for item in use.item_ids if item in enchanted)


def pc_prayer_resilience(state,actor,base):
    from towr.domain.faith_ongoing_prayer_models import paid_shield_bonus
    sources=pc_active_prayer_sources(state)
    if not any(row.active and row.activation.prayer_id is PrayerId.SHIELD_OF_MYRMIDIA for row in sources):
        return base
    if not any(row.entity_id==actor for row in state.battlefield.spatial.placements):
        from towr.domain.pc_actor_models import pc_companion
        companion=pc_companion(state,actor) if getattr(state,'companions',()) else None
        if companion is not None and companion.retained_since_round is None:
            # A mounted or departed body has no separate aura geometry. Its
            # rider remains the one entity; do not invent a second position.
            return base
    bonus=paid_shield_bonus(sources,actor,battle_id=state.source.id,battlefield=state.battlefield)
    # A Prayer's numeric protection is not a new worn Armour item.
    return replace(base,bonus=base.bonus+bonus,non_armour_bonus=base.non_armour_bonus+bonus,
        armoured=base.is_armoured) if bonus else base
