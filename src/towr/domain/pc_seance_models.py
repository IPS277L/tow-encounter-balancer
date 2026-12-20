"""Actual held keepsake, bounded dialogue and loss of voice (PG VIII173)."""
from dataclasses import dataclass, replace

from towr.domain.condition_models import Condition
from towr.domain.faith_creature_source_models import _id
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_truthbound_models import PcSpeechIntent, allowed_spoken_words, validate_speech_intent


SEANCE = PcSpellId.SEANCE_OF_THE_STOLEN_VOICE


@dataclass(frozen=True, slots=True)
class PcSeanceQuestion:
    speaker_id: str
    question: str
    answer: str | None
    about_morr_realm: bool = False
    speech_intent: PcSpeechIntent | None = None
    replacement_answer: str | None = None

    def __post_init__(self):
        _id(self.speaker_id, 'Seance speaker')
        _id(self.question, 'Seance question')
        validate_speech_intent(self.speech_intent,self.question)
        if self.replacement_answer is not None:
            _id(self.replacement_answer, 'Seance truthful replacement answer')
            if self.speech_intent is None or self.speech_intent.truthful_replacement is None:
                raise ValueError('a Seance replacement answer requires its actual replacement question')
            if self.about_morr_realm:
                raise ValueError('a spirit cannot answer a replacement question about Morr’s realm')
        if type(self.about_morr_realm) is not bool:
            raise TypeError('Seance retains the exact GM subject classification')
        if self.answer is not None:
            _id(self.answer, 'Seance answer')
            if self.about_morr_realm:
                raise ValueError('a spirit cannot answer a question about Morr’s realm')


@dataclass(frozen=True, slots=True)
class PcSeance:
    id: str
    caster_id: str
    corpse_id: str
    spirit_name: str
    item_id: str
    familiarity_confirmation_id: str
    recently_departed_confirmation_id: str
    valued_item_confirmation_id: str
    gm_confirmation_id: str
    questions: tuple[PcSeanceQuestion, ...]
    theft_at_question: int | None = None

    def __post_init__(self):
        for value in (self.id, self.caster_id, self.corpse_id, self.spirit_name, self.item_id,
                self.familiarity_confirmation_id, self.recently_departed_confirmation_id,
                self.valued_item_confirmation_id, self.gm_confirmation_id):
            _id(value, 'Seance source')
        if type(self.questions) is not tuple or any(type(row) is not PcSeanceQuestion for row in self.questions):
            raise TypeError('Seance retains its actual ordered questions')
        for row in self.questions:
            replace(row)
            if row.speaker_id == self.caster_id:
                raise ValueError('the lending caster cannot ask a Seance question')
        if self.theft_at_question is not None and (type(self.theft_at_question) is not int
                or not 1 <= self.theft_at_question <= len(self.questions)):
            raise ValueError('Seance theft requires an actual declared question boundary')


@dataclass(frozen=True, slots=True)
class PcSeanceDialogue:
    source: PcSeance
    questions: tuple[PcSeanceQuestion, ...]
    round_number: int
    voice_stolen: bool


@dataclass(frozen=True, slots=True)
class PcInitialStolenVoice:
    id: str
    caster_id: str
    gm_confirmation_id: str

    def __post_init__(self):
        for value in (self.id, self.caster_id, self.gm_confirmation_id):
            _id(value, 'initial stolen voice')


@dataclass(frozen=True, slots=True)
class PcInitialVoiceLoss:
    fact: PcInitialStolenVoice

    @property
    def id(self):
        return self.fact.id + ':initial-voice-loss'


def initial_necromancy_prefix(state):
    from towr.domain.pc_ranald_luck_models import PcRanaldLuckPreludeProof
    from towr.domain.pc_bilocation_combat import PcBilocationAppearance
    from towr.domain.pc_raise_dead_models import PcInitialSkeletonAppearance
    from towr.domain.pc_spectral_steed_models import PcSpectralArrival
    from towr.domain.pc_apparition_models import PcInitialApparitionAppearance
    from towr.domain.pc_pit_of_despair_models import PcInitialPitBurial
    from towr.domain.pc_curse_of_years_models import PcInitialAgeing

    return not state.history or type(state.history[-1]) in (
        PcRanaldLuckPreludeProof, PcBilocationAppearance, PcInitialSkeletonAppearance, PcSpectralArrival,
        PcInitialApparitionAppearance, PcInitialPitBurial, PcInitialAgeing, PcInitialVoiceLoss)


