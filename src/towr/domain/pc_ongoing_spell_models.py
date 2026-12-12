"""Native, source-bound ongoing effects and paid Dispeller continuations.

PG1.4 VIII163 Oaken Shield is the first executable ongoing-effect dependency.
Initial spells are explicit GM facts, never fabricated pre-combat action rolls.
"""
from __future__ import annotations
from dataclasses import dataclass,replace,field
from typing import TYPE_CHECKING

from towr.domain.magic_models import SpellDuration
from towr.domain.pc_magic_source_models import OAKEN_SHIELD, PcSpellId
from towr.domain.ongoing_spell_models import (OngoingSpellInstance,OngoingSpellStatus,
    OngoingSpellLifetimeSnapshot,OngoingDispelRequest,OngoingDispelResult,DISPELLER_RULE_ID)
from towr.domain.magic_willpower_models import (MagicWillpowerTestRequest,MagicWillpowerTestResult,
    MagicWillpowerPurpose,guarded_magic_willpower_test)
from towr.domain.magic_models import MiscastPreparationResult,MiscastPoolResolutionResult
from towr.domain.action_execution_models import SkippedCastingTestAfterActionResult
from towr.domain.turn_models import CombatRoundState,CombatActionKind,ImproviseKind
from towr.domain.test_models import Skill

if TYPE_CHECKING:
    from towr.domain.pc_bound_object_source import PcBoundWeaponSeed
    from towr.domain.pc_melee_result_models import PcFateDecline
    from towr.domain.fate_models import FateGloriousSpendResult

def active_hammerhand_effect(state, actor_id):
    from towr.domain.pc_ongoing_lifetime_models import active_hammerhand_effect as active
    return active(state, actor_id)


@dataclass(frozen=True,slots=True)
class PcInitialOngoingSpell:
    instance: OngoingSpellInstance
    gm_confirmation_id: str
    accessible_actor_ids: tuple[str,...]
    bound_object: PcBoundWeaponSeed | None = field(default=None,kw_only=True)

    def __post_init__(self):
        if type(self.instance) is not OngoingSpellInstance: raise TypeError('initial spell requires its full canonical instance')
        replace(self.instance)
        if type(self.gm_confirmation_id) is not str or not self.gm_confirmation_id.strip():
            raise TypeError('previously cast spell needs its actual GM confirmation')
        if (type(self.accessible_actor_ids) is not tuple or
                any(type(actor) is not str or not actor.strip() for actor in self.accessible_actor_ids)
                or len(set(self.accessible_actor_ids))!=len(self.accessible_actor_ids)):
            raise TypeError('dispel access needs distinct actual actor IDs')
        if self.instance.preflight.definition!=OAKEN_SHIELD:
            raise ValueError('this native effect bank currently executes Oaken Shield only')
        preflight=self.instance.preflight
        if (preflight.id!=self.instance.id+':preflight' or preflight.source.resolution_id!=self.instance.id+':cast'
                or preflight.source.rule_id!='RULE-MAGIC-004:cast-or-wait'
                or preflight.rule_id!='RULE-MAGIC-005:spell-schema'):
            raise ValueError('initial GM spell source must retain its canonical instance-derived source IDs')
        if self.bound_object is not None:
            from towr.domain.pc_bound_object_source import PcBoundWeaponSeed
            if type(self.bound_object) is not PcBoundWeaponSeed:
                raise TypeError('bound initial spell requires its exact semantic physical source')
            replace(self.bound_object)
        if (self.bound_object is None)!=(self.instance.bound_object is None):
            raise ValueError('bound spell reference and its complete GM physical source must occur together')
        targets=tuple(target.target_id for target in preflight.affected_targets)
        if (preflight.selected_target_id!=self.instance.caster_id
                or self.instance.caster_id not in targets
                or len(targets)>preflight.source.base_potency+1):
            raise ValueError('Oaken Shield affects its caster and at most Potency allies')


def validate_initial_ongoing_spells(source):
    from towr.domain.pc_magic_actor_models import source_actor_wizard
    from towr.domain.turn_models import CombatSide
    if type(source.ongoing_spells) is not tuple: raise TypeError('initial ongoing spells must retain their full ordered sources')
    actors=(*source.pc_activation_order,*source.npc_activation_order)
    seen=set(); effects=set()
    def side(actor):
        return CombatSide.PLAYERS_AND_ALLIES if actor in source.pc_activation_order else source.enemy(actor).state.side
    for row in source.ongoing_spells:
        if type(row) is not PcInitialOngoingSpell: raise TypeError('ongoing effects need typed GM/cast sources')
        replace(row); instance=row.instance
        if instance.battle_id!=source.id or instance.id in seen: raise ValueError('initial spell belongs to a foreign or repeated instance')
        seen.add(instance.id)
        if row.bound_object is not None:
            permission=row.bound_object.bind(source,instance.id)
            _same(instance.bound_object,permission.object_source.reference)
        if instance.caster_id not in actors: raise ValueError('initial caster must belong to the actual roster')
        wizard=source_actor_wizard(source,instance.caster_id)
        if wizard is None or 'battle_magic' not in wizard.lores:
            raise ValueError('Oaken Shield initial caster requires its real Battle Magic knowledge')
        if not set(row.accessible_actor_ids)<=set(actors): raise ValueError('GM access names an absent actor')
        for target in instance.preflight.affected_targets:
            actor=target.target_id
            if actor not in actors or side(actor) is not side(instance.caster_id):
                raise ValueError('Oaken Shield targets its caster and actual allies')
            if actor not in source.pc_activation_order and source.enemy(actor).definition.generated_components is None:
                raise ValueError('initial spell armour requires a real physical armour source for each NPC')
            _same(target.potency_modifiers,oaken_potency_modifiers(source,actor))
            if (actor in source.pc_activation_order and source.participant(actor).armour is None
                    and source.participant(actor).armour_worn is None):
                raise ValueError('Oaken Shield needs an explicit physical wearing fact for a legacy PC')
        for effect in instance.execution.follow_ups:
            if effect.resolution_id in effects: raise ValueError('ongoing effects cannot alias another instance source')
            effects.add(effect.resolution_id)


