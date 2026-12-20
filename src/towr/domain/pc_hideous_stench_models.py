"""Hideous Stench reacts to the actual roll-time geometry, PG1.4 VIII159."""
from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
from towr.domain.resolution_models import GiveGroundRequest


STENCH_RULE_ID = 'RULE-MISCAST-TABLE:hideous_stench'


def stench_retreat(state, task):
    from towr.domain.injury_models import CharacterInjuryState
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_character_body, pc_actor_injury
    from towr.domain.pc_give_ground_models import pc_give_ground_context
    from towr.domain.pc_terminal_body_models import terminal_body_allows_movement

    actor = task.target_id
    if actor not in pc_active_actor_ids(state):
        return None
    if (type(pc_actor_injury(state,actor)) is CharacterInjuryState
            and not terminal_body_allows_movement(pc_actor_character_body(state,actor))):
        return None
    route = pc_give_ground_context(state,actor,None,allow_friendly_source=True,
        away_from_zone_id=task.stench_origin_zone_id)
    if route.can_leave:
        return GiveGroundRequest(task.id,rule_id=STENCH_RULE_ID)
    return None


def stench_next_test_penalty(task):
    from towr.domain.pc_magic_models import PcMagicModifier

    return PcMagicModifier(task.id+':next-test',task.target_id,PcMagicTaskKind.NEXT_TEST_PENALTY)
