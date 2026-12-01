"""Several actual paid contacts protect one body and one mortality history."""
from copy import deepcopy
from dataclasses import replace
from unittest import TestCase

from tests.support.faith_terminal_facts import terminal_facts
from tests.unit.test_faith_morr_death import fixed_wound,released
from tests.unit.test_faith_morr_miscast import actual as catastrophic_miscast
from tests.unit.test_faith_sources import faith_talents
from towr.domain.condition_models import ConditionState
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_favour_models import FaithFavourSource
from towr.domain.faith_morr_contact_models import MorrContactSnapshot,MorrContactLedger,observe_morr_contact
from towr.domain.faith_morr_death_models import (
    MorrMortalityLedger,MorrFixedCharacterWound,MorrProfileWound,append_morr_mortality,
)
from towr.domain.faith_morr_protection_models import MorrProtectionGrant
from towr.domain.faith_observance_models import (
    FaithObservanceLedger,FaithObservanceEvent,FaithObservanceKind,observe_faith_event,
)
from towr.domain.faith_prayer_action_models import (
    FaithPrayerActionRequest,execute_faith_prayer,faith_prayer_declaration,
)
from towr.domain.faith_prayer_models import PrayerInstance
from towr.domain.faith_terminal_wound_models import MorrTorsoOutcome
from towr.domain.injury_models import CharacterInjuryState,ProfileInjuryState,ProfileNpcType,ProfileWoundRequest
from towr.domain.minion_defeat_models import MinionDefeatDecision,NpcDefeatDisposition
from towr.domain.pc_battlefield_models import PcBattlefieldState
from towr.domain.spatial_models import SpatialBattleState,SpatialEntityPlacement,ZoneGraph
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import DeityId,TalentOwnerFacts
from towr.domain.tool_inventory_models import ToolInventoryState
from towr.domain.turn_models import (
    CombatRoundState,CombatSide,CombatTurnParticipant,CombatTurnStartRequest,CombatActionSlotRequest,ActionSlotGrant,
)
from towr.domain.weapon_inventory_models import WeaponInventoryState,WeaponGrip
from towr.rules.injury_resolution import resolve_profile_wound
from towr.rules.turn_resolution import start_combat_turn,reserve_combat_action_slot


def grant(label,body,*,actor='priest',target='hero',battle='battle',action_id=None):
    """A canonical paid action, not a fabricated contact/activation pair."""
    source=FaithFavourSource(actor,battle,faith_talents(2,deity=DeityId.MORR),
        TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),FaithBattleSource('gm:'+label,True,0))
    observance=FaithObservanceLedger(source)
    actors=tuple(dict.fromkeys((target,'priest','priest2','priest3',actor)))
    spatial=SpatialBattleState(ZoneGraph(('room',)),tuple(
        SpatialEntityPlacement(identifier,'allies','room') for identifier in actors))
    close=tuple((target,identifier) for identifier in actors if identifier!=target)
    battlefield=PcBattlefieldState(spatial,close)
    action=label+':paid' if action_id is None else action_id
    snapshot=MorrContactSnapshot(label+':contact',actor,target,battlefield,WeaponInventoryState(),
        ToolInventoryState(),(WeaponGrip.LEFT,WeaponGrip.RIGHT),True,label+':awake',True,action,observance)
    participants=(CombatTurnParticipant(actor,CombatSide.PLAYERS_AND_ALLIES),
        CombatTurnParticipant('foe',CombatSide.OPPOSITION))
    start=start_combat_turn(CombatTurnStartRequest(label+':turn',CombatRoundState(1,participants),actor))
    clock=reserve_combat_action_slot(CombatActionSlotRequest(label+':reserve',start.state,actor,
        faith_prayer_declaration(PrayerId.STAY_MORRS_HAND),ActionSlotGrant.STANDARD)).state
    activation=PrayerInstance(label+':invocation',actor,battle,PrayerId.STAY_MORRS_HAND,(target,),1,start.request_id,
        source=observance.miracles.access,activation_action_id=action)
    paid=execute_faith_prayer(FaithPrayerActionRequest(action,observance,clock,start,ConditionState(),1,
        activation,(),morr_contact=snapshot))
    return MorrProtectionGrant(paid,MorrContactLedger(activation,snapshot),body)


def body_ledger(*,body=None,actor='priest',facts=None,target='hero'):
    body=CharacterInjuryState() if body is None else body
    initial=grant('first',body,actor=actor,target=target)
    if facts is None:facts=terminal_facts(target) if type(body) is CharacterInjuryState else ()
    return MorrMortalityLedger(target,'battle',body,initial.prayer,initial.contact,terminal_wound_facts=facts)


