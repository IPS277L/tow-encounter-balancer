"""C38 end-phase component with a real paid Prayer and actual K1 clock.

This narrow input is not a native journal or a whole-Faith admission claim.
It isolates end-phase permission, preserving the actual body and empty turn.
"""
from dataclasses import dataclass,replace
from unittest import TestCase

from tests.unit.test_faith_morr_death import protection,fixed_wound
from tests.unit.test_talent_actor_source import npc,player
from towr.domain.faith_morr_death_models import MorrFixedCharacterWound,append_morr_mortality
from towr.domain.condition_models import Condition
from towr.domain.fate_models import FateSessionState
from towr.domain.pc_heavy_turn_projection import project_heavy_turn_end
from towr.domain.pc_melee_result_models import PcMeleeParticipantState,PcIncapacitatedTurnEndProof,pc_melee_action_id
from towr.domain.turn_models import CombatTurnEndRequest,CombatTurnEndResult,CombatTurnStartRequest
from towr.domain.weapon_inventory_models import WeaponInventoryState
from towr.rules.turn_resolution import end_combat_turn,start_combat_turn


@dataclass(frozen=True,slots=True)
class EndSource:
    id:str='battle'
    pc_activation_order:tuple=('hero',)
    player_activation_order:tuple=('priest','hero')
    enemy_activation_order:tuple=('foe',)
    battlefield:object=None
    ongoing_spells:tuple=()
    party:tuple=()
    npc_sources:tuple=()
    npc_activation_order:tuple=('priest','foe')


@dataclass(frozen=True,slots=True)
class EndInput:
    round_state:object
    party:tuple
    source:EndSource=EndSource()
    pending:tuple=()
    pending_wound:object=None
    pending_actor_id:str|None=None
    history:tuple=()
    morr_protections:tuple=()
    oaths:tuple=()
    npc_champions:tuple=()
    magic_pending:object=None
    casting_window:object=None
    faith_actors:tuple=()
    mounts:tuple=()
    companions:tuple=()
    exited_npc_ids:tuple=()
    enemies:tuple=()
    def enemy(self,actor):return next(row for row in self.enemies if row.state.actor_id==actor)
    def participant(self,actor):return next(row for row in self.party if row.actor_id==actor)


def end_component(total=25):
    before=protection()
    # Close the actual paid priest turn, then start the real patient's turn.
    clock=end_combat_turn(CombatTurnEndRequest('priest:end',before.prayer.round_state,'priest')).state
    clock=start_combat_turn(CombatTurnStartRequest('hero:start',clock,'hero')).state
    accepted=append_morr_mortality(before,MorrFixedCharacterWound(fixed_wound(total)))
    body=PcMeleeParticipantState('hero',accepted.state,WeaponInventoryState(),
        FateSessionState('session','hero',0,0),accepted.daily_wounds,
        terminal_body=accepted.terminal_wounds)
    from towr.domain.pc_faith_models import PcFaithActor
    from towr.domain.faith_scene_models import FaithConsciousnessFact
    owner=PcFaithActor('priest',before.prayer.observance,
        FaithConsciousnessFact('gm:awake','priest',True))
    from towr.domain.turn_models import CombatSide
    # The paid invocation already supplies the priest's exact Faith acquisition.
    prayer_source=owner.observance.source
    priest=replace(npc(),talents=prayer_source.talents,talent_facts=prayer_source.owner_facts,
        faith=prayer_source.faith).participant('priest',side=CombatSide.PLAYERS_AND_ALLIES)
    foe=npc().participant('foe')
    npcs=(priest,foe)
    hero=player()
    hero=replace(hero,actor_id='hero',fate=body.fate,
        defeat_decisions=(replace(hero.defeat_decisions[0],attacker_id='hero',target_id='foe'),),
        target_priority=('foe',))
    context=EndInput(clock,(body,),source=EndSource(party=(hero,),npc_sources=npcs),enemies=npcs,
        morr_protections=(accepted,),faith_actors=(owner,))
    after=replace(clock,active_turn=None,completed_turn_entity_ids=(*clock.completed_turn_entity_ids,'hero'))
    result=CombatTurnEndResult(pc_melee_action_id(context,'hero')+':end',after,
        clock.active_turn,after.next_side,after.round_complete,
        ('RULE-COMBAT-001:rounds-sides-turns','RULE-FAITH-003:terminal-incapacity-turn'))
    return context,PcIncapacitatedTurnEndProof(result,None)


class TerminalTurnTests(TestCase):
    def test_real_empty_turn_closes_without_defenceless_recover_or_healing(self):
        context,proof=end_component()
        updates=project_heavy_turn_end(context,proof,lambda **changes:changes)
        self.assertEqual(updates['round_state'],proof.result.state)
        self.assertEqual(updates['party'],context.party)
        self.assertEqual(proof.result.completed_turn.action_slots,())
        self.assertFalse(context.party[0].injury.conditions.has(Condition.DEFENCELESS))
        self.assertFalse(context.party[0].injury.dead)
        self.assertEqual(context.party[0].injury.wounds[0].table_total,25)

    def test_permission_rule_and_actor_cannot_be_relabelled(self):
        context,proof=end_component()
        for result in (replace(proof.result,request_id='alias'),replace(proof.result,
                applied_rule_ids=('RULE-COMBAT-001:rounds-sides-turns','RULE-HEALTH-008:defenceless-turn'))):
            with self.subTest(result=result),self.assertRaises(ValueError):
                project_heavy_turn_end(context,replace(proof,result=result),lambda **changes:changes)

    def test_terminal_wound_does_not_authorise_skipping_a_permitted_action(self):
        context,proof=end_component(24)
        with self.assertRaisesRegex(ValueError,'actual incapacity'):
            project_heavy_turn_end(context,proof,lambda **changes:changes)

    def test_real_action_reservation_obeys_the_accepted_gm_permission(self):
        from towr.domain.pc_morr_combat_models import validate_morr_combat_scope
        from towr.domain.turn_models import CombatActionSlotRequest,CombatActionDeclaration,CombatActionKind,ActionSlotGrant
        from towr.rules.turn_resolution import reserve_combat_action_slot
        for total in (24,25):
            context,_=end_component(total)
            slot=reserve_combat_action_slot(CombatActionSlotRequest('hero:reserve',context.round_state,
                'hero',CombatActionDeclaration(CombatActionKind.ATTACK),ActionSlotGrant.STANDARD))
            if total==24:
                validate_morr_combat_scope(context,slot)
            else:
                with self.assertRaisesRegex(ValueError,'does not allow this voluntary action'):
                    validate_morr_combat_scope(context,slot)
