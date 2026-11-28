"""Refresh one native Morr contact from explicit observations and real moves.

The journal supplies the canonical bodies/items after admitted combat
transitions, including actual hand use during standard Recover.
No Condition or profile defeat is treated as proof of unconsciousness or death.
"""
from dataclasses import dataclass,replace

from towr.domain.faith_morr_contact_models import MorrContactSnapshot,observe_morr_contact
from towr.domain.faith_morr_death_models import MorrMortalityLedger,append_morr_mortality
from towr.domain.injury_models import CharacterInjuryState
from towr.domain.pc_actor_models import pc_actor_injury,pc_actor_inventory
from towr.domain.pc_faith_models import PcFaithActor,fold_pc_faith_actors
from towr.domain.pc_faith_observation_models import (
    PcFaithGmJudgementProof,PcFaithGmConsciousnessProof,PcMorrReleaseProof,
)
from towr.domain.pc_hand_use_models import pc_actor_usable_hands
from towr.domain.pc_faith_movement_models import PcFaithFreeMoveResult
from towr.domain.pc_tool_models import actor_tools


_OBSERVATIONS=(PcFaithGmJudgementProof,PcFaithGmConsciousnessProof,PcMorrReleaseProof,PcFaithFreeMoveResult)


@dataclass(frozen=True,slots=True)
class _MorrPhysicalView:
    previous:object
    party:tuple
    enemies:tuple
    def participant(self,actor):return next(row for row in self.party if row.actor_id==actor)
    def enemy(self,actor):return next(row for row in self.enemies if row.state.actor_id==actor)
    def __getattr__(self,name):return getattr(self.previous,name)


def _observe_morr_contacts(physical_state,proof,faith_actors,protections,*,battlefield=None,
        physical_party=None,physical_enemies=None)->tuple[MorrMortalityLedger,...]:
    """Physical queries only; the native owner supplies the admitted prefix.

    The journal owner supplies canonical after-tuples from the actual
    before-source; this read-only view does not construct a late native frame.
    """
    from towr.domain.pc_melee_result_models import PcMeleeState
    from towr.domain.pc_faith_combat_models import faith_combat_proof_types,faith_combat_proof_id
    if type(physical_state) is not PcMeleeState:
        raise TypeError('Morr observations require their actual native physical state')
    current=_MorrPhysicalView(physical_state,
        physical_state.party if physical_party is None else physical_party,
        physical_state.enemies if physical_enemies is None else physical_enemies)
    if type(current.party) is not tuple or type(current.enemies) is not tuple:
        raise TypeError('Morr physical context retains its canonical actor tuples')
    hand_actor=None
    from towr.domain.pc_melee_result_models import PcRecoverProof
    if type(proof) is PcRecoverProof:
        from towr.domain.pc_ally_recover_models import project_pc_standard_recover
        if project_pc_standard_recover(physical_state,proof.result.source_request,proof.result).used_hands:
            hand_actor=proof.result.source_request.actor_id
    combat=type(proof) in faith_combat_proof_types()
    if type(proof) not in _OBSERVATIONS and not combat:
        raise TypeError('Morr observations require an explicit native GM or release proof')
    replace(proof)
    proof_id=faith_combat_proof_id(proof,physical_state) if combat else proof.id
    if type(faith_actors) is not tuple or any(type(row) is not PcFaithActor for row in faith_actors):
        raise TypeError('Morr observations retain the exact native Faith actor tuple')
    for row in faith_actors:
        if replace(row)!=row:raise ValueError('Morr observations changed a canonical Faith actor')
    if len({row.actor_id for row in faith_actors})!=len(faith_actors):
        raise ValueError('Morr observations cannot duplicate a Faith actor')
    if type(protections) is not tuple or any(type(row) is not MorrMortalityLedger for row in protections):
        raise TypeError('Morr observations retain their complete immutable protection bank')
    if len(protections)>1:
        raise ValueError('multiple Morr protections require the future shared mortality owner')
    updated=[]
    for protection in protections:
        if replace(protection)!=protection:
            raise ValueError('Morr observation protection differs from its actual mortality prefix')
        contact=protection.current_contact
        activation=contact.activation
        if protection.battle_id!=physical_state.source.id:
            raise ValueError('Morr observation protection belongs to another actual battle')
        owner=next((row for row in faith_actors if row.actor_id==activation.actor_id),None)
        if owner is None:
            raise ValueError('Morr observation cannot replace its actual acquired Faith owner')
        fact=owner.current_consciousness
        if fact is None:
            raise ValueError('Morr contact requires its explicit current consciousness fact')
        conscious=fact.conscious
        consciousness_source=fact.id
        injury=pc_actor_injury(current,owner.actor_id)
        if type(injury) is CharacterInjuryState and injury.dead:
            conscious=False
            consciousness_source=proof_id
        touching=contact.latest.touching_confirmed
        if hand_actor==owner.actor_id:touching=False
        if type(proof) is PcMorrReleaseProof and proof.instance_id==activation.instance_id:
            if proof.actor_id!=activation.actor_id:
                raise ValueError('Morr release cannot borrow another actor\'s invocation')
            touching=False
        snapshot=MorrContactSnapshot(proof_id+':contact:'+activation.instance_id,owner.actor_id,
            protection.target_id,physical_state.battlefield if battlefield is None else battlefield,
            pc_actor_inventory(current,owner.actor_id),
            actor_tools(current,owner.actor_id),pc_actor_usable_hands(current,owner.actor_id),
            conscious,consciousness_source,touching,proof_id,owner.observance)
        updated.append(append_morr_mortality(protection,observe_morr_contact(contact,snapshot)))
    return tuple(updated)


def observe_pc_morr_context(state,proof,faith_actors)->tuple[MorrMortalityLedger,...]:
    """Observe the actual BEFORE frame with precisely the AFTER Faith fold."""
    from towr.domain.pc_melee_result_models import PcMeleeState
    if type(state) is not PcMeleeState:
        raise TypeError('Morr context requires the actual preceding native frame')
    if type(proof) not in _OBSERVATIONS:
        raise TypeError('Morr context requires an explicit native observation or movement proof')
    replace(proof)
    if state.faith_actors!=fold_pc_faith_actors(state.source,state.history):
        raise ValueError('Morr context received a stale preceding Faith actor bank')
    expected=fold_pc_faith_actors(state.source,(*state.history,proof))
    if type(faith_actors) is not tuple or faith_actors!=expected:
        raise ValueError('Morr observations must use the exact subsequent native Faith fold')
    if type(proof) is PcFaithFreeMoveResult:
        from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
        if proof.request.source!=state:
            raise ValueError('Morr movement must retain its actual preceding native frame')
        validate_pc_melee_source_types(proof.request.source,state)
    return _observe_morr_contacts(state,proof,faith_actors,state.morr_protections,
        battlefield=proof.battlefield if type(proof) is PcFaithFreeMoveResult else state.battlefield)
