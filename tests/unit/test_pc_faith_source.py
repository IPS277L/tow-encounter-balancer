"""Initial native Faith preparation retains actual ownership and scene facts."""
from copy import deepcopy
from dataclasses import FrozenInstanceError,replace
import pickle
from unittest import TestCase
from unittest.mock import patch

from tests.support.pc_melee_fixtures import make_pc_melee_scenario
from tests.unit.test_faith_sources import faith_talents
from tests.unit.test_talent_actor_source import npc
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_observance_models import FaithObservanceEvent,FaithObservanceKind,observe_faith_event
from towr.domain.faith_scene_models import FaithConsciousnessFact,FaithSceneContext
from towr.domain.pc_battlefield_models import PcBattlefieldSpec
from towr.domain.pc_faith_models import PcFaithActor,initial_pc_faith,actor_faith,validate_native_faith
from towr.domain.pc_melee_models import PcMeleePolicy
from towr.domain.pc_melee_result_models import prepare_pc_melee_state
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.resolution_models import TargetInjuryPolicy
from towr.domain.talent_actor_models import pc_talent_owner_facts,generated_talent_owner_facts
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import DeityId,TalentOwnerFacts
from towr.domain.turn_models import CombatSide


def source(*,consciousness=True,scene=True,enemy_champion=False,ally_champion=True):
    result=make_pc_melee_scenario()
    facts=TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN)
    member=replace(result.party[0],talents=faith_talents(2,deity=DeityId.MORR),talent_facts=facts,
        faith=FaithBattleSource('gm:pc:faith',True,0),policy=PcMeleePolicy.AUTOMATIC_COMBAT)
    enemy=replace(npc(),talents=faith_talents(1,deity=DeityId.ULRIC),talent_facts=facts,
        faith=FaithBattleSource('gm:enemy:faith',False,0),endurance=4,
        injury_policy=TargetInjuryPolicy.CHAMPION if enemy_champion else TargetInjuryPolicy.MINION)
    ally=replace(npc(),talents=faith_talents(3,deity=DeityId.MYRMIDIA),talent_facts=facts,
        faith=FaithBattleSource('gm:ally:faith',True,1),endurance=4,
        injury_policy=TargetInjuryPolicy.CHAMPION if ally_champion else TargetInjuryPolicy.MINION)
    context=FaithSceneContext('gm:scene',(
        FaithConsciousnessFact('gm:pc:conscious','pc',True),
        FaithConsciousnessFact('gm:enemy:unconscious','minion1',False)) if consciousness else (),())
    battlefield=(PcBattlefieldSpec(RangedWeaponRange.CLOSE,RangedWeaponRange.LONG,
        faith_context=context) if scene else None)
    decisions=()
    if not enemy_champion:
        decisions=(*decisions,replace(member.defeat_decisions[0],attacker_id='ally'))
    if not ally_champion:
        decisions=(*decisions,replace(member.defeat_decisions[0],attacker_id='minion1',target_id='ally'))
    return replace(result,party=(member,),enemies=(enemy.participant('minion1'),),
        npc_allies=(ally.participant('ally',side=CombatSide.PLAYERS_AND_ALLIES),),battlefield=battlefield,
        facts=replace(result.facts,can_leave_zone=True),enemy_target_priority=('pc','ally'),
        npc_defeat_decisions=decisions)