class MorrSharedProtectionTests(TestCase):
    def test_two_paid_contacts_have_one_body_daily_history_and_deferred_cause(self):
        initial=body_ledger()
        extra=grant('second',initial.state,actor='priest2')
        shared=append_morr_mortality(initial,extra)
        wound=fixed_wound(24)
        wounded=append_morr_mortality(shared,MorrFixedCharacterWound(wound))
        first_lost=append_morr_mortality(wounded,released(wounded.current_contact,'first:release'))
        self.assertFalse(first_lost.dead)
        self.assertTrue(first_lost.protected)
        self.assertFalse(first_lost.current_contact.active)
        self.assertTrue(first_lost.contact_for(extra.contact.activation.instance_id).active)
        self.assertEqual(first_lost.daily_wounds,wound.daily_wounds)
        self.assertEqual(first_lost.pending_causes,(MorrFixedCharacterWound(wound),))
        final=append_morr_mortality(first_lost,released(first_lost.current_contacts[1],'second:release'))
        self.assertTrue(final.dead)
        self.assertTrue(final.state.dead)
        self.assertFalse(final.protected)
        self.assertEqual(final.state.wounds,wound.state.wounds)
        self.assertEqual(final.pending_causes,first_lost.pending_causes)
        self.assertEqual(final.daily_wounds,wound.daily_wounds)
        self.assertEqual(len(final.terminal_wounds),1)

    def test_late_paid_contact_does_not_reset_existing_damage_or_sources(self):
        initial=body_ledger()
        wounded=append_morr_mortality(initial,MorrFixedCharacterWound(fixed_wound()))
        extra=grant('late',wounded.state,actor='priest2')
        shared=append_morr_mortality(wounded,extra)
        self.assertEqual(shared.state,wounded.state)
        self.assertEqual(shared.pending_causes,wounded.pending_causes)
        self.assertEqual(shared.daily_wounds,wounded.daily_wounds)
        self.assertEqual(shared.terminal_wounds,wounded.terminal_wounds)
        with self.assertRaisesRegex(ValueError,'current body'):
            append_morr_mortality(wounded,replace(extra,previous_state=initial.state))
        dead=append_morr_mortality(wounded,released(wounded.current_contact))
        with self.assertRaisesRegex(ValueError,'resurrect'):
            append_morr_mortality(dead,extra)
        with self.assertRaisesRegex(ValueError,'resurrect'):
            replace(extra,previous_state=dead.state)

    def test_grants_reject_paid_source_aliases_foreign_body_battle_and_stale_prefix(self):
        initial=body_ledger()
        extra=grant('second',initial.state,actor='priest2')
        shared=append_morr_mortality(initial,extra)
        for duplicate in (extra,MorrProtectionGrant(initial.prayer,initial.contact,initial.state)):
            with self.subTest(source=duplicate.source_id),self.assertRaisesRegex(ValueError,'repeated or aliased'):
                append_morr_mortality(shared,duplicate)
        aliased=grant('alias',shared.state,actor='priest2',action_id=extra.source_id)
        self.assertNotEqual(aliased.contact.activation.instance_id,extra.contact.activation.instance_id)
        with self.assertRaisesRegex(ValueError,'repeated or aliased'):
            append_morr_mortality(shared,aliased)
        for foreign in (grant('foreign',initial.state,target='other'),
                grant('foreign',initial.state,battle='other')):
            with self.assertRaisesRegex(ValueError,'another actual body or battle'):
                append_morr_mortality(shared,foreign)
        unknown=grant('unknown',initial.state,actor='priest3').contact
        with self.assertRaisesRegex(ValueError,'prefix'):
            append_morr_mortality(shared,released(unknown))
        observed=observe_morr_contact(extra.contact,replace(extra.contact.latest,observation_id='second:seen'))
        continued=append_morr_mortality(shared,observed)
        with self.assertRaisesRegex(ValueError,'prefix'):
            append_morr_mortality(continued,released(extra.contact))
        with self.assertRaisesRegex(ValueError,'not an actual granted invocation'):
            shared.contact_for('unknown')

    def test_aggregated_breach_and_amends_cannot_hide_a_gap_in_last_protection(self):
        initial=body_ledger()
        shared=append_morr_mortality(initial,grant('second',initial.state,actor='priest2'))
        wounded=append_morr_mortality(shared,MorrFixedCharacterWound(fixed_wound()))
        first=wounded.current_contact
        breached=observe_faith_event(first.latest.observance,FaithObservanceEvent(
            'breach','priest','battle',FaithObservanceKind.BREACH,'source:breach'))
        amended=observe_faith_event(breached,FaithObservanceEvent('amends','priest','battle',
            FaithObservanceKind.AMENDS,'source:amends','gm:amends'))
        aggregate=observe_morr_contact(first,replace(first.latest,observation_id='restored',observance=amended))
        still_alive=append_morr_mortality(wounded,aggregate)
        self.assertFalse(still_alive.dead)
        self.assertTrue(still_alive.protected)
        sole=append_morr_mortality(wounded,released(wounded.current_contacts[1],'second:release'))
        dead=append_morr_mortality(sole,aggregate)
        self.assertTrue(dead.dead)
        self.assertTrue(dead.current_contact.active)  # amends do not resurrect the body
        self.assertFalse(dead.protected)

    def test_self_injury_breaks_every_self_contact_but_another_priest_preserves_life(self):
        initial=body_ledger(actor='hero')
        second=grant('second:self',initial.state,actor='hero')
        shared=append_morr_mortality(initial,second)
        external=grant('external',shared.state,actor='priest2')
        shared=append_morr_mortality(shared,external)
        wounded=append_morr_mortality(shared,MorrFixedCharacterWound(fixed_wound()))
        self.assertEqual(tuple(contact.active for contact in wounded.current_contacts),(False,False,True))
        self.assertTrue(all(contact.physically_broken for contact in wounded.current_contacts[:2]))
        self.assertFalse(wounded.dead)
        self.assertTrue(wounded.protected)
        self.assertTrue(append_morr_mortality(wounded,released(wounded.current_contacts[2])).dead)

    def test_body_destruction_ends_all_contacts_before_mortality_materializes(self):
        facts=terminal_facts('hero')
        destroyed=replace(facts[1],torso=MorrTorsoOutcome.CRUSHED_BONES,conscious=False,body_destroyed=True)
        initial=body_ledger(facts=(facts[0],destroyed,*facts[2:]))
        shared=append_morr_mortality(initial,grant('second',initial.state,actor='priest2'))
        final=append_morr_mortality(shared,MorrFixedCharacterWound(fixed_wound(25)))
        self.assertTrue(final.body_destroyed)
        self.assertTrue(final.dead)
        self.assertFalse(final.protected)
        self.assertTrue(all(contact.physically_broken for contact in final.current_contacts))
        self.assertEqual(len(final.pending_causes),1)

    def test_profile_uses_its_actual_defeat_not_character_anatomy_and_waits_for_last_contact(self):
        initial=body_ledger(body=ProfileInjuryState(0,1))
        shared=append_morr_mortality(initial,grant('second',initial.state,actor='priest2'))
        request=ProfileWoundRequest('profile:wound',ProfileNpcType.MINION,shared.state)
        receipt=MorrProfileWound('hero',request,resolve_profile_wound(request),
            MinionDefeatDecision('foe','hero',NpcDefeatDisposition.KILLED,True))
        wounded=append_morr_mortality(shared,receipt)
        first_lost=append_morr_mortality(wounded,released(wounded.current_contacts[0],'first:release'))
        self.assertTrue(first_lost.state.defeated)
        self.assertFalse(first_lost.dead)
        self.assertTrue(first_lost.protected)
        final=append_morr_mortality(first_lost,released(first_lost.current_contacts[1],'second:release'))
        self.assertTrue(final.dead)
        self.assertEqual(final.state,wounded.state)
        self.assertEqual(final.terminal_wounds,())

    def test_actual_catastrophic_death_ends_all_contacts_and_preserves_reanimation_rule(self):
        initial=body_ledger(target='caster')
        shared=append_morr_mortality(initial,grant('second',initial.state,actor='priest2',target='caster'))
        catastrophe=catastrophic_miscast(body=shared.state)
        final=append_morr_mortality(shared,catastrophe)
        self.assertTrue(final.dead)
        self.assertTrue(final.state.dead)
        self.assertTrue(final.body_destroyed)
        self.assertTrue(final.reanimation_forbidden)
        self.assertFalse(final.protected)
        self.assertTrue(all(contact.physically_broken for contact in final.current_contacts))
        self.assertEqual(final.pending_causes,(catastrophe,))

    def test_full_source_and_derived_contact_bank_cannot_be_forged(self):
        initial=body_ledger()
        extra=grant('second',initial.state,actor='priest2')
        forged=deepcopy(extra)
        object.__setattr__(forged.prayer.source_request,'slot_index',True)
        with self.assertRaises((TypeError,ValueError)):
            append_morr_mortality(initial,forged)
        forged=deepcopy(initial)
        object.__setattr__(forged,'current_contacts',(extra.contact,))
        with self.assertRaises((TypeError,ValueError)):
            append_morr_mortality(forged,extra)
        forged_body=deepcopy(initial.state)
        object.__setattr__(forged_body,'dead',0)
        with self.assertRaises((TypeError,ValueError)):
            replace(extra,previous_state=forged_body)
        with self.assertRaises(TypeError):replace(initial,entries=[extra])
