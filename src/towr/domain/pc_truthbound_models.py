"""Spoken assertions and the personal Truthbound Miscast, PG1.4 VIII159."""
from dataclasses import dataclass

from towr.domain.miscast_effect_models import MiscastTruthboundRequest, MiscastTruthboundResult


@dataclass(frozen=True, slots=True)
class PcSpeechIntent:
    gm_confirmation_id: str
    believes_true: bool
    truthful_replacement: str | None = None

    def __post_init__(self):
        if type(self.gm_confirmation_id) is not str or not self.gm_confirmation_id.strip():
            raise ValueError('spoken assertion requires its actual GM confirmation')
        if type(self.believes_true) is not bool:
            raise TypeError('spoken assertion requires the exact belief of the speaker')
        if self.truthful_replacement is not None and (self.believes_true
                or type(self.truthful_replacement) is not str or not self.truthful_replacement.strip()):
            raise ValueError('a truthful replacement requires an actual false assertion and distinct words')


def validate_speech_intent(intent: PcSpeechIntent | None, words: str) -> None:
    from dataclasses import replace

    if intent is not None:
        if type(intent) is not PcSpeechIntent:
            raise TypeError('spoken assertion requires typed GM facts')
        replace(intent)
        if intent.truthful_replacement is not None and intent.truthful_replacement.strip() == words.strip():
            raise ValueError('a truthful replacement must differ from the false assertion')


def resolve_pc_truthbound(state, task) -> MiscastTruthboundResult:
    from towr.rules.miscast_effect_resolution import resolve_truthbound

    roll = state.magic_pending.miscast_roll
    return resolve_truthbound(MiscastTruthboundRequest(task.id,roll.effect_request,roll.state))


def pc_truthbound(state, actor: str) -> bool:
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_personal_miscast_models import personal_miscast_results

    return next(personal_miscast_results(state,actor,PcMagicTaskKind.TRUTHBOUND,MiscastTruthboundResult),None) is not None


def allowed_spoken_words(state, actor: str, words: str, intent: PcSpeechIntent | None) -> str | None:
    from towr.domain.pc_seance_models import has_spoken_voice
    if not has_spoken_voice(state,actor):
        return None
    if intent is not None and not intent.believes_true and pc_truthbound(state,actor):
        return intent.truthful_replacement
    return words
