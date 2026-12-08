"""PG1.4 III77: eligibility after a real completed Give Ground.

Eligibility is a pure source view; the separate permission retains its actual
combat clock. The native owner binds body, Close enemies and once/round facts
to the genuine frame and records commitment. These models execute no movement.
"""
from dataclasses import dataclass, field, replace

from towr.domain.condition_models import Condition, ConditionState
from towr.domain.resolution_models import GiveGroundResolutionRequest, GiveGroundResolutionResult
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent, TalentOwnerFacts, validate_acquired_talents
from towr.domain.turn_models import CombatSide,CombatRoundState
from towr.domain.wound_expiry_models import _readmit_children


INTERCEPTOR_RULE_ID = 'RULE-TALENT-002:interceptor'


def _id(value):
    if type(value) is not str or not value.strip():
        raise TypeError('Interceptor retains exact nonempty source and actor identifiers')


@dataclass(frozen=True, slots=True)
class InterceptorEligibility:
    actor_id: str
    actor_side: CombatSide
    target_side: CombatSide
    round_number: int
    talent: AcquiredTalent
    owner_facts: TalentOwnerFacts
    actor_conditions: ConditionState
    give_ground: GiveGroundResolutionResult
    used_in_round: bool
    close_enemy_ids: tuple[str, ...] = ()
    eligible: bool = field(init=False)

    def __post_init__(self):
        _id(self.actor_id)
        if type(self.actor_side) is not CombatSide or type(self.target_side) is not CombatSide:
            raise TypeError('Interceptor retains the actual typed sides of both participants')
        if type(self.round_number) is not int or self.round_number < 1:
            raise TypeError('Interceptor retains its exact actual positive round')
        if type(self.used_in_round) is not bool:
            raise TypeError('Interceptor once/round context is an exact bool')
        for value, kind in ((self.talent, AcquiredTalent), (self.owner_facts, TalentOwnerFacts),
                (self.actor_conditions, ConditionState), (self.give_ground, GiveGroundResolutionResult)):
            if type(value) is not kind:
                raise TypeError('Interceptor requires exact acquisition, body and completed movement sources')
            _readmit_children(value)
        if self.talent.id is not TalentId.INTERCEPTOR:
            raise ValueError('another Talent cannot supply Interceptor eligibility')
        validate_acquired_talents((self.talent,), self.owner_facts)

        ground = self.give_ground
        if type(ground.source_request) is not GiveGroundResolutionRequest:
            raise ValueError('Interceptor cannot use an unbound or merely selected Give Ground')
        from towr.rules.spatial_resolution import resolve_give_ground
        if ground != resolve_give_ground(ground.source_request):
            raise ValueError('Interceptor retains the actual completed K1 Give Ground result')
        if ground.state.round_number != self.round_number:
            raise ValueError('an earlier round cannot supply the current Interceptor window')
        if self.actor_id == ground.mover_id:
            raise ValueError('an interceptor cannot be its own retreating enemy')
        actor = ground.previous_state.placement_for(self.actor_id)
        target = ground.previous_state.placement_for(ground.mover_id)
        if actor.side_id != self.actor_side.value or target.side_id != self.target_side.value:
            raise ValueError('Interceptor sides cannot overwrite the actual movement participants')

        if type(self.close_enemy_ids) is not tuple:
            raise TypeError('Interceptor retains an immutable actual Close-enemy bank')
        for enemy_id in self.close_enemy_ids:
            _id(enemy_id)
            enemy = ground.previous_state.placement_for(enemy_id)
            if enemy_id == self.actor_id or enemy.side_id == actor.side_id:
                raise ValueError('a Close-enemy witness must be another actual opposing participant')
        if len(set(self.close_enemy_ids)) != len(self.close_enemy_ids):
            raise ValueError('Interceptor cannot duplicate a Close-enemy witness')

        object.__setattr__(self, 'eligible', (
            self.actor_side is not self.target_side
            and ground.origin_zone_id != ground.destination_zone_id
            and actor.zone_id in (ground.origin_zone_id, ground.destination_zone_id)
            and not self.actor_conditions.has(Condition.STAGGERED)
            and not self.close_enemy_ids
            and not self.used_in_round
        ))

    @property
    def actor_zone_id(self):
        return self.give_ground.previous_state.placement_for(self.actor_id).zone_id

    @property
    def target_id(self):
        return self.give_ground.mover_id


def interceptor_eligible(context: InterceptorEligibility) -> bool:
    """Re-admit a copied/unpickled eligibility source without issuing a grant."""
    if type(context) is not InterceptorEligibility:
        raise TypeError('Interceptor eligibility retains its exact complete source view')
    if type(context.eligible) is not bool:
        raise TypeError('Interceptor eligibility retains its exact derived boolean')
    if replace(context) != context:
        raise ValueError('Interceptor eligibility changed its derived source result')
    return context.eligible


@dataclass(frozen=True, slots=True)
class InterceptorPermission:
    """One accepted C66 interception; the native owner authenticates commitment."""
    id: str
    eligibility: InterceptorEligibility
    source_round: CombatRoundState

    def __post_init__(self):
        from towr.domain.turn_models import CombatRoundState
        _id(self.id)
        if type(self.source_round) is not CombatRoundState:
            raise TypeError('Interceptor retains the unchanged actual combat clock')
        replace(self.source_round)
        if not interceptor_eligible(self.eligibility):
            raise ValueError('an ineligible source cannot grant an interception')
        if self.source_round.round_number != self.eligibility.round_number:
            raise ValueError('Interceptor permission cannot leave its actual round')

    @property
    def actor_id(self): return self.eligibility.actor_id
    @property
    def target_id(self): return self.eligibility.target_id
    @property
    def round_number(self): return self.eligibility.round_number
