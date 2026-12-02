"""Physical equipment, movement and committed prices from actual selected preparations."""

from dataclasses import replace
from towr.domain._pc_projection_common import _same
from towr.domain.condition_models import Condition
from towr.domain.injury_models import WoundRestriction
from towr.domain.pc_battlefield_manoeuvre_models import (
    BATTLEFIELD_MANOEUVRE_PROOFS, project_pc_battlefield_manoeuvre,
)
from towr.domain.pc_battlefield_movement_models import PcBattlefieldMoveProof
from towr.domain.pc_briarroot_weapon_models import (
    PcBriarrootWeaponApproachProof, PcBriarrootWeaponPickupProof, apply_briarroot_weapon_approach,
    apply_briarroot_weapon_pickup,
)
from towr.domain.pc_generated_talents import PcDefensiveStanceProof, PcWildAttackProof
from towr.domain.pc_heavy_wound_models import critical_for_action, critical_for_hand
from towr.domain.pc_melee_result_models import (
    _enemy_update, _party_update, _ready, pc_melee_selected_action,
)
from towr.domain.pc_net_models import PcNpcNetDrawProof
from towr.domain.pc_npc_shield_models import PcNpcShieldRecoverProof, npc_shield_pickup_updates
from towr.domain.pc_shield_models import (
    PcShieldApproachProof, PcShieldLocation, PcShieldReleaseProof, PcShieldState,
    pc_shield_approach_updates,
)
from towr.domain.pc_short_opening_models import PcNpcApproachProof
from towr.domain.pc_weapon_inventory import PcWeaponSwapProof, apply_pc_weapon_swap
from towr.domain.pc_weighted_net_models import (
    NET_PROOFS, PcNetApproachProof, PcNetIncidentalPickupProof, PcNetRecoverKind, PcNetReleaseProof,
    project_weighted_net_step,
)
from towr.domain.turn_models import CombatActionKind


def project_pc_ground_step(state,proof,finish,*,shield_approach,net_approach,incidental_net,recovery,weapon_approach,weapon_recovery,movement):
    scenario=state.source
    if type(proof) is PcShieldApproachProof:
        _same(proof, shield_approach, 'Shield approach changed its selected physical source')
        return finish(**pc_shield_approach_updates(state, proof))
    from towr.domain.pc_extinguish_models import PcExtinguishProof,pc_extinguish_selected,project_pc_extinguish
    if type(proof) is PcExtinguishProof:
        _ready(state)
        if not pc_extinguish_selected(state):
            raise ValueError('extinguishing changed the actual selected action')
        return finish(**project_pc_extinguish(state,proof))
    if type(proof) in NET_PROOFS:
        if type(proof) is PcNetApproachProof:
            _same(proof,net_approach,'Net approach changed its selected physical item')
        elif type(proof) is PcNetIncidentalPickupProof:
            _same(proof,incidental_net,'incidental Net pickup changed its selected physical item')
        else:
            kind=PcNetRecoverKind.RELEASE if type(proof) is PcNetReleaseProof else PcNetRecoverKind.PICKUP
            if (recovery is None or recovery.requires_approach or recovery.kind is not kind
                    or recovery.item_id!=proof.item_id):
                raise ValueError('Net Recover changed its actual selected physical item or action')
        return finish(**project_weighted_net_step(state,proof))
    if type(proof) is PcBriarrootWeaponApproachProof:
        _same(proof,weapon_approach,'weapon approach changed the actual selected owned item')
        return finish(**apply_briarroot_weapon_approach(state,proof))
    if type(proof) is PcBriarrootWeaponPickupProof:
        _ready(state)
        if (pc_melee_selected_action(state) is not CombatActionKind.RECOVER
                or weapon_recovery is None or weapon_recovery.weapon_id!=proof.pickup.weapon_id):
            raise ValueError('physical weapon pickup must retain the selected standard Recover')
        return finish(**apply_briarroot_weapon_pickup(state,proof))
    from towr.domain.pc_briarroot_models import PcBriarrootReleaseProof,apply_briarroot_release
    if type(proof) is PcBriarrootReleaseProof:
        from towr.domain.pc_melee_result_models import pc_melee_briarroot_recovery
        binding=pc_melee_briarroot_recovery(state)
        if binding is None or binding.id!=proof.binding_id:
            raise ValueError('Briarroot Recover must preserve its selected actual binding')
        return finish(**apply_briarroot_release(state,proof))
    if type(proof) is PcBattlefieldMoveProof:
        if movement is None:
            raise ValueError('no actual battlefield positioning is due')
        _same(proof,movement,'battlefield movement changed its actor, Conditions, route or spatial source')
        updates = dict(battlefield=proof.state)
        if proof.actor_id in scenario.pc_activation_order:
            moving = state.participant(proof.actor_id)
            updates['party'] = _party_update(state,proof.actor_id,
                injury=critical_for_action(moving,None))
        return finish(**updates)
    if type(proof) in BATTLEFIELD_MANOEUVRE_PROOFS:
        _ready(state)
        return finish(**project_pc_battlefield_manoeuvre(state,proof))
    return None


