"""C36A: actual mortal causes under Stay Morr's Hand, PG1.4 VII145.

Canonical injury results remain intact. This separate chronological owner
projects living injury while contact protects it, then executes any unhealed
mortal cause on release. It neither rolls again nor heals/resurrects a target.
These explicit source families do not claim every possible death/healing path.
"""
from dataclasses import dataclass,field,replace

from towr.domain.condition_models import Condition,ConditionState
from towr.domain.critical_injury_models import CriticalInjuryTestResult
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_morr_contact_models import MorrContactLedger,observe_morr_contact
from towr.domain.faith_morr_medical_models import MorrWoundTreatment
from towr.domain.faith_morr_miscast_models import MorrCatastrophicMiscast
from towr.domain.faith_morr_surgery_models import MorrSurgeryRisk
from towr.domain.faith_morr_recover_models import MorrStandardRecover
from towr.domain.faith_morr_expiry_models import MorrWoundEffectExpiry,MorrActionlessWoundExpiry
from towr.domain.faith_morr_inventory_models import MorrTerminalCarrying
from towr.domain.faith_morr_test_models import MorrTestConsumption
from towr.domain.faith_terminal_wound_models import MorrTerminalWoundFacts
from towr.domain.faith_observance_models import FaithObservanceEvent,FaithObservanceKind
from towr.domain.faith_prayer_action_models import FaithPrayerActionResult
from towr.domain.infection_models import DailyWoundState
from towr.domain.injury_models import (
    CharacterInjuryState,ProfileInjuryState,ProfileWoundRequest,ProfileWoundResult,
    validate_character_wound_result_provenance,validate_profile_wound_result_provenance,
    validate_fixed_character_wound_result_provenance,
)
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.potion_models import heal_potion_wound
from towr.domain.recover_models import (
    RecoverActionExecutionResult,RecoverMode,RecoverStandardResult,_expected_recover_execution,
)
from towr.domain.surgery_failure_resolution_models import SurgeryDisfigurement
from towr.domain.wound_lifecycle_models import (
    CharacterWoundLifecycleCompletionResult,CharacterWoundLifecycleOutcome,
    FixedCharacterWoundLifecycleCompletionResult,
)
from towr.rules.wound_lifecycle_resolution import (
    complete_character_wound_lifecycle,complete_fixed_character_wound_lifecycle,
)


MORR_DEFERRED_DEATH_RULE_ID='RULE-FAITH-003:stay-morrs-hand-deferred-death'


def _id(value,label):
    if type(value) is not str or not value.strip():raise TypeError(label+' requires an exact nonempty identifier')


def _injury(state):
    if type(state) not in (CharacterInjuryState,ProfileInjuryState):
        raise TypeError('Morr mortality retains its actual typed injury source')
    if type(state.conditions) is not ConditionState or type(state.conditions.conditions) is not frozenset:
        raise TypeError('Morr mortality retains exact immutable Conditions')
    replace(state.conditions)
    if type(state) is CharacterInjuryState:
        if type(state.wounds) is not tuple or type(state.active_wound_effects) is not tuple:
            raise TypeError('Morr mortality retains immutable Wounds and effects')
        for row in (*state.wounds,*state.active_wound_effects):replace(row)
    if replace(state)!=state:raise ValueError('Morr injury source differs from its canonical facts')


@dataclass(frozen=True,slots=True)
class MorrCharacterWound:
    completion:CharacterWoundLifecycleCompletionResult

    def __post_init__(self):
        if type(self.completion) is not CharacterWoundLifecycleCompletionResult:
            raise TypeError('Morr table death requires its actual completed Wound lifecycle')
        source=self.completion.source_request
        replace(source.roll.source_request.wound)
        replace(source.roll.source_request)
        replace(source.roll)
        validate_character_wound_result_provenance(source.roll.source_request.wound,source.roll.wound_result)
        replace(source)
        if replace(self.completion)!=self.completion or complete_character_wound_lifecycle(source)!=self.completion:
            raise ValueError('Morr mortal Wound changed its actual canonical lifecycle')
        _injury(self.previous_state);_injury(self.state)
        if self.previous_state.dead:
            raise ValueError('Morr requires the actual Wound transition of a previously living target')

    @property
    def target_id(self):return self.completion.source_request.roll.source_request.target_id
    @property
    def previous_state(self):return self.completion.source_request.roll.source_request.wound.state
    @property
    def state(self):return self.completion.state
    @property
    def cause_key(self):return ('wound',self.completion.source_request.roll.source_request.wound.id)
    @property
    def source_id(self):return self.completion.request_id
    @property
    def wound_sequence(self):
        return (self.completion.wound_result.state.wounds[-1].sequence
            if self.completion.wound_result.wound_accepted else None)
    @property
    def fatal(self):return self.state.dead


