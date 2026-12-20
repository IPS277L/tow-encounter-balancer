"""Confirmed social expectations and introductions for existing social actions."""
from dataclasses import dataclass, replace
from enum import Enum

from towr.domain.condition_models import Condition
from towr.domain.pc_social_identity_models import (
    QUICK_CHANGE_RULE_ID, SECRET_BLOODLINE_RULE_ID, known_bloodline, successful_quick_change,
)
from towr.domain.talent_catalog import TalentId, TalentOrigin, TalentStatusTier
from towr.domain.test_models import DiceModifier, Skill

STATUS_RULE_ID = 'RULE-SOCIAL-004:status-expectations'
LONGBEARD_SOCIAL_RULE_ID = 'RULE-TALENT-002:longbeard-expectations'
VOUCH_RULE_ID = 'RULE-TALENT-002:vouch-for-them'


class ExpectationResponse(str, Enum):
    CONFORMS = 'conforms'
    DEFIES = 'defies'
    NEUTRAL = 'neutral'


@dataclass(frozen=True, slots=True)
class PcSocialEncounter:
    meeting_id: str
    actor_id: str
    npc_id: str
    opportunity_id: str
    round_number: int
    status: TalentStatusTier | None = None
    status_response: ExpectationResponse | None = None
    longbeard_response: ExpectationResponse | None = None
    voucher_id: str | None = None
    disgrace_confirmed: bool = False
    revealed_bloodline_id: str | None = None
    bloodline_response: ExpectationResponse | None = None
    quick_change_id: str | None = None
    knows_actor_well: bool | None = None

    def __post_init__(self):
        ids = (self.meeting_id,self.actor_id,self.npc_id,self.opportunity_id)
        ids = (*ids,*(value for value in (self.voucher_id,self.revealed_bloodline_id,self.quick_change_id)
            if value is not None))
        if any(type(value) is not str or not value.strip() for value in ids):
            raise TypeError('social encounter IDs must be nonempty strings')
        if self.actor_id == self.npc_id or self.voucher_id in (self.actor_id,self.npc_id):
            raise ValueError('social encounters need distinct speaker, listener and voucher')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('social encounter needs an actual positive round')
        if (self.status is None) != (self.status_response is None):
            raise ValueError('a Status judgment needs the tier it applies to')
        if self.status is not None and type(self.status) is not TalentStatusTier:
            raise TypeError('social expectations need a typed Status tier')
        if any(value is not None and type(value) is not ExpectationResponse
                for value in (self.status_response,self.longbeard_response,self.bloodline_response)):
            raise TypeError('social expectations need a typed GM judgment')
        if self.bloodline_response is not None and self.revealed_bloodline_id is None:
            raise ValueError('bloodline expectations require an actual revealed bloodline')
        if ((self.quick_change_id is None) != (self.knows_actor_well is None)
                or self.knows_actor_well is not None and type(self.knows_actor_well) is not bool):
            raise ValueError('Quick Change requires a confirmed preparation and listener familiarity')
        if type(self.disgrace_confirmed) is not bool:
            raise TypeError('disgrace requires an explicit GM fact')
        if (all(value is None for value in (self.status,self.longbeard_response,self.voucher_id,
                self.revealed_bloodline_id,self.quick_change_id)) and not self.disgrace_confirmed):
            raise ValueError('social encounter needs an actual expectation, introduction or disgrace')


def validate_social_encounters(encounters):
    if type(encounters) is not tuple or any(type(row) is not PcSocialEncounter for row in encounters):
        raise TypeError('social encounters require exact immutable scene facts')
    opportunities = set()
    vouchers = {}
    familiarity = {}
    for row in encounters:
        replace(row)
        meeting = (row.meeting_id,row.actor_id,row.npc_id)
        key = (row.round_number,row.actor_id,row.npc_id,row.opportunity_id)
        if key in opportunities:
            raise ValueError('one social judgment per actor, listener and opportunity')
        opportunities.add(key)
        if vouchers.setdefault(meeting,row.voucher_id) != row.voucher_id:
            raise ValueError('one confirmed voucher per actor, listener and meeting')
        if row.quick_change_id is not None:
            witness = (*meeting,row.quick_change_id)
            if familiarity.setdefault(witness,row.knows_actor_well) != row.knows_actor_well:
                raise ValueError('one familiarity judgment per listener and disguise in a meeting')


def validate_social_actors(scene, pc_ids, allied_ids, enemy_ids, max_rounds):
    if scene is None:
        return
    npcs = set(allied_ids) | set(enemy_ids)
    parties = (set(pc_ids) | set(allied_ids),set(enemy_ids))
    if any(not any(row.actor_id in side for side in parties) for row in scene.quick_changes):
        raise ValueError('Quick Change requires an actual initial participant')
    for row in scene.social_encounters:
        if row.npc_id not in npcs or not any(row.actor_id in side for side in parties) or row.round_number > max_rounds:
            raise ValueError('social encounter requires actual actors, an NPC listener and a legal round')
        if row.voucher_id is not None and not any({row.actor_id,row.voucher_id} <= side for side in parties):
            raise ValueError('the voucher must be an actual ally of the presented actor')