def project_pc_equipment_step(state,proof,finish,*,member,swap,wild,stance,approach,shield_release,net_draw):
    scenario=state.source
    if type(proof) is PcWeaponSwapProof:
        _ready(state)
        if swap is None:
            raise ValueError('no selected own-turn carried weapon swap is available')
        _same(proof,swap,'weapon swap changed its exact source or committed intent')
        updated=apply_pc_weapon_swap(state,proof)
        return finish(party=tuple(updated if member.actor_id==proof.actor_id else member for member in state.party))
    if type(proof) is PcWildAttackProof:
        replace(proof)
        if wild is None:
            raise ValueError('no Wild Attack price is available for this source/turn')
        _same(proof,wild,'Wild Attack changed its actual source actor or action')
        from towr.domain.pc_generated_talents import WildAttackBodyPrice
        if proof.actor_id in scenario.pc_activation_order:
            old=state.participant(proof.actor_id).injury
            injury=WildAttackBodyPrice(proof,old).state
            return finish(party=_party_update(state,proof.actor_id,injury=injury))
        enemy=state.enemy(proof.actor_id)
        injury=WildAttackBodyPrice(proof,enemy.state.injury).state
        from towr.domain.pc_actor_models import pc_actor_npc_update
        return finish(**pc_actor_npc_update(state,proof.actor_id,injury=injury))
    if type(proof) is PcDefensiveStanceProof:
        replace(proof)
        if stance is None:
            raise ValueError('no actual new miss Staggered can be traded by Defensive Stance')
        _same(proof,stance,'Defensive Stance changed its source Attack/actors/pending effect')
        if proof.actor_id in scenario.pc_activation_order:
            old=state.participant(proof.actor_id).injury
            injury=replace(old,conditions=old.conditions.without_condition(Condition.STAGGERED))
            return finish(party=_party_update(state,proof.actor_id,injury=injury),pending=state.pending[1:])
        enemy=state.enemy(proof.actor_id)
        injury=replace(enemy.state.injury,
            conditions=enemy.state.injury.conditions.without_condition(Condition.STAGGERED))
        from towr.domain.pc_actor_models import pc_actor_npc_update
        return finish(**pc_actor_npc_update(state,proof.actor_id,injury=injury),pending=state.pending[1:])
    if type(proof) is PcNpcApproachProof:
        replace(proof)
        if approach is None:
            raise ValueError('no NPC approach is due')
        _same(proof,approach,'approach changed its actual turn, opening or proximity source')
        return finish(approached_npc_ids=(*state.approached_npc_ids,proof.actor_id))
    if type(proof) is PcShieldReleaseProof:
        replace(proof)
        if shield_release is None:
            raise ValueError('no weapon-first shield release is due')
        _same(proof,shield_release,'shield release changed actual actor/action/hand')
        from towr.domain.pc_heavy_wound_models import add_critical,restriction_sources
        # W14 applies to an incidental drop; W15 explicitly permits dropping
        # held items, unlike the subsequent weapon swap or pickup.
        injury = add_critical(member.injury,
            restriction_sources(member.injury,WoundRestriction.NON_RECOVER_ACTION_CAUSES_CRITICAL))
        injury = critical_for_hand(replace(member,injury=injury),proof.hand)
        return finish(party=_party_update(state,proof.actor_id,injury=injury,
            shield=PcShieldState(PcShieldLocation.DROPPED,None)))
    if type(proof) is PcNpcShieldRecoverProof:
        return finish(**npc_shield_pickup_updates(state,proof))
    if type(proof) is PcNpcNetDrawProof:
        replace(proof)
        if net_draw is None:
            raise ValueError('no carried Net/Spear draw is due')
        _same(proof,net_draw,'Net draw changed its actual actor/action/profile')
        enemies = tuple(replace(e,state=replace(e.state,wields_weapon=True))
            if e.state.actor_id==proof.actor_id else e for e in state.enemies)
        return finish(enemies=enemies)
    return None
