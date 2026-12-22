"""Vampire fangs, Dark Arts and Curse of Lahmia (GM1.1 VII170)."""
from dataclasses import dataclass, field, replace

from towr.domain.condition_models import Condition, EffectClassification
from towr.domain.injury_models import CharacterInjuryState, injury_is_defeated
from towr.domain.npc_spellcasting_models import NpcSpellcastingKind

VAMPIRE_FANGS_RULE_ID='RULE-NPC-MAGIC:vampire-fangs'
LAHMIA_RULE_ID='RULE-NPC-MAGIC:curse-of-lahmia'
VAMPIRE_FEARSOME_RULE_ID='RULE-NPC-MAGIC:vampire-fearsome'
DARK_ARTS_RULE_ID='RULE-NPC-MAGIC:dark-arts'


def vampire_source(support):
    return getattr(support,'spellcasting',None) is NpcSpellcastingKind.VAMPIRE


def actor_vampire(state,actor):
    if actor in state.source.pc_activation_order:
        return False
    from towr.domain.pc_npc_psychology_models import actor_npc_support
    return vampire_source(actor_npc_support(state,actor))


def vampire_fangs_profile(strength,brawn):
    from towr.domain.npc_attack_preparation_models import NpcAttackProfile
    from towr.domain.attack_models import DamageProfile
    from towr.domain.test_models import Skill,InlineProfile
    from towr.domain.ranged_weapon_profiles import RangedWeaponRange
    return NpcAttackProfile('vampire-fangs',VAMPIRE_FANGS_RULE_ID,Skill.BRAWN,InlineProfile(strength,brawn),
        DamageProfile(max(1,strength-1)),RangedWeaponRange.CLOSE,RangedWeaponRange.CLOSE,None)


def vampire_fearsome_effects(state,actor,skill,*,mounted_attack=False):
    from towr.domain.attack_models import ConditionAfterGiveGroundSpec
    from towr.domain.test_models import Skill
    if mounted_attack or skill not in (Skill.MELEE,Skill.BRAWN) or not actor_vampire(state,actor):
        return ()
    return (ConditionAfterGiveGroundSpec(Condition.BROKEN,VAMPIRE_FEARSOME_RULE_ID,
        EffectClassification.PSYCHOLOGICAL),)


def _fangs_attack(proof):
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types
    return (type(proof) in pc_kernel_attack_types() and proof.weapon_intent.natural_attack is not None
        and proof.weapon_intent.natural_attack.source_rule_id==VAMPIRE_FANGS_RULE_ID)


def _eligible_blood(state,target):
    from towr.domain.pc_necromancy_models import _undead_identity
    from towr.domain.pc_daemon_rift_models import manifested_daemon
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.swarm_models import is_swarm_injury
    undead=_undead_identity(state,target)[0]
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    living=undead is False
    if undead is None:
        if target in state.source.pc_activation_order:
            living=True
        else:
            source=pc_actor_npc_snapshot(state,target).definition.generated_components
            facts=getattr(source,'talent_facts',None)
            living=(getattr(facts,'origin',None) is not None or state.source.battlefield is not None
                and target in state.source.battlefield.beasts_and_monsters)
    return living and manifested_daemon(state,target) is None and not is_swarm_injury(pc_actor_injury(state,target))


def selected_vampire_fangs(state,actor):
    """Feed when hurt or when a new blood-fuelled Casting benefit is useful."""
    if not actor_vampire(state,actor):
        return None
    from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_npc_snapshot
    from towr.domain.pc_monstrosity_attack_models import natural_target_available
    from towr.domain.pc_battlefield_movement_models import _enemies
    snapshot=pc_actor_npc_snapshot(state,actor)
    profile=next((row for row in snapshot.definition.attacks if row.source_rule_id==VAMPIRE_FANGS_RULE_ID
        and row.id in snapshot.state.available_attack_ids),None)
    if profile is None:
        return None
    injury=pc_actor_injury(state,actor)
    if injury_is_defeated(injury) or (not any(not wound.healed for wound in injury.wounds) and available_dark_arts(state,actor)):
        return None
    targets=_enemies(state,actor)
    if any(_eligible_blood(state,target) and natural_target_available(state,actor,target,profile) for target in targets):
        return profile
    return None


@dataclass(frozen=True, slots=True)
class VampireFangWound:
    actor_id: str
    target_id: str
    attack_id: str
    wound_id: str
    accepted_index: int

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.actor_id,self.target_id,self.attack_id,self.wound_id)) or self.actor_id==self.target_id:
            raise ValueError('Vampire feeding requires its actual distinct bite victim and Wound identity')
        if type(self.accepted_index) is not int or self.accepted_index<0:
            raise ValueError('Vampire feeding requires its actual accepted Wound position')


