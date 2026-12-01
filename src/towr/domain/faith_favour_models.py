"""Literal Favour components, PG1.4 VII141/143/145/146/148–149; Drained V123.

This is preparation for the shared Faith owner, not public battle admission.
Acquisition, current observance and physical sources stay distinct. There is
no Prayer interpreter, invented Miracle, random choice or action grant here.
"""
from dataclasses import dataclass,field,replace
from enum import Enum

from towr.domain.attack_models import DamageModifier
from towr.domain.condition_models import Condition,ConditionState
from towr.domain.faith_battle_source_models import FaithBattleSource,validate_faith_battle_source
from towr.domain.faith_models import FaithAccess
from towr.domain.talent_models import AcquiredTalent,DeityId,TalentOwnerFacts
from towr.domain.test_models import TestRequest,QualityModifier,TestQuality,QualityModifierSource
from towr.domain.turn_models import CombatRoundState,CombatTurnParticipant,CombatTurnState
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponInventoryState
from towr.domain.weapon_use_models import WeaponUse


SIGMAR_RECOVERY_RULE_ID='RULE-FAITH-003:sigmar-stagger-recovery'
SIGMAR_DAMAGE_RULE_ID='RULE-FAITH-003:sigmar-hammer-damage'
MYRMIDIA_DAMAGE_RULE_ID='RULE-FAITH-003:myrmidia-spear-damage'
MYRMIDIA_SHIELD_RULE_ID='RULE-FAITH-003:myrmidia-shield-outnumbering'
MORR_DAMAGE_RULE_ID='RULE-FAITH-003:morr-undead-damage'
RANALD_FALL_RULE_ID='RULE-FAITH-003:ranald-falling-hazard'


class FaithFavourTestPurpose(str,Enum):
    HUNT='hunt'
    TRACK='track'
    WILDERNESS_STEALTH='wilderness_stealth'
    IDENTIFY_INJURY_OR_ILLNESS='identify_injury_or_illness'
    TREAT_INJURY_OR_ILLNESS='treat_injury_or_illness'
    ALLEVIATE_INJURY_OR_ILLNESS='alleviate_injury_or_illness'


def _identifier(value,label):
    if type(value) is not str or not value.strip():raise TypeError(label+' requires a nonempty exact identifier')


@dataclass(frozen=True,slots=True)
class FaithFavourSource:
    actor_id:str
    battle_id:str
    talents:tuple[AcquiredTalent,...]
    owner_facts:TalentOwnerFacts
    faith:FaithBattleSource
    caster_capable:bool=False
    access:FaithAccess=field(init=False)

    def __post_init__(self):
        _identifier(self.actor_id,'Faith actor')
        _identifier(self.battle_id,'Faith battle')
        access=validate_faith_battle_source(self.talents,self.faith,
            owner_facts=self.owner_facts,caster_capable=self.caster_capable)
        if access is None:raise ValueError('Favour requires an actual acquired Faith source')
        object.__setattr__(self,'access',access)

    @property
    def active(self):return self.faith.strictures_observed


def _source(source):
    if type(source) is not FaithFavourSource:raise TypeError('Favour requires its complete typed actor source')
    if replace(source)!=source:raise ValueError('cached Favour access differs from its actual acquisition source')


def faith_favour_weapon_damage(source:FaithFavourSource,use:WeaponUse,*,
        target_undead:bool=False)->tuple[DamageModifier,...]:
    """One held primary weapon's bonus; target facts belong to the scene owner.

    A missing undead confirmation grants no Morr bonus. This does not classify
    an unknown target as living, bless the weapon or add offhand base Damage.
    """
    _source(source)
    if type(target_undead) is not bool:raise TypeError('Favour target undead requires an exact boolean')
    if type(use) is not WeaponUse:raise TypeError('Favour Damage requires an actual held weapon use')
    replace(use)
    if use.actor_id!=source.actor_id:raise ValueError('Favour cannot borrow another actor\'s weapon use')
    if not source.active:return ()
    if source.access.deity is DeityId.MORR and target_undead and use.primary_item_id is not None:
        return (DamageModifier(MORR_DAMAGE_RULE_ID,1),)
    if source.access.deity is DeityId.SIGMAR and use.kind in (
            WeaponKind.WARHAMMER,WeaponKind.GREATHAMMER,WeaponKind.GROTARGGS_HAMMER):
        return (DamageModifier(SIGMAR_DAMAGE_RULE_ID,1),)
    if source.access.deity is DeityId.MYRMIDIA and use.kind in (
            WeaponKind.FOOT_SPEAR,WeaponKind.CAVALRY_SPEAR,
            WeaponKind.THROWING_SPEAR,WeaponKind.UNWAVERING_SPEAR):
        return (DamageModifier(MYRMIDIA_DAMAGE_RULE_ID,1),)
    return ()


