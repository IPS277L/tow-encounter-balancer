"""First-round priority and actual surprise in the native combat clock."""
from towr.domain.condition_models import ConditionState, Condition
from towr.domain.talent_catalog import TalentId
from towr.domain.talent_actor_models import actor_has_talent, npc_definition_acquired_talents
from towr.domain.talent_models import has_talent
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatRoundState, CombatSide, CombatTurnParticipant

LIGHTNING_REFLEXES_RULE_ID = 'RULE-TALENT-002:lightning-reflexes'


def initial_pc_combat_round(source, participants: tuple[CombatTurnParticipant, ...]) -> CombatRoundState:
    first = source.battlefield.ambushing_side if source.battlefield else None
    first = first or CombatSide.PLAYERS_AND_ALLIES
    side_order = (first, next(side for side in CombatSide if side is not first))
    talents = {row.actor_id: row.talents for row in source.party}
    talents.update((row.state.actor_id, npc_definition_acquired_talents(row.definition))
        for row in source.npc_sources)
    priority = tuple(row.entity_id for row in participants
        if has_talent(talents[row.entity_id], TalentId.LIGHTNING_REFLEXES))
    return CombatRoundState(1, participants, side_order, opening_priority_entity_ids=priority)


def pc_ambush_blocks_opposition(state, defender: str) -> bool:
    spec = state.source.battlefield
    if spec is None or spec.ambushing_side is None or state.round_state.round_number != 1:
        return False
    from towr.domain.pc_actor_models import pc_actor_side
    return pc_actor_side(state, defender) is not spec.ambushing_side


def pc_reflex_athletics(state, defender: str, conditions: ConditionState) -> bool:
    return (not conditions.has(Condition.DEFENCELESS)
        and actor_has_talent(state, defender, TalentId.LIGHTNING_REFLEXES))


def pc_attack_surprises(state, attacker: str, defender: str) -> bool:
    if pc_ambush_blocks_opposition(state, defender):
        return True
    from towr.domain.pc_short_size_hiding import hidden_from_short_size
    return hidden_from_short_size(state, attacker, defender)


def pc_protection_aware(state, attacker: str, defender: str, skill: Skill | None) -> bool:
    from towr.domain.pc_actor_models import pc_actor_injury
    if not pc_attack_surprises(state, attacker, defender):
        return True
    return skill is Skill.ATHLETICS and pc_reflex_athletics(state, defender, pc_actor_injury(state, defender).conditions)
