"""Native Battlefield Musician sources and their actual next-turn lifetime.

PG1.4 III73; hearing at grant and disappearance are ADR-0141 C17 choices.
The journal is the source bank: no round-end timer or death heuristic can
silently replace the musician's next actual TurnStart.
"""
from dataclasses import dataclass, replace

from towr.rules.attack_resolution import ATTACK_TIE_RULE_ID
from towr.domain.talent_tie_models import compose_talent_tie_break
from towr.domain.test_models import OpposedSide, TieBreak
from towr.domain.pc_turn_start_models import pc_turn_start_evidence


@dataclass(frozen=True, slots=True)
class PcMusicianActionProof:
    result: object
    decline: object | None = None
    glorious: object | None = None

    def __post_init__(self):
        from towr.domain.talent_battlefield_musician_models import BattlefieldMusicianActionResult
        if type(self.result) is not BattlefieldMusicianActionResult:
            raise TypeError('music requires its exact completed Leadership action')
        replace(self.result)


@dataclass(frozen=True, slots=True)
class PcMusicianSignalProof:
    result: object

    def __post_init__(self):
        from towr.domain.talent_battlefield_musician_models import BattlefieldMusicianSignalResult
        if type(self.result) is not BattlefieldMusicianSignalResult:
            raise TypeError('music signal requires its exact own-turn receipt')
        replace(self.result)


def active_music_sources(state):
    """Return accepted paid actions not followed by their owner's actual turn.

    A recipient's subsequent movement/Deafened and a musician's death/exit do
    not end an already granted effect. Zero-success actions grant no source.
    """
    sources = []
    for proof in state.history:
        start=pc_turn_start_evidence(proof)
        if start is not None:
            actor = start.turn.actor_id
            sources = [source for source in sources if source.source_request.source.actor_id != actor]
        if type(proof) is PcMusicianActionProof and proof.result.beneficiary_ids:
            sources.append(proof.result)
    return tuple(sources)


def musician_defends_ties(state, target_id: str) -> bool:
    return any(target_id in source.beneficiary_ids for source in active_music_sources(state))


def special_attack_defender_wins_tie(state,target_id):
    from towr.domain.pc_illusion_spell_models import glittering_robe_effects
    return musician_defends_ties(state,target_id) or bool(glittering_robe_effects(state,target_id))


def pc_attack_tie_break(state, attacker_id: str, target_id: str, *, attack_skill=None,
        protection_skill=None) -> TieBreak | None:
    from towr.domain.short_size_models import AGILITY_SKILLS, STRENGTH_SKILLS, short_size_tie_preferences
    sources = tuple(source for source in active_music_sources(state) if target_id in source.beneficiary_ids)
    ordinary = TieBreak(ATTACK_TIE_RULE_ID, OpposedSide.INITIATOR)
    preferences = tuple(TieBreak('RULE-TALENT-002:battlefield-musician:'
        + str(len(source.source_request.id)) + ':' + source.source_request.id,
        OpposedSide.OPPONENT) for source in sources)
    from towr.domain.pc_illusion_spell_models import ROBE_RULE_ID, glittering_robe_effects
    if glittering_robe_effects(state,target_id):
        preferences += (TieBreak(ROBE_RULE_ID,OpposedSide.OPPONENT),)
    if protection_skill is not None and (attack_skill in STRENGTH_SKILLS
            or protection_skill in (*AGILITY_SKILLS, *STRENGTH_SKILLS)):
        from towr.domain.pc_actor_models import pc_actor_side
        from towr.domain.talent_actor_models import actor_acquired_talents
        preferences += short_size_tie_preferences(actor_acquired_talents(state, attacker_id), attack_skill,
            actor_acquired_talents(state, target_id), protection_skill,
            enemy_action=pc_actor_side(state, attacker_id) is not pc_actor_side(state, target_id))
    return compose_talent_tie_break(ordinary, preferences) if preferences else None


def pc_attack_defender_wins_tie(state, attacker, defender, attack_skill, protection_skill) -> bool:
    source = pc_attack_tie_break(state, attacker, defender, attack_skill=attack_skill,
        protection_skill=protection_skill)
    return source is not None and source.winner is OpposedSide.OPPONENT


def pc_attack_success_wins(state, attacker_id: str, target_id: str,
        successes: int, opposed: int) -> bool:
    if not successes:
        return False
    source = pc_attack_tie_break(state, attacker_id, target_id)
    return successes > opposed or (successes == opposed
        and (source is None or source.winner is OpposedSide.INITIATOR))
