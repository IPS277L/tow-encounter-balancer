"""Actual browser execution of the deterministic workload and planning policy."""
import html
from importlib.resources import files
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import unittest

from towr.adapters._local_ui_page import read_ui_asset
from towr.domain.generated_npc_models import GENERATED_PHYSICAL_WEAPONS
from tests.support.workspace_temp import workspace_temp_directory


UI_SCRIPT = read_ui_asset('/assets/ui.js')[0].decode('utf-8')
PLANNING_SCRIPT = files('towr.adapters.ui_assets').joinpath('planning.js').read_text(encoding='utf-8')


BROWSER=os.environ.get('TOWR_UI_BROWSER') or shutil.which('chromium') or shutil.which('google-chrome')
if not BROWSER:
    edge=Path(r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
    BROWSER=str(edge) if edge.is_file() else None


CHECK=r'''
const copy=value=>JSON.parse(JSON.stringify(value));
const canonical=value=>JSON.stringify(value);
const assert=(condition,name)=>{if(!condition)throw Error(name);};
const budget=plan=>plan.max_candidates*plan.exploration_trials+plan.top_k*plan.finalist_trials;
const standard=copy(inputs.melee);standard.npc_count={minimum:1,maximum:10};standard.max_rounds=15;
assert(canonical(generatedWeaponIds)===canonical(inputs.generated_weapon_ids),'UI and server expose the same ordered generated weapons');
standard.targets={win_rate:{numerator:1,denominator:2},started_rounds:{numerator:5,denominator:1}};
standard.search.max_total_trials=100;
const fellowshipParty=copy(standard);fellowshipParty.search_space=null;fellowshipParty.party=fellowshipParty.party.slice(0,1);delete fellowshipParty.party[0].characteristics.fellowship;fellowshipParty.party[0].talent_facts={fellowship:5};assert(canonical(planningSearchSpace(fellowshipParty).fellowship)===canonical([4,5,6]),'automatic Fellowship follows the authoritative initial Talent facts');
const original=canonical(standard),baseTime=estimatedSearchTime(standard),basePlan=automaticSearchPlan(standard);
assert(baseTime.low>0&&baseTime.high>=baseTime.low,'positive ordered time interval');
assert(canonical(standard)===original,'estimation and planning do not mutate the input');
const blockedPassages=copy(standard);blockedPassages.scene.enemy_zone_blocking=true;
const blockedBefore=canonical(blockedPassages);automaticSearchPlan(blockedPassages);estimatedSearchTime(blockedPassages);
assert(blockedPassages.scene.enemy_zone_blocking===true&&canonical(blockedPassages)===blockedBefore,'planning preserves the explicit GM enemy Zone blocking fact');
const companionScene=copy(standard);companionScene.scene.dismounted_mount_policy='wait_and_recover';companionScene.scene.dismounted_mounts_are_combatants=true;
const companionBefore=canonical(companionScene);automaticSearchPlan(companionScene);estimatedSearchTime(companionScene);
assert(canonical(companionScene)===companionBefore,'planning preserves mount policy and the explicit GM companion combatant status');
assert(basePlan.max_candidates>=8&&basePlan.max_candidates<=64,'ordinary capacity explores a useful range of candidates');
assert(basePlan.exploration_trials>=8&&basePlan.top_k<=basePlan.max_candidates,'screening and finalists are bounded');
assert(Number.isSafeInteger(budget(basePlan))&&budget(basePlan)<=searchCostModel.maxTrials,'automatic trial budget stays bounded');
const moreTrials=copy(standard);moreTrials.search.max_total_trials*=2;
assert(estimatedSearchTime(moreTrials).low>baseTime.low&&estimatedSearchTime(moreTrials).high>baseTime.high,'more trials increase both time bounds');
const ranged=copy(standard);ranged.party[0]=copy(inputs.mixed.party[0]);
assert(estimatedSearchTime(ranged).high>baseTime.high,'PC ranged equipment contributes to cost');
assert(budget(automaticSearchPlan(ranged))<budget(basePlan),'costlier ranged party receives fewer automatic trials');
const costly=copy(ranged);costly.npc_count={minimum:10,maximum:10};costly.max_rounds=30;costly.targets.started_rounds.numerator=15;
const costlyCapacity=Math.max(searchCostModel.minTrials,Math.min(searchCostModel.maxTrials,Math.floor(searchCostModel.targetSeconds/simulationCostEstimate(costly).seconds)));
const costlyPlan=automaticSearchPlan(costly);
assert(costlyCapacity<192&&costlyPlan.exploration_trials===8,'limited capacity preserves breadth with eight screening trials');
assert(costlyPlan.finalist_trials>0&&budget(costlyPlan)<=costlyCapacity,'fallback retains independent validation within the same capacity');
const noShield=copy(ranged);noShield.party[0].equipment.armour=[];
assert(estimatedSearchTime(ranged).high>estimatedSearchTime(noShield).high,'actual Shield kind contributes to cost independently');
const noBackup=copy(noShield);noBackup.party[0].equipment.weapons=noBackup.party[0].equipment.weapons.filter(item=>item.location!=='carried');
assert(estimatedSearchTime(noShield).high>estimatedSearchTime(noBackup).high,'carried melee backup contributes independently');
const highRangedDice=copy(ranged);highRangedDice.party[0].characteristics.ballistic_skill=8;highRangedDice.party[0].characteristics.initiative=8;
assert(estimatedSearchTime(highRangedDice).high>estimatedSearchTime(ranged).high,'actual BS and Initiative contribute to cost');
const mage=copy(ranged);mage.party.push(copy(inputs.mage.party[0]));
assert(estimatedSearchTime(mage).high>estimatedSearchTime(ranged).high,'caster and extra actor contribute to cost');
const oneSpell=copy(mage);oneSpell.party.at(-1).magic.memorised_spells=oneSpell.party.at(-1).magic.memorised_spells.slice(0,1);
assert(estimatedSearchTime(mage).high>estimatedSearchTime(oneSpell).high,'spell choices contribute independently');
const talented=copy(standard);talented.party[0].talents=[{id:'defensive_stance',acquisitions:[{phase:'advancement',funding:'xp'}]}];
assert(estimatedSearchTime(talented).high>baseTime.high,'PC combat talents contribute to cost');
const many=copy(standard);many.npc_count.maximum=20;
assert(estimatedSearchTime(many).high>baseTime.high,'more NPCs increase cost at the same trial count');
const longer=copy(standard);longer.max_rounds=30;longer.targets.started_rounds.numerator=10;
assert(estimatedSearchTime(longer).high>baseTime.high&&budget(automaticSearchPlan(longer))<budget(basePlan),'longer encounters increase cost and reduce trial capacity');
const meleeNpc=copy(standard);meleeNpc.search_space=planningSearchSpace(standard);meleeNpc.search_space.weapon=['staff'];meleeNpc.search_space.allowed_talents=[];
const rangedNpc=copy(meleeNpc);rangedNpc.search_space.weapon=['pistol'];
assert(estimatedSearchTime(rangedNpc).high>estimatedSearchTime(meleeNpc).high,'NPC ranged component contributes to cost');
const npcTalent=copy(meleeNpc);npcTalent.search_space.allowed_talents=['wild_attack'];
assert(estimatedSearchTime(npcTalent).high>estimatedSearchTime(meleeNpc).high,'permitted NPC talents contribute to cost');
const finite=copy(meleeNpc);finite.npc_count={minimum:1,maximum:1};
finite.search_space.brawn=[3];finite.search_space.endurance=[3];
for(const key of Object.keys(finite.search_space))if(Array.isArray(finite.search_space[key]))finite.search_space[key]=finite.search_space[key].slice(0,1);
assert(automaticSearchPlan(finite).max_candidates===1,'finite source space caps candidates');
const finiteThrowing=copy(finite);finiteThrowing.search_space.weapon=['rock'];finiteThrowing.search_space.throwing=[3];finiteThrowing.search_space.ballistic_skill=[3];
assert(automaticSearchPlan(finiteThrowing).max_candidates===1,'fixed Throwing source space keeps a single candidate');
finiteThrowing.search_space.throwing=[3,4];finiteThrowing.search_space.ballistic_skill=[2,3];
assert(automaticSearchPlan(finiteThrowing).max_candidates===4,'actual Throwing and shared BS both contribute independent source freedom');
const extreme=copy(standard);extreme.targets.win_rate={numerator:99,denominator:100};
assert(basePlan.finalist_trials>automaticSearchPlan(extreme).finalist_trials,'central win target reserves more independent precision');
const reseeded=copy(standard);reseeded.search.master_seed='101';
assert(canonical(automaticSearchPlan(reseeded))===canonical(basePlan),'seed does not change deterministic workload allocation');
assert(canonical(executionCostEstimate(standard))===canonical({...simulationCostEstimate(standard),startupSeconds:0}),'sequential workload estimate remains unchanged');
let previousTime=baseTime.high,previousBudget=budget(basePlan);
for(const workers of [2,3,4]){
 const parallel=copy(standard);parallel.execution={mode:'process',workers};
 const before=canonical(parallel),time=estimatedSearchTime(parallel),plan=automaticSearchPlan(parallel),cost=executionCostEstimate(parallel);
 assert(time.low>0&&time.high>=time.low&&time.high<previousTime,'measured process throughput reduces ordered ETA at '+workers+' workers');
 assert(budget(plan)>previousBudget&&budget(plan)<=searchCostModel.maxTrials,'process throughput increases bounded useful trial allocation at '+workers+' workers');
 assert(cost.startupSeconds+budget(plan)*cost.seconds<=searchCostModel.targetSeconds,'process automatic plan fits same wall target including one pool startup');
 assert(canonical(parallel)===before,'process planning and ETA preserve full source');
 previousTime=time.high;previousBudget=budget(plan);
}
const four=copy(standard);four.execution={mode:'process',workers:4};
const manyWorkers=copy(four);manyWorkers.execution.workers=61;
assert(canonical(estimatedSearchTime(manyWorkers))===canonical(estimatedSearchTime(four))&&canonical(automaticSearchPlan(manyWorkers))===canonical(automaticSearchPlan(four)),'unmeasured worker counts receive no fabricated additional speedup');
const oneWorker=copy(four);oneWorker.execution.workers=1;
assert(estimatedSearchTime(oneWorker).high===baseTime.high+searchCostModel.processStartupSeconds,'one process retains sequential throughput plus pool startup');
for(const execution of [null,{},[],{mode:'other'},{mode:'sequential',workers:2},{mode:'process'},{mode:'process',workers:true},{mode:'process',workers:0},{mode:'process',workers:62},{mode:'process',workers:2.5},{mode:'process',workers:4,batch_size:1}]){
 const invalid=copy(standard);invalid.execution=execution;
 assert(estimatedSearchTime(invalid)===null,'invalid execution receives no invented ETA');
 let rejected=false;try{automaticSearchPlan(invalid);}catch(_){rejected=true;}
 assert(rejected,'invalid execution cannot produce an automatic precision plan');
}
const manual=copy(standard);manual.search={master_seed:'987',max_candidates:3,exploration_trials:2,top_k:2,finalist_trials:7,max_total_trials:999};
manual.execution={mode:'process',workers:4};
controls['auto-search'].checked=false;applySearchPlan(manual);
assert(canonical(manual.search)===canonical({master_seed:'987',max_candidates:3,exploration_trials:2,top_k:2,finalist_trials:7,max_total_trials:20}),'manual settings and seed survive; budget is derived');
assert(canonical(manual.execution)===canonical({mode:'process',workers:4}),'manual precision preserves explicit process execution');
controls['auto-search'].checked=true;const automatic=copy(standard);applySearchPlan(automatic);
assert(automatic.search.master_seed===standard.search.master_seed&&automatic.search.max_total_trials===budget(automatic.search),'automatic application preserves seed and exact budget');
const automaticProcess=copy(four);applySearchPlan(automaticProcess);
assert(canonical(automaticProcess.execution)===canonical(four.execution)&&automaticProcess.search.master_seed===four.search.master_seed,'automatic precision preserves process mode and seed');
assert(estimatedSearchTime({})===null,'invalid inputs have no invented estimate');
const unarmed=copy(standard);unarmed.search_space=copy(planningSearchSpace(standard));unarmed.search_space.weapon_count=[0];unarmed.party[0].equipment.weapons=[];unarmed.party[0].skills.brawn=4;
assert(simulationCostEstimate(unarmed)?.seconds>0&&estimatedSearchTime(unarmed)?.high>0,'zero physical items keep a valid Unarmed simulation plan');
assert(budget(automaticSearchPlan(unarmed))>0,'Unarmed still spends real simulation trials');
assert(playerBrawnRequired(unarmed.party[0]),'Unarmed requires an explicit Brawn field');
for(const kind of ['weighted_net','rock','throwing_spear','throwing_axe','throwing_knives','oil_flask','blasting_charge']){const member=copy(standard.party[0]);member.equipment.weapons=[{id:'throw',weapon:kind,location:'carried'}];assert(playerThrowingWeapons(member).length===1,'all carried Throwing weapons activate genuine BS and Throwing inputs: '+kind);}
assert(!pcFiniteThrowingWeapons.has('throwing_knives') && ['rock','throwing_spear','throwing_axe','oil_flask','blasting_charge'].every(kind=>pcFiniteThrowingWeapons.has(kind)),'finite item quantities exclude individual Knives within a battle set');
const knuckles=copy(standard.party[0]);knuckles.equipment.weapons=[{id:'knuckles',weapon:'knuckledusters',location:'carried'},{id:'sword',weapon:'sword',location:'left_hand'}];
assert(playerBrawnRequired(knuckles),'carried Knuckledusters also require Brawn preparation');
const sword=copy(knuckles);sword.equipment.weapons=sword.equipment.weapons.filter(item=>item.weapon!=='knuckledusters');
assert(!playerBrawnRequired(sword),'ordinary held Sword retains optional Brawn');
const automaticEnvelope=copy(standard);delete automaticEnvelope.search_space;
assert(planningSearchSpace(automaticEnvelope).endurance.length>0,'automatic client envelope includes real Endurance choices');
document.body.dataset.planningCheck='passed';
document.body.textContent=JSON.stringify({basePlan,baseTime,rangedPlan:automaticSearchPlan(ranged),rangedTime:estimatedSearchTime(ranged),mageTime:estimatedSearchTime(mage)});
'''


def planning_document():
    folder=Path('docs/examples/dynamic')
    inputs={name:json.loads((folder/file).read_text('utf-8')) for name,file in (
        ('melee','search.request.json'),('mixed','pc-ranged.request.json'),('mage','elemental-mage.request.json'))}
    inputs['generated_weapon_ids']=[weapon.value for weapon in GENERATED_PHYSICAL_WEAPONS]
    # Reuse the actual editor's whole-inventory predicate and its source sets.
    ranged_function=UI_SCRIPT.split('function playerRangedRequirements(member){',1)[1].split('\n}',1)[0]
    ranged_function='function playerRangedRequirements(member){'+ranged_function+'\n}'
    ranged_sets=UI_SCRIPT.split('const pcRangedWeapons=',1)[1].split('function playerThrowingWeapons',1)[0]
    close_set=re.search(r'pcCloseRangedWeapons=new Set\(\[[^\n]+?\]\)',UI_SCRIPT).group()
    ranged_sets='const '+close_set+';const pcRangedWeapons='+ranged_sets
    dependencies="const controls={};const byId=id=>controls[id]||(controls[id]={checked:false});let busy=false;const syncForm=()=>{},message=()=>{};"
    throwing_function=re.search(r'function playerThrowingWeapons\(member\)\{[^\n]+\}',UI_SCRIPT).group()
    brawn_function=re.search(r'function playerBrawnRequired\(member\)\{[^\n]+\}',UI_SCRIPT).group()
    talent_set=re.search(r'const pcCombatTalentIds=[^\n]+;',UI_SCRIPT).group()
    metadata=re.search(r'const talentMetadata=[^\n]+;',UI_SCRIPT).group()
    program='try{'+dependencies+metadata+talent_set+ranged_sets+ranged_function+throwing_function+brawn_function+PLANNING_SCRIPT
    program+='const inputs='+json.dumps(inputs)+';'+CHECK+"}catch(error){document.body.dataset.planningError=error.stack;document.body.textContent=error.stack;}"
    return '<!doctype html><html><body><script>'+program+'</script></body></html>'


@unittest.skipUnless(BROWSER,'installed Edge/Chromium required for actual JS policy checks')
class DynamicPlanningTests(unittest.TestCase):
    def test_workload_precision_manual_override_and_seed_in_actual_javascript(self):
        with workspace_temp_directory('towr-planning-') as temporary:
            folder=Path(temporary)
            page=folder/'planning.html';page.write_text(planning_document(),encoding='utf-8')
            arguments=['--headless=new','--disable-gpu','--no-first-run','--no-default-browser-check',
                '--dump-dom','--virtual-time-budget=1000','--user-data-dir='+str(folder/'profile'),page.as_uri()]
            if os.name=='nt':
                quote=lambda value:"'"+value.replace("'","''")+"'"
                output,errors=folder/'dom.txt',folder/'errors.txt'
                command=(f'$p=Start-Process -FilePath {quote(BROWSER)} '
                    f'-ArgumentList {quote(subprocess.list2cmdline(arguments))} -WindowStyle Hidden -Wait -PassThru '
                    f'-RedirectStandardOutput {quote(str(output))} -RedirectStandardError {quote(str(errors))}; exit $p.ExitCode')
                result=subprocess.run(['powershell.exe','-NoProfile','-Command',command],capture_output=True,timeout=25)
                dom=output.read_text('utf-8')
            else:
                result=subprocess.run([BROWSER,*arguments],capture_output=True,timeout=25)
                dom=result.stdout.decode('utf-8',errors='replace')
            self.assertEqual(result.returncode,0,result.stderr[-1500:])
            self.assertIn('data-planning-check="passed"',dom,html.unescape(dom[-2500:]))


if __name__=='__main__':
    unittest.main()
