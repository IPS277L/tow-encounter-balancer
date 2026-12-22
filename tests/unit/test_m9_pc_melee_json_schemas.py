"""Current PC schemas and shared resources: offline closure and public shapes."""
from copy import deepcopy
from importlib.resources import files
import json
import unittest
from unittest.mock import patch

from jsonschema import Draft202012Validator, ValidationError
from referencing import Registry, Resource

from tests.unit.test_m9_pc_melee_json import (
    aggregate, balance_result, document, melee_help, weighted_net_document,
)
from towr.adapters import pc_melee_json as wire
from towr.adapters.pc_melee_json_errors import PcMeleeBalanceInputError, PcMeleeSimulationInputError
from towr.adapters import pc_melee_json_schema as schema
from towr.adapters.ranged_json_errors import RangedInputErrorCode as Code


def samples():
    simulation=document()
    balance=document(balance=True)
    simulation_command=wire.parse_pc_melee_simulation_request(json.dumps(simulation))
    balance_command=wire.parse_pc_melee_balance_request(json.dumps(balance))
    return (
        (schema.validate_pc_melee_simulation_document,'request',simulation),
        (schema.validate_pc_melee_balance_document,'request',balance),
        (schema.validate_pc_melee_simulation_document,'result',json.loads(
            wire.encode_pc_melee_simulation_result(simulation_command,aggregate(simulation_command.request)))),
        (schema.validate_pc_melee_balance_document,'result',json.loads(
            wire.encode_pc_melee_balance_result(balance_command,balance_result(balance_command)))),
        (schema.validate_pc_melee_simulation_document,'error',json.loads(
            wire.encode_pc_melee_simulation_error(PcMeleeSimulationInputError(Code.INVALID_JSON,'bad')))),
        (schema.validate_pc_melee_balance_document,'error',json.loads(
            wire.encode_pc_melee_balance_error(PcMeleeBalanceInputError(Code.INVALID_INPUT,'bad',path='/generation')))),
    )


