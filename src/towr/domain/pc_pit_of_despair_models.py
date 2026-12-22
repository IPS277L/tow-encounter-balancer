"""Pit of Despair: simultaneous zone targets, burial and paid release (PG1.4 VIII163)."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.bilocation_impact_models import BilocationImpactTarget
from towr.domain.condition_models import Condition
from towr.domain.pc_bilocation_models import BilocationBody
from towr.domain.test_models import Skill, TestRequest, TestResult
from towr.domain.turn_models import ActionExecutionReceipt, CombatActionDeclaration, CombatActionKind, ImproviseKind

if TYPE_CHECKING:
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState
    from towr.domain.pc_magic_miscast_plan import PcMagicTask
    from towr.domain.pc_melee_result_models import PcFateDecline


PIT_RULE_ID = 'RULE-SPELL-002:pit-of-despair'
PIT_DIG = CombatActionDeclaration(CombatActionKind.IMPROVISE,improvise_kind=ImproviseKind.SKILL,
    improvise_approach_id=PIT_RULE_ID+':dig')
PIT_ESCAPE = CombatActionDeclaration(CombatActionKind.IMPROVISE,improvise_kind=ImproviseKind.ABILITY,
    improvise_approach_id=PIT_RULE_ID+':escape')


def validate_pit_deadline(rounds):
    if rounds is not None and (type(rounds) is not int or rounds < 1):
        raise ValueError('Pit of Despair takes a positive GM-declared number of rounds')


@dataclass(frozen=True, slots=True)
class PcInitialPitFact:
    id: str
    caster_id: str
    actor_id: str
    gm_confirmation_id: str
    remaining_rounds: int | None = None
    body: BilocationBody | None = None

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.id, self.caster_id, self.actor_id, self.gm_confirmation_id)):
            raise ValueError('initial Pit requires actual identities and GM confirmation')
        validate_pit_deadline(self.remaining_rounds)
        if self.body is not None and type(self.body) is not BilocationBody:
            raise TypeError('initial Pit requires an exact physical body')


def validate_initial_pit_scene(rows):
    if type(rows) is not tuple or any(type(row) is not PcInitialPitFact for row in rows):
        raise TypeError('initial Pit requires immutable burial facts')
    for row in rows:
        replace(row)
    if len({row.id for row in rows}) != len(rows) or len({(row.actor_id,row.body) for row in rows}) != len(rows):
        raise ValueError('initial Pit requires distinct sources and buried bodies')


def validate_initial_pit_actors(scene, actors):
    if scene is not None and any(row.actor_id not in actors or row.caster_id not in actors
            for row in scene.initial_pit_burials):
        raise ValueError('initial Pit requires a caster and buried actor in the actual roster')


def validate_pit_profiles(scenario):
    from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition, wizard_knows_spell
    if scenario.battlefield is None:
        return
    from towr.domain.pc_magic_actor_models import source_actor_wizard
    from towr.domain.pc_bilocation_models import validate_initial_body
    for row in scenario.battlefield.initial_pit_burials:
        validate_initial_body(scenario, row.actor_id, row.body)
        caster = source_actor_wizard(scenario, row.caster_id)
        if caster is None or pc_spell_definition(PcSpellId.PIT_OF_DESPAIR).lore_id not in caster.lores:
            raise ValueError('initial Pit requires its actual Battle Magic caster')
    wizards = (*(row.wizard for row in scenario.party),
        *(row.definition.generated_components.wizard for row in scenario.npc_sources
            if row.definition.generated_components is not None))
    if not any(wizard_knows_spell(wizard,PcSpellId.PIT_OF_DESPAIR) for wizard in wizards):
        return
    for row in scenario.npc_sources:
        if any(profile.skill is Skill.ATHLETICS for profile in row.definition.protection):
            continue
        creature = row.definition.generated_components
        if creature is None or getattr(creature,'athletics',None) is None:
            raise ValueError('Pit of Despair needs the actual Athletics profile for every prospective target')


def pit_allows_prayer(state,actor,prayer):
    from towr.domain.faith_catalog import PrayerId
    return pit_burial(state,actor) is None or prayer not in (
        PrayerId.STAY_MORRS_HAND, PrayerId.BITTER_CARTHASIS, PrayerId.SWORD_OF_JUSTICE,
        PrayerId.WINTERS_BITE, PrayerId.HAMMER_OF_SIGMAR)


@dataclass(frozen=True, slots=True)
class PcPitBurial:
    id: str
    caster_id: str
    actor_id: str
    round_number: int
    monstrosity: bool
    death_round: int | None = None
    bilocation_target: BilocationImpactTarget | None = None

    def __post_init__(self):
        if (any(type(value) is not str or not value.strip() for value in (self.id,self.caster_id,self.actor_id))
                or type(self.round_number) is not int or self.round_number < 0 or type(self.monstrosity) is not bool):
            raise TypeError('Pit burial requires exact creature, origin and time')

        if self.death_round is not None and (type(self.death_round) is not int
                or self.death_round <= self.round_number or self.monstrosity):
            raise ValueError('Pit deadline requires a later round and an ordinary creature')
        if self.bilocation_target is not None:
            if (type(self.bilocation_target) is not BilocationImpactTarget
                    or self.bilocation_target.effect.caster_id != self.actor_id):
                raise ValueError('Pit burial must retain its actual Bilocation body')
            replace(self.bilocation_target)


@dataclass(frozen=True, slots=True)
class PcInitialPitBurial:
    fact: PcInitialPitFact
    burial: PcPitBurial

    @property
    def id(self):
        return self.burial.id


def expected_initial_pit_burial(state):
    scene = state.source.battlefield
    if scene is None or not scene.initial_pit_burials or state.round_state.round_number != 1:
        return None
    from towr.domain.pc_ranald_luck_models import PcRanaldLuckPreludeProof
    from towr.domain.pc_bilocation_combat import PcBilocationAppearance, initial_bilocation_target
    from towr.domain.pc_raise_dead_models import PcInitialSkeletonAppearance
    from towr.domain.pc_spectral_steed_models import PcSpectralArrival
    from towr.domain.pc_apparition_models import PcInitialApparitionAppearance
    from towr.domain.pc_magic_models import _is_monstrosity
    if state.history and type(state.history[-1]) not in (PcRanaldLuckPreludeProof, PcBilocationAppearance,
            PcInitialSkeletonAppearance, PcSpectralArrival, PcInitialApparitionAppearance, PcInitialPitBurial):
        return None
    opened = {proof.fact.id for proof in state.history if type(proof) is PcInitialPitBurial}
    for fact in scene.initial_pit_burials:
        if fact.id in opened:
            continue
        monstrosity = _is_monstrosity(state, fact.actor_id)
        deadline = None if monstrosity or fact.remaining_rounds is None else 1 + fact.remaining_rounds
        target = initial_bilocation_target(state, fact.actor_id, fact.body)
        burial = PcPitBurial(fact.id + ':initial-burial', fact.caster_id, fact.actor_id, 0, monstrosity, deadline,
            target)
        return PcInitialPitBurial(fact, burial)
    return None


@dataclass(frozen=True, slots=True)
class PcPitRelease:
    id: str
    actor_id: str
    burial: PcPitBurial
    test: TestResult | None = None
    fate_decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None


@dataclass(frozen=True, slots=True)
class PcPitDeadline:
    burial: PcPitBurial

    def __post_init__(self):
        if type(self.burial) is not PcPitBurial or self.burial.monstrosity:
            raise TypeError('fatal Pit deadline requires the actual buried ordinary creature')

    @property
    def id(self):
        return self.burial.id+':fatal-burial'


@dataclass(frozen=True, slots=True)
class MorrPitDeath:
    deadline: PcPitDeadline
    task: PcMagicTask
    previous_state: CharacterInjuryState | ProfileInjuryState

    def __post_init__(self):
        from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState, injury_is_defeated
        from towr.domain.pc_magic_miscast_plan import PcMagicTask, PcMagicTaskKind
        if (type(self.deadline) is not PcPitDeadline or self.deadline.burial.monstrosity
                or type(self.task) is not PcMagicTask or self.task.kind is not PcMagicTaskKind.DEATH
                or self.task.id != self.deadline.id+':death' or self.task.target_id != self.deadline.burial.actor_id
                or self.task.bilocation_target != self.deadline.burial.bilocation_target
                or type(self.previous_state) not in (CharacterInjuryState,ProfileInjuryState)
                or injury_is_defeated(self.previous_state)):
            raise ValueError('Morr protection requires the actual fatal Pit deadline and living body')

    @property
    def target_id(self):
        return self.task.target_id

    @property
    def source_id(self):
        return self.task.id

    @property
    def cause_key(self):
        return ('pit_of_despair',self.source_id)

    @property
    def state(self):
        from towr.domain.injury_models import CharacterInjuryState, ProfileDirectDeathCause
        if type(self.previous_state) is CharacterInjuryState:
            return replace(self.previous_state,dead=True)
        return replace(self.previous_state,defeated=True,defeat_cause=ProfileDirectDeathCause(self.source_id,PIT_RULE_ID))

    @property
    def fatal(self):
        return True


def active_pit_burials(state):
    if state.source.battlefield is None:
        return ()
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_bilocation_combat import (
        PcBilocationRevealProof, PcBilocationEnd, _survivor_after_reveal, frozen_bilocation_body_present,
    )
    rows = {}
    for proof in state.history:
        if type(proof) is PcInitialPitBurial:
            rows[(proof.burial.actor_id,proof.burial.bilocation_target)] = proof.burial
        elif type(proof) is PcMagicEffectProof and proof.task.kind is PcMagicTaskKind.PIT_RESISTANCE:
            if type(proof.result) is TestResult and proof.result.effective_successes < proof.task.value:
                rounds = state.source.battlefield.pit_death_after_rounds
                deadline = None if proof.task.pit_monstrosity or rounds is None else proof.task.pit_round + rounds
                target = proof.task.bilocation_target
                rows.setdefault((proof.task.target_id,target),PcPitBurial(proof.task.id,proof.task.pit_caster_id,
                    proof.task.target_id,proof.task.pit_round,proof.task.pit_monstrosity,deadline,target))
        elif type(proof) is PcPitRelease and (proof.test is None or proof.test.succeeded):
            rows = {key:row for key,row in rows.items() if row.id != proof.burial.id}
        elif rows and type(proof) in (PcBilocationRevealProof,PcBilocationEnd):
            survivor = _survivor_after_reveal(proof) if type(proof) is PcBilocationRevealProof else proof.survivor
            actor = survivor.effect.caster_id
            rows = {(actor,None) if key == (actor,survivor) else key:row for key,row in rows.items()
                if key[0] != actor or key[1] is None or key[1] == survivor}
    if not rows:
        return ()
    from towr.domain.pc_actor_models import pc_active_actor_ids
    active = set(pc_active_actor_ids(state))
    return tuple(row for row in rows.values() if row.actor_id in active and (
        row.bilocation_target is None or frozen_bilocation_body_present(state,row.bilocation_target)))


def burial_placement(state, burial):
    """Find the physical body's current placement, including the surviving caster."""
    if burial.bilocation_target is None:
        return burial.actor_id
    from towr.domain.pc_bilocation_combat import bilocation_body_targets
    placements = bilocation_body_targets(state,burial.actor_id)
    return next((placement for placement,target in placements.items()
        if target == burial.bilocation_target),burial.actor_id)