def ranald_falling_hazard(source:FaithFavourSource,hazard:int)->int:
    """Accepted C4: floor, minimum zero; other deities do not halve a Hazard."""
    _source(source)
    if type(hazard) is not int or hazard<0:raise TypeError('fall Hazard must be an exact nonnegative rating')
    return hazard//2 if source.active and source.access.deity is DeityId.RANALD else hazard


def myrmidia_prevents_outnumbering(observance,actor_id:str,inventory:WeaponInventoryState,
        usable_hands:tuple[WeaponGrip,...])->bool:
    """PG148: holding a usable Shield suffices; no Protection Test is required.

    The native owner binds the complete inventory to this actor. Item origin
    namespaces do not select its current holder; a carried/dropped Shield has
    no current ``shield_hand`` in that inventory.
    """
    from towr.domain.faith_observance_models import FaithObservanceLedger,_ledger
    if type(observance) is not FaithObservanceLedger:
        raise TypeError('Myrmidia Shield Favour retains its actual current Faith ledger')
    _ledger(observance)
    _identifier(actor_id,'Shield Favour actual owner')
    if actor_id!=observance.source.actor_id:
        raise ValueError('Shield Favour cannot borrow another actor\u2019s current inventory')
    if type(inventory) is not WeaponInventoryState or replace(inventory)!=inventory:
        raise TypeError('Shield Favour requires its canonical actual owned inventory')
    if (type(usable_hands) is not tuple or any(type(hand) is not WeaponGrip for hand in usable_hands)
            or WeaponGrip.BOTH in usable_hands or len(set(usable_hands))!=len(usable_hands)):
        raise TypeError('Shield Favour retains the exact distinct usable Left/Right hands')
    return (observance.benefits_active and observance.source.access.deity is DeityId.MYRMIDIA
        and inventory.shield_hand is not None and inventory.shield_hand in usable_hands)


def faith_favour_test(source:FaithFavourSource,test:TestRequest,purpose:FaithFavourTestPurpose,
        conditions:ConditionState)->TestRequest:
    """PG141/149: a real qualifying Test becomes Glorious, not a success.

    The action/scene owner supplies the actual purpose; a Skill name alone
    cannot turn every Awareness or every Recall into hunting or medicine.
    Ordinary Drained suppression remains in force, independently of PC Fate.
    """
    _source(source)
    if type(test) is not TestRequest or type(purpose) is not FaithFavourTestPurpose:
        raise TypeError('Favour requires the actual typed Test and its particular purpose')
    replace(test)
    if type(conditions) is not ConditionState or type(conditions.conditions) is not frozenset:
        raise TypeError('Favour Test requires exact actual Conditions')
    replace(conditions)
    own_rules={'RULE-FAITH-003:taal-test','RULE-FAITH-003:shallya-test'}
    qualities=tuple(value for value in test.quality_modifiers if value.rule_id not in own_rules)
    qualifies=(source.access.deity is DeityId.TAAL and purpose in (
        FaithFavourTestPurpose.HUNT,FaithFavourTestPurpose.TRACK,FaithFavourTestPurpose.WILDERNESS_STEALTH)
        or source.access.deity is DeityId.SHALLYA and purpose in (
        FaithFavourTestPurpose.IDENTIFY_INJURY_OR_ILLNESS,
        FaithFavourTestPurpose.TREAT_INJURY_OR_ILLNESS,
        FaithFavourTestPurpose.ALLEVIATE_INJURY_OR_ILLNESS))
    if (qualifies and source.active and not conditions.has(Condition.DRAINED)
            and not any(value.source is QualityModifierSource.FATE for value in qualities)):
        qualities=(*qualities,QualityModifier('RULE-FAITH-003:'+source.access.deity.value+'-test',TestQuality.GLORIOUS))
    return test if qualities==test.quality_modifiers else replace(test,quality_modifiers=qualities)


