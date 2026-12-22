"""Canonical Recover and Reload transitions using the shared finalizer."""

from dataclasses import replace
from towr.domain._pc_projection_common import _same
from towr.domain.pc_battlefield_movement_models import (
    PcBattlefieldRecoverProof,
    battlefield_recovered_injury,
    build_pc_battlefield_npc_recover,
)
from towr.domain.pc_briarroot_weapon_models import briarroot_pc_pickup_updates
from towr.domain.pc_fate_test_models import validate_pc_test_fate
from towr.domain.pc_flagellant_models import (
    PcNpcRecoverProof,
    build_pc_npc_recover,
    flagellant_recovered_injury,
)
from towr.domain.pc_heavy_wound_models import critical_for_action
from towr.domain.pc_melee_models import PcTwoHandedGrip
from towr.domain.pc_melee_result_models import (
    PcRecoverProof,
    _enemy_update,
    _party_update,
    _ready,
    _test_result,
    build_pc_melee_recover,
    pc_after_test,
    pc_melee_selected_action,
)
from towr.domain.pc_npc_ranged_models import (
    PcNpcRangedReloadProof,
    build_pc_npc_ranged_reload,
    npc_ranged_inventory_update,
)
from towr.domain.pc_potion_models import (
    PcPotionRecoverProof,
    build_pc_potion_recover,
    selected_pc_potion,
)
from towr.domain.pc_ranged_models import PcRangedReloadProof, build_pc_ranged_reload
from towr.domain.pc_shield_models import pc_shield_pickup_updates
from towr.domain.reload_models import _complete_reload_action_after_test
from towr.domain.test_models import Skill
from towr.domain.turn_models import CombatActionKind

