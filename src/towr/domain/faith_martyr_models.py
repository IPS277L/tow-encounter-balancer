"""PG1.4 VII149, accepted C34B: route one future Wounds Table roll.

The native owner supplies the actual activation-ordered effective Prayer bank
and each recipient's own fully prepared roll source. This module neither rolls
dice nor copies the original victim's injury, Hardy, Fate or pool to another
actor. A profile recipient takes one own-type Wound under accepted C35;
the transfer chain then ends, without inventing a Wounds Table roll.
"""
from dataclasses import dataclass,replace

from towr.domain.condition_models import ConditionState
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_models import PrayerInstance,_instances
from towr.domain.injury_models import (
    CharacterInjuryState,CharacterWoundRequest,CharacterWoundType,
    ProfileWoundRequest,ProfileInjuryState,ProfileNpcType,
    WoundRecord,WoundDiceModifier,WoundNegationOption,
    WoundConditionEffect,WoundRestrictionEffect,
)
from towr.domain.wound_lifecycle_models import (
    CHARACTER_WOUND_LIFECYCLE_RULE_ID,CharacterWoundLifecycleRollRequest,
)


MARTYR_TRANSFER_RULE_ID='RULE-FAITH-003:martyr-transfer'


def _id(value,label):
    if type(value) is not str or not value.strip():
        raise TypeError(label+' requires an exact nonempty identifier')


def _roll(value):
    if type(value) is not CharacterWoundLifecycleRollRequest:
        raise TypeError('Martyr requires an actual future Character Wounds Table roll, not a profile or fixed Wound')
    if value.rule_id!=CHARACTER_WOUND_LIFECYCLE_RULE_ID:
        raise ValueError('Martyr cannot borrow a foreign Wound lifecycle rule')
    if type(value.wound) is not CharacterWoundRequest or type(value.wound.subject_type) is not CharacterWoundType:
        raise TypeError('Martyr retains the recipient\'s exact Character Wound preparation')
    wound=value.wound
    if wound.fixed_entry is not None:
        raise ValueError('Martyr does not invent a table roll for a fixed Wound selection')
    if type(wound.state) is not CharacterInjuryState:
        raise TypeError('Martyr recipient requires its actual Character injury state')
    body=wound.state
    if type(body.conditions) is not ConditionState or type(body.conditions.conditions) is not frozenset:
        raise TypeError('Martyr recipient retains its exact immutable Conditions')
    if type(body.wounds) is not tuple or any(type(row) is not WoundRecord for row in body.wounds):
        raise TypeError('Martyr recipient retains its actual immutable Wound records')
    if type(body.active_wound_effects) is not tuple or any(type(row) not in (
            WoundConditionEffect,WoundRestrictionEffect) for row in body.active_wound_effects):
        raise TypeError('Martyr recipient retains its exact immutable Wound effects')
    for rows,cls in ((wound.dice_modifiers,WoundDiceModifier),(wound.negation_options,WoundNegationOption)):
        if type(rows) is not tuple or any(type(row) is not cls for row in rows):
            raise TypeError('Martyr recipient retains its own typed immutable Wound modifiers and negations')
        for row in rows:replace(row)
    for row in (*body.wounds,*body.active_wound_effects):replace(row)
    replace(body.conditions)
    if replace(body)!=body or replace(wound)!=wound or replace(value)!=value:
        raise ValueError('Martyr recipient preparation differs from its canonical source')


@dataclass(frozen=True,slots=True)
class MartyrProfileRecipient:
    target_id:str
    wound:ProfileWoundRequest

    def __post_init__(self):
        _id(self.target_id,'Martyr profile recipient')
        if type(self.wound) is not ProfileWoundRequest or type(self.wound.npc_type) is not ProfileNpcType:
            raise TypeError('Martyr profile recipient retains its exact own NPC Wound type')
        if type(self.wound.state) is not ProfileInjuryState:
            raise TypeError('Martyr profile recipient retains its actual profile injury state')
        body=self.wound.state
        if type(body.conditions) is not ConditionState or type(body.conditions.conditions) is not frozenset:
            raise TypeError('Martyr profile recipient retains exact immutable Conditions')
        replace(body.conditions)
        if type(self.wound.base_wounds) is not int or self.wound.base_wounds!=1:
            raise ValueError('Martyr transfers exactly one Wound to a profile recipient')
        if type(self.wound.additional_wounds) is not tuple or self.wound.additional_wounds:
            raise ValueError('Martyr does not invent another Attack\'s additional profile Wounds')
        if self.wound.decapitation_cause is not None:
            raise ValueError('Martyr does not invent a Decapitation source')
        if type(self.wound.negation_options) is not tuple or any(
                type(option) is not WoundNegationOption for option in self.wound.negation_options):
            raise TypeError('Martyr retains the profile recipient\'s exact own Wound negations')
        for option in self.wound.negation_options:
            replace(option)
            if option.rule_id.startswith('RULE-FATE-'):
                raise ValueError('a profile Martyr recipient cannot receive PC Fate')
        if replace(body)!=body or replace(self.wound)!=self.wound:
            raise ValueError('Martyr profile preparation differs from its canonical source')


def _preparation(value):
    if type(value) is MartyrProfileRecipient:
        if replace(value)!=value:raise ValueError('Martyr profile recipient changed its actual source')
    else:
        _roll(value)


def _unavailable(value):
    return value.wound.state.defeated if type(value) is MartyrProfileRecipient else value.wound.state.dead