@dataclass(frozen=True, slots=True)
class PcSocialStanding:
    encounter: PcSocialEncounter
    effective_status: TalentStatusTier | None
    voucher_id: str | None
    modifier: DiceModifier | None
    revealed_bloodline_id: str | None = None
    disguise_id: str | None = None
    glamour_status: TalentStatusTier | None = None

    @property
    def applied_rule_ids(self):
        voucher = () if self.voucher_id is None else (VOUCH_RULE_ID,)
        disguise = () if self.disguise_id is None else (QUICK_CHANGE_RULE_ID,)
        bloodline = () if self.revealed_bloodline_id is None else (SECRET_BLOODLINE_RULE_ID,)
        modifier = () if self.modifier is None else (self.modifier.rule_id,)
        from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition
        glamour = () if self.glamour_status is None else (pc_spell_definition(PcSpellId.GLAMOUR).rule_id,)
        return tuple(dict.fromkeys((*voucher,*disguise,*bloodline,*glamour,*modifier)))

    @property
    def disgraced_ids(self):
        if not self.encounter.disgrace_confirmed:
            return ()
        actor = self.encounter.actor_id
        return (actor,) if self.voucher_id is None else (actor,self.voucher_id)


def pc_social_standing(state, actor, npc, opportunity_id, skill):
    scene = state.source.battlefield
    if scene is None or not scene.social_encounters or skill not in (Skill.CHARM,Skill.LEADERSHIP):
        return None
    round_number = state.round_state.round_number
    encounter = next((row for row in scene.social_encounters if
        (row.actor_id,row.npc_id,row.opportunity_id,row.round_number) == (actor,npc,opportunity_id,round_number)),None)
    if encounter is None:
        return None
    from towr.domain.pc_scrutiny_models import _owner
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.talent_actor_models import actor_has_talent
    _, actor_facts = _owner(state,actor)
    _, listener_facts = _owner(state,npc)
    status = getattr(actor_facts,'status',None)
    from towr.domain.pc_social_illusion_models import glamour_apparent_status
    glamour = glamour_apparent_status(state,actor,npc,opportunity_id,status)
    disguise = (successful_quick_change(state,actor,encounter.quick_change_id)
        if glamour is None and encounter.knows_actor_well is False else None)
    if glamour is not None:
        status = glamour
    elif disguise is not None:
        status = disguise.request.preparation.apparent_status
    voucher = encounter.voucher_id
    if voucher is not None and actor_has_talent(state,voucher,TalentId.VOUCH_FOR_THEM):
        _, voucher_facts = _owner(state,voucher)
        status = getattr(voucher_facts,'status',None)
        if status is None:
            raise ValueError('a confirmed voucher needs its actual Status')
    else:
        voucher = None
    modifier = None
    bloodline = encounter.revealed_bloodline_id
    if bloodline is not None and not known_bloodline(state,actor,bloodline):
        bloodline = None
    if bloodline is not None and encounter.bloodline_response is not None:
        verdict, rule = encounter.bloodline_response,SECRET_BLOODLINE_RULE_ID
    elif (encounter.longbeard_response is not None and getattr(listener_facts,'origin',None) is TalentOrigin.DWARF
            and actor_has_talent(state,actor,TalentId.LONGBEARD)):
        verdict, rule = encounter.longbeard_response,LONGBEARD_SOCIAL_RULE_ID
    else:
        verdict = encounter.status_response if status is encounter.status else None
        rule = STATUS_RULE_ID
    if verdict is ExpectationResponse.DEFIES:
        modifier = DiceModifier(rule,-1)
    elif verdict is ExpectationResponse.CONFORMS and not pc_actor_injury(state,actor).conditions.has(Condition.DRAINED):
        modifier = DiceModifier(rule,1)
    return PcSocialStanding(encounter,status,voucher,modifier,bloodline,
        None if disguise is None else disguise.request.preparation.id,glamour)


def social_expectation_test(test, standing):
    if standing is None or standing.modifier is None:
        return test
    return replace(test,dice_modifiers=(*test.dice_modifiers,standing.modifier))


def pc_social_disgrace(state, npc_id):
    """The actual relationships affected before this point in the battle journal."""
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    disgraced = []
    for event in state.history:
        standing = getattr(pc_melee_proof_event(event),'social_standing',None)
        if type(standing) is PcSocialStanding and standing.encounter.npc_id == npc_id:
            disgraced.extend(standing.disgraced_ids)
    return tuple(dict.fromkeys(disgraced))