def oaken_potency_modifiers(source,actor):
    from towr.domain.pc_magic_models import talent_spell_potency_modifiers
    talents=(source.participant(actor).talents if actor in source.pc_activation_order else source.enemy(actor).definition.talents)
    return talent_spell_potency_modifiers(talents)


def _spell_ended_ids(source,history):
    from towr.domain.pc_bound_object_models import PcBoundSpellCompletionProof
    ended=set()
    for proof in history:
        if type(proof) is PcOngoingDispelCommitProof and proof.result.end_request is not None:
            ended.add(proof.result.source.instance.id)
        elif type(proof) is PcOngoingBattleEndProof:
            ended.update(proof.instance_ids)
        elif type(proof) is PcBoundSpellCompletionProof:
            ended.add(proof.result.source.instance.id)
    return ended


def ongoing_armour_sources(state,actor_id,*,history=None):
    rows=getattr(state.source,'ongoing_spells',())
    actual_history=state.history if history is None else history
    ended=_spell_ended_ids(state.source,actual_history) if rows else ()
    initial=tuple(row for row in rows if row.instance.id not in ended
        and any(effect.target_id==actor_id for effect in row.instance.execution.follow_ups))
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    native=tuple(cast.ongoing_origin.instance for cast in completed_casting_proofs(actual_history)
        if cast.spell_id is PcSpellId.OAKEN_SHIELD and cast.ongoing_origin is not None
        and any(effect.target_id==actor_id for effect in cast.ongoing_origin.instance.execution.follow_ups))
    if not native:return initial
    ended=_spell_ended_ids(state.source,actual_history) if not rows else ended
    return (*initial,*(instance for instance in native if instance.id not in ended))


def armour_spell_instance(source):
    if type(source) is PcInitialOngoingSpell:
        return source.instance
    if type(source) is OngoingSpellInstance and source.preflight.definition==OAKEN_SHIELD:
        return source
    raise TypeError('spell armour requires its complete Oaken Shield source')


def ongoing_armour_resilience_from_sources(base,sources,*,worn):
    from towr.domain.attack_models import ResilienceProfile
    if type(base) is not ResilienceProfile or type(worn) is not bool or type(sources) is not tuple:
        raise TypeError('spell armour requires actual resilience, worn fact and ordered full sources')
    replace(base)
    for row in sources:replace(row)
    if len({armour_spell_instance(row).id for row in sources})!=len(sources):
        raise ValueError('spell armour cannot duplicate an instance')
    # C29: independent instances, maximum same-spell bonus, not their sum.
    bonus=(1 if worn else 2) if sources else 0
    return replace(base,bonus=base.bonus+bonus,armoured=True) if bonus else base


def ongoing_armour_resilience(state,actor_id,base):
    from towr.domain.pc_armour_models import actor_armour
    from towr.domain.armour_models import armour_is_worn
    sources=ongoing_armour_sources(state,actor_id)
    if not sources:return base
    equipment=actor_armour(state,actor_id)
    if equipment is not None:
        worn = armour_is_worn(equipment)
    elif actor_id in state.source.pc_activation_order:
        member = state.source.participant(actor_id)
        worn = member.armour_worn is True or member.pc.armour_bonus > 0
    else:
        from towr.domain.pc_npc_source_registry import pc_npc_actor_ids, pc_npc_source
        from towr.domain.pc_actor_models import pc_actor_npc_snapshot
        original = (pc_npc_source(state, actor_id) if actor_id in pc_npc_actor_ids(state)
            else pc_actor_npc_snapshot(state, actor_id))
        profile = original.definition.resilience
        # A supplied numeric profile describes single-bonus Shield protection
        # separately via the original held-Shield fact.
        worn = profile.is_armoured and (not original.state.holds_shield
            or profile.bonus - profile.non_armour_bonus > 1)
    return ongoing_armour_resilience_from_sources(base,sources,worn=worn)