def expected_initial_voice_loss(state):
    scene = state.source.battlefield
    if (scene is None or not scene.initial_stolen_voices or state.round_state.round_number != 1
            or not initial_necromancy_prefix(state)):
        return None
    opened = {proof.fact.id for proof in state.history if type(proof) is PcInitialVoiceLoss}
    return next((PcInitialVoiceLoss(fact) for fact in scene.initial_stolen_voices if fact.id not in opened), None)


def has_spoken_voice(state, actor):
    scene = state.source.battlefield
    if scene is None or not (scene.seances or scene.initial_stolen_voices):
        return True
    from towr.domain.pc_elemental_weather_models import EnvironmentMoment
    from towr.domain.pc_magic_models import PcMagicEffectProof
    stolen = next((proof.result.round_number for proof in reversed(state.history) if type(proof) is PcMagicEffectProof
        and type(proof.result) is PcSeanceDialogue and proof.result.source.caster_id == actor
        and proof.result.voice_stolen), None)
    if stolen is None and any(type(proof) is PcInitialVoiceLoss and proof.fact.caster_id == actor
            for proof in state.history):
        stolen = 0
    return stolen is None or any(row.moment is EnvironmentMoment.MANNSLIEB_RISE
        and stolen < row.round_number <= state.round_state.round_number
        for row in scene.environment_boundaries)


def _held_keepsake(state, fact):
    from towr.domain.pc_actor_models import pc_actor_inventory
    from towr.domain.pc_hand_use_models import pc_actor_usable_hands
    from towr.domain.pc_tool_models import actor_tools
    from towr.domain.weapon_inventory_models import WeaponGrip, WeaponItemLocation

    held = []
    inventory = pc_actor_inventory(state, fact.caster_id)
    if inventory is not None:
        held.extend(item.grip for item in inventory.items
            if item.id == fact.item_id and item.location is WeaponItemLocation.HELD)
    held.extend(item.grip for item in actor_tools(state, fact.caster_id).items
        if item.id == fact.item_id and item.location is WeaponItemLocation.HELD)
    usable = set(pc_actor_usable_hands(state, fact.caster_id))
    return any(({WeaponGrip.LEFT, WeaponGrip.RIGHT} if grip is WeaponGrip.BOTH else {grip}) <= usable
        for grip in held)


def seance_plan(state, caster, priority, *, recast=False):
    from towr.domain.pc_magic_models import PcMagicEffectProof, SpellChoice
    from towr.domain.pc_necromancy_corpse_models import declared_corpse_facts

    scene = state.source.battlefield
    if scene is None or not scene.seances or not has_spoken_voice(state, caster):
        return SpellChoice()
    already = {proof.result.source.id for proof in state.history if type(proof) is PcMagicEffectProof
        and type(proof.result) is PcSeanceDialogue}
    from towr.domain.pc_last_rites_models import pc_last_rites_necromancy_permitted
    corpses = {fact.corpse_id for fact in declared_corpse_facts(state)
        if pc_last_rites_necromancy_permitted(state,fact)}
    fact = next((row for row in scene.seances if row.caster_id == caster and (recast or row.id not in already)
        and row.corpse_id in corpses and (priority is None or row.id in priority)
        and _held_keepsake(state, row)), None)
    return SpellChoice(SEANCE, (fact.id,), .8) if fact is not None else SpellChoice()