@dataclass(frozen=True,slots=True)
class MartyrTransferRequest:
    id:str
    battle_id:str
    original:CharacterWoundLifecycleRollRequest
    prayers:tuple[PrayerInstance,...]
    recipient_rolls:tuple[CharacterWoundLifecycleRollRequest|MartyrProfileRecipient,...]

    def __post_init__(self):
        _id(self.id,'Martyr transfer')
        _id(self.battle_id,'Martyr battle')
        _roll(self.original)
        if self.original.wound.state.dead:
            raise ValueError('Martyr cannot route a Wound inflicted on an already dead original victim')
        _instances(self.prayers)
        if any(prayer.battle_id!=self.battle_id for prayer in self.prayers):
            raise ValueError('Martyr cannot use Prayers from another battle')
        rounds=tuple(prayer.activation_round for prayer in self.prayers)
        if rounds!=tuple(sorted(rounds)):
            raise ValueError('Martyr bank must retain the native activation order')
        if type(self.recipient_rolls) is not tuple:
            raise TypeError('Martyr requires its immutable actual recipient preparation bank')
        actors=set();roll_ids=set();wound_ids=set()
        for roll in self.recipient_rolls:
            _preparation(roll)
            if (roll.target_id in actors or roll.wound.id in wound_ids
                    or type(roll) is CharacterWoundLifecycleRollRequest and roll.id in roll_ids):
                raise ValueError('Martyr recipient preparations cannot duplicate actors or alias roll sources')
            actors.add(roll.target_id);wound_ids.add(roll.wound.id)
            if type(roll) is CharacterWoundLifecycleRollRequest:roll_ids.add(roll.id)
        original=next((roll for roll in self.recipient_rolls if roll.target_id==self.original.target_id),None)
        if original!=self.original:
            raise ValueError('Martyr requires the actual original victim\'s unchanged prepared roll')


@dataclass(frozen=True,slots=True)
class MartyrTransferHop:
    prayer:PrayerInstance
    previous_target_id:str
    target_id:str

    def __post_init__(self):
        _id(self.previous_target_id,'Martyr previous target')
        _id(self.target_id,'Martyr recipient')
        if type(self.prayer) is not PrayerInstance:
            raise TypeError('Martyr hop requires its complete active Prayer source')
        replace(self.prayer)
        if self.prayer.prayer_id is not PrayerId.MARTYR:
            raise ValueError('another Prayer cannot transfer a Wounds Table roll')
        if self.prayer.target_ids!=(self.previous_target_id,) or self.prayer.actor_id!=self.target_id:
            raise ValueError('Martyr hop changed its actual protected target or praying recipient')


def _route(request):
    bank={roll.target_id:roll for roll in request.recipient_rolls}
    target=request.original.target_id
    used=set();hops=[]
    while True:
        if type(bank[target]) is MartyrProfileRecipient:
            return tuple(hops),target,bank[target]
        selected=None
        for prayer in request.prayers:
            if (prayer.prayer_id is not PrayerId.MARTYR or prayer.instance_id in used
                    or prayer.target_ids!=(target,)):
                continue
            recipient=bank.get(prayer.actor_id)
            if recipient is None:
                raise ValueError('active Martyr recipient lacks its actual own-type Wound preparation')
            if _unavailable(recipient):
                continue
            selected=prayer
            break
        if selected is None:
            return tuple(hops),target,bank[target]
        hops.append(MartyrTransferHop(selected,target,selected.actor_id))
        used.add(selected.instance_id)
        target=selected.actor_id


@dataclass(frozen=True,slots=True)
class MartyrTransferResult:
    source_request:MartyrTransferRequest
    hops:tuple[MartyrTransferHop,...]
    target_id:str
    preparation:CharacterWoundLifecycleRollRequest|MartyrProfileRecipient

    def __post_init__(self):
        if type(self.source_request) is not MartyrTransferRequest:
            raise TypeError('Martyr result retains the complete actual transfer request')
        if replace(self.source_request)!=self.source_request:
            raise ValueError('Martyr request changed its canonical sources')
        if type(self.hops) is not tuple or any(type(hop) is not MartyrTransferHop for hop in self.hops):
            raise TypeError('Martyr result retains the exact immutable transfer sequence')
        for hop in self.hops:replace(hop)
        _id(self.target_id,'Martyr result target')
        _preparation(self.preparation)
        expected_hops,expected_target,expected_roll=_route(self.source_request)
        if self.hops!=expected_hops or self.target_id!=expected_target or self.preparation!=expected_roll:
            raise ValueError('Martyr result changed the deterministic route or recipient\'s own preparation')

    @property
    def original_roll(self):return self.source_request.original

    @property
    def original_cause_id(self):return self.source_request.original.id


def route_martyr_wound(request:MartyrTransferRequest)->MartyrTransferResult:
    """Resolve no dice, preserving one original cause and own-type obligation.

    IDs are never sorted to invent turn order. The native owner must prove the
    given bank against the activation journal and filter observance/lifetime.
    Known dead/defeated recipients are unavailable. A selected profile receives
    one profile Wound and ends the chain; missing preparation is an explicit
    source error, never a silently discarded obligation.
    """
    if type(request) is not MartyrTransferRequest:
        raise TypeError('Martyr routing requires its actual typed request')
    if replace(request)!=request:
        raise ValueError('Martyr request changed its actual source bank')
    hops,target,roll=_route(request)
    return MartyrTransferResult(request,hops,target,roll)