def initial_ongoing_npc_snapshots(source,snapshots):
    from towr.domain.armour_models import armour_is_worn
    rows=[]
    for enemy in snapshots:
        actor=enemy.state.actor_id
        effects=tuple(row for row in source.ongoing_spells
            if any(effect.target_id==actor for effect in row.instance.execution.follow_ups))
        if effects:
            worn=armour_is_worn(enemy.definition.generated_components.armour)
            resilience=ongoing_armour_resilience_from_sources(enemy.state.current_resilience,effects,worn=worn)
            enemy=replace(enemy,state=replace(enemy.state,current_resilience=resilience))
        rows.append(enemy)
    return tuple(rows)


@dataclass(frozen=True,slots=True)
class PcOngoingDispelTestProof:
    instance_id: str
    round_state: CombatRoundState
    slot_index: int
    request: MagicWillpowerTestRequest
    result: MagicWillpowerTestResult
    fate_decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None

    @property
    def actor_id(self):return self.request.actor_id


@dataclass(frozen=True,slots=True)
class PcOngoingMaintenanceProof:
    request: MagicWillpowerTestRequest
    result: MagicWillpowerTestResult
    fate_decline: PcFateDecline | None = None
    glorious: FateGloriousSpendResult | None = None

    @property
    def actor_id(self):return self.request.actor_id


@dataclass(frozen=True,slots=True)
class PcOngoingDispelWindow:
    start: PcOngoingDispelTestProof
    maintenance: PcOngoingMaintenanceProof | None = None


@dataclass(frozen=True,slots=True)
class PcOngoingDispelCommitProof:
    result: OngoingDispelResult
    live_effect_target_ids:tuple[str,...]=()
    skipped_casting:SkippedCastingTestAfterActionResult | None=None
    dispelling_pool:MiscastPoolResolutionResult | None=None

    def __post_init__(self):
        if type(self.result) is not OngoingDispelResult:raise TypeError('dispel commit requires its actual complete result')
        _same(self.result,replace(self.result))
        if (type(self.live_effect_target_ids) is not tuple
                or any(type(actor) is not str for actor in self.live_effect_target_ids)
                or len(set(self.live_effect_target_ids))!=len(self.live_effect_target_ids)
                or not set(self.live_effect_target_ids)<={effect.target_id for effect in self.result.source.instance.execution.follow_ups}):
            raise ValueError('dispel intervention must retain actual distinct spell recipients')
        source=self.result.source
        start=PcOngoingDispelTestProof(source.instance.id,source.round_state,source.slot_index,
            source.dispelling.source,source.dispelling)
        consumed=() if self.skipped_casting is None else self.skipped_casting.previous_consumed_action_execution_ids
        skipped,pool=_dispel_action_pool(start,self.result,consumed)
        _same(self.skipped_casting,skipped);_same(self.dispelling_pool,pool)

    @property
    def actor_id(self):return self.result.source.dispelling.source.actor_id


@dataclass(frozen=True,slots=True)
class PcOngoingMiscastProof:
    action_id: str
    actor_id: str
    preparation: MiscastPreparationResult


@dataclass(frozen=True,slots=True)
class PcOngoingBattleEndProof:
    round_state:CombatRoundState
    instance_ids:tuple[str,...]
    effect_ids:tuple[str,...]
    reason:str='no_opposing_active_side'


ONGOING_PROOFS=(PcOngoingDispelTestProof,PcOngoingMaintenanceProof,PcOngoingDispelCommitProof,
    PcOngoingMiscastProof,PcOngoingBattleEndProof)


def _same(actual,expected):
    from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
    if actual!=expected:raise ValueError('ongoing spell transition changed its actual source, Test or action')
    validate_pc_melee_source_types(actual,expected)


def _has_runtime_dispel_access(scene):
    return scene is not None and (bool(scene.runtime_dispel_access)
        or any(spell.duration is not None and spell.duration.accessible_actor_ids for spell in scene.petty_spells))


def _dispel_sources(state):
    has_runtime_access = _has_runtime_dispel_access(state.source.battlefield)
    if not state.source.ongoing_spells and not has_runtime_access:
        return ()
    ended = _spell_ended_ids(state.source,state.history)
    declared = tuple(row for row in state.source.ongoing_spells if row.instance.id not in ended)
    if not has_runtime_access:
        return declared
    from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
    return (*declared,*(row for row in pc_cast_spell_lifetimes(state) if row.accessible_actor_ids and row.active))


def _row(state,instance_id):
    row=next((row for row in _dispel_sources(state) if row.instance.id==instance_id),None)
    if row is None:
        raise ValueError('spell instance is absent or already ended')
    return row


def _attempts(state,instance_id):
    return tuple(proof.result for proof in state.history if type(proof) is PcOngoingDispelCommitProof
        and proof.result.source.instance.id==instance_id)


def _willpower_request(state,actor,identifier,purpose):
    from towr.domain.pc_magic_actor_models import actor_wizard,actor_magic_state,actor_willpower_test
    wizard=actor_wizard(state,actor)
    return MagicWillpowerTestRequest(identifier,actor,purpose,
        actor_willpower_test(state,actor,identifier+':willpower',magical_reaction=True,magical_purpose=purpose),
        actor_magic_state(state,actor),0 if wizard is None else wizard.wizard_level)


def ongoing_dispel_test_id(state,actor,instance_id):
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    return pc_melee_action_id(state,actor)+':dispelling:'+str(len(instance_id))+':'+instance_id


