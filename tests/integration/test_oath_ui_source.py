"""Actual editor DOM: explicit GM facts survive edits without starting a search."""
import html
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

from towr.adapters._local_ui_page import PAGE
from tests.support.local_ui_server import serve_ui_page
from tests.support.workspace_temp import workspace_temp_directory


BROWSER=os.environ.get('TOWR_UI_BROWSER') or shutil.which('chromium') or shutil.which('google-chrome')
if not BROWSER:
    edge=Path(r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
    BROWSER=str(edge) if edge.is_file() else None


CHECK=r'''
<script>
(async()=>{
 const assert=(value,name)=>{if(!value)throw Error(name);},copy=value=>JSON.parse(JSON.stringify(value));
 const field=path=>document.querySelector('[data-path="'+path+'"]');
 const change=(path,value)=>{const input=field(path);assert(input,'field '+path);if(input.type==='checkbox')input.checked=value;else input.value=value;input.dispatchEvent(new Event('change'));};
 const load=value=>{byId('request').value=pretty(value);syncForm();};
 try{
  for(let i=0;i<100&&!byId('request').value;i++)await new Promise(resolve=>setTimeout(resolve,1));
  assert(byId('request').value,'source loaded');byId('auto-search').checked=false;
  const original=read(),draft=copy(original);
  const throwing=copy(original);throwing.party=throwing.party.slice(0,1);
  throwing.party[0].equipment.weapons=[{id:'knife',weapon:'throwing_knives',location:'left_hand'}];
  delete throwing.party[0].ranged;
  throwing.party[0].characteristics.initiative=4;throwing.party[0].characteristics.ballistic_skill=3;
  throwing.party[0].skills.awareness=5;throwing.party[0].skills.throwing=4;
  load(throwing);change('party/0/characteristics/initiative','5');change('party/0/skills/awareness','6');
  byId('request-json-tab').click();byId('request-visual-tab').click();
  assert(read().party[0].characteristics.initiative===5&&read().party[0].skills.awareness===6,'pure Throwing retains editable generic I/Awareness');
  assert(!read().party[0].ranged&&!read().party[0].skills.shooting,'Aim preparation never creates fictitious Shooting');
  const reasonDraft=copy(original);reasonDraft.party=reasonDraft.party.slice(0,1);delete reasonDraft.party[0].characteristics.reason;reasonDraft.party[0].talent_facts={reason:4};load(reasonDraft);
  change('party/0/talent_facts/reason','6');
  assert(read().party[0].talent_facts.reason===6,'ordinary PC edits actual initial Reason through existing prerequisite facts');
  const reasonBefore=JSON.stringify(read()),reasonSpace=planningSearchSpace({...read(),search_space:null});
  assert(JSON.stringify(reasonSpace.reason)==='[5,6,7]','automatic Reason pool follows actual initial facts');
  assert(JSON.stringify(read())===reasonBefore,'planning never turns a derived modifier into an initial Reason fact');
  const manualReason=copy(read());manualReason.search_space={...reasonSpace,allowed_talents:[],reason:[4,8]};load(manualReason);
  change('search_space/reason','5, 9');
  assert(JSON.stringify(read().search_space.reason)==='[5,9]','manual Reason pool is editable in the ordinary range grid');
  const preservedReason=JSON.stringify(read());automaticSearchPlan(read());estimatedSearchTime(read());
  byId('request-json-tab').click();byId('request-visual-tab').click();
  assert(JSON.stringify(read())===preservedReason,'manual initial Reason and its pool survive planning and view changes');
  draft.party[0].talents=[{id:'honour_bound',acquisitions:[{phase:'advancement',funding:'xp',choice:{oath_id:'protect-allies'},devotion_confirmed:null}]}];
  draft.party[0].oath_context={gm_confirmation_id:'gm:actual',in_good_standing_confirmed:true,oath_id:'protect-allies',combat_tests_fulfil_oath_confirmed:false,forbidden_attack_skills:['shooting'],fleeing_breaks_oath:true,lady_prayer_before_battle_confirmed:false,honour_bound_used_this_session:true};
  load(draft);const before=JSON.stringify(read());byId('request-json-tab').click();byId('request-visual-tab').click();
  assert(JSON.stringify(read())===before,'view/render does not approve or repair GM facts');
  assert(field('party/0/oath_context/honour_bound_used_this_session').checked,'real session expenditure preserved');
  assert(!field('party/0/oath_context/unmitigated_success_scope_confirmed').checked,'omitted scope does not grant Unmitigated Success');
  change('party/0/oath_context/combat_tests_fulfil_oath_confirmed',true);
  assert(read().party[0].oath_context.combat_tests_fulfil_oath_confirmed===true,'explicit fulfilment edit');
  assert(read().party[0].oath_context.unmitigated_success_scope_confirmed!==true,'fulfilment confirmation does not imply outcome scope');
  change('party/0/oath_context/unmitigated_success_scope_confirmed',true);
  assert(read().party[0].oath_context.unmitigated_success_scope_confirmed===true,'scope is a separate deliberate GM fact');
  change('party/0/talents/0/acquisitions/0/choice/oath_id','new-oath');
  assert(read().party[0].oath_context.oath_id==='new-oath','intentional OathChoice edit stays matched');
  change('party/0/oath_context/in_good_standing_confirmed',false);
  assert(read().party[0].oath_context.in_good_standing_confirmed===false,'false is retained, not repaired');
  const npc=copy(original);npc.search_space=planningSearchSpace({...npc,search_space:null});npc.search_space.allowed_oath_sources=[];load(npc);
  const add=document.querySelector('[data-role="add-oath-source"]');assert(add,'NPC source add');add.click();
  let source=read().search_space.allowed_oath_sources[0];
  assert(source.context.in_good_standing_confirmed===false&&source.context.gm_confirmation_id==='','new source invents no GM approval');
  assert(!source.talent_facts.origin&&!(source.talent_facts.lores||[]).length,'new source invents no Origin/Lore');
  change('search_space/allowed_oath_sources/0/oath_id','defend-land');
  change('search_space/allowed_oath_sources/0/context/gm_confirmation_id','gm:npc');
  change('search_space/allowed_oath_sources/0/context/in_good_standing_confirmed',true);
  change('search_space/allowed_oath_sources/0/talents','both');
  source=read().search_space.allowed_oath_sources[0];
  assert(source.talents.some(t=>t.id==='blessings_of_the_lady'),'Lady selected explicitly');
  assert(!source.talent_facts.origin&&!(source.talent_facts.lores||[]).length,'adding Lady does not manufacture paid Requirements');
  change('search_space/allowed_oath_sources/0/talent_facts/origin','bretonnian_human');
  change('search_space/allowed_oath_sources/0/talent_facts/high_society',true);
  change('search_space/allowed_oath_sources/0/context/forbidden_attack_skills/shooting',true);
  source=read().search_space.allowed_oath_sources[0];
  assert(source.context.oath_id==='defend-land'&&source.talents[0].acquisitions[0].choice.oath_id==='defend-land','same source oath identity');
  assert(source.talent_facts.lores.some(l=>l.id==='high_society'&&l.magic===false),'explicit ordinary High Society Lore');
  assert(source.context.forbidden_attack_skills.includes('shooting'),'explicit prohibited action');
  assert(source.context.unmitigated_success_scope_confirmed===false,'NPC source has no automatic outcome permission');
  change('search_space/allowed_oath_sources/0/context/unmitigated_success_scope_confirmed',true);source=read().search_space.allowed_oath_sources[0];
  const hint=oathContextHint(source.context);assert(hint.includes('gm:npc')&&hint.includes('defend-land')&&hint.includes('Исходные GM-факты')&&hint.includes('Shooting'),'result Talent tooltip shows the actual initial GM context');
  const encoded=JSON.stringify(read());byId('request-json-tab').click();byId('request-visual-tab').click();assert(JSON.stringify(read())===encoded,'complete NPC source survives representation changes');
  const grail=copy(original);grail.party=grail.party.slice(0,1);
  grail.party[0].talents=[{id:'grail_vow',acquisitions:[{phase:'creation',funding:'free',choice:null,devotion_confirmed:null}]}];
  grail.party[0].talent_facts={grail_quest_completed:true};
  grail.party[0].oath_context={...blankOathContext(),gm_confirmation_id:'gm:grail',in_good_standing_confirmed:true,honour_bound_used_this_session:true,unmitigated_success_scope_confirmed:true,combat_tests_fulfil_oath_confirmed:true};
  load(grail);assert(field('party/0/oath_context/honour_bound_used_this_session').checked,'implied-only Vow displays its real shared expenditure');
  change('party/0/oath_context/gm_confirmation_id','gm:grail-edited');
  let knight=read().party[0];assert(knight.oath_context.honour_bound_used_this_session&&knight.oath_context.unmitigated_success_scope_confirmed&&knight.oath_context.combat_tests_fulfil_oath_confirmed,'Vow context edit does not reset implied Honour facts');
  assert(knight.talents.length===1&&knight.talents[0].id==='grail_vow','Vow context never manufactures Honour or Lady acquisitions');
  const composite=copy(read());composite.search_space=planningSearchSpace({...composite,search_space:null});
  composite.search_space.allowed_oath_sources=[{talents:copy(knight.talents),context:copy(knight.oath_context),talent_facts:{grail_quest_completed:true}}];load(composite);
  change('search_space/allowed_oath_sources/0/context/gm_confirmation_id','gm:composite');
  change('search_space/allowed_oath_sources/0/talents','both');
  source=read().search_space.allowed_oath_sources[0];assert(source.talents.some(t=>t.id==='grail_vow')&&source.talent_facts.grail_quest_completed,'legacy base-oath editor preserves actual Grail source and completion');
  change('search_space/allowed_oath_sources/0/talents','vows_only');
  source=read().search_space.allowed_oath_sources[0];assert(source.talents.length===1&&source.talents[0].id==='grail_vow'&&source.context.honour_bound_used_this_session,'implied-only source retains one real session bank');
  document.body.setAttribute('data-oath-check','passed');
 }catch(error){document.body.setAttribute('data-oath-check','failed:'+error.message);}
})();
</script>
'''


@unittest.skipUnless(BROWSER,'installed Edge/Chromium required for actual editor checks')
class OathUiSourceTests(unittest.TestCase):
    def test_actual_editor_preserves_and_edits_explicit_pc_and_npc_oath_sources(self):
        initial=json.loads(Path('docs/examples/dynamic/search.request.json').read_text(encoding='utf-8'))
        initial['party']=initial['party'][:1]
        page_source=PAGE.replace('</html>',CHECK+'</html>')
        with serve_ui_page(json.dumps(initial).encode('utf-8'),page_source) as url, \
                workspace_temp_directory('oath-editor-') as temporary:
            folder=Path(temporary)
            arguments=['--headless=new','--disable-gpu','--no-first-run','--no-default-browser-check',
                '--dump-dom','--virtual-time-budget=2000','--user-data-dir='+str(folder/'profile'),url]
            if os.name=='nt':
                quote=lambda value:"'"+value.replace("'","''")+"'"
                output,errors=folder/'dom.txt',folder/'errors.txt'
                command=(f'$p=Start-Process -FilePath {quote(BROWSER)} '
                    f'-ArgumentList {quote(subprocess.list2cmdline(arguments))} -WindowStyle Hidden -Wait -PassThru '
                    f'-RedirectStandardOutput {quote(str(output))} -RedirectStandardError {quote(str(errors))}; exit $p.ExitCode')
                result=subprocess.run(['powershell.exe','-NoProfile','-Command',command],capture_output=True,timeout=30)
                dom=output.read_text(encoding='utf-8')
            else:
                result=subprocess.run([BROWSER,*arguments],capture_output=True,timeout=30)
                dom=result.stdout.decode('utf-8',errors='replace')
            self.assertEqual(result.returncode,0,result.stderr[-1000:])
            self.assertIn('data-oath-check="passed"',dom,html.unescape(dom[-3500:]))
