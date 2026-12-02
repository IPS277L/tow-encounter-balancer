"""Howl of the Wolf's real independent NPC source, PG140 / GM1.1 VII136.

The native insertion owner must add the creature to actor queries and its real
queue position after the summoner from the following round (accepted C33).
Creation grants no turn, action or Fate and does not pretend this is a mount.
"""
from __future__ import annotations

from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.attack_models import ResilienceProfile
from towr.domain.condition_models import Condition,ConditionApplicationRequest,ConditionApplicationResult
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource,validate_paid_prayer_effect_source,paid_prayer_slot_key
from towr.domain.faith_prayer_test_models import _same
from towr.domain.injury_models import ProfileInjuryState,ProfileNpcType,ProfileWoundRequest,ProfileWoundResult,validate_profile_wound_result_provenance
from towr.domain.movement_models import MovementSpeed
from towr.domain.npc_roster_models import NpcDefinition,NpcParticipantState,NpcParticipantSnapshot
from towr.domain.pc_npc_catalog import PcBookNpcProfile,get_pc_book_npc_entry
from towr.domain.spatial_models import SpatialEntityPlacement
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatRoundState
from towr.domain.wound_expiry_models import _readmit_children
from towr.rules.condition_effect_resolution import resolve_condition_application

if TYPE_CHECKING:
    from towr.domain.pc_reinforcement_models import PcReinforcementSource


WHITE_WOLF_SOURCE='BOOK-GM-GUIDE:1.1:p136:white_wolf'


@dataclass(frozen=True,slots=True)
class WhiteWolfProfile:
    weapon_skill:int=3
    ballistic_skill:int=0
    strength:int=5
    toughness:int=5
    initiative:int=4
    agility:int=4
    reason:int=2
    fellowship:int=1

    def __post_init__(self):
        values=(self.weapon_skill,self.ballistic_skill,self.strength,self.toughness,
            self.initiative,self.agility,self.reason,self.fellowship)
        if any(type(value) is not int for value in values) or values!=(3,0,5,5,4,4,2,1):
            raise ValueError('Howl uses the full actual GM136 White Wolf profile, not authored replacement statistics')

    @property
    def speed(self):return MovementSpeed.FAST
    @property
    def default_skill(self):return 1

    def skill_rating(self,skill):
        if type(skill) is not Skill:raise TypeError('White Wolf Skill requires its exact typed source')
        return {Skill.MELEE:4,Skill.BRAWN:3,Skill.ENDURANCE:3,Skill.AWARENESS:4,
            Skill.ATHLETICS:4,Skill.STEALTH:3,Skill.WILLPOWER:4}.get(skill,self.default_skill)

    def characteristic_for_skill(self,skill):
        if type(skill) is not Skill:raise TypeError('White Wolf Characteristic requires its actual typed Skill')
        return {Skill.MELEE:self.weapon_skill,Skill.DEFENCE:self.weapon_skill,
            Skill.SHOOTING:self.ballistic_skill,Skill.THROWING:self.ballistic_skill,
            Skill.BRAWN:self.strength,Skill.TOIL:self.strength,Skill.SURVIVAL:self.toughness,Skill.ENDURANCE:self.toughness,
            Skill.AWARENESS:self.initiative,Skill.DEXTERITY:self.initiative,
            Skill.ATHLETICS:self.agility,Skill.STEALTH:self.agility,
            Skill.WILLPOWER:self.reason,Skill.RECALL:self.reason,
            Skill.LEADERSHIP:self.fellowship,Skill.CHARM:self.fellowship}[skill]


@dataclass(frozen=True,slots=True)
class WhiteWolfAbilities:
    """Complete printed ability sources for the native attack/Charge owners."""
    jaws_attack_id:str='clamping_jaws'
    claws_attack_id:str='rending_claws'
    jaws_no_give_ground_rule_id:str=WHITE_WOLF_SOURCE+':clamping-jaws-no-give-ground'
    pin_and_tear_rule_id:str=WHITE_WOLF_SOURCE+':pin-and-tear'
    fearsome_rule_id:str=WHITE_WOLF_SOURCE+':fearsome'

    def __post_init__(self):
        if (self.jaws_attack_id,self.claws_attack_id,self.jaws_no_give_ground_rule_id,
                self.pin_and_tear_rule_id,self.fearsome_rule_id)!=('clamping_jaws','rending_claws',
                WHITE_WOLF_SOURCE+':clamping-jaws-no-give-ground',WHITE_WOLF_SOURCE+':pin-and-tear',WHITE_WOLF_SOURCE+':fearsome'):
            raise ValueError('White Wolf retains both actual attacks and its complete printed ability sources')