def build_ongoing_dispel_test(state,instance_id):
    from towr.domain.talent_actor_models import actor_has_talent
    from towr.domain.talent_catalog import TalentId
    from towr.domain.pc_actor_models import pc_actor_injury,pc_active_actor_ids
    from towr.domain.condition_models import Condition
    row=_row(state,instance_id);turn=state.round_state.active_turn
    if turn is None:raise ValueError('Dispelling requires an actual active turn')
    actor=turn.actor_id
    if (actor not in pc_active_actor_ids(state) or not actor_has_talent(state,actor,TalentId.DISPELLER)
            or actor not in row.accessible_actor_ids or pc_actor_injury(state,actor).conditions.has(Condition.DEFENCELESS)):
        raise ValueError('Dispelling requires actual Talent, life, ability and explicit GM access')
    if not turn.action_slots:raise ValueError('Dispelling requires its actually reserved Ability action')
    slot=turn.action_slots[-1];decl=slot.declaration
    if (slot.closed or decl.kind is not CombatActionKind.IMPROVISE
            or decl.improvise_kind is not ImproviseKind.ABILITY or decl.improvise_approach_id!=DISPELLER_RULE_ID):
        raise ValueError('Dispelling cannot borrow another action slot')
    previous=_attempts(state,instance_id)
    if previous and previous[-1].progress.completed:raise ValueError('completed Dispelling cannot be paid twice')
    if selected_ongoing_dispel(state)!=instance_id:
        raise ValueError('Dispelling must retain its actual pre-roll selected spell instance')
    identifier=ongoing_dispel_test_id(state,actor,instance_id)
    request=_willpower_request(state,actor,identifier,MagicWillpowerPurpose.DISPELLING)
    from towr.domain.pc_action_help_models import AssistedAction, apply_action_help
    return replace(request,test=apply_action_help(state,actor,AssistedAction.DISPEL,Skill.WILLPOWER,request.test))


@dataclass(frozen=True,slots=True)
class PcOngoingDispelChoice:
    instance_id:str
    utility:float


def _risk(request):
    from math import comb
    from towr.domain.test_models import _expected_initial_roll_parameters,TestQuality
    guarded=guarded_magic_willpower_test(request)
    dice,threshold=_expected_initial_roll_parameters(guarded)[5:7]
    qualities={value.quality for value in guarded.quality_modifiers}
    p=.1
    if qualities=={TestQuality.GRIM}:p+=.01*(threshold-int(9<=threshold))
    elif qualities=={TestQuality.GLORIOUS}:p+=.01*(10-threshold-int(9>threshold))
    capacity=request.wizard_level-request.state.miscast_dice
    return sum(comb(dice,n)*p**n*(1-p)**(dice-n) for n in range(capacity+1,dice+1))


def _caster_within_long(state,caster,dispeller):
    from towr.domain.pc_actor_models import pc_actor_side
    from towr.domain.pc_battlefield_models import battlefield_range
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    from towr.domain.pc_short_opening_models import pc_enemy_range
    if caster==dispeller:return True
    return (battlefield_range(state.battlefield,caster,dispeller) is not RangedWeaponRange.EXTREME
        if state.battlefield is not None else True if pc_actor_side(state,caster) is pc_actor_side(state,dispeller)
        else pc_enemy_range(state,caster,dispeller) is not RangedWeaponRange.EXTREME)


def _maintenance_candidate(state,row,dispeller,identifier):
    from towr.domain.pc_actor_models import pc_active_actor_ids,pc_actor_injury
    from towr.domain.condition_models import Condition
    from towr.domain.pc_magic_actor_models import actor_wizard_level,actor_magic_capable,actor_magic_state
    actor=row.instance.caster_id
    if actor==dispeller or actor not in pc_active_actor_ids(state):return None
    if pc_actor_injury(state,actor).conditions.has(Condition.DEFENCELESS):return None
    within=_caster_within_long(state,actor,dispeller)
    if not within or not actor_magic_capable(state,actor) or actor_magic_state(state,actor).miscast_dice>actor_wizard_level(state,actor):return None
    return _willpower_request(state,actor,identifier,MagicWillpowerPurpose.MAINTAINING)


