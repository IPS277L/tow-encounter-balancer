"""Ordinary opposed ties with the actual active Music preferences."""
from towr.domain.test_models import TieBreak,OpposedSide
from towr.domain.talent_tie_models import compose_talent_tie_break


def pc_opposed_tie_break(state,initiator,opponent):
    from towr.domain.pc_musician_effect_models import active_music_sources
    preferences=[]
    for music in active_music_sources(state):
        for actor,side in ((initiator,OpposedSide.INITIATOR),(opponent,OpposedSide.OPPONENT)):
            if actor in music.beneficiary_ids:
                identifier=music.source_request.id
                preferences.append(TieBreak('RULE-TALENT-002:battlefield-musician:'
                    +str(len(identifier))+':'+identifier+':'+actor,side))
    return compose_talent_tie_break(TieBreak('RULE-TEST-006',OpposedSide.INITIATOR),tuple(preferences))