def project_pc_recovery_step(state,proof,finish,pc_actor,member):
    """Validate Recover/Reload through the caller's unchanged finalizer."""
    from towr.domain.pc_condition_recover_models import PcConditionRecoverProof, project_condition_recover
    if type(proof) is PcConditionRecoverProof:
        return finish(**project_condition_recover(state, proof))
    combat,scenario=state.round_state,state.source
    if type(proof) is PcNpcRecoverProof:
        _ready(state)
        if pc_melee_selected_action(state) is not CombatActionKind.RECOVER:
            raise ValueError('NPC Recover must be selected by this source policy')
        request = build_pc_npc_recover(state)
        from towr.domain.pc_ally_recover_models import expected_pc_standard_recover
        canonical = expected_pc_standard_recover(request)
        actor = combat.active_turn.actor_id
        before = state.enemy(actor).state.injury
        expected = PcNpcRecoverProof(request,canonical,before,flagellant_recovered_injury(before,canonical))
        _same(proof,expected,'NPC Recover changed its actor, receipt, heal or source')
        from towr.domain.pc_actor_models import pc_actor_npc_update
        from towr.domain.pc_npc_wound_models import after_brute_healing
        return finish(round_state=canonical.round_state,**pc_actor_npc_update(state,actor,
            injury=after_brute_healing(state,actor,before,expected.injury)))
    if type(proof) is PcBattlefieldRecoverProof:
        _ready(state)
        if pc_melee_selected_action(state) is not CombatActionKind.RECOVER:
            raise ValueError('battlefield NPC Recover must be its actual selected action')
        from towr.domain.pc_actor_models import pc_companion, pc_actor_injury, pc_actor_npc_update
        from towr.domain.pc_companion_turn_models import build_companion_recover
        actor = state.round_state.active_turn.actor_id
        request = (build_companion_recover(state) if pc_companion(state, actor) is not None
            else build_pc_battlefield_npc_recover(state))
        from towr.domain.pc_ally_recover_models import expected_pc_standard_recover
        canonical = expected_pc_standard_recover(request)
        before = pc_actor_injury(state, request.actor_id)
        expected = PcBattlefieldRecoverProof(request,canonical,before,
            battlefield_recovered_injury(before,canonical))
        _same(proof,expected,'battlefield NPC Recover changed its full source or standard benefits')
        return finish(round_state=canonical.round_state,
            **pc_actor_npc_update(state,request.actor_id,injury=expected.injury))
    if type(proof) is PcNpcRangedReloadProof:
        _ready(state)
        actor = combat.active_turn.actor_id
        from towr.domain.pc_npc_source_registry import pc_npc_actor_ids
        if actor not in pc_npc_actor_ids(state) or pc_melee_selected_action(state) is not CombatActionKind.IMPROVISE:
            raise ValueError('NPC Reload cannot replace another actor or selected action')
        request = build_pc_npc_ranged_reload(state)
        _same(proof.request,request,'NPC Reload changed its current actor/weapon/slot/Test')
        actual = proof.result.exacting.test_result
        _test_result(request.dexterity_test,actual)
        canonical = _complete_reload_action_after_test(request,actual)
        _same(proof.result,canonical,'NPC Reload changed its actual Test/progress/receipt')
        from towr.domain.pc_npc_ranged_models import npc_ranged_inventory_updates
        return finish(round_state=canonical.round_state,**npc_ranged_inventory_updates(state,actor,canonical.state))
    if type(proof) is PcRangedReloadProof:
        _ready(state)
        if pc_melee_selected_action(state) is not CombatActionKind.IMPROVISE:
            raise ValueError('Reload cannot replace another selected action')
        request = build_pc_ranged_reload(state)
        _same(proof.request,request,'Reload changed its current weapon/slot/profile/source')
        actual = proof.result.exacting.test_result
        effective,fate = validate_pc_test_fate(state,pc_actor,Skill.DEXTERITY,
            request.dexterity_test,actual,proof.fate_decline,proof.glorious)
        canonical = _complete_reload_action_after_test(replace(request,dexterity_test=effective),actual)
        _same(proof.result,canonical,'Reload changed its actual Test/progress/receipt')
        injury = pc_after_test(state,pc_actor,critical_for_action(member,CombatActionKind.IMPROVISE,
            used_hand=PcTwoHandedGrip.BOTH))
        return finish(round_state=canonical.round_state,party=_party_update(state,pc_actor,
            injury=injury,fate=fate,ranged=canonical.state))
    from towr.domain.pc_scarab_recover_models import PcScarabHealingProof,project_scarab_healing
    from towr.domain.pc_hammer_recover_models import PcHammerRetrievalProof,project_pc_hammer_retrieval
    if type(proof) is PcHammerRetrievalProof:
        _ready(state)
        from towr.domain.pc_magic_weapon_models import pc_hammer_retrieval_selected
        if not pc_hammer_retrieval_selected(state):
            raise ValueError('Hammer extraction is not the selected actual Recover')
        return finish(**project_pc_hammer_retrieval(state,proof))
    if type(proof) is PcScarabHealingProof:
        _ready(state)
        if pc_melee_selected_action(state) is not CombatActionKind.RECOVER:
            raise ValueError('Scarab healing must consume its actually selected Recover')
        return finish(**project_scarab_healing(state,proof))
    if type(proof) is PcPotionRecoverProof:
        _ready(state)
        if pc_melee_selected_action(state) is not CombatActionKind.RECOVER:
            raise ValueError('potion use cannot replace the selected action')
        canonical = build_pc_potion_recover(state)
        _same(proof,canonical,'potion Recover changed its supply, source, hand, heal, enhancement or slot')
        return finish(round_state=canonical.result.round_state,
            party=tuple(canonical.after if member.actor_id == canonical.actor_id else member for member in state.party))
    if isinstance(proof,PcRecoverProof):
        _ready(state)
        if selected_pc_potion(state) is not None:
            raise ValueError('potion Recover must retain its full use and supply proof')
        if pc_melee_selected_action(state) is not CombatActionKind.RECOVER:
            raise ValueError('Recover must be the selected PC action')
        expected = build_pc_melee_recover(state)
        from towr.domain.pc_ally_recover_models import expected_pc_standard_recover,pc_after_standard_recover
        canonical = expected_pc_standard_recover(expected)
        _same(proof.result,canonical,'Recover differs from its full current choices/recipients/slot/clock')
        return finish(round_state=canonical.round_state,
            party=pc_after_standard_recover(state,expected,canonical),
            **briarroot_pc_pickup_updates(state,canonical,proof.briarroot_weapon_pickup),
            **pc_shield_pickup_updates(state,canonical,proof.pc_shield_pickup))
    return None