def _affected_by_dispel(state,row,actor,alive):
    from towr.domain.pc_actor_models import pc_actor_side
    if row.instance.preflight.definition==OAKEN_SHIELD:
        targets = tuple(effect.target_id for effect in row.instance.execution.follow_ups
            if effect.target_id in alive and pc_actor_side(state,effect.target_id) is not pc_actor_side(state,actor))
        return sum(1/len(ongoing_armour_sources(state,target)) for target in targets)
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_improvised_spell_models import PcPettySpell, PettyEffect
    cast, = completed_casting_proofs((state.history[row.creation_history_index],))
    if cast.spell_id is PcSpellId.IGNITE_MISSILES:
        from towr.domain.pc_ignite_missiles_models import ignite_missiles_remaining
        batches = {batch.id: batch for batch in state.source.battlefield.ignite_missiles}
        return sum(
            batch.recipient_id in alive and pc_actor_side(state,batch.recipient_id) is not pc_actor_side(state,actor)
            and ignite_missiles_remaining(state,batch,effect,row.creation_history_index) > 0
            for effect in row.active_effects for batch in (batches[effect.target_id],))
    if cast.spell_id is PcSpellId.FLAMING_SWORD:
        from towr.domain.pc_fire_spell_models import live_flaming_weapon_holders
        holders = live_flaming_weapon_holders(state,{effect.target_id for effect in row.active_effects},alive)
        return sum(pc_actor_side(state,holder) is not pc_actor_side(state,actor) for holder in holders)
    from towr.domain.pc_magic_source_models import ENVIRONMENT_SPELLS
    if cast.spell_id in (*ENVIRONMENT_SPELLS,PcSpellId.SUMMON_EARTH_SPIRIT):
        return float(pc_actor_side(state,row.instance.caster_id) is not pc_actor_side(state,actor))
    if cast.spell_id in (PcSpellId.FLEETFOOT,PcSpellId.RALLY,PcSpellId.HAMMERHAND,PcSpellId.FIERY_AEGIS):
        return sum(effect.target_id in alive and pc_actor_side(state,effect.target_id) is not pc_actor_side(state,actor)
            for effect in row.active_effects)
    if type(cast.spell_id) is PcPettySpell and cast.spell_id.effect is PettyEffect.HAZARD:
        return float(pc_actor_side(state,row.instance.caster_id) is not pc_actor_side(state,actor))
    condition_ids = {source.source_id for source in state.magic_modifiers
        if source.target_id in alive and pc_actor_side(state,source.target_id) is pc_actor_side(state,actor)}
    return sum(effect.resolution_id in condition_ids for effect in row.active_effects)


def choose_ongoing_dispel(state,actor):
    """Pre-roll bounded value of removing actual enemy protection per action."""
    from towr.domain.pc_actor_models import pc_active_actor_ids,pc_actor_injury
    from towr.domain.talent_actor_models import actor_has_talent
    from towr.domain.talent_catalog import TalentId
    from towr.domain.condition_models import Condition
    from towr.domain.pc_tactical_models import _distribution
    from towr.domain.pc_countercasting_models import _countercasting_tie
    from towr.domain.test_models import OpposedSide
    if (actor not in pc_active_actor_ids(state) or not actor_has_talent(state,actor,TalentId.DISPELLER)
            or pc_actor_injury(state,actor).conditions.has(Condition.DEFENCELESS)):return None
    alive=set(pc_active_actor_ids(state));best=None
    for row in _dispel_sources(state):
        if actor not in row.accessible_actor_ids:continue
        attempts=_attempts(state,row.instance.id)
        if attempts and attempts[-1].progress.completed:continue
        effective=_affected_by_dispel(state,row,actor,alive)
        if not effective:continue
        request=_willpower_request(state,actor,'tactics:dispelling:'+row.instance.id,MagicWillpowerPurpose.DISPELLING)
        if request.state.miscast_dice>request.wizard_level:continue
        own=_distribution(guarded_magic_willpower_test(request))
        maintenance=_maintenance_candidate(state,row,actor,'tactics:maintaining:'+row.instance.id)
        opposition=(1.,) if maintenance is None else _distribution(guarded_magic_willpower_test(maintenance))
        tie=_countercasting_tie(state,actor,row.instance.caster_id)
        mean=sum(p*q*((1 if tie.winner is OpposedSide.INITIATOR else 0) if a==b and a>0 else max(0,a-b))
            for a,p in enumerate(own) for b,q in enumerate(opposition))
        remaining=row.instance.casting_value-(attempts[-1].progress.accumulated_successes if attempts else 0)
        value=1.2*effective*min(1.,mean/remaining)-_risk(request)
        if value>0 and (best is None or value>best.utility+1e-12):best=PcOngoingDispelChoice(row.instance.id,value)
    return best


def selected_ongoing_dispel(state):
    turn=state.round_state.active_turn
    if turn is None or not _dispel_sources(state):return None
    if turn.actor_id not in (*state.source.pc_activation_order,*state.source.npc_activation_order):return None
    if turn.action_slots and not turn.action_slots[-1].closed:
        if turn.action_slots[-1].declaration.improvise_approach_id!=DISPELLER_RULE_ID:return None
        choice=choose_ongoing_dispel(state,turn.actor_id)
        return None if choice is None else choice.instance_id
    if turn.actor_id in state.source.pc_activation_order:
        from towr.domain.pc_tactical_models import select_pc_tactic
        return select_pc_tactic(state).dispel_instance_id
    from towr.domain.pc_magic_actor_models import npc_magic_tactic
    _,baseline=npc_magic_tactic(state,turn.actor_id,with_utility=True)
    choice=choose_ongoing_dispel(state,turn.actor_id)
    return choice.instance_id if choice is not None and choice.utility>baseline+1e-12 else None


def is_ongoing_dispel_action(state):
    turn=state.round_state.active_turn
    if turn is None:return False
    if turn.action_slots and not turn.action_slots[-1].closed:
        declaration=turn.action_slots[-1].declaration
        return declaration.improvise_approach_id==DISPELLER_RULE_ID
    return selected_ongoing_dispel(state) is not None