@dataclass(frozen=True,slots=True)
class MorrFixedCharacterWound:
    """Canonical named-entry lifecycle, retaining its actual source without dice.

    This legacy lifecycle has no Fate stage. Fixed-entry Wounds with an actual
    Near Miss use the ordinary lifecycle and MorrCharacterWound instead.
    """
    completion:FixedCharacterWoundLifecycleCompletionResult

    def __post_init__(self):
        if type(self.completion) is not FixedCharacterWoundLifecycleCompletionResult:
            raise TypeError('Morr fixed Wound requires its actual completed fixed lifecycle')
        source=self.completion.source_request
        replace(source.pending.source_request.wound)
        replace(source.pending.source_request)
        validate_fixed_character_wound_result_provenance(
            source.pending.source_request.wound,source.pending.wound_result)
        replace(source.pending);replace(source)
        if (replace(self.completion)!=self.completion
                or complete_fixed_character_wound_lifecycle(source)!=self.completion):
            raise ValueError('Morr fixed Wound changed its actual canonical lifecycle')
        _injury(self.previous_state);_injury(self.state)
        if self.previous_state.dead:
            raise ValueError('Morr fixed Wound requires a previously living target')

    @property
    def target_id(self):return self.completion.source_request.pending.source_request.target_id
    @property
    def previous_state(self):return self.completion.source_request.pending.source_request.wound.state
    @property
    def state(self):return self.completion.state
    @property
    def cause_key(self):return ('wound',self.completion.source_request.pending.source_request.wound.id)
    @property
    def source_id(self):return self.completion.request_id
    @property
    def wound_sequence(self):return self.completion.wound_result.state.wounds[-1].sequence
    @property
    def fatal(self):return self.state.dead


@dataclass(frozen=True,slots=True)
class MorrCriticalTest:
    result:CriticalInjuryTestResult

    def __post_init__(self):
        if type(self.result) is not CriticalInjuryTestResult:
            raise TypeError('Morr critical death requires its actual critical Endurance result')
        replace(self.result.source_request);replace(self.result.test)
        if replace(self.result)!=self.result:raise ValueError('Morr critical result changed its canonical transition')
        _injury(self.previous_state);_injury(self.state)
        if self.previous_state.dead:
            raise ValueError('Morr critical source must belong to a previously living target')

    @property
    def target_id(self):return self.result.source_request.actor_id
    @property
    def previous_state(self):return self.result.source_request.state
    @property
    def state(self):return self.result.state
    @property
    def cause_key(self):return ('critical',self.result.source_request.test_id)
    @property
    def source_id(self):return self.result.source_request.id
    @property
    def fatal(self):return self.state.dead


