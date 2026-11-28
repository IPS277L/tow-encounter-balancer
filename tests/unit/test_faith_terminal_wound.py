"""C38 explicit GM facts retain PG191 injury while Morr delays death."""
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
import pickle
from unittest import TestCase

from towr.domain.faith_terminal_wound_models import MorrLimb,MorrTorsoOutcome,MorrTerminalWoundFacts
from towr.domain.injury_models import WoundEntryId,WoundRecord,WoundRecordOrigin
from towr.domain.weapon_inventory_models import WeaponGrip


def terminal_facts(entry=WoundEntryId.APPALLING_STRIKE,**changes):
    torso={WoundEntryId.APPALLING_STRIKE:MorrTorsoOutcome.NONE,WoundEntryId.BISECTION:MorrTorsoOutcome.BISECTED,
        WoundEntryId.PIERCED_HEART:MorrTorsoOutcome.CHEST_RUINED,WoundEntryId.DECAPITATION:MorrTorsoOutcome.NONE}[entry]
    values=dict(id='gm:terminal:1',gm_confirmation_id='gm:confirmation:1',target_id='hero',entry_id=entry,
        crushed_limbs=(MorrLimb.LEFT_LEG,) if entry is WoundEntryId.APPALLING_STRIKE else (),
        severed_limbs=(MorrLimb.RIGHT_LEG,) if entry is WoundEntryId.APPALLING_STRIKE else (),
        torso=torso,conscious=True,usable_hands=(WeaponGrip.LEFT,WeaponGrip.RIGHT),
        voluntary_actions_allowed=True,voluntary_movement_allowed=False,body_destroyed=False)
    values.update(changes)
    return MorrTerminalWoundFacts(**values)