def _complete_magic_test(state,request,test,decline,glorious):
    from towr.domain.pc_fate_test_models import validate_pc_test_fate
    if request.actor_id in state.source.pc_activation_order:
        effective,_=validate_pc_test_fate(state,request.actor_id,Skill.WILLPOWER,
            guarded_magic_willpower_test(request),test,decline,glorious)
    else:
        if decline is not None or glorious is not None or test.honour_bound is not None:
            raise ValueError('NPC magical Willpower cannot inherit PC Fate')
        effective=guarded_magic_willpower_test(request)
    funded=replace(request,test=replace(effective,reroll_locks=request.test.reroll_locks))
    return MagicWillpowerTestResult(funded,test)


def complete_ongoing_dispel_test(state,instance_id,test,decline=None,glorious=None):
    request=build_ongoing_dispel_test(state,instance_id)
    return PcOngoingDispelTestProof(instance_id,state.round_state,state.round_state.active_turn.action_slots[-1].index,
        request,_complete_magic_test(state,request,test,decline,glorious),decline,glorious)


def next_ongoing_maintenance(state):
    window=state.ongoing_dispel_window
    if window is None or window.maintenance is not None:return None
    start=window.start;row=_row(state,start.instance_id);actor=row.instance.caster_id
    if start.result.test.effective_successes==0:return None
    request=_maintenance_candidate(state,row,start.actor_id,start.request.id+':maintaining')
    if request is None:return None
    from towr.domain.pc_tactical_models import _distribution
    from towr.domain.pc_countercasting_models import _countercasting_tie
    from towr.domain.test_models import OpposedSide
    from towr.domain.pc_actor_models import pc_active_actor_ids
    raw=start.result.test.effective_successes
    previous=_attempts(state,start.instance_id)
    remaining=row.instance.casting_value-(previous[-1].progress.accumulated_successes if previous else 0)
    tie=_countercasting_tie(state,start.actor_id,actor)
    saved=sum(chance*(min(remaining,raw)-min(remaining,
        (1 if tie.winner is OpposedSide.INITIATOR else 0) if raw==successes and raw>0 else max(0,raw-successes)))/remaining
        for successes,chance in enumerate(_distribution(guarded_magic_willpower_test(request))))
    live=set(pc_active_actor_ids(state))
    benefit=_affected_by_dispel(state,row,start.actor_id,live)
    return request if 1.2*benefit*saved>_risk(request)+1e-12 else None


def complete_ongoing_maintenance(state,test,decline=None,glorious=None):
    request=next_ongoing_maintenance(state)
    if request is None:raise ValueError('there is no actual selected maintenance reaction')
    return PcOngoingMaintenanceProof(request,_complete_magic_test(state,request,test,decline,glorious),decline,glorious)


def build_ongoing_dispel_commit(state):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_countercasting_models import _countercasting_tie
    from towr.domain.test_models import TieBreak,OpposedSide
    window=state.ongoing_dispel_window
    if window is None or next_ongoing_maintenance(state) is not None:
        raise ValueError('actual pending maintenance must finish before dispel contribution')
    start=window.start;row=_row(state,start.instance_id)
    source=OngoingDispelRequest(start.request.id+':execute',row.instance,
        OngoingSpellLifetimeSnapshot(start.request.id+':active',row.instance.id,state.source.id,OngoingSpellStatus.ACTIVE),
        start.round_state,start.slot_index,pc_actor_injury(state,start.actor_id).conditions,
        start.result,_caster_within_long(state,row.instance.caster_id,start.actor_id),
        _countercasting_tie(state,start.actor_id,row.instance.caster_id) if window.maintenance is not None
            else TieBreak('RULE-TEST-006',OpposedSide.INITIATOR),
        window.maintenance.result if window.maintenance is not None else None,
        _attempts(state,start.instance_id))
    from towr.domain.pc_actor_models import pc_active_actor_ids
    live=set(pc_active_actor_ids(state))
    result=OngoingDispelResult(source)
    from towr.domain.pc_magic_models import PcMagicInterruptionProof
    consumed=tuple(p.source_action_id for p in state.history if type(p) is PcMagicInterruptionProof)
    consumed=(*consumed,*(p.result.action.id for p in state.history
        if type(p) is PcOngoingDispelCommitProof and p.skipped_casting is not None))
    skipped,pool=_dispel_action_pool(start,result,consumed)
    effects = row.instance.execution.follow_ups if type(row) is PcInitialOngoingSpell else row.active_effects
    return PcOngoingDispelCommitProof(result,
        tuple(effect.target_id for effect in effects if effect.target_id in live),skipped,pool)


