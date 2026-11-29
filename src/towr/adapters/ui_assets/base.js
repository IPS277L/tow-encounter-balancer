
'use strict';
const byId = id => document.getElementById(id);
const paths = {minimum:['npc_count','minimum'],maximum:['npc_count','maximum'],
 maxRounds:['max_rounds'],seed:['search','master_seed'],candidates:['search','max_candidates'],
 exploration:['search','exploration_trials'],top:['search','top_k'],finalTrials:['search','finalist_trials']};
let lastResult=null, busy=false, activeRunId=null, cancelling=false, fileLoadVersion=0, resultFileLoadVersion=0, randomizingRequest=false;
function message(text,kind=''){byId('status').textContent=kind==='error'?text:'';byId('status').className=kind==='error'?'error':'';}
function pretty(value){return JSON.stringify(value,null,2)+'\n';}
function read(){const value=JSON.parse(byId('request').value);if(!value || typeof value!=='object' || Array.isArray(value))throw Error('Запрос должен быть JSON-объектом.');return value;}
function get(value,path){return path.reduce((v,k)=>v?.[k],value);}
function put(value,path,next){let owner=value;for(const k of path.slice(0,-1)){if(!Object.hasOwn(owner,k) || owner[k]===null || typeof owner[k]!=='object')throw Error('В JSON отсутствует раздел '+k);owner=owner[k];}owner[path.at(-1)]=next;}
function integer(text){const n=Number(text);if(!text.trim() || !Number.isSafeInteger(n))throw Error('Введите целое число.');return n;}
function fraction(text,scale=1){
 if(!/^\d+(\.\d{1,6})?$/.test(text))throw Error('Введите положительное число, не более 6 знаков после точки.');
 const [whole,decimal='']=text.split('.');let n=Number(whole+decimal),d=10**decimal.length*scale;
 if(!Number.isSafeInteger(n)||!Number.isSafeInteger(d))throw Error('Слишком большое число.');
 let a=n,b=d;while(b){const r=a%b;a=b;b=r;}return {numerator:n/a,denominator:d/a};
}
function syncForm(commit=true,requirePlan=false){
 const data=read(),before=JSON.stringify(data.search);let planFailure=null;
 try{applySearchPlan(data);}catch(error){planFailure=error;}
 if(commit&&before!==JSON.stringify(data.search))byId('request').value=pretty(data);
 markResultStale();
 for(const [id,path] of Object.entries(paths))byId(id).value=get(data,path)??'';
 const win=data.targets?.win_rate, rounds=data.targets?.started_rounds;
 byId('win').value=win?Number((100*win.numerator/win.denominator).toFixed(6)):'';
 byId('rounds').value=rounds?Number((rounds.numerator/rounds.denominator).toFixed(6)):'';
 updateSearchPlanSummary(data,planFailure);
 updatePlanControls();
 renderRequestVisual(data);
 // An unfinished character must remain editable even when planning fails.
 // Callers starting execution still receive the error after the form updates.
 if(planFailure&&requirePlan)throw planFailure;
}
function updateSearchPlanSummary(data,planFailure=null){
 const search=data.search,win=data.targets?.win_rate,rounds=data.targets?.started_rounds;
 const roundText=rounds?Number((rounds.numerator/rounds.denominator).toFixed(6)):'';
 const timeText=formatSearchTime(estimatedSearchTime(data));
 byId('cost').textContent=planFailure?'План: '+planFailure.message:search?'План: '+search.max_candidates+' составов × '+search.exploration_trials+' боёв + '+search.top_k+' финалиста × '+search.finalist_trials+' боёв = до '+search.max_total_trials+' симуляций · '+timeText+'.':'';
 byId('settings-preview').textContent=data.npc_count&&win?data.npc_count.minimum+'–'+data.npc_count.maximum+' NPC · '+roundText+' раундов · победа игроков '+Number((100*win.numerator/win.denominator).toFixed(6))+'% · до '+(search?.max_total_trials??'—')+' симуляций · '+timeText:'';
}
function changed(id){
 try{const data=read();
  if(id==='win')put(data,['targets','win_rate'],fraction(byId(id).value,100));
  else if(id==='rounds')put(data,['targets','started_rounds'],fraction(byId(id).value));
  else put(data,paths[id],id==='seed'?byId(id).value:integer(byId(id).value));
  byId('request').value=pretty(data);syncForm();message('Запрос изменён. Результат расчёта относится к предыдущему запуску.');
 }catch(error){message(error.message,'error');}
}
function downloadFileName(name){const dot=name.lastIndexOf('.'),stem=dot>0?name.slice(0,dot):name,extension=dot>0?name.slice(dot):'';return stem+'_'+new Date().toISOString().replace(/[:.]/g,'-')+'_'+crypto.randomUUID().slice(0,8)+extension;}
function download(text,name){const url=URL.createObjectURL(new Blob([text],{type:'application/json;charset=utf-8'}));const a=document.createElement('a');a.href=url;a.download=downloadFileName(name);a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
function setBusy(value){busy=value;byId('controls').disabled=value;byId('visual-request-controls').disabled=value;byId('request').readOnly=value;for(const id of ['run','load','save','format','file'])byId(id).disabled=value;byId('random-request').disabled=value||randomizingRequest;byId('run').classList.toggle('hidden',value);byId('cancel').classList.toggle('hidden',!value);byId('cancel').disabled=!value||cancelling;byId('cancel').textContent=cancelling?'Отмена…':'Отменить генерацию';updatePlanControls();updateFileActions();}
async function randomizeRequest(){
 if(busy||randomizingRequest)return;
 const previous=byId('request').value,version=++fileLoadVersion;
 randomizingRequest=true;byId('random-request').disabled=true;byId('random-request').setAttribute('aria-busy','true');
 try{
  read();invalidateCharacterImports();
  const response=await fetch('/api/random-request',{method:'POST',headers:{'Content-Type':'application/json'},body:previous});
  const data=await response.json();
  if(version!==fileLoadVersion||busy||byId('request').value!==previous)return;
  if(!response.ok)throw Error(data.error?.message||'Не удалось создать случайный запрос.');
  visualEditError=null;byId('request').value=pretty(data);syncForm();message('');
 }catch(error){if(version===fileLoadVersion&&!busy)message(error.message,'error');}
 finally{randomizingRequest=false;byId('random-request').disabled=busy;byId('random-request').removeAttribute('aria-busy');}
}
async function run(){
 if(busy)return;
 if(visualEditError){message('Исправьте поле: '+visualEditError,'error');return;}
 try{syncForm(true,true);}catch(error){message(error.message,'error');return;}
 fileLoadVersion++;resultFileLoadVersion++;resetCharacterFiles();activeRunId=crypto.randomUUID();cancelling=false;setBusy(true);lastResult=null;byId('download').disabled=true;byId('result').textContent='Выполняется расчёт…';
 byId('result-stale').classList.add('hidden');byId('result-visual').replaceChildren(document.createTextNode('Выполняется расчёт…'));
 syncResultCardHeading();
 message('');
 const progressRun=activeRunId;let progressOutcome='failed',progressResult=null;startGenerationProgress(progressRun,read());
 try{
  const response=await fetch('/api/generate',{method:'POST',headers:{'Content-Type':'application/json','X-TOWR-Run-ID':activeRunId},body:byId('request').value});
  const result=await response.json();
  if(result.kind==='dynamic_encounter_cancelled'){progressOutcome='cancelled';byId('result').textContent='Генерация отменена.';byId('result-visual').replaceChildren(document.createTextNode('Генерация отменена.'));message('Генерация отменена. Можно изменить запрос и запустить новый расчёт.');return;}
  byId('result').textContent=pretty(result);renderResultVisual(result);
  if(!response.ok){throw Error([result.error?.path,result.error?.message||'Не удалось выполнить расчёт.'].filter(Boolean).join(': '));}
  lastResult=result;byId('download').disabled=false;markResultStale();
  progressOutcome='complete';progressResult=result;
 }catch(error){message(error.message,'error');if(byId('result').textContent==='Выполняется расчёт…'){byId('result').textContent='Результат не получен.';byId('result-visual').replaceChildren(document.createTextNode('Результат не получен.'));}}
 finally{finishGenerationProgress(progressRun,progressOutcome,progressResult);activeRunId=null;cancelling=false;setBusy(false);if(lastResult)renderResultVisual(lastResult);}
}
for(const id of [...Object.keys(paths),'win','rounds'])byId(id).addEventListener('change',()=>changed(id));
byId('request').addEventListener('input',()=>{try{syncForm(false);message('JSON изменён. Нажмите «Запустить генератор» для нового расчёта.');}catch(error){markResultStale();message('JSON: '+error.message,'error');}});
byId('format').onclick=()=>{try{byId('request').value=pretty(read());syncForm();message('JSON отформатирован.');}catch(error){message(error.message,'error');}};
byId('request').addEventListener('blur',()=>{try{syncForm();}catch(error){markResultStale();message(error.message,'error');}});
byId('save').onclick=()=>{try{syncForm();download(byId('request').value,'encounter-request.json');}catch(error){message(error.message,'error');}};
byId('download').onclick=()=>{if(lastResult)download(pretty(lastResult),'encounter-result.json');};
byId('load').onclick=()=>byId('file').click();
byId('random-request').onclick=randomizeRequest;
byId('load-result').onclick=()=>byId('result-file').click();
byId('format-result').onclick=()=>{if(busy||!lastResult)return;try{byId('result').textContent=pretty(JSON.parse(byId('result').textContent));message('');}catch(error){message(error.message,'error');}};
byId('result-file').onchange=async event=>{
 const file=event.target.files[0];if(!file||busy)return;const version=++resultFileLoadVersion;
 try{
  const raw=(await file.text()).replace(/^\uFEFF/,'');if(version!==resultFileLoadVersion||busy)return;const data=JSON.parse(raw);
  if(!data||data.kind!=='dynamic_encounter_search_result'||data.schema_version!=='1'||data.source_request?.kind!=='dynamic_encounter_search'||!Array.isArray(data.explored)||!Array.isArray(data.validations)||!Array.isArray(data.selected)||!data.selected.every(id=>typeof id==='string')||!Number.isSafeInteger(data.total_trials)||data.total_trials<0)throw Error('Выберите JSON результата динамического генератора (формат 1).');
  for(const candidate of [...data.explored,...data.validations]){
   if(!candidate||!Array.isArray(candidate.npcs)||!candidate.npcs.every(npc=>npc&&typeof npc==='object'&&!Array.isArray(npc))||typeof candidate.replay?.scenario?.id!=='string'||!Number.isFinite(candidate.win_rate)||candidate.win_rate<0||candidate.win_rate>1||!Number.isFinite(candidate.mean_started_rounds)||!Number.isSafeInteger(candidate.trials)||candidate.trials<1||!candidate.outcomes||['objective_achieved','party_defeated','round_limit','unsupported_path'].some(key=>!Number.isSafeInteger(candidate.outcomes[key])||candidate.outcomes[key]<0))throw Error('Некорректные данные состава в JSON результата.');
  }
  validateTargetMetadata(data);
  const preview=document.createElement('div');renderResultVisual(data,preview);
  resetCharacterFiles();lastResult=data;byId('result').textContent=raw;byId('result-visual').replaceChildren(...preview.childNodes);syncResultCardHeading();byId('generation-progress').classList.add('hidden');markResultStale();updateFileActions();message('');
 }catch(error){message(error.message,'error');}finally{event.target.value='';}
};
byId('file').onchange=async event=>{const file=event.target.files[0];if(!file)return;const version=++fileLoadVersion;try{const raw=(await file.text()).replace(/^\uFEFF/,'');if(version!==fileLoadVersion||busy)return;const data=JSON.parse(raw);if(!data||typeof data!=='object'||Array.isArray(data))throw Error('Запрос должен быть JSON-объектом.');invalidateCharacterImports();byId('auto-search').checked=false;byId('request').value=raw;syncForm();message('Загружен '+file.name+'.');}catch(error){message(error.message,'error');}finally{event.target.value='';}};
async function cancelGeneration(){
 if(!busy||!activeRunId||cancelling)return;
 const runId=activeRunId;cancelling=true;byId('cancel').disabled=true;byId('cancel').textContent='Отмена…';message('Отмена генерации…');
 byId('progress-phase').textContent='Останавливаем генерацию…';
 try{const response=await fetch('/api/cancel',{method:'POST',headers:{'Content-Type':'application/json','X-TOWR-Run-ID':runId},body:'{}'});const result=await response.json();
  if(activeRunId!==runId)return;
  if(!response.ok)throw Error(result.error?.message||'Не удалось отменить генерацию.');
  if(!result.cancel_requested)message('Расчёт уже завершается. Ожидаем результат.');
 }catch(error){if(activeRunId===runId){cancelling=false;byId('cancel').disabled=false;byId('cancel').textContent='Отменить генерацию';message(error.message,'error');}}
}
byId('cancel').onclick=cancelGeneration;
byId('run').onclick=run;
fetch('/api/request').then(response=>{if(!response.ok)throw Error('Не удалось загрузить начальный запрос.');if(response.headers.get('X-TOWR-UI-Mode')==='manual')byId('auto-search').checked=false;return response.text();}).then(raw=>{if(busy||byId('request').value.trim())return;const data=JSON.parse(raw.replace(/^\uFEFF/,''));byId('request').value=pretty(data);syncForm();message(data.kind==='dynamic_encounter_search'?'Готово к запуску. Можно изменить форму или JSON.':'Загрузите JSON запроса, чтобы заполнить форму.');}).catch(error=>message(error.message+' Загрузите JSON запроса.','error'));
