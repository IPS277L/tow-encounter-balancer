"""Native frozen Casting Test; reactions may not reroll or repay that action.

The Test phase is the sole consumer of the action, Fate and hand/Test prices.
The commit phase retains current bodies/clock and produces spell/Miscast work.
Actual opposing Willpower reactions and their cleanup journal own scheduling;
the arithmetic projection alone never grants permission to skip a Miscast.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from towr.domain.pc_casting_intent_models import PcCastingIntent
from towr.domain.pc_smash_models import PcSmashOpposition, complete_smash_opposition, next_smash_opposition
from typing import TYPE_CHECKING

from towr.domain.action_execution_models import CastingAttemptExecutionRequest, CastingAttemptExecutionResult
from towr.domain.test_models import Skill

if TYPE_CHECKING:
    from towr.domain.pc_magic_models import PcCastingProof
    from towr.domain.pc_melee_result_models import PcFateDecline
    from towr.domain.fate_models import FateGloriousSpendResult
    from towr.domain.magic_willpower_models import MagicWillpowerTestRequest,MagicWillpowerTestResult
    from towr.domain.dispeller_countercasting_models import DispellerCountercastingProjection
    from towr.domain.magic_models import MiscastPreparationResult


@dataclass(frozen=True, slots=True)
class PcCastingTestProof:
    request: CastingAttemptExecutionRequest
    execution: CastingAttemptExecutionResult
    fate_decline: PcFateDecline | None
    glorious: FateGloriousSpendResult | None
    intent: PcCastingIntent | None = field(default=None,kw_only=True)

    def __post_init__(self):
        if type(self.request) is not CastingAttemptExecutionRequest or type(self.execution) is not CastingAttemptExecutionResult:
            raise TypeError('Casting Test phase requires its exact original action source and execution')
        replace(self.request); replace(self.execution)
        if self.intent is not None:
            if type(self.intent) is not PcCastingIntent:raise TypeError('Casting phase retains its exact pre-Test intent')
            replace(self.intent)
        if self.execution.countercasting is not None or self.execution.physical_opposition is not None:
            raise ValueError('the initial Casting Test cannot contain future reactions')
        if (self.request.id != self.execution.request_id or self.request.actor_id != self.execution.actor_id
                or self.request.state != self.execution.previous_state):
            raise ValueError('Casting Test phase changed its original actor/action clock')

    @property
    def actor_id(self): return self.request.actor_id


@dataclass(frozen=True, slots=True)
class PcCastingWindow:
    start: PcCastingTestProof
    reactions: tuple[PcCountercastingProof, ...] = ()
    opposition: PcSmashOpposition | None = field(default=None,kw_only=True)

    def __post_init__(self):
        if type(self.start) is not PcCastingTestProof:
            raise TypeError('a Casting window requires its actual completed Test phase')
        replace(self.start)
        if type(self.reactions) is not tuple or any(type(p) is not PcCountercastingProof for p in self.reactions):
            raise TypeError('a Casting window retains its actual ordered reaction proofs')
        if self.opposition is not None and type(self.opposition) is not PcSmashOpposition:
            raise TypeError('a Casting window retains its actual physical opposition')


@dataclass(frozen=True, slots=True)
class PcCastingCommitProof:
    casting: PcCastingProof

    def __post_init__(self):
        from towr.domain.pc_magic_models import PcCastingProof
        if type(self.casting) is not PcCastingProof:
            raise TypeError('Casting commit requires its complete final spell/post-Test source')

    @property
    def actor_id(self): return self.casting.actor_id


@dataclass(frozen=True, slots=True)
class PcCountercastingProof:
    request: MagicWillpowerTestRequest
    result: MagicWillpowerTestResult
    comparison: DispellerCountercastingProjection
    fate_decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None

    def __post_init__(self):
        from towr.domain.magic_willpower_models import MagicWillpowerTestRequest, MagicWillpowerTestResult
        from towr.domain.dispeller_countercasting_models import DispellerCountercastingProjection
        if (type(self.request) is not MagicWillpowerTestRequest
                or type(self.result) is not MagicWillpowerTestResult
                or type(self.comparison) is not DispellerCountercastingProjection):
            raise TypeError('a native reaction requires its actual Test and full arithmetic source')
        replace(self.request); replace(self.result); replace(self.comparison)

    @property
    def actor_id(self): return self.request.actor_id


@dataclass(frozen=True, slots=True)
class PcCountercastingMiscastProof:
    reaction_id: str
    preparation: MiscastPreparationResult

    def __post_init__(self):
        from towr.domain.magic_models import MiscastPreparationResult
        if type(self.reaction_id) is not str or type(self.preparation) is not MiscastPreparationResult:
            raise TypeError('reactor Miscast preparation requires its actual reaction source')
        replace(self.preparation)


CASTING_WINDOW_PROOFS = (PcCastingTestProof, PcCastingCommitProof,
    PcCountercastingProof, PcCountercastingMiscastProof, PcSmashOpposition)


def completed_casting_proofs(history):
    """Only released spell decisions, never an unfinished raw Casting Test."""
    from towr.domain.pc_magic_models import PcCastingProof, PcMagicEffectProof, PcMagicInterruptionProof
    from towr.domain.pc_spell_recast_models import PcRecastSpellRelease, PcSpellRecast

    releases = []
    for proof in history:
        if type(proof) is PcCastingCommitProof:
            releases.append(proof.casting)
        elif type(proof) in (PcCastingProof, PcRecastSpellRelease):
            releases.append(proof)
        elif type(proof) is PcMagicInterruptionProof and proof.spell_id is not None:
            releases.append(proof)
        elif (type(proof) is PcMagicEffectProof and type(proof.result) is PcSpellRecast
                and proof.result.release is not None):
            releases.append(proof.result.release)
    return tuple(releases)


def validate_casting_window(state):
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    pending = None
    for proof in state.history:
        if type(proof) is PcCastingTestProof:
            if pending is not None:
                raise ValueError('another Casting Test cannot replace an unfinished actual window')
            pending = PcCastingWindow(proof)
        elif type(proof) is PcCountercastingProof:
            if (pending is None or pending.opposition is not None
                    or proof.comparison.source.casting_result != pending.start.execution.casting):
                raise ValueError('a reaction lost its actual frozen Casting Test')
            pending = replace(pending,reactions=(*pending.reactions,proof))
        elif type(proof) is PcSmashOpposition:
            if pending is None or pending.opposition is not None:
                raise ValueError('Smash opposition requires its actual open Casting Test')
            pending = replace(pending,opposition=proof)
        elif type(proof) is PcCastingCommitProof:
            if pending is None or proof.casting.request != pending.start.request:
                raise ValueError('Casting commit lost or replayed its original Test phase')
            if proof.casting.execution.casting != pending.start.execution.casting:
                raise ValueError('Casting commit replaced its actual frozen Test')
            if proof.casting.intent!=pending.start.intent:
                raise ValueError('Casting commit replaced its pre-Test spell or targets')
            validate_pc_melee_source_types(proof.casting.execution.casting,pending.start.execution.casting)
            expected_counter = pending.reactions[-1].comparison if pending.reactions else None
            if proof.casting.execution.countercasting != expected_counter:
                raise ValueError('Casting commit lost or changed its actual reactions')
            if proof.casting.execution.physical_opposition != pending.opposition:
                raise ValueError('Casting commit lost or changed its physical opposition')
            validate_pc_melee_source_types(proof.casting.execution.physical_opposition,pending.opposition)
            pending = None
    if pending is None:
        if state.casting_window is not None:
            raise ValueError('a closed Casting journal cannot retain a window')
    else:
        if type(state.casting_window) is not PcCastingWindow or state.casting_window != pending:
            raise ValueError('Casting window differs from the complete actual Test journal')
        replace(state.casting_window)
        validate_pc_melee_source_types(state.casting_window,pending)


def complete_pc_casting_test(state, test, decline, glorious):
    from towr.domain.pc_magic_models import build_pc_casting_request
    from towr.rules.casting_test_resolution import _complete_casting_test
    from towr.rules.casting_action_execution import _complete_casting_attempt_after_test
    request = build_pc_casting_request(state)
    casting = _complete_casting_test(request.casting_request,test)
    execution = _complete_casting_attempt_after_test(request,casting)
    from towr.domain.pc_casting_intent_models import prepare_casting_intent
    from towr.domain.pc_magic_actor_models import actor_willpower_test
    from towr.domain.pc_taal_ring_models import is_ring_cast,ring_casting_intent
    if is_ring_cast(request.casting_request):
        intent,_=ring_casting_intent(state,request.actor_id,request.casting_request.test)
    else:
        intent,_=prepare_casting_intent(state,request.actor_id,request.casting_request.lore_id,
            actor_willpower_test(state,request.actor_id,request.casting_request.test.id,casting=True))
    return PcCastingTestProof(request,execution,decline,glorious,intent=intent)


def build_pc_casting_commit(state):
    from towr.domain.pc_magic_models import complete_pc_casting
    if type(state.casting_window) is not PcCastingWindow:
        raise ValueError('there is no actual Casting Test to commit')
    if (next_pc_countercasting_request(state) is not None or expected_countercasting_miscast(state) is not None
            or next_smash_opposition(state) is not None):
        raise ValueError('actual reactions and their mandatory consequences must precede Casting commit')
    start = state.casting_window.start
    return PcCastingCommitProof(complete_pc_casting(state,start.execution.casting.test,
        start.fate_decline,start.glorious,request_override=start.request))


def _caster_overflow(state):
    from towr.domain.pc_magic_actor_models import actor_magic_state
    from towr.domain.pc_taal_ring_models import casting_source_level
    window=state.casting_window
    return (window is not None and actor_magic_state(state,window.start.actor_id).miscast_dice
        > casting_source_level(state,window.start.actor_id,window.start.request.casting_request))


def next_pc_countercasting_request(state):
    """Current live, opposing Dispellers in committed roster order, once/round.

    No hidden caller-selected pairs and no hindsight reroll. A reaction is
    offered even against a zero contribution: exceeding it can cause a Miscast.
    """
    from towr.domain.pc_actor_models import pc_opponent_ids,pc_actor_injury,pc_active_actor_ids
    from towr.domain.pc_magic_actor_models import actor_wizard,actor_magic_state,actor_willpower_test
    from towr.domain.talent_actor_models import actor_has_talent
    from towr.domain.talent_catalog import TalentId
    from towr.domain.condition_models import Condition
    from towr.domain.pc_short_opening_models import pc_enemy_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.magic_willpower_models import MagicWillpowerTestRequest,MagicWillpowerPurpose
    window=state.casting_window
    if (window is None or window.opposition is not None
            or state.magic_pending is not None or state.pending or state.pending_wound is not None
            or window.reactions and _caster_overflow(state)):
        return None
    caster=window.start.actor_id
    if caster not in pc_active_actor_ids(state): return None
    if pc_actor_injury(state,caster).conditions.has(Condition.DEFENCELESS): return None
    from towr.domain.pc_dispel_scroll_models import available_dispel_scroll, prepare_dispel_scroll
    used={p.actor_id for p in state.history if type(p) is PcCountercastingProof
        and p.comparison.source.round_number==state.round_state.round_number}
    from towr.domain.pc_bray_magic_models import devolved
    for actor in pc_opponent_ids(state,caster):
        if devolved(state,actor):continue
        identifier=window.start.request.id+':counter:'+str(len(actor))+':'+actor
        using_scroll=available_dispel_scroll(state,actor,identifier+':willpower',MagicWillpowerPurpose.COUNTERCASTING)
        from towr.domain.npc_spellcasting_models import actor_intrinsic_spellcasting
        if actor in used or not (using_scroll or actor_has_talent(state,actor,TalentId.DISPELLER)
                or actor_intrinsic_spellcasting(state,actor) is not None): continue
        if pc_actor_injury(state,actor).conditions.has(Condition.DEFENCELESS): continue
        if pc_enemy_range(state,actor,caster) is RangedWeaponRange.EXTREME: continue
        wizard=actor_wizard(state,actor)
        level=0 if wizard is None else wizard.wizard_level
        magic=actor_magic_state(state,actor)
        if magic.miscast_dice>level: continue
        test=actor_willpower_test(state,actor,identifier+':willpower',magical_reaction=True,
            magical_purpose=MagicWillpowerPurpose.COUNTERCASTING,focus_actor_id=caster)
        test,using_scroll=prepare_dispel_scroll(state,actor,test,MagicWillpowerPurpose.COUNTERCASTING)
        request=MagicWillpowerTestRequest(identifier,actor,MagicWillpowerPurpose.COUNTERCASTING,test,magic,level,
            dispel_scroll=using_scroll)
        if using_scroll or _countercasting_has_value(state,request): return request
    return None


def _countercasting_has_value(state,request):
    """Bounded automatic tactic, using only the prepared pool before its roll.

    Score net CV reduction plus a small benefit for forcing a caster pool die;
    discount the probability of an own Miscast. These are tactical weights,
    not book probabilities or a prediction of the actual die values.
    """
    from math import comb
    from towr.domain.magic_willpower_models import guarded_magic_willpower_test
    from towr.domain.pc_tactical_models import _distribution
    from towr.domain.test_models import _expected_initial_roll_parameters,TestQuality,OpposedSide
    window=state.casting_window
    remaining=(window.reactions[-1].comparison.contribution if window.reactions
        else window.start.execution.casting.latest_roll_successes)
    previous=window.start.request.casting_request.state.casting_successes
    guarded=guarded_magic_willpower_test(request)
    distribution=_distribution(guarded)
    tie=_countercasting_tie(state,window.start.actor_id,request.actor_id)
    benefit=0.
    for successes,chance in enumerate(distribution):
        after=(1 if tie.winner is OpposedSide.INITIATOR else 0) if successes==remaining and successes>0 else max(0,remaining-successes)
        benefit+=chance*((min(2,previous+remaining)-min(2,previous+after))/2
            + .35*(successes>remaining))
    parameters=_expected_initial_roll_parameters(guarded)
    dice,threshold=parameters[5:7]
    qualities={value.quality for value in guarded.quality_modifiers}
    nine_probability=.1
    if qualities=={TestQuality.GRIM}:
        nine_probability+=.01*(threshold-int(9<=threshold))
    elif qualities=={TestQuality.GLORIOUS}:
        nine_probability+=.01*(10-threshold-int(9>threshold))
    capacity=request.wizard_level-request.state.miscast_dice
    risk=sum(comb(dice,n)*nine_probability**n*(1-nine_probability)**(dice-n)
        for n in range(capacity+1,dice+1))
    return benefit>risk+1e-12


from towr.domain.pc_opposed_test_models import pc_opposed_tie_break as _countercasting_tie


def complete_pc_countercasting(state,test,decline=None,glorious=None):
    from towr.domain.magic_willpower_models import guarded_magic_willpower_test,MagicWillpowerTestResult
    from towr.domain.dispeller_countercasting_models import (DispellerCountercastingRequest,
        DispellerCountercastingReaction,DispellerCountercastingProjection)
    from towr.domain.pc_taal_ring_models import casting_source_level
    from towr.domain.pc_fate_test_models import validate_pc_test_fate
    request=next_pc_countercasting_request(state)
    if request is None or expected_countercasting_miscast(state) is not None:
        raise ValueError('there is no lawful next countercasting reaction')
    guarded=guarded_magic_willpower_test(request)
    if request.actor_id in state.source.pc_activation_order:
        effective,_=validate_pc_test_fate(state,request.actor_id,Skill.WILLPOWER,guarded,test,decline,glorious)
    else:
        if decline is not None or glorious is not None or test.honour_bound is not None:
            raise ValueError('NPC reactions cannot inherit PC Fate')
        effective=guarded
    # The generic receipt owns its nine lock; keep only original other locks.
    funded=replace(request,test=replace(effective,reroll_locks=request.test.reroll_locks))
    result=MagicWillpowerTestResult(funded,test)
    window=state.casting_window; start=window.start
    reaction=DispellerCountercastingReaction(request.id+':reaction',result,True,True,
        _countercasting_tie(state,start.actor_id,request.actor_id))
    previous=window.reactions[-1].comparison.source.reactions if window.reactions else ()
    casting_source=start.request.casting_request
    if start.glorious is not None:
        casting_source=replace(casting_source,test=replace(start.glorious.test,
            reroll_locks=casting_source.test.reroll_locks))
    comparison=DispellerCountercastingProjection(DispellerCountercastingRequest(
        start.request.id+':countercasting',state.source.id,state.round_state.round_number,
        casting_source,start.execution.casting,casting_source_level(state,start.actor_id,start.request.casting_request),
        (*previous,reaction)))
    return PcCountercastingProof(request,result,comparison,decline,glorious)


def expected_countercasting_miscast(state):
    """Journal-backed queue; caster overflow is released first by Commit.

    A cleanup is accepted only by the existing native Magic projector after
    the actual table roll and all its effects. No boolean settlement or fake
    replacement of an overflowing Willpower receipt is permitted.
    """
    if state.magic_pending is not None or state.pending or state.pending_wound is not None: return None
    from towr.domain.pc_magic_models import PcMagicCleanupProof
    from towr.domain.magic_models import MiscastPreparationRequest
    from towr.rules.miscast_resolution import prepare_miscast
    from towr.domain.pc_magic_actor_models import actor_magic_state
    cleaned={p.source_id for p in state.history if type(p) is PcMagicCleanupProof}
    for proof in state.history:
        if type(proof) is not PcCountercastingProof or proof.result.roll_request is None: continue
        if proof.request.id in cleaned: continue
        if state.casting_window is not None and _caster_overflow(state): return None
        preparation=prepare_miscast(MiscastPreparationRequest(proof.request.id+':prepare',
            proof.result.roll_request,actor_magic_state(state,proof.actor_id)))
        return PcCountercastingMiscastProof(proof.request.id,preparation)
    return None


def project_pc_casting_window(state, proof):
    return _project_pc_casting_window(state,proof,lambda **updates:replace(state,**updates))


def project_pc_casting_window_updates(state, proof):
    """Canonical Casting phases for the enclosing Faith/body journal owner."""
    return _project_pc_casting_window(state,proof,lambda **updates:updates)


def _project_pc_casting_window(state, proof, materialize):
    from towr.domain.pc_melee_result_models import _ready,pc_is_casting_action,validate_pc_melee_source_types
    from towr.domain.pc_magic_models import (
        build_pc_casting_request, guarded_casting_test, casting_test_actor_updates,
        casting_pending, consume_magic_modifiers,
    )
    from towr.domain.pc_magic_actor_models import actor_magic_update
    from towr.domain.pc_fate_test_models import validate_pc_test_fate

    def same(actual, expected):
        if actual != expected:
            raise ValueError('Casting phase changed its actual frozen Test, actor or source')
        validate_pc_melee_source_types(actual,expected)

    if state.pending or state.pending_wound is not None or state.magic_pending is not None:
        raise ValueError('mandatory actual consequences must finish before Casting continuation')
    if type(proof) in (PcCastingCommitProof,PcCountercastingProof,PcSmashOpposition):
        from towr.domain.pc_investigation_models import select_casting_observation
        if select_casting_observation(state) is not None:
            raise ValueError('resolve the approved observation before continuing the actual Casting Test')
    if type(proof) is PcSmashOpposition:
        if next_pc_countercasting_request(state) is not None or expected_countercasting_miscast(state) is not None:
            raise ValueError('actual magical reactions finish before Smash opposition')
        expected,fate = complete_smash_opposition(state,proof.test,proof.fate_decline,proof.glorious)
        same(proof,expected)
        from towr.domain.pc_melee_result_models import _party_update,pc_after_test
        from towr.domain.pc_npc_champion_models import npc_champion_after_test,npc_champion_updates
        from towr.domain.pc_actor_models import pc_actor_injury
        from towr.domain.injury_models import CharacterInjuryState
        updates = {}
        actor = proof.actor_id
        if actor in state.source.pc_activation_order:
            updates['party'] = _party_update(state,actor,injury=pc_after_test(state,actor),fate=fate)
        elif type(pc_actor_injury(state,actor)) is CharacterInjuryState:
            updates.update(npc_champion_updates(state,actor,injury=npc_champion_after_test(
                state,actor,pc_actor_injury(state,actor))))
        return materialize(history=(*state.history,proof),
            casting_window=replace(state.casting_window,opposition=proof),**updates)
    if type(proof) is PcCountercastingMiscastProof:
        same(proof,expected_countercasting_miscast(state))
        from towr.domain.pc_magic_models import PcMagicPending
        preparation=proof.preparation
        actor=preparation.follow_ups[-1].target_id
        return materialize(history=(*state.history,proof),
            magic_pending=PcMagicPending(actor,proof.reaction_id,(),preparation.follow_ups[-1]),
            **actor_magic_update(state,actor,preparation.state))
    if type(proof) is PcCountercastingProof:
        same(proof,complete_pc_countercasting(state,proof.result.test,proof.fate_decline,proof.glorious))
        from towr.domain.pc_melee_result_models import _party_update,pc_after_test
        updates=actor_magic_update(state,proof.actor_id,proof.result.state)
        if proof.actor_id in state.source.pc_activation_order:
            from towr.domain.magic_willpower_models import guarded_magic_willpower_test
            _,fate=validate_pc_test_fate(state,proof.actor_id,Skill.WILLPOWER,
                guarded_magic_willpower_test(proof.request),proof.result.test,proof.fate_decline,proof.glorious)
            updates['party']=_party_update(state,proof.actor_id,injury=pc_after_test(state,proof.actor_id),
                fate=fate,magic=proof.result.state)
        else:
            from towr.domain.pc_npc_champion_models import npc_champion_after_test,npc_champion_updates
            from towr.domain.pc_actor_models import pc_actor_injury
            from towr.domain.injury_models import CharacterInjuryState
            injury=pc_actor_injury(state,proof.actor_id)
            if type(injury) is CharacterInjuryState:
                updates.update(npc_champion_updates(state,proof.actor_id,
                    injury=npc_champion_after_test(state,proof.actor_id,injury)))
        # The two independent banks must merge without replacing other PCs.
        caster=state.casting_window.start.actor_id
        from towr.domain.pc_taal_ring_models import is_ring_cast,merge_ring_casting_state
        from towr.domain.pc_magic_actor_models import actor_magic_state
        magic=proof.comparison.state
        if is_ring_cast(state.casting_window.start.request.casting_request):
            magic=merge_ring_casting_state(actor_magic_state(state,caster),magic)
        updates.update(actor_magic_update(state,caster,magic,prior_updates=updates))
        return materialize(history=(*state.history,proof),**updates,
            casting_window=replace(state.casting_window,reactions=(*state.casting_window.reactions,proof)),
            magic_modifiers=consume_magic_modifiers(state.magic_modifiers,proof))
    if type(proof) is PcCastingTestProof:
        _ready(state)
        if not pc_is_casting_action(state):
            raise ValueError('Casting Test cannot replace the actually selected action')
        expected = build_pc_casting_request(state)
        same(proof.request,expected)
        test = proof.execution.casting.test
        if proof.actor_id in state.source.pc_activation_order:
            _,fate = validate_pc_test_fate(state,proof.actor_id,Skill.WILLPOWER,
                guarded_casting_test(expected.casting_request),test,proof.fate_decline,proof.glorious)
        else:
            if proof.fate_decline is not None or proof.glorious is not None or test.honour_bound is not None:
                raise ValueError('NPC Casting Test cannot receive PC Fate')
            from towr.domain.talent_test_source import validate_completed_talent_test
            validate_completed_talent_test(guarded_casting_test(expected.casting_request),test)
            fate = None
        same(proof,complete_pc_casting_test(state,test,proof.fate_decline,proof.glorious))
        raw = proof.execution.casting
        magic = replace(raw.state,miscast_dice=raw.state.miscast_dice+raw.miscast_dice_added)
        from towr.domain.pc_taal_ring_models import is_ring_cast
        updates = casting_test_actor_updates(state,proof.actor_id,magic,fate,intent=proof.intent,
            ring=is_ring_cast(expected.casting_request))
        return materialize(history=(*state.history,proof),round_state=proof.execution.state,
            casting_window=PcCastingWindow(proof),
            magic_modifiers=consume_magic_modifiers(state.magic_modifiers,proof),**updates)
    if type(proof) is not PcCastingCommitProof:
        raise TypeError('unknown Casting continuation proof')
    same(proof,build_pc_casting_commit(state))
    start = state.casting_window.start
    from towr.domain.pc_actor_models import pc_active_actor_ids
    turn=state.round_state.active_turn
    if (state.round_state.round_number != start.execution.state.round_number
            or (turn is not None and turn.actor_id != start.actor_id)
            or (turn is None and start.actor_id in pc_active_actor_ids(state))):
        raise ValueError('Casting cannot commit after replacing its actual turn')
    result = proof.casting
    magic = result.preparation.preparation.state if result.preparation is not None else result.post_test.state
    from towr.domain.pc_taal_ring_models import is_ring_cast,merge_ring_casting_state
    from towr.domain.pc_magic_actor_models import actor_magic_state
    if is_ring_cast(start.request.casting_request):
        magic=merge_ring_casting_state(actor_magic_state(state,proof.actor_id),magic,miscast=result.preparation is not None)
    from towr.domain.pc_magic_source_models import PcSpellId
    history=(*state.history,proof)
    armour_updates={}
    if result.spell_id is PcSpellId.OAKEN_SHIELD:
        from towr.domain.pc_ongoing_spell_models import refresh_ongoing_npc_resilience
        armour_updates=refresh_ongoing_npc_resilience(state,history)
    # No round_state/body/Fate/Test-consumption update: reactions own their
    # real changes, and the action was already executed by the Test phase.
    return materialize(history=history,casting_window=None,magic_pending=casting_pending(result,state),
        **armour_updates,**actor_magic_update(state,proof.actor_id,magic))