class MorrTerminalWoundTests(TestCase):
    def test_all_entries_retain_explicit_facts_and_no_automatic_activity_inference(self):
        for entry in (WoundEntryId.APPALLING_STRIKE,WoundEntryId.BISECTION,
                WoundEntryId.PIERCED_HEART,WoundEntryId.DECAPITATION):
            with self.subTest(entry=entry):
                facts=terminal_facts(entry)
                self.assertIs(facts.entry_id,entry)
                self.assertEqual(facts.head_severed,entry is WoundEntryId.DECAPITATION)
                self.assertFalse(facts.body_destroyed)
                self.assertTrue(facts.voluntary_actions_allowed)
                self.assertFalse(facts.voluntary_movement_allowed)
                self.assertEqual(pickle.loads(pickle.dumps(facts)),facts)
                with self.assertRaises(FrozenInstanceError):facts.conscious=False

    def test_appalling_strike_requires_exactly_one_crushed_and_other_severed_limbs(self):
        for changes in ({'crushed_limbs':()},{'crushed_limbs':(MorrLimb.LEFT_LEG,MorrLimb.LEFT_ARM)},
                {'severed_limbs':()},{'severed_limbs':(MorrLimb.LEFT_LEG,)},
                {'severed_limbs':(MorrLimb.RIGHT_LEG,MorrLimb.RIGHT_LEG)},
                {'torso':MorrTorsoOutcome.CHEST_RUINED}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):terminal_facts(**changes)
        facts=terminal_facts(severed_limbs=(MorrLimb.RIGHT_LEG,MorrLimb.RIGHT_ARM),usable_hands=(WeaponGrip.LEFT,))
        self.assertEqual(len(facts.severed_limbs),2)

    def test_bisection_allows_each_explicit_outcome_without_automatic_body_destruction(self):
        for torso in (MorrTorsoOutcome.BISECTED,MorrTorsoOutcome.CRUSHED_BONES):
            with self.subTest(torso=torso):
                facts=terminal_facts(WoundEntryId.BISECTION,torso=torso,
                    severed_limbs=(MorrLimb.LEFT_ARM,),usable_hands=(WeaponGrip.RIGHT,))
                self.assertFalse(facts.body_destroyed)
                self.assertEqual(facts.usable_hands,(WeaponGrip.RIGHT,))
        with self.assertRaises(ValueError):terminal_facts(WoundEntryId.BISECTION,torso=MorrTorsoOutcome.NONE)

    def test_destroyed_body_is_explicit_crushed_bones_only_and_has_no_activity(self):
        destroyed=dict(torso=MorrTorsoOutcome.CRUSHED_BONES,body_destroyed=True,conscious=False,
            usable_hands=(),voluntary_actions_allowed=False,voluntary_movement_allowed=False)
        facts=terminal_facts(WoundEntryId.BISECTION,**destroyed)
        self.assertTrue(facts.body_destroyed)
        for field,value in (('conscious',True),('usable_hands',(WeaponGrip.LEFT,)),
                ('voluntary_actions_allowed',True),('voluntary_movement_allowed',True),
                ('torso',MorrTorsoOutcome.BISECTED)):
            with self.subTest(field=field),self.assertRaises(ValueError):replace(facts,**{field:value})
        for entry in (WoundEntryId.APPALLING_STRIKE,WoundEntryId.PIERCED_HEART,WoundEntryId.DECAPITATION):
            with self.subTest(entry=entry),self.assertRaises(ValueError):terminal_facts(entry,body_destroyed=True)

    def test_chest_and_head_outcomes_do_not_invent_other_limb_injuries(self):
        for entry in (WoundEntryId.PIERCED_HEART,WoundEntryId.DECAPITATION):
            for field in ('crushed_limbs','severed_limbs'):
                with self.subTest(entry=entry,field=field),self.assertRaises(ValueError):
                    terminal_facts(entry,**{field:(MorrLimb.LEFT_LEG,)})
        with self.assertRaises(ValueError):terminal_facts(WoundEntryId.PIERCED_HEART,torso=MorrTorsoOutcome.NONE)
        with self.assertRaises(ValueError):terminal_facts(WoundEntryId.DECAPITATION,torso=MorrTorsoOutcome.BISECTED)

    def test_usable_hands_are_individual_distinct_and_never_from_damaged_arms(self):
        for hands in ([WeaponGrip.LEFT],('left',),(WeaponGrip.BOTH,),
                (WeaponGrip.LEFT,WeaponGrip.LEFT)):
            with self.subTest(hands=hands),self.assertRaises((TypeError,ValueError)):terminal_facts(usable_hands=hands)
        for limb,hand in ((MorrLimb.LEFT_ARM,WeaponGrip.LEFT),(MorrLimb.RIGHT_ARM,WeaponGrip.RIGHT)):
            for field in ('crushed_limbs','severed_limbs'):
                changes={field:(limb,), 'usable_hands':(hand,)}
                with self.subTest(limb=limb,field=field),self.assertRaises(ValueError):terminal_facts(**changes)
        self.assertEqual(terminal_facts(usable_hands=()).usable_hands,())

    def test_explicit_unconsciousness_excludes_voluntary_activity_without_inventing_body_loss(self):
        facts=terminal_facts(conscious=False,voluntary_actions_allowed=False,voluntary_movement_allowed=False)
        self.assertFalse(facts.conscious)
        self.assertEqual(facts.usable_hands,(WeaponGrip.LEFT,WeaponGrip.RIGHT))
        self.assertFalse(facts.body_destroyed)
        for field in ('voluntary_actions_allowed','voluntary_movement_allowed'):
            with self.subTest(field=field),self.assertRaises(ValueError):replace(facts,**{field:True})

    def test_explicit_identifiers_typed_choices_tuples_and_booleans_are_required(self):
        for field,value in (('id',''),('gm_confirmation_id',' '),('target_id',False),
                ('entry_id','appalling_strike'),('entry_id',WoundEntryId.SEVERED_ARM),
                ('crushed_limbs',['left_leg']),('severed_limbs',('right_leg',)),('torso','none'),
                ('conscious',1),('body_destroyed',0),('voluntary_actions_allowed',None),
                ('voluntary_movement_allowed','false')):
            with self.subTest(field=field,value=value),self.assertRaises((TypeError,ValueError)):
                terminal_facts(**{field:value})
        with self.assertRaises(TypeError):MorrTerminalWoundFacts('id','gm','hero',WoundEntryId.DECAPITATION)

    def test_match_actual_rolled_and_fixed_records_including_unbounded_decapitation(self):
        for total,entry in ((24,WoundEntryId.APPALLING_STRIKE),(25,WoundEntryId.BISECTION),
                (26,WoundEntryId.PIERCED_HEART),(27,WoundEntryId.DECAPITATION),(99,WoundEntryId.DECAPITATION)):
            with self.subTest(total=total):
                facts=terminal_facts(entry)
                fixed=WoundRecord(1,entry,total,(),origin=WoundRecordOrigin.FIXED_ENTRY)
                self.assertTrue(facts.matches_wound(fixed))
                values=(10,10,total-20) if total<=27 else (9,)*11
                rolled=WoundRecord(1,entry,total,values)
                self.assertTrue(facts.matches_wound(rolled))
                other=terminal_facts(WoundEntryId.BISECTION if entry is not WoundEntryId.BISECTION
                    else WoundEntryId.DECAPITATION)
                self.assertFalse(other.matches_wound(fixed))

    def test_mismatched_malformed_or_forged_record_provenance_is_rejected(self):
        facts=terminal_facts()
        mismatch=WoundRecord(1,WoundEntryId.APPALLING_STRIKE,25,(10,10,5))
        with self.assertRaises(ValueError):facts.matches_wound(mismatch)
        for field,value in (('table_total',True),('sequence',True),('entry_id','appalling_strike'),
                ('origin','fixed_entry'),('roll_values',[10,10,4]),('effect_resolved',1)):
            forged=WoundRecord(1,WoundEntryId.APPALLING_STRIKE,24,(10,10,4))
            object.__setattr__(forged,field,value)
            with self.subTest(field=field),self.assertRaises((TypeError,ValueError)):facts.matches_wound(forged)
        with self.assertRaises(TypeError):facts.matches_wound({'entry_id':'appalling_strike'})
        forged=deepcopy(facts)
        object.__setattr__(forged,'usable_hands',(WeaponGrip.BOTH,))
        with self.assertRaises(TypeError):forged.matches_wound(WoundRecord(1,WoundEntryId.APPALLING_STRIKE,24,(10,10,4)))