@dataclass(frozen=True,slots=True)
class MorrProfileWound:
    target_id:str
    request:ProfileWoundRequest
    result:ProfileWoundResult
    decision:MinionDefeatDecision|None=None

    def __post_init__(self):
        _id(self.target_id,'Morr Profile Wound target')
        if type(self.request) is not ProfileWoundRequest or type(self.result) is not ProfileWoundResult:
            raise TypeError('Morr Profile Wound requires its actual full source/result')
        replace(self.request);replace(self.result)
        validate_profile_wound_result_provenance(self.request,self.result)
        if self.result.state.defeated:
            if self.decision is None:raise ValueError('actual profile defeat requires its own GM disposition')
            _decision(self.decision)
            if self.decision.target_id!=self.target_id:
                raise ValueError('profile disposition belongs to another actual target')
            if self.decision.disposition is NpcDefeatDisposition.KILLED and self.result.wounds_inflicted<1:
                raise ValueError('a negated Profile Wound cannot invent a killing event')
            if self.request.decapitation_cause is not None and (
                    self.request.decapitation_cause.target_id!=self.target_id
                    or self.decision.disposition is not NpcDefeatDisposition.KILLED):
                raise ValueError('actual profile Decapitation cannot change its target or become a nonlethal defeat')
        elif self.decision is not None:
            raise ValueError('an undefeated profile cannot carry an invented defeat disposition')

    @property
    def previous_state(self):return self.request.state
    @property
    def state(self):return self.result.state
    @property
    def cause_key(self):return ('profile',self.request.id)
    @property
    def source_id(self):return self.request.id
    @property
    def fatal(self):
        return self.decision is not None and self.decision.disposition is NpcDefeatDisposition.KILLED


def _decision(value):
    if type(value) is not MinionDefeatDecision or type(value.gm_approved) is not bool:
        raise TypeError('Morr profile disposition retains its exact GM decision')
    replace(value)
    if not value.gm_approved:raise ValueError('Morr cannot infer death without actual GM approval')


@dataclass(frozen=True,slots=True)
class MorrPotionHealing:
    """One actual paid GM90 Recover; no arbitrary IDs declare a cause cured.

    The existing potion owner supports resolved rows1–23. This is an execution
    boundary, not a universal book prohibition on supernatural healing of
    grievous injuries kept alive by Morr. Other heal owners remain to connect.
    """
    recover:RecoverActionExecutionResult
    other_condition_sources:frozenset[Condition]=frozenset()
    state:CharacterInjuryState=field(init=False)

    def __post_init__(self):
        if type(self.recover) is not RecoverActionExecutionResult:
            raise TypeError('Morr healing requires an actual paid Healing Potion Recover')
        replace(self.recover)
        request=self.recover.source_request
        if request.healing_potion is None or request.mode is not RecoverMode.STANDARD:
            raise ValueError('Morr healing cannot replace a real Potion source with a generic Recover')
        replace(request.healing_potion)
        if type(self.recover.resolution) is not RecoverStandardResult:
            raise TypeError('Morr Potion healing retains its actual standard Recover result')
        if _expected_recover_execution(request,self.recover.resolution)!=self.recover:
            raise ValueError('Morr Potion source changed its actual action expenditure')
        if type(self.other_condition_sources) is not frozenset or any(type(c) is not Condition for c in self.other_condition_sources):
            raise TypeError('Morr healing retains explicit independent Condition sources')
        body=request.healing_potion.injury
        for change in self.recover.resolution.condition_changes:
            if change.entity_id==request.actor_id:
                if change.previous_conditions!=body.conditions:
                    raise ValueError('Morr Potion Recover changed its actual pre-healing Conditions')
                body=replace(body,conditions=change.conditions)
        object.__setattr__(self,'state',heal_potion_wound(body,request.healing_potion.wound_sequence,
            self.other_condition_sources))

    @property
    def target_id(self):return self.recover.source_request.actor_id
    @property
    def previous_state(self):return self.recover.source_request.healing_potion.injury
    @property
    def source_id(self):return self.recover.request_id
    @property
    def wound_sequence(self):return self.recover.source_request.healing_potion.wound_sequence
    @property
    def remaining_item(self):
        item=self.recover.source_request.healing_potion.item
        return replace(item,quantity=item.quantity-1) if item.quantity>1 else None


MorrInjuryReceipt=(MorrCharacterWound|MorrFixedCharacterWound|MorrCriticalTest|MorrProfileWound
    |MorrSurgeryRisk|MorrCatastrophicMiscast)