class PcMeleeJsonSchemaTests(unittest.TestCase):
    def test_weapon_enum_is_exact_and_applies_to_request_and_all_result_sources(self):
        weapons=['staff','sword','dagger','axe','warhammer','morning_star','foot_spear','polearm',
            'pickaxe','flail','billhook','halberd','glaive','greataxe','greatsword','greathammer']
        common=json.loads(files('towr.adapters.schemas').joinpath('pc-melee-common.schema.json')
            .read_text(encoding='utf-8'))
        from towr.domain.weapon_catalog import WeaponKind, NPC_ONLY_WEAPON_KINDS
        declared=common['$defs']['pc']['properties']['weapon']
        self.assertEqual(set(declared),{'enum'})
        self.assertEqual(set(declared['enum']),{kind.value for kind in WeaponKind if kind not in NPC_ONLY_WEAPON_KINDS})
        self.assertEqual(len(declared['enum']),len(WeaponKind)-len(NPC_ONLY_WEAPON_KINDS))
        for balance,variable_grip in ((balance,grip) for balance in (False,True)
                for grip in ('left','right','both')):
            raw=document(balance=balance,party_size=len(weapons))
            key='template' if balance else 'scenario'
            for member,weapon in zip(raw[key]['party'],weapons):
                member['pc']['weapon']=weapon
                member['initial_weapon_hand']='both' if weapon in ('pickaxe','flail','billhook','halberd','glaive','greataxe','greatsword','greathammer') else 'left'
                if weapon in ('foot_spear','polearm'):
                    member['initial_weapon_hand']=variable_grip
            validate=schema.validate_pc_melee_balance_document if balance else schema.validate_pc_melee_simulation_document
            validate(raw)
            parse=wire.parse_pc_melee_balance_request if balance else wire.parse_pc_melee_simulation_request
            command=parse(json.dumps(raw))
            result=json.loads(wire.encode_pc_melee_balance_result(command,balance_result(command)) if balance
                else wire.encode_pc_melee_simulation_result(command,aggregate(command.request)))
            validate(result,'result')
            result_sources=[result['request'][key]]
            if balance:
                result_sources.extend(candidate['request']['scenario'] for candidate in result['candidates'])
            for source in result_sources:
                self.assertEqual([member['pc']['weapon'] for member in source['party']],weapons)
                self.assertEqual([member['initial_weapon_hand'] for member in source['party']
                    if member['pc']['weapon'] in ('foot_spear','polearm')],[variable_grip,variable_grip])
                for weapon in ('unknown_weapon','AXE','Morning Star','morning-star','',False,1,None,[],{}):
                    saved=source['party'][0]['pc']['weapon']
                    source['party'][0]['pc']['weapon']=weapon
                    with self.subTest(balance=balance,weapon=weapon),self.assertRaises(ValidationError):
                        validate(result,'result')
                    source['party'][0]['pc']['weapon']=saved
            for weapon in ('unknown_weapon','AXE','Morning Star','morning-star','',False,1,None,[],{}):
                changed=deepcopy(raw)
                changed[key]['party'][0]['pc']['weapon']=weapon
                with self.subTest(balance=balance,request_weapon=weapon),self.assertRaises(ValidationError):
                    validate(changed)

    def test_weighted_net_requires_its_real_profiles_and_two_handed_inventory(self):
        for balance in (False,True):
            raw=weighted_net_document(balance=balance)
            key='template' if balance else 'scenario'
            validate=schema.validate_pc_melee_balance_document if balance else schema.validate_pc_melee_simulation_document
            parse=wire.parse_pc_melee_balance_request if balance else wire.parse_pc_melee_simulation_request
            validate(raw)
            command=parse(json.dumps(raw))
            result=json.loads(wire.encode_pc_melee_balance_result(command,balance_result(command)) if balance
                else wire.encode_pc_melee_simulation_result(command,aggregate(command.request)))
            validate(result,'result')
            for field in ('ballistic_skill','throwing'):
                changed=deepcopy(raw)
                del changed[key]['party'][0]['pc'][field]
                with self.subTest(balance=balance,missing=field),self.assertRaises(ValidationError):
                    validate(changed)
                changed=deepcopy(raw)
                changed[key]['party'][0]['pc'][field]=True
                with self.subTest(balance=balance,boolean=field),self.assertRaises(ValidationError):
                    validate(changed)
            for grip in ('left','right'):
                changed=deepcopy(raw)
                changed[key]['party'][0]['initial_weapon_hand']=grip
                with self.subTest(balance=balance,grip=grip),self.assertRaises(ValidationError):
                    validate(changed)

    def test_ally_recover_strategy_and_counters_are_current_required_closed_shapes(self):
        raw=document(party_size=2)
        member=raw['scenario']['party'][0]
        member.update(policy='recover_ally_or_attack_or_recover_self',
            ally_recover_policy={'beneficiary_id':'pc2'})
        schema.validate_pc_melee_simulation_document(raw)
        for policy,criteria in (('attack_or_recover_self',{'beneficiary_id':'pc2'}),
                ('help_ally_or_attack_or_recover_self',{'beneficiary_id':'pc2'}),
                ('recover_ally_or_attack_or_recover_self',None),
                ('recover_ally_or_attack_or_recover_self',{}),
                ('recover_ally_or_attack_or_recover_self',{'beneficiary_id':False}),
                ('recover_ally_or_attack_or_recover_self',{'beneficiary_id':'pc2','extra':0})):
            changed=deepcopy(raw)
            changed['scenario']['party'][0].update(policy=policy,ally_recover_policy=criteria)
            with self.subTest(policy=policy,criteria=criteria),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(changed)
        changed=deepcopy(raw)
        del changed['scenario']['party'][0]['ally_recover_policy']
        with self.assertRaises(ValidationError):
            schema.validate_pc_melee_simulation_document(changed)
        command=wire.parse_pc_melee_simulation_request(json.dumps(raw))
        result=json.loads(wire.encode_pc_melee_simulation_result(command,aggregate(command.request)))
        schema.validate_pc_melee_simulation_document(result,'result')
        for field in ('ally_recover_action_trial_count','ally_recover_action_counts','total_ally_recover_action_count'):
            changed=deepcopy(result)
            del changed['summary'][field]
            with self.subTest(missing=field),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(changed,'result')
        for value in (True,-1,1.5,None):
            changed=deepcopy(result)
            changed['summary']['ally_recover_action_counts'][0]['count']=value
            with self.subTest(count=value),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(changed,'result')

    def test_help_target_skill_shapes_are_required_closed_and_correlated(self):
        raw=document(party_size=2)
        helper=raw['scenario']['party'][1]
        helper['policy']='help_ally_or_attack_or_recover_self'
        for target,skill in (('attack','melee'),('first_incoming_protection','defence'),
                ('first_incoming_protection','athletics'),('first_incoming_protection','melee')):
            helper['help_policy']={'beneficiary_id':'pc','target':target,'skill':skill}
            schema.validate_pc_melee_simulation_document(raw)
        for target,skill in (('attack','defence'),('first_incoming_protection',None),
                ('first_incoming_protection','shooting'),('first_incoming_protection',False),
                ('protection','defence'),(True,'athletics')):
            helper['help_policy']={'beneficiary_id':'pc','target':target,'skill':skill}
            with self.subTest(target=target,skill=skill),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(raw)
        for field in ('beneficiary_id','target','skill'):
            helper['help_policy']=melee_help('pc')
            del helper['help_policy'][field]
            with self.subTest(missing=field),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(raw)
        helper['help_policy']=dict(melee_help('pc'),incoming_attacker_id='minion1')
        with self.assertRaises(ValidationError):
            schema.validate_pc_melee_simulation_document(raw)

    def test_help_strategy_and_summary_metrics_are_current_required_closed_shapes(self):
        raw=document(party_size=2)
        helper=raw['scenario']['party'][1]
        helper.update(policy='help_ally_or_attack_or_recover_self',help_policy=melee_help('pc'))
        schema.validate_pc_melee_simulation_document(raw)
        for policy,criteria in (('attack_or_recover_self',melee_help('pc')),
                ('help_ally_or_attack_or_recover_self',None),
                ('help_ally_or_attack_or_recover_self',{}),
                ('help_ally_or_attack_or_recover_self',{'beneficiary_id':False}),
                ('help_ally_or_attack_or_recover_self',{'beneficiary_id':'pc','extra':1})):
            changed=deepcopy(raw)
            changed['scenario']['party'][1].update(policy=policy,help_policy=criteria)
            with self.subTest(policy=policy,criteria=criteria),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(changed)
        changed=deepcopy(raw)
        del changed['scenario']['party'][1]['help_policy']
        with self.assertRaises(ValidationError):
            schema.validate_pc_melee_simulation_document(changed)
        command=wire.parse_pc_melee_simulation_request(json.dumps(raw))
        result=json.loads(wire.encode_pc_melee_simulation_result(command,aggregate(command.request)))
        schema.validate_pc_melee_simulation_document(result,'result')
        for field in ('help_action_counts','help_action_trial_count','total_help_action_count'):
            changed=deepcopy(result)
            del changed['summary'][field]
            with self.subTest(missing=field),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(changed,'result')
        changed=deepcopy(result)
        changed['summary']['help_action_counts'][0]['count']=True
        with self.assertRaises(ValidationError):
            schema.validate_pc_melee_simulation_document(changed,'result')

    def test_glorious_strategy_is_explicit_composable_closed_and_strictly_typed(self):
        raw=document()
        member=raw['scenario']['party'][0]
        member.update(fate_policy='configured',glorious_policy={
            'skills':['melee','defence','athletics','endurance','shooting','dexterity','willpower','throwing','brawn'],
            'maximum_initial_successes':1,'minimum_remaining_spends':0})
        schema.validate_pc_melee_simulation_document(raw)
        awareness=deepcopy(raw)
        awareness['scenario']['party'][0]['glorious_policy']['skills']=['awareness']
        schema.validate_pc_melee_simulation_document(awareness)
        for field,value in (('skills',[]),('skills',['melee','melee']),
                ('skills',['unknown']),('skills',['Brawn']),('skills',[True]),
                ('maximum_initial_successes',True),('minimum_remaining_spends',False),
                ('maximum_initial_successes',-1),('minimum_remaining_spends',-1)):
            changed=deepcopy(raw)
            changed['scenario']['party'][0]['glorious_policy'][field]=value
            with self.subTest(field=field,value=value),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(changed)
        for field in ('skills','maximum_initial_successes','minimum_remaining_spends'):
            changed=deepcopy(raw)
            del changed['scenario']['party'][0]['glorious_policy'][field]
            with self.subTest(missing=field),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(changed)
        member['near_miss_policy']={'minimum_table_total':14,'minimum_rating_to_keep':1}
        schema.validate_pc_melee_simulation_document(raw)
        for field in ('glorious_policy','near_miss_policy'):
            changed=deepcopy(raw)
            del changed['scenario']['party'][0][field]
            with self.subTest(missing=field),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(changed)

    def test_near_miss_strategy_is_closed_required_and_correlated_with_fate_policy(self):
        raw=document(party_size=2)
        member=raw['scenario']['party'][1]
        member.update(fate_policy='configured',near_miss_policy={
            'minimum_table_total':16,'minimum_rating_to_keep':0})
        schema.validate_pc_melee_simulation_document(raw)
        for field in ('minimum_table_total','minimum_rating_to_keep'):
            changed=deepcopy(raw)
            del changed['scenario']['party'][1]['near_miss_policy'][field]
            with self.subTest(missing=field),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(changed)
        for policy,criteria in (('decline_optional_fate',member['near_miss_policy']),
                ('configured',None),('invented',None)):
            changed=deepcopy(raw)
            changed['scenario']['party'][1].update(fate_policy=policy,near_miss_policy=criteria)
            with self.subTest(policy=policy,criteria=criteria),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(changed)
        for field in ('minimum_table_total','minimum_rating_to_keep'):
            changed=deepcopy(raw)
            changed['scenario']['party'][1]['near_miss_policy'][field]=True
            with self.subTest(boolean=field),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(changed)

    def test_current_heavy_policies_are_required_closed_and_not_legacy_aliases(self):
        for field in ('random_side_policy','heavy_wound_policy'):
            for value in (None,True,'invented'):
                raw=document(party_size=2)
                raw['scenario']['party'][1][field]=value
                with self.subTest(field=field,value=value),self.assertRaises(ValidationError):
                    schema.validate_pc_melee_simulation_document(raw)
        raw=document(party_size=2)
        second=raw['scenario']['party'][1]
        second['random_hand_policy']=second.pop('random_side_policy')
        with self.assertRaises(ValidationError):
            schema.validate_pc_melee_simulation_document(raw)

    def test_profile_npc_kind_and_limit_are_complete_closed_and_type_specific(self):
        raw=document(party_size=2,mixed=True)
        schema.validate_pc_melee_simulation_document(raw)
        definition=raw['scenario']['enemies'][1]['definition']
        for field in definition.keys()-{'groups'}:
            changed=deepcopy(raw)
            del changed['scenario']['enemies'][1]['definition'][field]
            with self.subTest(missing=field),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(changed)
        for field,value in (('injury_policy','champion'),('injury_policy','invented'),
                            ('wound_limit',True),('wound_limit',None),('wound_limit',0),
                            ('wound_effect',None)):
            changed=deepcopy(raw)
            changed['scenario']['enemies'][1]['definition'][field]=value
            with self.subTest(field=field,value=value),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(changed)
        changed=deepcopy(raw)
        changed['scenario']['enemies'][0]['definition']['wound_limit']=2
        with self.assertRaises(ValidationError):
            schema.validate_pc_melee_simulation_document(changed)
        for limit in (1,2,50):
            changed=deepcopy(raw)
            changed['scenario']['enemies'][1]['definition']['wound_limit']=limit
            schema.validate_pc_melee_simulation_document(changed)
            # The current shared contract also admits an explicit profile
            # Monstrosity; generated NPCs have their separate narrower source.
            changed['scenario']['enemies'][1]['definition']['injury_policy']='monstrosity'
            changed['scenario']['enemies'][1]['definition']['monstrosity']=dict(size=2,reaction='undead_monstrosity',gm_confirmation_id='gm:fixture-monster')
            schema.validate_pc_melee_simulation_document(changed)

    def test_current_documents_and_shared_refs_resolve_offline(self):
        names=['pc-melee-common.schema.json','talent-common.schema.json','faith-world-common.schema.json',
            'faith-reinforcement.schema.json','water-scene-common.schema.json', *[
            f'pc-melee-{family}-{kind}-v1.schema.json'
            for family in ('simulation','balance') for kind in ('request','result','error')]]
        resources=files('towr.adapters.schemas')
        documents=[json.loads(resources.joinpath(name).read_text(encoding='utf-8')) for name in names]
        self.assertEqual(len({document['$id'] for document in documents}),len(names))
        registry=Registry().with_resources((doc['$id'],Resource.from_contents(doc)) for doc in documents)
        refs=[]
        def collect(value,base):
            if isinstance(value,dict):
                if '$ref' in value:
                    refs.append((base,value['$ref']))
                for child in value.values():
                    collect(child,base)
            elif isinstance(value,list):
                for child in value:
                    collect(child,base)
        with patch('socket.create_connection',side_effect=AssertionError('schemas must be offline')):
            for doc in documents:
                Draft202012Validator.check_schema(doc)
                collect(doc,doc['$id'])
            self.assertGreater(len(refs),0)
            for base,reference in refs:
                registry.resolver(base_uri=base).lookup(reference)
            for validator,kind,value in samples():
                validator(value,kind)

    def test_six_public_shapes_require_every_field_and_reject_unknown_fields(self):
        for validator,kind,value in samples():
            for name in value:
                changed=deepcopy(value)
                del changed[name]
                with self.subTest(kind=kind,field=name),self.assertRaises(ValidationError):
                    validator(changed,kind)
            changed=dict(value,not_in_contract=True)
            with self.subTest(kind=kind),self.assertRaises(ValidationError):
                validator(changed,kind)

    def test_nested_result_and_error_fields_are_closed(self):
        for validator,kind,value in samples():
            if kind=='request':
                continue
            changed=deepcopy(value)
            inner=changed['error'] if kind=='error' else changed['runtime']
            inner['private_cause']='forbidden'
            with self.subTest(kind=kind),self.assertRaises(ValidationError):
                validator(changed,kind)
        balance=samples()[3][2]
        for path in (('candidates',0,'summary'),('candidates',0,'summary','pc_defeat_counts',0),
                     ('candidates',0,'summary','near_miss_burn_counts',0),
                     ('candidates',0,'summary','glorious_spend_counts',0),
                     ('candidates',0,'assessment'),('request','evaluation')):
            changed=deepcopy(balance)
            target=changed
            for name in path:
                target=target[name]
            target['extra']=True
            with self.subTest(path=path),self.assertRaises(ValidationError):
                schema.validate_pc_melee_balance_document(changed,'result')

    def test_familiar_and_group_facts_are_optional_but_keep_their_closed_shapes(self):
        raw=document()
        member=raw['scenario']['party'][0]
        definition=raw['scenario']['enemies'][0]['definition']
        member.pop('familiar',None)
        member.pop('groups',None)
        definition.pop('groups',None)
        schema.validate_pc_melee_simulation_document(raw)
        scenario=wire.parse_pc_melee_simulation_request(json.dumps(raw)).request.scenario
        self.assertIsNone(scenario.party[0].familiar)
        self.assertEqual(scenario.party[0].groups,())
        self.assertEqual(scenario.enemies[0].definition.groups,())

        from tests.unit.test_generated_familiar_sources import source as familiar_template
        from towr.adapters._familiar_json import familiar_source_document
        from towr.adapters._talent_json import acquired_talents_document
        from towr.domain.talent_catalog import FamiliarEffect
        familiar=familiar_template(FamiliarEffect.COMBATANT)
        member['familiar']=familiar_source_document(familiar.familiar)
        member['talents']=acquired_talents_document((familiar.talent,))
        membership=dict(group_id='guard',kind='faction',gm_confirmation_id='gm:guard')
        member['groups']=[membership]
        definition['groups']=[membership]
        schema.validate_pc_melee_simulation_document(raw)
        scenario=wire.parse_pc_melee_simulation_request(json.dumps(raw)).request.scenario
        self.assertEqual(scenario.party[0].familiar,familiar.familiar)
        self.assertEqual(scenario.party[0].groups,scenario.enemies[0].definition.groups)
        self.assertEqual(scenario.party[0].groups[0].gm_confirmation_id,'gm:guard')

        for path,field in ((('party',0,'familiar','facts'),'alive'),
                (('party',0,'groups',0),'kind'),(('enemies',0,'definition','groups',0),'gm_confirmation_id')):
            changed=deepcopy(raw)
            nested=changed['scenario']
            for segment in path:
                nested=nested[segment]
            del nested[field]
            with self.subTest(path=path,field=field),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(changed)

        definition['groups']=[dict(membership,kind='region')]
        schema.validate_pc_melee_simulation_document(raw)
        with self.assertRaisesRegex(PcMeleeSimulationInputError,'one semantic group cannot change category') as caught:
            wire.parse_pc_melee_simulation_request(json.dumps(raw))
        self.assertEqual(caught.exception.path,'/scenario')

    def test_party_members_and_loss_counts_require_complete_closed_shapes(self):
        raw=document(party_size=2)
        for field in raw['scenario']['party'][1].keys()-{'familiar','groups'}:
            changed=deepcopy(raw)
            del changed['scenario']['party'][1][field]
            with self.subTest(field=field),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(changed)
        changed=deepcopy(raw)
        changed['scenario']['party'][1]['invented_state']={}
        with self.assertRaises(ValidationError):
            schema.validate_pc_melee_simulation_document(changed)
        command=wire.parse_pc_melee_simulation_request(json.dumps(raw))
        result=json.loads(wire.encode_pc_melee_simulation_result(command,aggregate(command.request)))
        for field in ('any_pc_defeated_count','pc_defeat_counts','near_miss_burn_trial_count',
                      'near_miss_burn_counts','total_near_miss_burn_count',
                      'glorious_spend_trial_count','glorious_spend_counts','total_glorious_spend_count'):
            changed=deepcopy(result)
            del changed['summary'][field]
            with self.subTest(field=field),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(changed,'result')

    def test_execution_modes_refuse_bool_or_missing_or_irrelevant_process_options(self):
        for execution in ({'mode':'sequential','workers':None}, {'mode':'process'},
                          {'mode':'process','workers':True,'batch_size':1},
                          {'mode':'process','workers':62,'batch_size':1},
                          {'mode':'process','workers':1,'batch_size':0}):
            raw=document()
            raw['execution']=execution
            with self.subTest(execution=execution),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(raw)
        raw=document()
        raw['execution']={'mode':'process','workers':61,'batch_size':1}
        schema.validate_pc_melee_simulation_document(raw)

    def test_fate_and_enemy_derived_scope_cannot_be_overridden_in_wire(self):
        for update in (lambda raw:raw['scenario']['party'][0]['fate'].update(spends=[{}]),
                       lambda raw:raw['scenario']['enemies'][0]['definition']['attack']['test_profile'].update(pool_cap=4),
                       lambda raw:raw['scenario']['enemies'][0]['definition']['attack']['damage'].update(success_multiplier=2),
                       lambda raw:raw['scenario']['party'][0]['defeat_decisions'][0].update(gm_approved=False),
                       lambda raw:raw['scenario']['party'][0]['pc'].update(armour_bonus=False)):
            raw=document()
            update(raw)
            with self.subTest(update=update),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(raw)

    def test_current_family_versions_and_kinds_have_no_legacy_shapes(self):
        raw=document()
        for version in ('0','2','6',1,True):
            with self.subTest(version=version),self.assertRaises(ValidationError):
                schema.validate_pc_melee_simulation_document(dict(raw,schema_version=version))
        with self.assertRaises(ValidationError):
            schema.validate_pc_melee_balance_document(raw)
        for kind in ('other',None):
            with self.assertRaises(ValueError):
                schema._validator(kind)
        with self.assertRaises(ValueError):
            schema._validator('request','other')

    def test_validator_cache_is_bounded_to_the_six_current_shapes(self):
        schema._validator.cache_clear()
        for family in ('simulation','balance'):
            for kind in ('request','result','error'):
                self.assertIs(schema._validator(kind,family),schema._validator(kind,family))
        info=schema._validator.cache_info()
        self.assertEqual((info.maxsize,info.currsize,info.misses),(6,6,6))


if __name__=='__main__':
    unittest.main()