def pit_burial(state,actor):
    return next((row for row in active_pit_burials(state) if burial_placement(state,row) == actor),None)


def pit_plan(state,actor,potency,committed_zone,*,recast=False):
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_side
    from towr.domain.pc_battlefield_models import _zone_distance, battlefield_is_midair
    from towr.domain.pc_magic_models import SpellChoice, spell_effect_potency
    from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition
    from towr.domain.pc_bilocation_combat import physical_spell_targets, bilocation_body_owners

    if state.battlefield is None:
        return SpellChoice()
    field = state.battlefield
    spatial = field.spatial
    origin = spatial.placement_for(actor).zone_id
    active = set(physical_spell_targets(state,pc_active_actor_ids(state),origin=actor,reachable=True))
    owners = bilocation_body_owners(state)
    trapped = {burial_placement(state,row) for row in active_pit_burials(state)}
    side = pc_actor_side(state,actor)
    definition = pc_spell_definition(PcSpellId.PIT_OF_DESPAIR)
    best = SpellChoice()
    for zone in spatial.graph.zone_ids:
        if (committed_zone is not None and zone != committed_zone or battlefield_is_midair(field,zone,zone=True)
                or _zone_distance(spatial.graph,origin,zone) > 2):
            continue
        from towr.domain.pc_platter_models import platter_violent_targets
        targets = platter_violent_targets(state,actor,tuple(row.entity_id for row in spatial.placements_in(zone) if row.entity_id in active))
        value = sum((1 if pc_actor_side(state,owners.get(target,target)) is not side else -1) *
            (1.25+.35*potency) for target in targets if target not in trapped
            and spell_effect_potency(state,owners.get(target,target),definition,potency) > 0)
        if value > best.value or recast and committed_zone is not None:
            best = SpellChoice(PcSpellId.PIT_OF_DESPAIR,targets,value,zone_id=zone)
    return best