@dataclass(frozen=True,slots=True)
class MorrTerminalWoundApplication:
    """Actual terminal Wound plus the scene's explicit C38 physical outcome."""
    source:MorrCharacterWound|MorrFixedCharacterWound
    facts:MorrTerminalWoundFacts

    def __post_init__(self):
        if type(self.source) not in (MorrCharacterWound,MorrFixedCharacterWound):
            raise TypeError('terminal anatomy retains its complete actual Character Wound source')
        if replace(self.source)!=self.source or not self.source.fatal:
            raise ValueError('terminal anatomy requires its actual accepted fatal Wound')
        if type(self.facts) is not MorrTerminalWoundFacts or replace(self.facts)!=self.facts:
            raise TypeError('terminal anatomy requires its full explicit GM facts')
        if (self.facts.target_id!=self.source.target_id or self.source.wound_sequence is None
                or not self.facts.matches_wound(self.source.state.wounds[self.source.wound_sequence-1])):
            raise ValueError('terminal anatomy differs from its actual target or Wounds Table entry')

    @property
    def wound_sequence(self):return self.source.wound_sequence


def _cleared(cause,healing):
    if type(cause) in (MorrCharacterWound,MorrFixedCharacterWound):
        sequence=cause.wound_sequence
        return (sequence==healing.wound_sequence and healing.state.wounds[sequence-1].healed)
    if type(cause) is MorrCriticalTest:
        # This owner can prove removal of the actual critical morbidity, not
        # a narrative cure or a mere treatment of an unrelated injury.
        return not healing.state.conditions.has(Condition.CRITICALLY_INJURED)
    return False