def _fang_wounds(state):
    from towr.domain.pc_demigryph_models import pc_kernel_resolution
    from towr.domain.pc_melee_result_models import PcWoundCompletionProof
    from towr.domain.wound_lifecycle_models import CharacterWoundLifecycleOutcome
    from towr.domain.pc_martyr_models import PcMartyrWoundProof
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    history=tuple(pc_melee_proof_event(row) for row in state.history)
    attacks=[]
    for index,proof in enumerate(history):
        if _fangs_attack(proof) and _eligible_blood(state,proof.request.target_id):
            result=pc_kernel_resolution(proof)
            attacks.append(proof)
            if result.profile_wound is not None and result.profile_wound.wounds_inflicted:
                yield VampireFangWound(proof.request.actor_id,proof.request.target_id,proof.request.id,
                    result.profile_wound.request_id,index)
        elif type(proof) is PcWoundCompletionProof and proof.completion.outcome is CharacterWoundLifecycleOutcome.ACCEPTED:
            roll=proof.completion.source_request.roll
            target=roll.source_request.target_id
            transferred=next((row for row in reversed(history[:index]) if type(row) is PcMartyrWoundProof and row.result==roll),None)
            for attack in reversed(attacks):
                result=pc_kernel_resolution(attack)
                if attack.request.target_id==target and (result.pending_character_wound==roll
                        or transferred is not None and transferred.target_id==target and result.deferred_character_wound==transferred.obligation):
                    yield VampireFangWound(attack.request.actor_id,target,attack.request.id,proof.completion.request_id,index)
                    break


@dataclass(frozen=True, slots=True)
class PcVampireFeedingProof:
    wound: VampireFangWound
    before: CharacterInjuryState
    independent_conditions: frozenset[Condition]
    sequence: int | None = field(init=False)
    injury: CharacterInjuryState = field(init=False)

    def __post_init__(self):
        from towr.domain.pc_npc_necromancy_models import _healable_character_wound
        from towr.domain.pc_staunch_models import _character_staunch
        if type(self.wound) is not VampireFangWound or type(self.before) is not CharacterInjuryState:
            raise TypeError('Vampire feeding requires actual bite wound and Champion body')
        replace(self.wound);replace(self.before)
        if self.before.dead:
            raise ValueError('dead Vampire cannot drink')
        if type(self.independent_conditions) is not frozenset or any(type(row) is not Condition for row in self.independent_conditions):
            raise TypeError('Vampire healing retains independent Conditions')
        sequence=_healable_character_wound(self.before)
        after=self.before if sequence is None else _character_staunch(self.before,sequence,True,self.independent_conditions)
        object.__setattr__(self,'sequence',sequence)
        object.__setattr__(self,'injury',after)

    @property
    def actor_id(self): return self.wound.actor_id
    @property
    def id(self): return self.wound.wound_id+':vampire-feeding'


def expected_vampire_feeding(state):
    from towr.domain.npc_support_models import npc_support_source
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or not any(vampire_source(npc_support_source(row.definition))
                for row in (*state.source.npc_sources,*(row.source.initial_snapshot for row in state.reinforcements)))):
        return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_prayer_effect_models import _independent_conditions
    from towr.domain.pc_condition_recover_models import active_transient_conditions
    from towr.domain.pc_hit_condition_models import active_hit_condition_sources
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    done={proof.wound.wound_id for row in state.history if type(proof:=pc_melee_proof_event(row)) is PcVampireFeedingProof}
    for wound in _fang_wounds(state):
        if wound.wound_id in done or injury_is_defeated(pc_actor_injury(state,wound.actor_id)):
            continue
        actor=wound.actor_id
        independent=(_independent_conditions(state,actor)|active_transient_conditions(state,actor)
            |frozenset(row.condition for row in active_hit_condition_sources(state,{actor})))
        return PcVampireFeedingProof(wound,pc_actor_injury(state,actor),independent)
    return None


def project_vampire_feeding(state,proof):
    if type(proof) is not PcVampireFeedingProof or proof!=expected_vampire_feeding(state):
        raise ValueError('Vampire feeding lost or repeated its actual accepted bite Wound')
    from towr.domain.pc_actor_models import pc_actor_character_body
    from towr.domain.pc_prayer_projection import put_pc_prayer_healed_body
    updates={}
    actor=proof.actor_id
    body=pc_actor_character_body(state,actor)
    put_pc_prayer_healed_body(state,updates,actor,proof.injury,body.terminal_body)
    return updates


def available_dark_arts(state,actor):
    from towr.domain.pc_countercasting_models import PcCastingTestProof
    from towr.domain.pc_magic_models import PcCastingProof
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    for row in reversed(state.history):
        proof=pc_melee_proof_event(row)
        if type(proof) in (PcCastingTestProof,PcCastingProof) and proof.actor_id==actor:
            return False
        if type(proof) is PcVampireFeedingProof and proof.actor_id==actor:
            return True
    return False


@dataclass(frozen=True, slots=True)
class MorrVampireFeeding:
    battle_id: str
    proof: PcVampireFeedingProof

    def __post_init__(self):
        if (type(self.battle_id) is not str or not self.battle_id.strip() or type(self.proof) is not PcVampireFeedingProof
                or self.proof!=replace(self.proof) or self.proof.injury==self.proof.before):
            raise ValueError('Morr feeding requires its actual accepted bite healing')
    @property
    def target_id(self): return self.proof.actor_id
    @property
    def source_id(self): return self.proof.id
    @property
    def previous_state(self): return self.proof.before
    @property
    def state(self): return self.proof.injury
    @property
    def wound_sequence(self): return self.proof.sequence


def vampire_feeding_morr_receipt(before,proof):
    return MorrVampireFeeding(before.source.id,proof) if proof.injury!=proof.before else None