def seance_dialogue(state, task):
    from towr.domain.pc_actor_models import pc_combatant_actor_ids, pc_actor_injury
    from towr.domain.pc_hold_line_models import hearing_from_zone

    fact = next(row for row in state.source.battlefield.seances if row.id == task.target_id)
    zone = state.battlefield.spatial.placement_for(fact.caster_id).zone_id
    active = set(pc_combatant_actor_ids(state))
    questions = []
    stolen = False
    for index, row in enumerate(fact.questions, start=1):
        if len(questions) == task.value:
            break
        if (row.speaker_id not in active or pc_actor_injury(state, row.speaker_id).conditions.has(Condition.DEFENCELESS)
                or not has_spoken_voice(state, row.speaker_id) or not hearing_from_zone(state, zone, row.speaker_id)):
            continue
        words = allowed_spoken_words(state,row.speaker_id,row.question,row.speech_intent)
        if words is None:
            continue
        questions.append(row if words == row.question else replace(row,question=words,
            answer=row.replacement_answer,speech_intent=None,replacement_answer=None))
        if index == fact.theft_at_question:
            stolen = True
            break
    return PcSeanceDialogue(fact, tuple(questions), state.round_state.round_number, stolen)


def validate_late_necromancy_scene(scene):
    from towr.domain.pc_curse_of_years_models import PcAgeFact, PcInitialAgeingFact

    for rows, kind, key in ((scene.age_facts, PcAgeFact, lambda row: row.actor_id),
            (scene.seances, PcSeance, lambda row: row.id),
            (scene.initial_ageing, PcInitialAgeingFact, lambda row: row.id),
            (scene.initial_stolen_voices, PcInitialStolenVoice, lambda row: row.id)):
        if type(rows) is not tuple or any(type(row) is not kind for row in rows):
            raise TypeError('Necromancy requires immutable typed scene facts')
        if len({key(row) for row in rows}) != len(rows):
            raise ValueError('Necromancy scene declaration identity cannot repeat')
        for row in rows:
            replace(row)
    corpses = {row.corpse_id for row in scene.necromancy_corpses}
    if any(row.corpse_id not in corpses for row in scene.seances):
        raise ValueError('Seance requires confirmed remains of the actual named spirit')
    if any(row.actor_id not in {fact.actor_id for fact in scene.age_facts} for row in scene.initial_ageing):
        raise ValueError('initial ageing requires its actual age and threshold')
    if len({row.caster_id for row in scene.initial_stolen_voices}) != len(scene.initial_stolen_voices):
        raise ValueError('one initial voice loss per actual caster')
    if any(row.actor_id in {fact.actor_id for fact in scene.undead_creatures} or
            scene.faith_context is not None and scene.faith_context.undead_status(row.actor_id) is True
            for row in scene.initial_ageing):
        raise ValueError('initial Curse of Years requires a living target')


def validate_late_necromancy_actors(scene, actors):
    if scene is None:
        return
    if any(row.caster_id not in actors or row.rider_id not in actors
            or row.rider_id + ':mount' in actors for row in scene.spectral_steeds):
        raise ValueError('Spectral Steed requires its actual guaranteed caster and appointed rider')
    if any(row.actor_id not in actors for row in scene.age_facts) or any(
            row.caster_id not in actors or any(q.speaker_id not in actors for q in row.questions)
            for row in scene.seances):
        raise ValueError('Necromancy requires its actual guaranteed caster, targets and speakers')
    if any(row.caster_id not in actors or row.actor_id not in actors for row in scene.initial_ageing) or any(
            row.caster_id not in actors for row in scene.initial_stolen_voices):
        raise ValueError('initial Necromancy needs its actual guaranteed caster and target')


def validate_initial_necromancy_sources(scenario):
    scene = scenario.battlefield
    if scene is None:
        return
    from towr.domain.pc_magic_actor_models import source_actor_wizard
    for row in (*scene.initial_ageing, *scene.initial_stolen_voices):
        wizard = source_actor_wizard(scenario, row.caster_id)
        if wizard is None or 'necromancy' not in wizard.lores:
            raise ValueError('initial Necromancy requires its actual Lore source')
    from towr.domain.faith_creature_source_models import FullCreatureSource
    for row in scene.initial_ageing:
        from towr.domain.pc_bilocation_models import validate_initial_body
        validate_initial_body(scenario,row.actor_id,row.body)
        if row.actor_id in scenario.pc_activation_order:
            continue
        creature = scenario.enemy(row.actor_id).definition.generated_components
        if type(creature) is FullCreatureSource and creature.undead:
            raise ValueError('initial Curse of Years requires a living target')
