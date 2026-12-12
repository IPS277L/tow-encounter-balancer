"""Explicit book profile-Wound effects and the Official's actual Broken-turn boundary."""
from __future__ import annotations

from towr.domain.injury_models import injury_is_defeated
from towr.domain.pc_demigryph_models import pc_kernel_attack_types

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from towr.domain.condition_models import Condition
from towr.domain.injury_models import ProfileInjuryState, ProfileNpcType, ProfileStateChangeRequest
from towr.domain.npc_roster_models import NpcDefinition
from towr.domain.pc_npc_catalog import validate_pc_book_npc_definition

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


OFFICIAL_DEFINITION_ID = 'pc-book-npc:empire_official_dagger'
OFFICIAL_DEFINITION_IDS = (OFFICIAL_DEFINITION_ID,'pc-book-npc:empire_official_pistol')
OFFICIAL_BROKEN_RULE_ID = 'RULE-PROFILE-TALABEC-007:first-wound-broken'
ELF_MERCHANT_DEFINITION_ID = 'pc-book-npc:elf_merchant_jewelled_blade'
CENTIGOR_DEFINITION_ID = 'pc-book-npc:centigor_spear'
_FIRST_WOUND_DRAINED_DEFINITIONS = (
    'faith:white-wolf',
    'pc-book-npc:white_wolf_clamping_jaws',
    'pc-book-npc:empire_knight_lance',
    'pc-book-npc:empire_knight_lance_shield',
    'pc-book-npc:knight_white_wolf_hammer',
    'pc-book-npc:big_un_choppas',
    'pc-book-npc:big_un_spear_shield',
    'pc-book-npc:big_un_spear',
    'pc-book-npc:bear_sweeping_claws',
    'pc-book-npc:bear_crushing_weight',
    'pc-book-npc:demigryph',
    'pc-book-npc:white_wolf_rending_claws',
)


def _first_wound(change: ProfileStateChangeRequest) -> bool:
    return (type(change) is ProfileStateChangeRequest and type(change.npc_type) is ProfileNpcType
        and change.npc_type is ProfileNpcType.BRUTE and type(change.previous_wounds) is int
        and change.previous_wounds==0 and type(change.current_wounds) is int and change.current_wounds==1
        and type(change.defeated) is bool and not change.defeated)


def _broken_source(actor_id: str, attack_id: str) -> str:
    return f'{OFFICIAL_BROKEN_RULE_ID}:{actor_id}:{attack_id}'


@dataclass(frozen=True, slots=True)
class PcNpcBrokenTurnUnsupported:
    actor_id: str
    source_id: str
    attack_id: str
    profile_change: ProfileStateChangeRequest
    reason: str = 'npc_broken_turn'

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.actor_id,self.source_id,self.attack_id)):
            raise TypeError('Broken-turn stop requires its exact actor, source and Attack execution ID')
        if type(self.reason) is not str or self.reason!='npc_broken_turn':
            raise ValueError('Broken-turn stop requires its canonical reason')
        if not _first_wound(self.profile_change):
            raise ValueError('Broken-turn stop requires the actual undefeated Brute0-to-1 Wound change')
        if self.source_id!=_broken_source(self.actor_id,self.attack_id):
            raise ValueError('Broken-turn source must bind its rule, actor and actual Attack execution')


@dataclass(frozen=True, slots=True)
class PcNpcBrokenWaveTurnUnsupported:
    actor_id: str
    source_id: str
    wave_id: str
    profile_change: ProfileStateChangeRequest
    reason: str = 'npc_broken_turn'

    def __post_init__(self):
        if any(type(value) is not str or not value.strip()
                for value in (self.actor_id, self.source_id, self.wave_id)):
            raise TypeError('Broken wave stop requires its exact actor and wave source')
        if type(self.reason) is not str or self.reason != 'npc_broken_turn':
            raise ValueError('Broken wave stop requires its canonical reason')
        if not _first_wound(self.profile_change) or self.source_id != _broken_source(self.actor_id, self.wave_id):
            raise ValueError('Broken wave stop requires its actual first Wound source')


def official_profile_wound_state(definition: NpcDefinition, injury: ProfileInjuryState,
        change: ProfileStateChangeRequest) -> ProfileInjuryState:
    """Called only while acknowledging the actual mandatory profile-Wound receipt."""
    if definition.id not in OFFICIAL_DEFINITION_IDS:
        return injury
    validate_pc_book_npc_definition(definition)
    if not _first_wound(change):
        return injury
    if injury.wounds!=1 or injury.defeated:
        raise ValueError('Official first-Wound effect requires its actual updated injury')
    return replace(injury,conditions=injury.conditions.with_condition(Condition.BROKEN))