class PcFaithSourceTests(TestCase):
    def test_real_pc_profile_opponent_and_champion_ally_get_their_complete_initial_sources(self):
        description=source()
        state=prepare_pc_melee_state(description)
        rows=state.faith_actors
        self.assertEqual(tuple(row.actor_id for row in rows),('pc','minion1','ally'))
        self.assertEqual(initial_pc_faith(description),rows)
        self.assertEqual(rows[0].observance.source.owner_facts,pc_talent_owner_facts(description.party[0]))
        for row in rows[1:]:
            generated=description.enemy(row.actor_id).definition.generated_components
            self.assertEqual(row.observance.source.owner_facts,generated_talent_owner_facts(generated))
            self.assertEqual(row.observance.source.talents,generated.talents)
            self.assertEqual(row.observance.source.faith,generated.faith)
            self.assertFalse(hasattr(row,'fate'))
        self.assertEqual(tuple(row.observance.source.battle_id for row in rows),(description.id,)*3)
        self.assertTrue(rows[0].observance.benefits_active)
        self.assertFalse(rows[1].observance.benefits_active)
        self.assertEqual(rows[2].observance.miracles.access.miracles_spent,1)
        self.assertEqual(state.history,())
        self.assertIsNone(state.round_state.active_turn)
        self.assertEqual(pickle.loads(pickle.dumps(rows)),rows)
        with self.assertRaises(FrozenInstanceError):rows[0].actor_id='other'

    def test_consciousness_is_only_its_explicit_fact_and_absence_stays_none(self):
        state=prepare_pc_melee_state(source())
        self.assertTrue(actor_faith(state,'pc').initial_consciousness.conscious)
        self.assertFalse(actor_faith(state,'minion1').initial_consciousness.conscious)
        self.assertIsNone(actor_faith(state,'ally').initial_consciousness)
        for description in (source(consciousness=False),source(scene=False)):
            with self.subTest(scene=description.battlefield is not None):
                prepared=prepare_pc_melee_state(description)
                self.assertTrue(all(row.initial_consciousness is None for row in prepared.faith_actors))

    def test_champion_opponent_and_profile_ally_keep_same_faith_ownership_without_pc_resources(self):
        state=prepare_pc_melee_state(source(enemy_champion=True,ally_champion=False))
        for actor in ('minion1','ally'):
            row=actor_faith(state,actor)
            self.assertEqual(row.observance.source.actor_id,actor)
            self.assertEqual(row.observance.entries,())
            self.assertFalse(hasattr(row,'fate'))
        self.assertIs(state.enemy('minion1').definition.injury_policy,TargetInjuryPolicy.CHAMPION)
        self.assertIs(state.enemy('ally').definition.injury_policy,TargetInjuryPolicy.MINION)
        self.assertEqual(state.history,())

    def test_gm_consciousness_alone_never_grants_faith(self):
        description=make_pc_melee_scenario()
        context=FaithSceneContext('gm:scene',(FaithConsciousnessFact('fact:pc','pc',True),),())
        description=replace(description,battlefield=PcBattlefieldSpec(RangedWeaponRange.CLOSE,
            RangedWeaponRange.LONG,faith_context=context),facts=replace(description.facts,can_leave_zone=True),
            party=(replace(description.party[0],policy=PcMeleePolicy.AUTOMATIC_COMBAT),))
        state=prepare_pc_melee_state(description)
        self.assertEqual(state.faith_actors,())
        self.assertIsNone(actor_faith(state,'pc'))
        self.assertIsNone(actor_faith(state,'foreign'))

    def test_empty_bank_without_source_faith_has_no_prerequisite_or_favour_rebuild(self):
        description=make_pc_melee_scenario()
        state=prepare_pc_melee_state(description)
        with (patch('towr.domain.pc_faith_models.pc_talent_owner_facts',side_effect=AssertionError('no PC rebuild')),
                patch('towr.domain.pc_faith_models.generated_talent_owner_facts',side_effect=AssertionError('no NPC rebuild')),
                patch('towr.domain.pc_faith_models.FaithFavourSource',side_effect=AssertionError('no Favour rebuild'))):
            self.assertEqual(initial_pc_faith(description),())
            validate_native_faith(state)
            self.assertIsNone(actor_faith(state,'pc'))

    def test_bank_cannot_drop_duplicate_reorder_or_gain_an_owner(self):
        state=prepare_pc_melee_state(source())
        rows=state.faith_actors
        for changed in ((),rows[:1],(*rows,rows[0]),tuple(reversed(rows)),[ *rows ]):
            with self.subTest(changed=changed),self.assertRaises((TypeError,ValueError)):
                replace(state,faith_actors=changed)
        empty=prepare_pc_melee_state(make_pc_melee_scenario())
        with self.assertRaises(ValueError):replace(empty,faith_actors=rows)

    def test_foreign_battle_faith_gm_origin_and_consciousness_cannot_replace_initial_source(self):
        state=prepare_pc_melee_state(source());row=state.faith_actors[0]
        original=row.observance.source
        changes=(replace(row,observance=replace(row.observance,source=replace(original,battle_id='other'))),
            replace(row,observance=replace(row.observance,source=replace(original,
                faith=replace(original.faith,gm_confirmation_id='other:gm')))),
            replace(row,initial_consciousness=replace(row.initial_consciousness,id='other:fact')),
            replace(row,initial_consciousness=replace(row.initial_consciousness,conscious=False)),
            replace(row,initial_consciousness=None))
        for changed in changes:
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                replace(state,faith_actors=(changed,*state.faith_actors[1:]))
        with self.assertRaises(ValueError):replace(row,actor_id='other')
        with self.assertRaises(ValueError):
            replace(row,initial_consciousness=replace(row.initial_consciousness,actor_id='other'))

    def test_runtime_observance_is_not_admitted_before_its_native_receipt_fold(self):
        state=prepare_pc_melee_state(source());row=state.faith_actors[0]
        event=FaithObservanceEvent('breach','pc',state.source.id,FaithObservanceKind.BREACH,'action:unbound')
        changed=replace(row,observance=observe_faith_event(row.observance,event))
        self.assertFalse(changed.observance.benefits_active)
        with self.assertRaises(ValueError):replace(state,faith_actors=(changed,*state.faith_actors[1:]))

    def test_forged_nested_cached_state_and_fact_are_readmitted(self):
        state=prepare_pc_melee_state(source())
        for path,field,value in ((('observance',),'benefits_active',False),
                (('initial_consciousness',),'conscious',1)):
            rows=deepcopy(state.faith_actors);target=rows[0]
            for part in path:target=getattr(target,part)
            object.__setattr__(target,field,value)
            with self.subTest(field=field),self.assertRaises((TypeError,ValueError)):
                replace(state,faith_actors=rows)

    def test_actor_row_requires_exact_source_types_and_mandatory_initial_fact_slot(self):
        row=initial_pc_faith(source())[0]
        with self.assertRaises(TypeError):PcFaithActor(row.actor_id,row.observance)
        for changes in ({'actor_id':False},{'observance':{}},{'initial_consciousness':True}):
            with self.subTest(changes=changes),self.assertRaises(TypeError):replace(row,**changes)
        with self.assertRaises(TypeError):initial_pc_faith({})