def white_wolf_definition():
    jaws=get_pc_book_npc_entry(PcBookNpcProfile.WHITE_WOLF_CLAMPING_JAWS).definition
    claws=get_pc_book_npc_entry(PcBookNpcProfile.WHITE_WOLF_RENDING_CLAWS).definition
    return NpcDefinition('faith:white-wolf',WHITE_WOLF_SOURCE,jaws.injury_policy,2,ResilienceProfile(5),
        (jaws.attacks[0],claws.attacks[0]),jaws.protection)


@dataclass(frozen=True,slots=True)
class SummonedNpcSource:
    prayer:PaidPrayerEffectSource
    actor_id:str=field(init=False)
    summoner_id:str=field(init=False)
    definition:NpcDefinition=field(init=False)
    profile:WhiteWolfProfile=field(init=False)
    abilities:WhiteWolfAbilities=field(init=False)
    initial_snapshot:NpcParticipantSnapshot=field(init=False)
    initial_placement:SpatialEntityPlacement=field(init=False)
    first_turn_round:int=field(init=False)

    def __post_init__(self):
        validate_paid_prayer_effect_source(self.prayer)
        activation=self.prayer.activation
        owner=activation.actor_id
        if activation.prayer_id is not PrayerId.HOWL_OF_THE_WOLF or not self.prayer.active or activation.target_ids!=(owner,):
            raise ValueError('Howl summons from its actually paid currently effective owner-anchored Prayer')
        actor=activation.instance_id+':white-wolf'
        field=self.prayer.activation_battlefield
        if actor in {row.entity_id for row in field.spatial.placements}|{row.entity_id for row in self.prayer.payment.round_state.participants}:
            raise ValueError('a summoned creature cannot replace an existing physical actor')
        definition=white_wolf_definition()
        side=self.prayer.payment.round_state.participant_for(owner).side
        placement=field.spatial.placement_for(owner)
        snapshot=NpcParticipantSnapshot(definition,NpcParticipantState(actor,definition.id,side,
            ProfileInjuryState(0,2),tuple(attack.id for attack in definition.attacks),definition.resilience,False,False))
        for name,value in (('actor_id',actor),('summoner_id',owner),('definition',definition),('profile',WhiteWolfProfile()),
                ('abilities',WhiteWolfAbilities()),('initial_snapshot',snapshot),
                ('initial_placement',SpatialEntityPlacement(actor,placement.side_id,placement.zone_id)),
                ('first_turn_round',activation.activation_round+1)):
            object.__setattr__(self,name,value)

    @property
    def initial_battlefield(self):
        field=self.prayer.activation_battlefield
        return replace(field,spatial=replace(field.spatial,placements=(*field.spatial.placements,self.initial_placement)),
            close_pairs=(*field.close_pairs,(self.summoner_id,self.actor_id)))

    @property
    def battle_id(self):return self.prayer.activation.battle_id


def validate_white_wolf_combat_source(source:SummonedNpcSource|PcReinforcementSource)->None:
    """The same GM136 component, with its actual Prayer or Miracle owner."""
    if type(source) is SummonedNpcSource:
        if not _same(source,replace(source)):
            raise ValueError('White Wolf combat changed its complete actual Prayer source')
        return
    from towr.domain.pc_reinforcement_models import PcReinforcementSource
    from towr.domain.faith_creature_source_models import FullCreatureSource
    if type(source) is not PcReinforcementSource:
        raise TypeError('White Wolf combat requires its exact actual Prayer or Miracle source')
    if (not _same(source,replace(source)) or not _same(source.proof,replace(source.proof))
            or type(source.npc) is not FullCreatureSource or type(source.abilities) is not WhiteWolfAbilities
            or not _same(source.npc,replace(source.npc))):
        raise ValueError('White Wolf combat needs its complete canonical arrived GM136 creature source')


def white_wolf_wound_application(source:SummonedNpcSource|PcReinforcementSource,
        request:ProfileWoundRequest,result:ProfileWoundResult)->ConditionApplicationResult|None:
    """A real own W0→W1 applies Drained, without a new Wound or body source."""
    validate_white_wolf_combat_source(source)
    if (type(request) is not ProfileWoundRequest or request.npc_type is not ProfileNpcType.BRUTE
            or request.target_id!=source.actor_id or request.state.wound_limit!=2):
        raise ValueError('White Wolf Wound requires its actual own Brute source')
    _readmit_children(request)
    validate_profile_wound_result_provenance(request,result)
    if request.state.wounds==0 and result.state.wounds==1 and not result.state.defeated:
        return resolve_condition_application(ConditionApplicationRequest(request.id+':white-wolf-w1-drained',
            result.state.conditions,Condition.DRAINED,WHITE_WOLF_SOURCE+':wound1-drained'))
    return None