def elf_merchant_profile_wound_state(definition: NpcDefinition, injury: ProfileInjuryState,
        change: ProfileStateChangeRequest) -> ProfileInjuryState:
    """Apply the profile's new Staggered after the actual Wound removed the old condition."""
    if definition.id!=ELF_MERCHANT_DEFINITION_ID:
        return injury
    validate_pc_book_npc_definition(definition)
    if not _first_wound(change):
        return injury
    if injury.wounds!=1 or injury.defeated:
        raise ValueError('Elf Merchant first-Wound effect requires its actual updated injury')
    return replace(injury,conditions=injury.conditions.with_condition(Condition.STAGGERED))


def pc_npc_drained_profile_wound_state(definition: NpcDefinition,injury: ProfileInjuryState,
        change: ProfileStateChangeRequest) -> ProfileInjuryState:
    """Apply printed Brute Drained bands at their actual Wound acknowledgement."""
    if definition.id=='pc-book-npc:great_stag':
        validate_pc_book_npc_definition(definition)
        if (type(change) is not ProfileStateChangeRequest or type(change.npc_type) is not ProfileNpcType
                or change.npc_type is not ProfileNpcType.BRUTE or type(change.previous_wounds) is not int
                or type(change.current_wounds) is not int or type(change.defeated) is not bool):
            raise TypeError('Great Stag Drained requires its exact typed profile change')
        if change.previous_wounds!=1 or change.current_wounds!=2 or change.defeated:
            return injury
        if injury.wounds!=2 or injury.defeated:
            raise ValueError('Great Stag W2 Drained requires its actual updated injury')
        return replace(injury,conditions=injury.conditions.with_condition(Condition.DRAINED))
    if definition.id not in _FIRST_WOUND_DRAINED_DEFINITIONS:
        return injury
    from towr.domain.pc_npc_ability_models import validate_pc_npc_ability_definition
    validate_pc_npc_ability_definition(definition)
    if not _first_wound(change):
        return injury
    if injury.wounds!=1 or injury.defeated:
        raise ValueError('profile first-Wound Drained requires its actual updated injury')
    return replace(injury,conditions=injury.conditions.with_condition(Condition.DRAINED))


def pc_npc_wound_band_retains_drained(definition, injury):
    return type(injury) is ProfileInjuryState and (
        definition.id in _FIRST_WOUND_DRAINED_DEFINITIONS and injury.wounds >= 1
        or definition.id == 'pc-book-npc:great_stag' and injury.wounds >= 2)


def pc_npc_prone_profile_wound_state(definition: NpcDefinition,injury: ProfileInjuryState,
        change: ProfileStateChangeRequest) -> ProfileInjuryState:
    """Centigor falls Prone only while acknowledging its actual first Wound."""
    if definition.id != CENTIGOR_DEFINITION_ID:
        return injury
    validate_pc_book_npc_definition(definition)
    if not _first_wound(change):
        return injury
    if injury.wounds != 1 or injury.defeated:
        raise ValueError('Centigor first-Wound Prone requires its actual updated injury')
    return replace(injury,conditions=injury.conditions.with_condition(Condition.PRONE))


def pc_creature_profile_wound_state(source,injury,request,result):
    """Apply a canonical creature's own band at its actual Wound ACK.

    Generic Miracle arrivals inherit no White Wolf rule. The complete paid
    creature source and original Wound request/result authenticate that rule;
    unrelated Conditions already settled on the current body are retained.
    """
    from towr.domain.faith_summon_models import SummonedNpcSource,white_wolf_wound_application
    from towr.domain.pc_reinforcement_models import PcReinforcementSource
    from towr.domain.injury_models import ProfileWoundRequest,ProfileWoundResult,validate_profile_wound_result_provenance
    if type(source) not in (SummonedNpcSource,PcReinforcementSource):
        raise TypeError('creature Wound ACK requires its actual paid Prayer or Miracle source')
    if (type(injury) is not ProfileInjuryState or type(request) is not ProfileWoundRequest
            or type(result) is not ProfileWoundResult):
        raise TypeError('creature Wound ACK retains its exact current body and actual Wound pair')
    original=source.initial_snapshot.state.injury
    if (type(original) is not ProfileInjuryState or request.target_id!=source.actor_id
            or request.state.wound_limit!=original.wound_limit):
        raise ValueError('creature Wound ACK requires its actual source-bound profile body')
    validate_profile_wound_result_provenance(request,result)
    if (injury.wounds!=result.state.wounds or injury.wound_limit!=result.state.wound_limit
            or injury.defeated is not result.state.defeated):
        raise ValueError('creature Wound ACK changed its actual current injury')
    if type(source) is PcReinforcementSource and source.abilities is None:
        return injury
    application=white_wolf_wound_application(source,request,result)
    if application is None or application.blocked:return injury
    return replace(injury,conditions=injury.conditions.with_condition(application.condition))