def pit_test(state,task):
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_falling_models import prepare_physical_test
    from towr.domain.pc_bilocation_combat import frozen_bilocation_body_present
    if task.bilocation_target is not None and not frozen_bilocation_body_present(state,task.bilocation_target):
        return None
    if task.target_id not in pc_active_actor_ids(state):
        return None
    return prepare_physical_test(state,task.target_id,task.id+':athletics',Skill.ATHLETICS,environmental=True)


def project_pit_resistance(state,proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_morr_body_models import MorrPhysicalView

    request = pit_test(state,proof.task)
    if request is None:
        _same(proof,PcMagicEffectProof(proof.task),'absent Pit subject cannot roll')
        return {}
    if (type(proof.result) is not TestResult or proof.result.honour_bound is not None
            or proof.decision is not None or proof.previous_injury is not None or proof.gm_disposition is not None):
        raise ValueError('Pit of Despair requires its actual Athletics Test')
    actor = proof.task.target_id
    updates = {}
    project_distract_test(state,updates,actor,Skill.ATHLETICS,request,proof.result,
        proof.fate_decline,proof.glorious,allow_honour=False)
    if proof.result.effective_successes >= proof.task.value:
        injury = pc_actor_injury(MorrPhysicalView(state,updates),actor)
        _put_injury(state,updates,actor,replace(injury,conditions=injury.conditions.with_condition(Condition.PRONE)))
    return updates


def selected_pit_action(state,actor):
    from towr.domain.pc_actor_models import pc_active_actor_ids, pc_actor_side, pc_companion, pc_actor_injury
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.pc_golden_voice_models import _available_body
    from towr.domain.pc_summon_registry_models import pc_summon
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange

    burials = active_pit_burials(state)
    if not burials:
        return None
    active = pc_active_actor_ids(state)
    if actor not in active or not _available_body(state,actor):
        return None
    from towr.domain.pc_bilocation_combat import active_bilocation_channel
    channel = active_bilocation_channel(state)
    if channel is not None and channel.focus.turn_actor_id == actor:
        return None
    own = next((row for row in burials if burial_placement(state,row) == actor),None)
    if own is not None:
        if not own.monstrosity:
            return None
        from towr.domain.pc_actor_models import pc_opponent_ids
        from towr.domain.pc_battlefield_movement_models import pc_battlefield_attack_available
        if not pc_actor_injury(state,actor).conditions.has(Condition.BROKEN) and any(
                pc_battlefield_attack_available(state,actor,target) for target in pc_opponent_ids(state,actor)):
            from towr.domain.turn_models import CombatActionDeclaration
            return CombatActionDeclaration(CombatActionKind.ATTACK),own
        return PIT_ESCAPE,own
    if pc_actor_injury(state,actor).conditions.has(Condition.BROKEN):
        return None
    if pc_companion(state,actor) is not None or pc_summon(state,actor) is not None:
        return None
    side = pc_actor_side(state,actor)
    for row in burials:
        if (not row.monstrosity and row.actor_id != actor and row.actor_id in active
                and pc_actor_side(state,row.actor_id) is side
                and battlefield_range(state.battlefield,actor,burial_placement(state,row)) is RangedWeaponRange.CLOSE):
            try:
                _dig_test(state,actor,'tactics:pit-dig')
            except ValueError:
                continue
            return PIT_DIG,row
    return None


def _dig_test(state,actor,identifier) -> TestRequest:
    from towr.domain.pc_falling_models import prepare_physical_test
    from towr.domain.pc_oath_models import filter_honour_test
    from towr.domain.pc_talisman_models import actor_talisman
    from towr.domain.talisman_models import passkey_obstacle_quality
    from towr.domain.pc_actor_models import pc_actor_injury
    test = prepare_physical_test(state,actor,identifier,Skill.BRAWN)
    qualities = passkey_obstacle_quality(actor_talisman(state,actor),
        drained=pc_actor_injury(state,actor).conditions.has(Condition.DRAINED))
    return filter_honour_test(replace(test,quality_modifiers=(*test.quality_modifiers,*qualities)))


def pit_release_source(state):
    turn = state.round_state.active_turn
    if turn is None or len(turn.action_slots) != 1 or turn.action_slots[0].closed:
        return None
    slot = turn.action_slots[0]
    if slot.declaration not in (PIT_DIG,PIT_ESCAPE):
        return None
    choice = selected_pit_action(state,turn.actor_id)
    if choice is None or slot.declaration != choice[0]:
        return None
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    identifier = pc_melee_action_id(state,turn.actor_id)+slot.declaration.improvise_approach_id.removeprefix(PIT_RULE_ID)
    test = (_dig_test(state,turn.actor_id,identifier+':brawn')
        if slot.declaration == PIT_DIG else None)
    return identifier,choice[1],test


def project_pit_release_mortality(state, proof, protection):
    from towr.domain.injury_models import CharacterInjuryState, WoundRestriction, WoundRestrictionEffect
    if (proof.test is None or protection.target_id != proof.actor_id
            or type(protection.state) is not CharacterInjuryState
            or not any(type(effect) is WoundRestrictionEffect and effect.restriction is WoundRestriction.NEXT_TEST_IS_GRIM
                for effect in protection.state.active_wound_effects)):
        return protection
    from towr.domain.faith_morr_death_models import append_morr_mortality
    from towr.domain.faith_morr_test_models import MorrTestConsumption
    request = pit_release_source(state)[2] if proof.glorious is None else proof.glorious.test
    return append_morr_mortality(protection,MorrTestConsumption(proof.actor_id,protection.state,request,proof.test))


def pit_turn_declaration(state, actor):
    choice = selected_pit_action(state,actor)
    if choice is not None:
        return choice[0]
    burial = pit_burial(state,actor)
    if burial is None or burial.monstrosity:
        return None
    from towr.domain.golden_voice_models import GoldenVoiceCost
    from towr.domain.pc_golden_voice_models import golden_voice_declaration, selected_pc_golden_voice
    voice = selected_pc_golden_voice(state,actor,cost=GoldenVoiceCost.IMPROVISE)
    if voice is not None:
        return golden_voice_declaration(voice)
    from towr.domain.pc_earth_spirit_models import EARTH_SPIRIT_COMMAND, selected_earth_spirit_order
    return EARTH_SPIRIT_COMMAND if selected_earth_spirit_order(state,paid=True) is not None else None


def pit_restricts_preparation(state,actor):
    return pit_burial(state,actor) is not None or selected_pit_action(state,actor) is not None


def project_pit_release(state,proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_distraction_models import project_distract_test
    turn = state.round_state.active_turn
    selected = pit_release_source(state)
    if selected is None or proof.actor_id != turn.actor_id:
        raise ValueError('Pit release needs its actual paid action')
    identifier,burial,test = selected
    _same((proof.id,proof.burial),(identifier,burial),'Pit release changed its actual target')
    updates = {}
    if test is None:
        if any(value is not None for value in (proof.test,proof.fate_decline,proof.glorious)):
            raise ValueError('a Monstrosity escapes by spending its turn')
    else:
        if type(proof.test) is not TestResult or proof.test.honour_bound is not None:
            raise ValueError('digging requires its actual Brawn Test')
        project_distract_test(state,updates,proof.actor_id,Skill.BRAWN,test,proof.test,
            proof.fate_decline,proof.glorious,allow_honour=False)
    slot, = turn.action_slots
    receipt = ActionExecutionReceipt(identifier,PIT_RULE_ID,identifier,identifier if test is None else test.id,
        proof.actor_id,state.round_state.round_number,slot.index,slot.declaration)
    return dict(updates,round_state=replace(state.round_state,active_turn=replace(turn,
        action_slots=(replace(slot,execution=receipt),))))


def expected_pit_deadline(state):
    scene = state.source.battlefield
    if (scene is None or (scene.pit_death_after_rounds is None and not any(
            row.remaining_rounds is not None for row in scene.initial_pit_burials))
            or state.magic_pending is not None
            or state.pending or state.pending_wound is not None or state.casting_window is not None
            or state.ongoing_dispel_window is not None):
        return None
    paid = {proof.burial.id for proof in state.history if type(proof) is PcPitDeadline}
    for row in active_pit_burials(state):
        if (row.death_round is not None and row.id not in paid
                and state.round_state.round_number >= row.death_round):
            return PcPitDeadline(row)
    return None