@dataclass(frozen=True,slots=True)
class MorrMortalityLedger:
    target_id:str
    battle_id:str
    initial_state:CharacterInjuryState|ProfileInjuryState
    prayer:FaithPrayerActionResult
    contact:MorrContactLedger
    entries:tuple[MorrInjuryReceipt|MorrPotionHealing|MorrWoundTreatment|MorrContactLedger
        |MorrStandardRecover|MorrWoundEffectExpiry|MorrActionlessWoundExpiry|MorrTerminalCarrying|MorrTestConsumption,...]=()
    initial_profile_decision:MinionDefeatDecision|None=field(default=None,kw_only=True)
    terminal_wound_facts:tuple[MorrTerminalWoundFacts,...]=field(default=(),kw_only=True)
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)
    dead:bool=field(init=False)
    pending_causes:tuple[MorrInjuryReceipt,...]=field(init=False)
    current_contact:MorrContactLedger=field(init=False)
    daily_wounds:DailyWoundState|None=field(init=False)
    disfigurements:tuple[SurgeryDisfigurement,...]=field(init=False)
    body_destroyed:bool=field(init=False)
    reanimation_forbidden:bool=field(init=False)
    terminal_wounds:tuple[MorrTerminalWoundApplication,...]=field(init=False)

    def __post_init__(self):
        _id(self.target_id,'Morr target');_id(self.battle_id,'Morr battle')
        _injury(self.initial_state)
        if type(self.initial_state) is CharacterInjuryState:
            if self.initial_state.dead:raise ValueError('Stay Morr\'s Hand cannot resurrect an already dead character')
            if any(wound.table_total>=24 and not wound.healed for wound in self.initial_state.wounds):
                raise ValueError('living terminal Wounds require their preceding actual protection history')
            if self.initial_profile_decision is not None:raise ValueError('Character mortality cannot borrow a profile disposition')
        elif self.initial_state.defeated:
            if self.initial_profile_decision is None:
                raise ValueError('an already defeated profile requires its actual nonlethal disposition, not assumed life')
            _decision(self.initial_profile_decision)
            if self.initial_profile_decision.target_id!=self.target_id or self.initial_profile_decision.disposition is NpcDefeatDisposition.KILLED:
                raise ValueError('Morr cannot resurrect or borrow another defeated profile')
        elif self.initial_profile_decision is not None:
            raise ValueError('an undefeated profile cannot carry an invented prior defeat disposition')
        if type(self.prayer) is not FaithPrayerActionResult or replace(self.prayer)!=self.prayer:
            raise TypeError('Morr mortality requires the complete actual paid Prayer result')
        if type(self.contact) is not MorrContactLedger or replace(self.contact)!=self.contact:
            raise TypeError('Morr mortality requires the actual complete contact ledger')
        activation=self.prayer.source_request.activation
        if (activation.prayer_id is not PrayerId.STAY_MORRS_HAND or self.contact.activation!=activation
                or self.prayer.source_request.morr_contact!=self.contact.initial
                or activation.target_ids!=(self.target_id,) or activation.battle_id!=self.battle_id
                or not self.contact.active or self.contact.observations):
            raise ValueError('Morr mortality detached from its actual paid activation and initial lawful contact')
        if type(self.entries) is not tuple:raise TypeError('Morr mortality retains a chronological immutable receipt tuple')
        if type(self.terminal_wound_facts) is not tuple:
            raise TypeError('terminal Wound GM facts require an immutable explicit bank')
        if type(self.initial_state) is ProfileInjuryState and self.terminal_wound_facts:
            raise ValueError('profile Wounds cannot acquire Character terminal anatomy')
        fact_ids=set();fact_entries=set()
        for facts in self.terminal_wound_facts:
            if type(facts) is not MorrTerminalWoundFacts or replace(facts)!=facts:
                raise TypeError('terminal Wound facts retain their complete typed GM source')
            if facts.target_id!=self.target_id:
                raise ValueError('terminal Wound facts cannot borrow another actual target')
            if facts.id in fact_ids or facts.entry_id in fact_entries:
                raise ValueError('terminal Wound GM fact identity and selected outcome cannot repeat')
            fact_ids.add(facts.id);fact_entries.add(facts.entry_id)
        current=self.initial_state;contact=self.contact;dead=False;pending=[];ids=set();causes=set();potion_stock={};daily=None;fixed_consumed=None
        disfigurements=[];surgery_consumed=None;body_destroyed=False;reanimation_forbidden=False;terminal_wounds=[]
        carrying_inventory=None
        for entry_index,entry in enumerate(self.entries):
            if type(entry) is MorrContactLedger:
                if replace(entry)!=entry:raise ValueError('Morr contact changed cached current facts')
                if (entry.activation!=contact.activation or entry.initial!=contact.initial
                        or len(entry.observations)<=len(contact.observations)
                        or entry.observations[:len(contact.observations)]!=contact.observations):
                    raise ValueError('Morr contact cannot rewind or replace its actual observation prefix')
                # An aggregated observation cannot hide an earlier loss of
                # protection behind later amends. Execute the mortal cause at
                # its first actual interruption, even if physical contact and
                # Faith are restored by the end of this supplied prefix.
                previous=contact.latest
                interrupted=not entry.active
                for snapshot in entry.observations[len(contact.observations):]:
                    changes=snapshot.observance.entries[len(previous.observance.entries):]
                    if not snapshot.protection_active or any(
                            type(change) is FaithObservanceEvent
                            and change.kind in (FaithObservanceKind.BREACH,FaithObservanceKind.PERMANENT_LOSS)
                            for change in changes):
                        interrupted=True
                    previous=snapshot
                contact=entry
                if pending and interrupted:dead=True
                if dead and type(current) is CharacterInjuryState:current=replace(current,dead=True)
                continue
            if type(entry) not in (MorrCharacterWound,MorrFixedCharacterWound,MorrCriticalTest,MorrProfileWound,
                    MorrPotionHealing,MorrWoundTreatment,MorrSurgeryRisk,MorrCatastrophicMiscast,
                    MorrStandardRecover,MorrWoundEffectExpiry,MorrActionlessWoundExpiry,MorrTerminalCarrying,MorrTestConsumption):
                raise TypeError('Morr mortality accepts only connected canonical mortal/healing sources')
            if replace(entry)!=entry:raise ValueError('Morr mortality receipt changed its canonical derived state')
            if dead:raise ValueError('Morr mortality cannot heal or rewrite a confirmed dead target')
            if entry.target_id!=self.target_id or entry.previous_state!=current:
                raise ValueError('Morr mortality receipt belongs to another target or stale injury state')
            if entry.source_id in ids:raise ValueError('Morr mortality source identity cannot be repeated or aliased')
            ids.add(entry.source_id)
            acting=(entry.recover.source_request.actor_id if type(entry) in (MorrPotionHealing,MorrWoundTreatment,MorrStandardRecover)
                else entry.surgery.source_request.surgeon_id if type(entry) is MorrSurgeryRisk else None)
            if acting==self.target_id and any(not wound.facts.voluntary_actions_allowed for wound in terminal_wounds):
                raise ValueError('the actual terminal Wound facts prohibit this voluntary action')
            if type(entry) is MorrTerminalCarrying:
                if entry.terminal_wounds!=tuple(terminal_wounds):
                    raise ValueError('terminal Carrying must retain this actual mortality application prefix')
                if carrying_inventory is not None and entry.previous_inventory!=carrying_inventory:
                    raise ValueError('terminal Carrying cannot refill or replace its observed physical inventory')
                carrying_inventory=entry.inventory
                current=entry.state
            elif type(entry) in (MorrStandardRecover,MorrWoundEffectExpiry,MorrActionlessWoundExpiry,MorrTestConsumption):
                # These real condition/expiry benefits update the body source;
                # neither is treatment or healing of a mortal cause.
                if type(entry) is MorrStandardRecover:
                    if entry.target_id==entry.recover.source_request.actor_id and any(
                            hand not in self._terminal_hands(terminal_wounds) for hand in entry.used_hands):
                        raise ValueError('Recover cannot use a hand lost in its actual terminal Wound')
                    if entry.inventory_before is not None:
                        if carrying_inventory is not None and entry.inventory_before!=carrying_inventory:
                            raise ValueError('Recover cannot replace the observed actual physical inventory')
                        carrying_inventory=entry.inventory_after
                if type(entry) is MorrActionlessWoundExpiry:
                    if entry.terminal_wounds!=tuple(terminal_wounds):
                        raise ValueError('actionless expiry must retain this actual mortality application prefix')
                    preceding=self.entries[entry_index-1] if entry_index else None
                    critical=preceding.result if type(preceding) is MorrCriticalTest else None
                    if entry.critical_result!=critical:
                        raise ValueError('actionless expiry must retain its actual immediately preceding Critical result')
                current=entry.state
            elif type(entry) in (MorrPotionHealing,MorrWoundTreatment):
                # The native owner binds the first actual item inventory. Once
                # observed here, that same finite source cannot refill between
                # independently paid Recover actions under new request IDs.
                if type(entry) is MorrPotionHealing:
                    item=entry.recover.source_request.healing_potion.item
                    if item.id in potion_stock and potion_stock[item.id]!=item.quantity:
                        raise ValueError('Morr healing cannot refill an already observed finite Potion source')
                    potion_stock[item.id]=item.quantity-1
                current=entry.state
                pending=[cause for cause in pending if not _cleared(cause,entry)]
            else:
                keys=(entry.cause_key,)
                if type(entry) is MorrCharacterWound:
                    keys=(*keys,('lifecycle-roll',entry.completion.source_request.roll.request_id))
                elif type(entry) is MorrFixedCharacterWound:
                    keys=(*keys,('fixed-lifecycle-pending',entry.completion.source_request.pending.request_id))
                if any(key in causes for key in keys):
                    raise ValueError('one injury source cannot recur under another receipt ID')
                causes.update(keys)
                if type(entry) in (MorrCharacterWound,MorrFixedCharacterWound):
                    if daily is not None and entry.completion.previous_daily_wounds!=daily:
                        raise ValueError('Morr cannot rewind the actual daily Wound registration source')
                    daily=entry.completion.daily_wounds
                    if entry.fatal and contact.active:
                        facts=next((facts for facts in self.terminal_wound_facts
                            if facts.matches_wound(entry.state.wounds[entry.wound_sequence-1])),None)
                        if facts is None:
                            raise ValueError('survival of a terminal Wound requires its explicit GM physical facts')
                        terminal_wounds.append(MorrTerminalWoundApplication(entry,facts))
                        if self.target_id==contact.initial.actor_id:
                            # A self-protecting priest retains the actual harm:
                            # loss of consciousness or either needed hand ends
                            # their own continuous contact immediately.
                            contact=observe_morr_contact(contact,replace(contact.latest,
                                observation_id=entry.source_id+':morr-caster-injury',
                                caster_conscious=contact.latest.caster_conscious and facts.conscious,
                                consciousness_source_id=facts.id,
                                usable_hands=tuple(hand for hand in contact.latest.usable_hands
                                    if hand in facts.usable_hands),contact_source_id=entry.source_id))
                        if facts.body_destroyed:
                            contact=observe_morr_contact(contact,replace(contact.latest,
                                observation_id=entry.source_id+':morr-body-destroyed',
                                touching_confirmed=False,contact_source_id=entry.source_id))
                            body_destroyed=True
                if type(entry) is MorrFixedCharacterWound:
                    if fixed_consumed is not None and entry.completion.previous_consumed_pending_ids!=fixed_consumed:
                        raise ValueError('Morr cannot rewind consumed fixed Wound lifecycle sources')
                    fixed_consumed=entry.completion.consumed_pending_ids
                if type(entry) is MorrSurgeryRisk:
                    if entry.battle_id!=self.battle_id:
                        raise ValueError('Morr Surgery must belong to this actual battle')
                    if (surgery_consumed is not None
                            and entry.result.source_request.consumed_risk_ids!=surgery_consumed):
                        raise ValueError('Morr cannot rewind consumed Surgery risk sources')
                    surgery_consumed=entry.result.consumed_risk_ids
                    if entry.disfigurement is not None:disfigurements.append(entry.disfigurement)
                if type(entry) is MorrCatastrophicMiscast:
                    # Accepted C37: PG159's real destruction is further harm,
                    # not merely a death flag which the ward can defer. It
                    # physically ends PG145's required continuous contact.
                    contact=observe_morr_contact(contact,replace(contact.latest,
                        observation_id=entry.source_id+':morr-contact-destroyed',
                        touching_confirmed=False,contact_source_id=entry.source_id))
                    body_destroyed=entry.body_destroyed
                    reanimation_forbidden=not entry.can_be_reanimated
                if entry.fatal:pending.append(entry)
                current=(replace(entry.state,dead=False) if entry.fatal
                    and type(entry.state) is CharacterInjuryState and contact.active else entry.state)
                if entry.fatal and not contact.active:dead=True
        object.__setattr__(self,'state',current)
        object.__setattr__(self,'dead',dead)
        object.__setattr__(self,'pending_causes',tuple(pending))
        object.__setattr__(self,'current_contact',contact)
        object.__setattr__(self,'daily_wounds',daily)
        object.__setattr__(self,'disfigurements',tuple(disfigurements))
        object.__setattr__(self,'body_destroyed',body_destroyed)
        object.__setattr__(self,'reanimation_forbidden',reanimation_forbidden)
        object.__setattr__(self,'terminal_wounds',tuple(terminal_wounds))

    @property
    def terminal_usable_hands(self):
        return self._terminal_hands(self.terminal_wounds)

    @staticmethod
    def _terminal_hands(wounds):
        from towr.domain.weapon_inventory_models import WeaponGrip
        return tuple(hand for hand in (WeaponGrip.LEFT,WeaponGrip.RIGHT)
            if all(hand in wound.facts.usable_hands for wound in wounds))

    @property
    def terminal_allows_consciousness(self):
        return all(wound.facts.conscious for wound in self.terminal_wounds)

    @property
    def terminal_allows_voluntary_actions(self):
        return all(wound.facts.voluntary_actions_allowed for wound in self.terminal_wounds)

    @property
    def terminal_allows_voluntary_movement(self):
        return all(wound.facts.voluntary_movement_allowed for wound in self.terminal_wounds)


def append_morr_mortality(ledger:MorrMortalityLedger,entry)->MorrMortalityLedger:
    if type(ledger) is not MorrMortalityLedger or replace(ledger)!=ledger:
        raise TypeError('Morr mortality update requires its actual complete preceding ledger')
    return replace(ledger,entries=(*ledger.entries,entry))