def _dispel_action_pool(start,result,consumed=()):
    """One final own pool, preserving both Nine and paid interruption sources.

    Finish the actual pair first (C28). When its own Willpower already
    overflowed, derive the whole action atomically from the original safe
    pool rather than adding to a pending Miscast or losing the skipped die.
    """
    original=start.request.state
    if original.casting_lore_id is None:return None,start.result.pool_resolution
    from towr.domain.action_execution_models import SkippedCastingTestAfterActionRequest
    from towr.rules.casting_interruption_resolution import resolve_skipped_casting_test_after_action
    from towr.domain.magic_models import MiscastPoolIncreaseRequest,MiscastPoolIncreaseSourceKind,MiscastPoolResolutionRequest
    from towr.rules.miscast_pool_resolution import resolve_miscast_pool_increase
    skipped=resolve_skipped_casting_test_after_action(SkippedCastingTestAfterActionRequest(
        result.action.id+':skipped-casting',start.actor_id,result.action,original,start.request.wizard_level,consumed))
    if not start.result.miscast_dice_added:return skipped,skipped.miscast_pool
    aggregate=MiscastPoolIncreaseRequest(result.action.id+':own-magic-increase',start.actor_id,
        start.result.miscast_dice_added+skipped.source.amount,MiscastPoolIncreaseSourceKind.ACTION,
        result.action.id,skipped.source.rule_id)
    pool=resolve_miscast_pool_increase(MiscastPoolResolutionRequest(result.action.id+':own-magic-pool',
        aggregate,original,start.request.wizard_level))
    return skipped,pool


def expected_ongoing_miscast(state):
    if not state.source.ongoing_spells and not _has_runtime_dispel_access(state.source.battlefield):
        return None
    if state.ongoing_dispel_window is not None or state.magic_pending is not None or state.pending or state.pending_wound is not None:
        return None
    from towr.domain.pc_magic_models import PcMagicCleanupProof
    from towr.domain.pc_magic_actor_models import actor_magic_state
    from towr.domain.magic_models import MiscastPreparationRequest
    from towr.rules.miscast_resolution import prepare_miscast
    cleaned={p.source_id for p in state.history if type(p) is PcMagicCleanupProof}
    for proof in state.history:
        if type(proof) is not PcOngoingDispelCommitProof:continue
        own=proof.result.source.dispelling
        requests=[(own.source.id,own.source.actor_id,
            None if proof.dispelling_pool is None else proof.dispelling_pool.roll_request)]
        maintenance=proof.result.source.maintaining
        if maintenance is not None:requests.append((maintenance.source.id,maintenance.source.actor_id,maintenance.roll_request))
        for source_id,actor_id,roll_request in requests:
            if roll_request is None:continue
            identifier=source_id+':mandatory-miscast'
            if identifier in cleaned:continue
            preparation=prepare_miscast(MiscastPreparationRequest(identifier+':prepare',roll_request,
                actor_magic_state(state,actor_id)))
            return PcOngoingMiscastProof(identifier,actor_id,preparation)
    return None


def expected_ongoing_battle_end(state):
    scene = state.source.battlefield
    timed = scene is not None and any(spell.duration is not None and spell.duration.caster_turns is None
        for spell in scene.petty_spells)
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    timed = timed or any(cast.spell_id in (PcSpellId.OAKEN_SHIELD,PcSpellId.FIERY_AEGIS,PcSpellId.SUMMON_EARTH_SPIRIT)
        for cast in completed_casting_proofs(state.history))
    if not state.source.ongoing_spells and not timed:return None
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.ongoing_dispel_window is not None or state.casting_window is not None
            or expected_ongoing_miscast(state) is not None):return None
    from towr.domain.pc_countercasting_models import expected_countercasting_miscast
    if expected_countercasting_miscast(state) is not None:return None
    from towr.domain.pc_reinforcement_end_models import _outcome
    if _outcome(state) is None:return None
    ended=_spell_ended_ids(state.source,state.history)
    from towr.domain.pc_ongoing_lifetime_models import pc_cast_spell_lifetimes
    instances = (*tuple(row.instance for row in state.source.ongoing_spells
        if row.instance.id not in ended and row.instance.duration is SpellDuration.BATTLE),
        *tuple(row.origin.instance for row in pc_cast_spell_lifetimes(state) if timed
            if not row.ended and row.origin.instance.duration is SpellDuration.BATTLE))
    return (PcOngoingBattleEndProof(state.round_state,tuple(instance.id for instance in instances),
        tuple(effect for instance in instances for effect in instance.effect_ids)) if instances else None)


def _test_updates(state,proof):
    from towr.domain.pc_magic_actor_models import actor_magic_update
    from towr.domain.pc_fate_test_models import validate_pc_test_fate
    from towr.domain.pc_melee_result_models import _party_update,pc_after_test
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import CharacterInjuryState
    actor=proof.actor_id;updates=actor_magic_update(state,actor,proof.result.state)
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    injury=(pc_injury_after_hand_use(state,actor,CombatActionKind.IMPROVISE,())
        if type(proof) is PcOngoingDispelTestProof else pc_actor_injury(state,actor))
    if actor in state.source.pc_activation_order:
        _,fate=validate_pc_test_fate(state,actor,Skill.WILLPOWER,guarded_magic_willpower_test(proof.request),
            proof.result.test,proof.fate_decline,proof.glorious)
        updates['party']=_party_update(state,actor,injury=pc_after_test(state,actor,injury),fate=fate,magic=proof.result.state)
    elif type(pc_actor_injury(state,actor)) is CharacterInjuryState:
        from towr.domain.pc_npc_champion_models import npc_champion_after_test,npc_champion_updates
        updates.update(npc_champion_updates(state,actor,injury=npc_champion_after_test(state,actor,injury)))
    return updates