@dataclass(frozen=True,slots=True)
class SigmarStaggerRecovery:
    source:FaithFavourSource
    round_state:CombatRoundState
    previous:ConditionState
    conditions:ConditionState=field(init=False)

    def __post_init__(self):
        _source(self.source)
        if not self.source.active or self.source.access.deity is not DeityId.SIGMAR:
            raise ValueError('free Staggered recovery requires active Sigmar Favour')
        if type(self.round_state) is not CombatRoundState:
            raise TypeError('Sigmar recovery requires the real combat round source')
        if type(self.round_state.participants) is not tuple or any(
                type(value) is not CombatTurnParticipant for value in self.round_state.participants):
            raise TypeError('Sigmar recovery retains the actual typed turn participants')
        for participant in self.round_state.participants:replace(participant)
        if type(self.round_state.active_turn) is not CombatTurnState:
            raise ValueError('Sigmar recovery requires the actor\'s actual active turn')
        if replace(self.round_state.active_turn)!=self.round_state.active_turn or replace(self.round_state)!=self.round_state:
            raise ValueError('Sigmar recovery requires a canonical immutable round source')
        if self.round_state.active_turn.actor_id!=self.source.actor_id:
            raise ValueError('Sigmar recovery is available only on its owner\'s turn')
        if type(self.previous) is not ConditionState or type(self.previous.conditions) is not frozenset:
            raise TypeError('Sigmar recovery requires exact actual Conditions')
        replace(self.previous)
        if not self.previous.has(Condition.STAGGERED):
            raise ValueError('Sigmar recovery cannot remove an absent Staggered')
        object.__setattr__(self,'conditions',self.previous.without_condition(Condition.STAGGERED))


@dataclass(frozen=True,slots=True)
class SigmarFavourLedger:
    source:FaithFavourSource
    use:SigmarStaggerRecovery|None=None

    def __post_init__(self):
        _source(self.source)
        if self.source.access.deity is not DeityId.SIGMAR:
            raise ValueError('Sigmar recovery ledger requires its actual deity')
        if self.use is not None:
            if type(self.use) is not SigmarStaggerRecovery:
                raise TypeError('Sigmar ledger requires its exact one-use receipt')
            if replace(self.use)!=self.use:raise ValueError('cached Sigmar recovery changed its source Conditions')
            if self.use.source!=self.source:
                raise ValueError('Sigmar recovery belongs to another actor, battle or Faith source')


def recover_sigmar_staggered(ledger:SigmarFavourLedger,round_state:CombatRoundState,
        conditions:ConditionState,*,ongoing_staggered_sources:tuple[str,...]=())->SigmarFavourLedger:
    """Take a legal useful free recovery once; do not erase an ongoing cause.

    The native owner supplies actual current Conditions and independent causes.
    The unchanged round source is retained in the receipt; no action is spent
    or granted. An unavailable opportunity does not consume the battle use.
    """
    if type(ledger) is not SigmarFavourLedger:raise TypeError('Sigmar recovery requires its actual ledger')
    if replace(ledger)!=ledger:raise ValueError('cached Sigmar ledger differs from its receipt')
    if type(conditions) is not ConditionState or type(conditions.conditions) is not frozenset:
        raise TypeError('Sigmar recovery requires exact actual Conditions')
    replace(conditions)
    if type(ongoing_staggered_sources) is not tuple:
        raise TypeError('ongoing Staggered causes must be an explicit immutable source tuple')
    for value in ongoing_staggered_sources:_identifier(value,'ongoing Staggered source')
    if len(set(ongoing_staggered_sources))!=len(ongoing_staggered_sources):
        raise ValueError('ongoing Staggered sources cannot be repeated')
    if ledger.use is not None or not ledger.source.active or ongoing_staggered_sources or not conditions.has(Condition.STAGGERED):
        return ledger
    return replace(ledger,use=SigmarStaggerRecovery(ledger.source,round_state,conditions))