def pc_creature_stagger_wound_state(state,actor,injury,request,result):
    """Actual non-Attack Wound owners share the same creature W1 component."""
    from towr.domain.pc_reinforcement_models import pc_reinforcement
    from towr.domain.pc_summon_registry_models import pc_summon
    creature=pc_reinforcement(state,actor) or pc_summon(state,actor)
    if creature is None or result.profile_wound is None:return injury
    from towr.rules.injury_resolution import profile_wound_request_for_impact
    source=replace(request.target_state,conditions=result.stagger.state)
    wound=profile_wound_request_for_impact(request,source)
    return pc_creature_profile_wound_state(creature.source,injury,wound,result.profile_wound)


def profile_wound_condition_sources(definition: NpcDefinition,injury: ProfileInjuryState,
        change: ProfileStateChangeRequest):
    """Printed Condition sources at an already authenticated actual ACK.

    The calling native receipt binds the health change. Masking unrelated
    flags here prevents a Portal/ailment flag becoming a printed Wound source.
    """
    from towr.domain.condition_models import ConditionState
    if type(injury) is not ProfileInjuryState or type(change) is not ProfileStateChangeRequest:
        raise TypeError('profile Condition sources retain the actual typed injury/change')
    intrinsic=replace(injury,conditions=ConditionState())
    for apply in (official_profile_wound_state,elf_merchant_profile_wound_state,
            pc_npc_drained_profile_wound_state,pc_npc_prone_profile_wound_state):
        intrinsic=apply(definition,intrinsic,change)
    return intrinsic.conditions.conditions


def pc_npc_broken_turn_unsupported(state: PcMeleeState) -> PcNpcBrokenTurnUnsupported | PcNpcBrokenWaveTurnUnsupported | None:
    """Keep the observed prefix; stop before a Broken Official's own unstarted turn."""
    combat = state.round_state
    if (state.pending or state.pending_wound is not None or combat.active_turn is not None
            or combat.round_complete or not state.live_party or not state.live_enemies):
        return None
    from towr.domain.pc_melee_result_models import PcAttackProof, PcProfileWoundProof, pc_melee_next_actor
    from towr.domain.pc_demigryph_models import PcDemigryphStrikeProof,pc_kernel_resolution
    actor = pc_melee_next_actor(state)
    from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
    if actor not in pc_npc_actor_ids(state):
        return None
    enemy = state.enemy(actor)
    if (enemy.definition.id not in OFFICIAL_DEFINITION_IDS or injury_is_defeated(enemy.state.injury)
            or not enemy.state.injury.conditions.has(Condition.BROKEN)):
        return None
    validate_pc_book_npc_definition(enemy.definition)
    if enemy.state.injury.wounds!=1:
        raise ValueError('live Broken Official must preserve its actual first Wound')
    attack = None
    cause = None
    from towr.domain.pc_warped_form_models import PcWarpedFormProfileProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingProfileProof,cleaving_wave_receipt
    wave_cause = False
    for index,proof in enumerate(state.history):
        if type(proof) is PcWarpedFormProfileProof and proof.target_id==actor and _first_wound(proof.source):
            if cause is not None:
                raise ValueError('Official first-Wound Broken was acknowledged twice')
            cause=(proof.activation_id,proof.source)
            wave_cause = True
        elif type(proof) is PcCleavingProfileProof and proof.target_id==actor and _first_wound(proof.source):
            wave,_=cleaving_wave_receipt(state.history[:index],proof)
            if proof.decision is not None:
                raise ValueError('living Broken Official cannot receive a defeat disposition')
            if cause is not None:
                raise ValueError('Official first-Wound Broken was acknowledged twice')
            cause=(wave.wave_id,proof.source)
            wave_cause=True
        if type(proof) in pc_kernel_attack_types():
            attack = proof
        elif (type(proof) is PcProfileWoundProof and attack is not None
                and attack.request.target_id==actor and _first_wound(proof.source)):
            wound=pc_kernel_resolution(attack).profile_wound
            if (proof.decision is not None or wound is None or proof.source!=wound.state_change):
                raise ValueError('Broken-turn cause lacks its exact profile-Wound acknowledgement')
            if cause is not None:
                raise ValueError('Official first-Wound Broken cause cannot be acknowledged twice')
            cause = (attack.request.id,proof.source)
    if cause is None:
        raise ValueError('Broken-turn stop lacks its actual first-Wound Attack and acknowledgement')
    from towr.domain.pc_npc_exit_models import pc_npc_exit_supported
    if pc_npc_exit_supported(state,actor):
        return None
    attack_id,change = cause
    if wave_cause:
        return PcNpcBrokenWaveTurnUnsupported(actor,_broken_source(actor,attack_id),attack_id,change)
    return PcNpcBrokenTurnUnsupported(actor,_broken_source(actor,attack_id),attack_id,change)