class _OngoingView:
    def __init__(self,state,history):self._state=state;self.history=history
    def __getattr__(self,name):return getattr(self._state,name)


def refresh_ongoing_npc_resilience(state,history):
    from towr.domain.pc_npc_resilience_models import npc_current_resilience
    view=_OngoingView(state,history)
    def body(snapshot):
        return replace(snapshot,state=replace(snapshot.state,
            current_resilience=npc_current_resilience(view,snapshot.state.actor_id)))
    return dict(enemies=tuple(body(row) for row in state.enemies),
        companions=tuple(replace(row,snapshot=body(row.snapshot)) for row in state.companions),
        summons=tuple(row if row.vanished else replace(row,snapshot=body(row.snapshot)) for row in state.summons),
        reinforcements=tuple(row if row.departed else replace(row,snapshot=body(row.snapshot)) for row in state.reinforcements))


def project_ongoing_step(state,proof):
    return replace(state,**project_ongoing_step_updates(state,proof))


def project_ongoing_step_updates(state,proof):
    from towr.domain.pc_melee_result_models import _ready
    from towr.domain.pc_magic_models import consume_magic_modifiers,PcMagicPending
    from towr.domain.pc_magic_actor_models import actor_magic_update
    if state.pending or state.pending_wound is not None or state.magic_pending is not None:
        raise ValueError('mandatory real effects must finish before ongoing spell continuation')
    history=(*state.history,proof)
    if type(proof) is PcOngoingBattleEndProof:
        _same(proof,expected_ongoing_battle_end(state))
        return dict(history=history,**refresh_ongoing_npc_resilience(state,history))
    if type(proof) is PcOngoingDispelTestProof:
        _ready(state)
        _same(proof,complete_ongoing_dispel_test(state,proof.instance_id,proof.result.test,proof.fate_decline,proof.glorious))
        return dict(history=history,ongoing_dispel_window=PcOngoingDispelWindow(proof),
            magic_modifiers=consume_magic_modifiers(state.magic_modifiers,proof),**_test_updates(state,proof))
    if type(proof) is PcOngoingMaintenanceProof:
        _same(proof,complete_ongoing_maintenance(state,proof.result.test,proof.fate_decline,proof.glorious))
        return dict(history=history,ongoing_dispel_window=replace(state.ongoing_dispel_window,maintenance=proof),
            magic_modifiers=consume_magic_modifiers(state.magic_modifiers,proof),**_test_updates(state,proof))
    if type(proof) is PcOngoingDispelCommitProof:
        _same(proof,build_ongoing_dispel_commit(state))
        _same(state.round_state,state.ongoing_dispel_window.start.round_state)
        # Ending the instance first changes only its derived protection; all
        # other spell sources, physical equipment and actual Wounds survive.
        magic=(proof.result.source.dispelling.state if proof.dispelling_pool is None else proof.dispelling_pool.state)
        return dict(history=history,round_state=proof.result.round_state,ongoing_dispel_window=None,
            **refresh_ongoing_npc_resilience(state,history),**actor_magic_update(state,proof.actor_id,magic))
    if type(proof) is PcOngoingMiscastProof:
        _same(proof,expected_ongoing_miscast(state))
        return dict(history=history,magic_pending=PcMagicPending(proof.actor_id,proof.action_id,(),
            proof.preparation.follow_ups[-1]),**actor_magic_update(state,proof.actor_id,proof.preparation.state))
    raise TypeError('unknown ongoing spell proof')


def validate_ongoing_state(state):
    from towr.domain.pc_bound_object_models import validate_bound_object_history
    validate_bound_object_history(state)
    pending=None
    for proof in state.history:
        if type(proof) is PcOngoingDispelTestProof:
            if pending is not None:raise ValueError('another dispel attempt cannot replace the actual pending Test')
            pending=PcOngoingDispelWindow(proof)
        elif type(proof) is PcOngoingMaintenanceProof:
            if pending is None or pending.maintenance is not None:raise ValueError('maintenance is detached or repeated')
            pending=replace(pending,maintenance=proof)
        elif type(proof) is PcOngoingDispelCommitProof:
            if pending is None:raise ValueError('ongoing dispel commit lost its actual Test')
            _same(proof,replace(proof))
            _same(proof.result.source.dispelling,pending.start.result)
            _same(proof.result.source.maintaining,pending.maintenance.result if pending.maintenance is not None else None)
            _same(proof.result.source.round_state,pending.start.round_state)
            if proof.result.source.instance.id!=pending.start.instance_id:raise ValueError('dispel commit replaced its actual spell')
            pending=None
    _same(state.ongoing_dispel_window,pending)
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    if state.source.ongoing_spells or any(cast.spell_id is PcSpellId.OAKEN_SHIELD
            for cast in completed_casting_proofs(state.history)):
        from towr.domain.pc_npc_resilience_models import npc_current_resilience
        for enemy in state.enemies:_same(enemy.state.current_resilience,npc_current_resilience(state,enemy.state.actor_id))