@dataclass(frozen=True,slots=True)
class SummonedNpcBattleEnd:
    battle_id:str
    source_result_id:str
    clock:CombatRoundState

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.battle_id,self.source_result_id)):
            raise TypeError('summon disappearance retains an actual terminal battle source')
        if type(self.clock) is not CombatRoundState or not _same(self.clock,replace(self.clock)):
            raise TypeError('summon disappearance retains the actual terminal combat clock')


@dataclass(frozen=True,slots=True)
class SummonedNpcState:
    source:SummonedNpcSource
    snapshot:NpcParticipantSnapshot
    placement:SpatialEntityPlacement
    battle_end:SummonedNpcBattleEnd|None=None

    def __post_init__(self):
        if type(self.source) is not SummonedNpcSource or not _same(self.source,replace(self.source)):
            raise TypeError('a summoned creature retains its actual complete Prayer source')
        if type(self.snapshot) is not NpcParticipantSnapshot or not _same(self.snapshot,replace(self.snapshot)):
            raise TypeError('a summoned creature retains its actual independent NPC body')
        _readmit_children(self.snapshot)
        original=self.source.initial_snapshot
        if (self.snapshot.definition!=original.definition or self.snapshot.state.actor_id!=self.source.actor_id
                or self.snapshot.state.side is not original.state.side
                or self.snapshot.state.current_resilience.toughness!=original.state.current_resilience.toughness
                or self.snapshot.state.wields_weapon or self.snapshot.state.holds_shield
                or self.snapshot.state.available_attack_ids!=original.state.available_attack_ids
                or self.snapshot.state.weapon_inventory is not None
                or self.snapshot.state.tool_inventory!=original.state.tool_inventory):
            raise ValueError('a summoned White Wolf cannot change its identity, actual side, profile or two natural attacks')
        if type(self.placement) is not SpatialEntityPlacement or not _same(self.placement,replace(self.placement)):
            raise TypeError('a summoned creature retains its actual physical placement')
        if (self.placement.entity_id!=self.source.actor_id or self.placement.side_id!=self.source.initial_placement.side_id
                or not self.source.prayer.activation_battlefield.spatial.graph.contains(self.placement.zone_id)):
            raise ValueError('a summoned creature cannot change its actor/side or leave the actual scene graph')
        if self.battle_end is not None:
            if type(self.battle_end) is not SummonedNpcBattleEnd or not _same(self.battle_end,replace(self.battle_end)):
                raise TypeError('a summon expires only through its actual terminal battle proof')
            if (self.battle_end.battle_id!=self.source.prayer.activation.battle_id
                    or self.battle_end.clock.round_number<self.source.prayer.activation.activation_round):
                raise ValueError('a summon cannot disappear at another battle or before its invocation')

    @property
    def vanished(self):return self.battle_end is not None


def initial_summoned_npc_state(source:SummonedNpcSource)->SummonedNpcState:
    return SummonedNpcState(source,source.initial_snapshot,source.initial_placement)


@dataclass(frozen=True,slots=True)
class SummonedNpcWound:
    before:SummonedNpcState
    request:ProfileWoundRequest
    result:ProfileWoundResult
    drained_application:ConditionApplicationResult|None=field(init=False)
    after:SummonedNpcState=field(init=False)

    def __post_init__(self):
        if type(self.before) is not SummonedNpcState or not _same(self.before,replace(self.before)) or self.before.vanished:
            raise ValueError('a summon Wound retains its actual present NPC body')
        if (type(self.request) is not ProfileWoundRequest or self.request.npc_type is not ProfileNpcType.BRUTE
                or self.request.target_id!=self.before.source.actor_id or self.request.state!=self.before.snapshot.state.injury):
            raise ValueError('a summoned White Wolf Wound requires its actual own Brute body')
        injury=self.result.state
        application=white_wolf_wound_application(self.before.source,self.request,self.result)
        if application is not None:
            injury=replace(injury,conditions=application.state)
        snapshot=replace(self.before.snapshot,state=replace(self.before.snapshot.state,injury=injury))
        object.__setattr__(self,'drained_application',application)
        object.__setattr__(self,'after',replace(self.before,snapshot=snapshot))


@dataclass(frozen=True,slots=True)
class SummonedNpcHistory:
    sources:tuple[SummonedNpcSource,...]=()

    def __post_init__(self):
        if type(self.sources) is not tuple:raise TypeError('summons retain an actual immutable source bank')
        slots=set();ids=set()
        for source in self.sources:
            if type(source) is not SummonedNpcSource or not _same(source,replace(source)):
                raise TypeError('summons retain complete canonical actual Prayer sources')
            slot=paid_prayer_slot_key(source.prayer)
            if slot in slots or source.actor_id in ids:raise ValueError('one actual paid Howl cannot recur as an aliased or duplicate creature')
            slots.add(slot);ids.add(source.actor_id)
