
let planningError=null;
const precisionIds=['candidates','exploration','top','finalTrials'];
const generatedWeaponIds=Object.freeze(['knuckledusters','cavalry_spear','lance','staff','dagger','foot_spear','polearm','axe','sword','warhammer','morning_star','pickaxe','flail','billhook','halberd','glaive','greataxe','greatsword','greathammer','pistol','repeater_pistol','repeater_handbow','sling','shortbow','warbow','longbow','crossbow','handgun','blunderbuss','hochland_long_rifle','hochland_sharpshooter_rifle','repeater_crossbow','repeater_handgun','weighted_net','rock','throwing_spear','throwing_axe','throwing_knives','oil_flask','blasting_charge','dragon_bow','duellist_blades','grotarggs_hammer','headsmans_axe','morning_star_of_fracasse','scarab_knife','trickster_blade','unwavering_spear','sword_of_justice','ogre_pistol']);
const explicitlyPermittedWeaponIds=new Set(['hochland_sharpshooter_rifle','dragon_bow','duellist_blades','grotarggs_hammer','headsmans_axe','morning_star_of_fracasse','scarab_knife','trickster_blade','unwavering_spear','sword_of_justice','ogre_pistol']);
function planningParty(data){
 return [...data.party,...(data.npc_allies||[]).map(({npc})=>({characteristics:{...npc,...(npc.ranged||{})},skills:{...npc,...(npc.ranged||{})},talents:npc.talents||[],talent_facts:npc.talent_facts,equipment:{weapons:npc.weapons||[],armour:npc.armour?.shield?[{kind:npc.armour.shield,location:'right_hand'}]:[]}}))];
}
function planningSearchSpace(data){
 // Client estimate for planning/manual initialization. Execution derives its
 // authoritative automatic envelope on the server from the admitted party.
 if(data.search_space)return data.search_space;
 const space={injury_policy:['minion'],weapon:generatedWeaponIds.filter(key=>!explicitlyPermittedWeaponIds.has(key)),weapon_count:[1,2,3],initial_loaded:[true],armour:[null,'light_armour','heavy_armour','full_plate_armour'],secondary_armour:[null],helmet:[null,'helmet'],shield:[null,'shield'],barding:[false,true],talisman:[null],rider_kind:['human','elf','other'],agilulf_code_confirmed:null,weapon_grip:['1h','2h'],mount:[null,'horse','bretonnian_warhorse','elven_steed'],abilities:[[]],allowed_talents:[...defaultGeneratedTalentIds]};
 for(const key of ['weapon_skill','strength','toughness','agility','melee','defence','athletics','endurance']){
  const skill=['melee','defence','athletics','endurance'].includes(key),floor=skill?2:1,ceiling=skill?6:10;
  const values=planningParty(data).map(m=>(skill?m.skills:m.characteristics)?.[key]).filter(Number.isSafeInteger);
  if(!values.length||values.some(v=>!Number.isSafeInteger(v)))throw Error('Проверьте характеристики и навыки партии.');
  const low=Math.max(floor,Math.min(ceiling,Math.min(...values)-1));
  const high=Math.max(low,Math.min(ceiling,Math.max(...values)+1));
  space[key]=Array.from({length:high-low+1},(_,i)=>low+i);
 }
 space.musician_instrument_hands=[1,2];
 for(const key of ['ballistic_skill','initiative','shooting','dexterity','recall','awareness','throwing','brawn','leadership','charm','stealth']){
  const skill=['shooting','dexterity','recall','awareness','throwing','brawn','leadership','charm','stealth'].includes(key),floor=skill?2:1,ceiling=skill?6:10;
  const values=planningParty(data).map(m=>(skill?m.skills:m.characteristics)?.[key]).filter(value=>value!=null).map(Number).filter(Number.isSafeInteger);
  if(!values.length){space[key]=skill?[3,4,5]:[2,3,4];continue;}
  const low=Math.max(floor,Math.min(ceiling,Math.min(...values)-1));
  const high=Math.max(low,Math.min(ceiling,Math.max(...values)+1));
  space[key]=Array.from({length:high-low+1},(_,i)=>low+i);
 }
 const fellowship=planningParty(data).map(member=>member.characteristics?.fellowship??member.talent_facts?.fellowship).filter(value=>value!=null).map(Number).filter(Number.isSafeInteger);
 if(fellowship.length){
  const low=Math.max(1,Math.min(10,Math.min(...fellowship)-1)),high=Math.max(low,Math.min(10,Math.max(...fellowship)+1));
  space.fellowship=Array.from({length:high-low+1},(_,i)=>low+i);
 }else space.fellowship=[2,3,4];
 const initialReason=planningParty(data).map(member=>member.characteristics?.reason??member.talent_facts?.reason).filter(value=>value!=null).map(Number).filter(Number.isSafeInteger);
 if(initialReason.length){
  const low=Math.max(1,Math.min(10,Math.min(...initialReason)-1)),high=Math.max(low,Math.min(10,Math.max(...initialReason)+1));
  space.reason=Array.from({length:high-low+1},(_,i)=>low+i);
 }else space.reason=[3,4,5];
 for(const member of planningParty(data)){
  if(member.magic?.memorised_spells?.includes('lightning_blast')){
   const reason=Number(member.characteristics?.reason),willpower=Number(member.skills?.willpower);
   if(!Number.isSafeInteger(reason)||reason<1||!Number.isSafeInteger(willpower)||willpower<1)throw Error('Проверьте Разум (Reason) и Силу воли (Willpower).');
   const pivot=Math.min(10,4+Math.ceil(reason*willpower/10));
   space.toughness=[...new Set([...space.toughness,Math.max(1,pivot-1),pivot])].sort((a,b)=>a-b);
  }
 }
 return space;
}
// Deterministic workload model for allocation. Displayed time additionally
// requires a current local measurement; allocation never reads that calibration.
const searchCostModel=Object.freeze({actorRoundSeconds:.018,actorExponent:1.5,
 npcRangedWeight:.30,pcRangedWeight:1.2,pcMagicWeight:.15,equipmentWeight:.10,
 npcTalentWeight:.025,pcTalentWeight:.05,abilityWeight:.10,capExponent:.25,
 lowFactor:.40,highFactor:2.0,targetSeconds:750,minTrials:16,maxTrials:4096,
 processStartupSeconds:3,processThroughput:Object.freeze([1,1.25,1.9,2.5])});
function simulationCostEstimate(data){
 const space=planningSearchSpace(data);
 const min=data.npc_count?.minimum,max=data.npc_count?.maximum,cap=data.max_rounds;
 const rounds=data.targets?.started_rounds?.numerator/data.targets?.started_rounds?.denominator;
 if(!Number.isSafeInteger(min)||min<1||!Number.isSafeInteger(max)||max<min||!Number.isSafeInteger(cap)||cap<1||!Number.isFinite(rounds)||rounds<1||rounds>cap||!Array.isArray(data.party)||!data.party.length)return null;
 const mean=values=>{if(!Array.isArray(values)||!values.length||values.some(value=>!Number.isFinite(value)||value<=0))throw Error('Проверьте характеристики участников.');return values.reduce((sum,value)=>sum+value,0)/values.length;};
 const count=(min+max)/2,actors=count+planningParty(data).length;
 if(!Array.isArray(space.weapon)||!space.weapon.length||!Array.isArray(space.abilities)||!space.abilities.length||space.abilities.some(group=>!Array.isArray(group)))return null;
 const rangedWeapons=new Set(['pistol','repeater_pistol','repeater_handbow','shortbow','warbow','longbow','crossbow','repeater_crossbow','handgun','repeater_handgun','blunderbuss','hochland_long_rifle','hochland_sharpshooter_rifle','sling','dragon_bow','ogre_pistol']);
 const weaponCounts=space.weapon_count;if(!Array.isArray(weaponCounts)||!weaponCounts.length||weaponCounts.some(value=>!Number.isSafeInteger(value)||value<0))return null;
 const meanWeapons=weaponCounts.reduce((sum,value)=>sum+value,0)/weaponCounts.length,rangedShare=space.weapon.filter(weapon=>rangedWeapons.has(weapon)).length/space.weapon.length;
 const npcRanged=weaponCounts.reduce((sum,n)=>sum+1-Math.pow(1-rangedShare,n),0)/weaponCounts.length;
 const partyDice=mean(planningParty(data).map(member=>{const ranged=playerRangedRequirements(member);return Math.max(Number(member.characteristics?.weapon_skill)+Number(member.characteristics?.agility),
  ranged?Number(member.characteristics?.ballistic_skill)+Number(ranged.exacting||member.skills?.awareness?member.characteristics?.initiative:member.characteristics?.agility):0,
  member.magic?.memorised_spells?.length?Number(member.characteristics?.reason)+Number(member.characteristics?.agility):0);}));
 const npcMeleeDice=mean(space.weapon_skill)+mean(space.agility);
 const npcDice=(1-npcRanged)*npcMeleeDice+(npcRanged?npcRanged*(mean(space.ballistic_skill)+mean(space.initiative)):0);
 const pcRanged=planningParty(data).filter(member=>playerRangedRequirements(member)).length/planningParty(data).length;
 const pcMagic=planningParty(data).reduce((total,member)=>total+(member.magic?.memorised_spells?.length||0),0)/planningParty(data).length;
 const equipment=planningParty(data).reduce((total,member)=>total+Number(Boolean(playerRangedRequirements(member))&&(member.equipment?.weapons?.length||0)>1)+Number((member.equipment?.armour||[]).some(item=>['shield','briarroot_shield'].includes(item.kind)&&['left_hand','right_hand'].includes(item.location))),0)/planningParty(data).length;
 const pcTalents=planningParty(data).reduce((total,member)=>total+(member.talents||[]).filter(talent=>pcCombatTalentIds.includes(talent.id)).length,0)/planningParty(data).length;
 const npcTalents=Array.isArray(space.allowed_talents)?space.allowed_talents.length:0;
 const abilities=Math.max(...space.abilities.map(group=>group.length));
 const m=searchCostModel;
 const seconds=m.actorRoundSeconds*Math.pow(actors,m.actorExponent)*rounds*Math.pow(cap/15,m.capExponent)*Math.sqrt((npcDice+partyDice)/12)
  *(1+m.npcRangedWeight*npcRanged)*(1+m.pcRangedWeight*pcRanged)*(1+m.pcMagicWeight*pcMagic)
  *(1+m.equipmentWeight*(equipment+Math.max(0,meanWeapons-1)))*(1+m.npcTalentWeight*npcTalents+m.pcTalentWeight*pcTalents+m.abilityWeight*abilities);
 if(!Number.isFinite(seconds)||seconds<=0)return null;
 return {seconds,low:seconds*m.lowFactor,high:seconds*m.highFactor};
}
function executionCostEstimate(data){
 const cost=simulationCostEstimate(data),execution=data.execution;
 if(!cost||!execution||typeof execution!=='object'||Array.isArray(execution))return null;
 const keys=Object.keys(execution);
 if(execution.mode==='sequential'&&keys.length===1)return {...cost,startupSeconds:0};
 if(execution.mode!=='process'||keys.length!==2||!Object.hasOwn(execution,'workers')||!Number.isSafeInteger(execution.workers)||execution.workers<1||execution.workers>61)return null;
 // Conservative credits below measured throughput for 2/3/4 workers. Higher
 // counts receive no unmeasured scaling credit; one pool starts per search.
 const throughput=searchCostModel.processThroughput[Math.min(4,execution.workers)-1];
 return {seconds:cost.seconds/throughput,low:cost.low/throughput,high:cost.high/throughput,startupSeconds:searchCostModel.processStartupSeconds};
}
function modelSearchTime(data){
 try{
  const total=data.search?.max_total_trials,cost=executionCostEstimate(data);
  if(!cost||!Number.isSafeInteger(total)||total<1)return null;
  return {low:Math.max(1,Math.ceil(cost.startupSeconds+total*cost.low)),high:Math.max(1,Math.ceil(cost.startupSeconds+total*cost.high))};
 }catch(_){return null;}
}
// Local wall time already includes the selected process throughput. The model
// only normalises observed NPC counts; it never supplies an unmeasured ETA.
const measuredTimingRevision='prepared-runtime-npc-sources-3';
const measuredTimingStorage='towr-measured-search-time:'+measuredTimingRevision;
const measuredTimingLifetime=7*24*60*60*1000;
let activeSearchTiming=null;
function timingSignature(data){
 try{
  if(!executionCostEstimate(data))return null;
  return JSON.stringify({revision:measuredTimingRevision,
   environment:{platform:typeof navigator==='undefined'?'':navigator.platform,
    cores:typeof navigator==='undefined'?null:navigator.hardwareConcurrency||null},
   party:data.party,npc_allies:data.npc_allies||[],search_space:data.search_space||null,
   npc_count:data.npc_count,targets:data.targets,max_rounds:data.max_rounds,
   scene:data.scene||null,execution:data.execution,ruleset:data.ruleset,
   defeat_disposition:data.defeat_disposition,kind:data.kind,schema_version:data.schema_version});
 }catch(_){return null;}
}
function validTimingMeasurement(row,now=Date.now()){
 return row&&typeof row.signature==='string'&&Number.isFinite(row.factor)&&row.factor>0
  &&Number.isSafeInteger(row.trials)&&row.trials>=4&&Number.isFinite(row.created)
  &&row.created<=now&&now-row.created<=measuredTimingLifetime;
}
function loadTimingMeasurements(){
 try{const rows=JSON.parse(localStorage.getItem(measuredTimingStorage)||'[]');return Array.isArray(rows)?rows.filter(row=>validTimingMeasurement(row)):[];}
 catch(_){return [];}
}
let timingMeasurements=loadTimingMeasurements();
function timingUnits(data,npcs){
 if(!Number.isSafeInteger(npcs)||npcs<1)return null;
 try{return executionCostEstimate({...data,npc_count:{minimum:npcs,maximum:npcs}})?.seconds??null;}
 catch(_){return null;}
}
function createSearchTiming(data,now=performance.now()){
 try{
  const request=JSON.parse(JSON.stringify(data)),signature=timingSignature(request);
  if(!signature)return null;
  const unit=executionCostEstimate(request)?.seconds;
  return unit?{request,signature,unit,started:now,rows:new Map(),completed:0,current:null}:null;
 }catch(_){return null;}
}
function observeSearchTiming(timing,p){
 if(!timing||!p||p.trial_budget!==timing.request.search.max_total_trials
  ||!Number.isSafeInteger(p.total_completed_trials)||p.total_completed_trials<timing.completed
  ||p.total_completed_trials>p.trial_budget)return;
 timing.completed=p.total_completed_trials;timing.current=p;
 if(p.candidate_number>0&&Number.isSafeInteger(p.completed_trials)&&p.completed_trials>=0
  &&p.completed_trials<=p.total_completed_trials&&timingUnits(timing.request,p.npc_count)){
  const key=p.stage+':'+p.candidate_number,old=timing.rows.get(key);
  if(!old||p.completed_trials>=old.completed)timing.rows.set(key,{completed:p.completed_trials,npcs:p.npc_count});
 }
}
function completedTimingUnits(timing){
 let units=0,seen=0;
 for(const row of timing.rows.values()){units+=row.completed*timingUnits(timing.request,row.npcs);seen+=row.completed;}
 // Polling can miss entire quick candidates. They retain the request's mean
 // weight rather than disappearing from measured completed work.
 return units+Math.max(0,timing.completed-seen)*timing.unit;
}
function liveTimingEstimate(timing,now=performance.now()){
 if(!timing||timing.completed<4)return null;
 const elapsed=(now-timing.started)/1000,units=completedTimingUnits(timing);
 if(!Number.isFinite(elapsed)||elapsed<2||!(units>0))return null;
 const p=timing.current,total=timing.request.search.max_total_trials;
 let remaining=(total-timing.completed)*timing.unit;
 if(p&&p.trial_count>p.completed_trials&&p.npc_count>0){
  const known=timingUnits(timing.request,p.npc_count);
  if(known)remaining+=(p.trial_count-p.completed_trials)*(known-timing.unit);
 }
 const seconds=elapsed*Math.max(0,remaining)/units;
 return {low:Math.max(1,Math.ceil(seconds*searchCostModel.lowFactor)),
  high:Math.max(1,Math.ceil(seconds*searchCostModel.highFactor)),remaining:true,measured:true};
}
function rememberCompletedTiming(timing,result,now=performance.now()){
 if(!timing||!result||timingSignature(result.source_request)!==timing.signature
  ||!Array.isArray(result.explored)||!Array.isArray(result.validations)
  ||!Number.isSafeInteger(result.total_trials)||result.total_trials<4)return false;
 let units=0,completed=0;
 for(const row of [...(result.explored||[]),...(result.validations||[])]){
  if(!row||!Array.isArray(row.npcs))return false;
  const weight=timingUnits(timing.request,row.npcs.length);
  if(!weight||!Number.isSafeInteger(row.trials)||row.trials<1)return false;
  units+=weight*row.trials;completed+=row.trials;
 }
 const elapsed=(now-timing.started)/1000;
 if(completed!==result.total_trials||!Number.isFinite(elapsed)||elapsed<2||!(units>0))return false;
 const row={signature:timing.signature,factor:elapsed/units,trials:completed,created:Date.now()};
 timingMeasurements=[row,...timingMeasurements.filter(old=>old.signature!==row.signature&&validTimingMeasurement(old))].slice(0,8);
 try{localStorage.setItem(measuredTimingStorage,JSON.stringify(timingMeasurements));}catch(_){/* Private mode/storage limits do not affect the search. */}
 return true;
}
function estimatedSearchTime(data){
 try{
  const signature=timingSignature(data),model=modelSearchTime(data);
  if(!signature||!model)return null;
  if(activeSearchTiming?.signature===signature
   &&activeSearchTiming.request.search.max_total_trials===data.search.max_total_trials){
   const live=liveTimingEstimate(activeSearchTiming);if(live)return live;
  }
  const row=timingMeasurements.find(row=>row.signature===signature&&validTimingMeasurement(row));
  if(!row||!Number.isFinite(model.high*row.factor))return null;
  return {low:Math.max(1,Math.ceil(model.low*row.factor)),
   high:Math.max(1,Math.ceil(model.high*row.factor)),measured:true};
 }catch(_){return null;}
}
function formatSearchTime(estimate){
 if(!estimate)return 'время: после замера';
 const range=(low,high,unit)=>(estimate.remaining?'осталось ≈ ':'≈ ')+low+(low===high?'':'–'+high)+' '+unit+(estimate.measured?' · по замеру':'');
 if(estimate.high<60)return range(estimate.low,estimate.high,'с');
 if(estimate.high<3600)return range(Math.max(1,Math.round(estimate.low/60)),Math.max(1,Math.ceil(estimate.high/60)),'мин');
 return range((estimate.low/3600).toFixed(1),(estimate.high/3600).toFixed(1),'ч');
}
function bruteWoundOptions(space,limits){
 const sources=space.allowed_brute_wound_sources||[];
 const flags=['cancel_aim','distract_attacker','glorious_next_attack','melee_die_per_wound','must_choose_wound_at_zero','feel_no_pain','fly','fearsome','stupidity','vomit','stone_troll','river_troll','quickening_storm','undead_warlord','sundering_blow']
 const thresholds=['broken_from_wounds','staggered_from_wounds','prone_from_wounds','drained_from_wounds','flight_lost_from_wounds'];
 const validThreshold=value=>value==null||Number.isSafeInteger(value)&&value>=1;
 const validSpeed=value=>value==null||['slow','normal','fast'].includes(value);
 const sourceError=()=>Error('Проверьте подтверждённые эффекты ран Брутов (Brutes), естественные атаки и допустимые пределы ран (Wounds).');
 if(!Array.isArray(sources))throw sourceError();
 if(sources.length&&!(space.injury_policy||[]).includes('brute'))throw sourceError();
 let variants=limits.length;
 const seen=new Set();
 for(const source of sources){
  if(!source||typeof source.gm_confirmation_id!=='string'||!source.gm_confirmation_id.trim()
      ||flags.some(key=>source[key]!==undefined&&typeof source[key]!=='boolean')
      ||thresholds.some(key=>!validThreshold(source[key]))
      ||!validSpeed(source.speed)||!validSpeed(source.wounded_speed)
      ||source.wounded_speed!=null&&source.speed==null||source.flight_lost_from_wounds!=null&&!source.fly
      ||source.stone_troll&&source.river_troll||source.regeneration!=null&&!['troll','warped_form'].includes(source.regeneration))throw sourceError();
  const attacks=source.natural_attacks??[],attackFlags=['prone_only','untargeted_enemies','prone_on_hit','drained_on_hit','forbids_give_ground'];
  if(!Array.isArray(attacks)||attacks.some(attack=>!attack||typeof attack.id!=='string'||!attack.id.trim()||attack.id.startsWith('generated')
      ||!['melee','brawn'].includes(attack.skill)||!Number.isSafeInteger(attack.damage_modifier)||Math.min(...space.strength)+attack.damage_modifier<0
      ||!validThreshold(attack.disabled_from_wounds)||attackFlags.some(key=>attack[key]!==undefined&&typeof attack[key]!=='boolean')||attack.prone_on_hit&&attack.drained_on_hit)
      ||new Set(attacks.map(attack=>attack.id)).size!==attacks.length)throw sourceError();
  const normalized={gm_confirmation_id:source.gm_confirmation_id,speed:source.speed??null,wounded_speed:source.wounded_speed??null,regeneration:source.regeneration??null,
   ...Object.fromEntries(flags.map(key=>[key,source[key]??false])),...Object.fromEntries(thresholds.map(key=>[key,source[key]??null])),natural_attacks:attacks.map(attack=>({id:attack.id,skill:attack.skill,damage_modifier:attack.damage_modifier,
    ...Object.fromEntries(attackFlags.map(key=>[key,attack[key]??false])),disabled_from_wounds:attack.disabled_from_wounds??null}))};
  const key=JSON.stringify(normalized);if(seen.has(key))throw sourceError();seen.add(key);
  const minimum=1+Math.max(1,...thresholds.map(key=>source[key]??0),...attacks.map(attack=>attack.disabled_from_wounds??0));
  const compatible=limits.filter(limit=>limit>=minimum&&(!source.feel_no_pain||limit===2));
  if(!compatible.length)throw sourceError();variants+=compatible.length;
 }
 return variants;
}
function automaticSearchPlan(data){
 const space=planningSearchSpace(data);
 const positive=value=>{if(!Number.isSafeInteger(value)||value<1)throw Error('Для автоплана нужны положительные целые численность и предел раундов.');return value;};
 const min=positive(data.npc_count?.minimum),max=positive(data.npc_count?.maximum),cap=positive(data.max_rounds);
 const p=data.targets?.win_rate?.numerator/data.targets?.win_rate?.denominator;
 const rounds=data.targets?.started_rounds?.numerator/data.targets?.started_rounds?.denominator;
 if(min>max||!Number.isFinite(p)||p<0||p>1||!Number.isFinite(rounds)||rounds<1||rounds>cap||!Array.isArray(data.party)||!data.party.length)throw Error('Проверьте состав и цели боя для автоплана.');
 let profiles=1,bits=0;
 const supportSources=space.allowed_support_sources||[];
 const supportFlags=['noble_service','cooler_heads','heard_it_all_before','look_out_sir','martial_prowess','ladys_grace','paragons','unbreakable','supporting_action','detachment','whistleblower'];
 const supportKinds=['torches_and_pitchforks','strength_in_numbers','horde','power_of_the_waaagh'];
 if(!Array.isArray(supportSources)||supportSources.some(source=>!source||!source.gm_confirmation_id?.trim()
   ||source.automatic_help!=null&&!supportKinds.includes(source.automatic_help)
   ||supportFlags.some(key=>source[key]!==undefined&&typeof source[key]!=='boolean')
   ||!source.automatic_help&&!supportFlags.some(key=>source[key])))throw Error('Укажите подтверждённые врождённые способности (Abilities).');
 if(supportSources.some(source=>source.look_out_sir)&&!(space.allowed_statuses||[]).some(status=>status!=null))throw Error('Берегитесь, господин (Look Out Sir!) требует общественного положения (Status).');
 profiles*=1+supportSources.length;bits+=Math.log2(1+supportSources.length);

 for(const key of ['weapon_skill','strength','toughness','agility','melee','defence','athletics','weapon','armour','shield','abilities']){
  const values=space[key];if(!Array.isArray(values)||!values.length)throw Error('Задайте допустимые значения: '+key);
  profiles=Math.min(1e12,profiles*values.length);bits+=Math.log2(values.length);
 }
 for(const [key,fallback] of [['injury_policy',['minion']],['secondary_armour',[null]],['helmet',[null]],['barding',[false]],['talisman',[null]],['consumables',[[]]],['enchanted_items',[{}]],['mount',[null]],['weapon_count',[1,2,3]],['initial_loaded',[true]],['brawn',[3,4,5]],['endurance',[3,4,5]]]){const values=space[key]||fallback;if(!Array.isArray(values)||!values.length)throw Error('Задайте допустимые значения: '+key);profiles=Math.min(1e12,profiles*values.length);bits+=Math.log2(values.length);}
 if(!(space.injury_policy||[]).includes('brute')&&space.allowed_brute_wound_sources?.length)bruteWoundOptions(space,[]);
 if((space.injury_policy||[]).some(role=>['brute','monstrosity'].includes(role))){const values=space.wound_limit;if(!Array.isArray(values)||!values.length||values.some(value=>!Number.isSafeInteger(value)||value<2)||new Set(values).size!==values.length)throw Error('Укажите допустимые пределы профильных ран (Wounds).');const roles=space.injury_policy;let variants=roles.filter(role=>!['brute','monstrosity'].includes(role)).length;if(roles.includes('brute'))variants+=bruteWoundOptions(space,values);if(roles.includes('monstrosity')){const sources=space.allowed_monstrosity_sources;if(!Array.isArray(sources)||!sources.length||sources.some(row=>!Number.isSafeInteger(row.size)||row.size<1||!['undead_monstrosity','monstrous_flight','unsteady','monstrous_regeneration'].includes(row.reaction)||!row.gm_confirmation_id?.trim()))throw Error('Укажите подтверждённые профили Чудовищ (Monstrosities).');variants+=values.length*sources.length;}const ratio=variants/roles.length;profiles=Math.min(1e12,profiles*ratio);bits+=Math.log2(ratio);}
 if(space.weapon.includes('scarab_knife')){const values=space.scarab_initial_charges||[0];if(!Array.isArray(values)||!values.length||values.some(value=>!Number.isSafeInteger(value)||value<0))throw Error('Проверьте начальные заряды Ножа скарабея (Scarab Knife).');profiles=Math.min(1e12,profiles*values.length);bits+=Math.log2(values.length);}
 const extraWeaponBits=Math.max(0,Math.max(...space.weapon_count)-1)*Math.log2(space.weapon.length);profiles=Math.min(1e12,profiles*Math.pow(2,Math.min(40,extraWeaponBits)));bits+=extraWeaponBits;
 const shooting=space.weapon.some(weapon=>['pistol','repeater_pistol','repeater_handbow','sling','shortbow','warbow','longbow','crossbow','repeater_crossbow','handgun','repeater_handgun','blunderbuss','hochland_long_rifle','hochland_sharpshooter_rifle'].includes(weapon));
 if(shooting){
  for(const key of ['ballistic_skill','initiative','shooting','dexterity',...(space.weapon.some(weapon=>!['pistol','repeater_pistol','repeater_handbow'].includes(weapon))?['awareness']:[])]){const values=space[key]||(key==='awareness'?[3,4,5]:null);if(!Array.isArray(values)||!values.length)throw Error('Задайте допустимые значения: '+key);profiles=Math.min(1e12,profiles*values.length);bits+=Math.log2(values.length);}
 }
 if(space.weapon.some(weapon=>pcThrowingWeapons.has(weapon))){
  for(const key of ['throwing',...(shooting?[]:['ballistic_skill'])]){const values=space[key]||(key==='throwing'?[3,4,5]:[2,3,4]);if(!Array.isArray(values)||!values.length)throw Error('Задайте допустимые значения: '+key);profiles=Math.min(1e12,profiles*values.length);bits+=Math.log2(values.length);}
 }
 if(!Array.isArray(space.allowed_talents)||new Set(space.allowed_talents).size!==space.allowed_talents.length||space.allowed_talents.some(t=>!generatedExecutableTalentIds.includes(t)))throw Error('Проверьте разрешённые таланты (Talents) NPC.');
 if(space.allowed_talents.includes('allies_in_arms')||space.allowed_talents.includes('battlefield_musician')||space.allowed_talents.includes('hold_the_line')||space.allowed_talents.includes('vouch_for_them')){const values=space.fellowship||[2,3,4];if(!Array.isArray(values)||!values.length||values.some(value=>!Number.isSafeInteger(value)||value<1))throw Error('Проверьте Обаяние (Fellowship) NPC.');profiles=Math.min(1e12,profiles*values.length);bits+=Math.log2(values.length);}
 if(space.allowed_talents.includes('hold_the_line')&&!space.allowed_talents.includes('battlefield_musician')){const values=space.leadership||[3,4,5];if(!Array.isArray(values)||!values.length||values.some(value=>!Number.isSafeInteger(value)||value<2||value>6))throw Error('Проверьте Лидерство (Leadership) NPC.');profiles=Math.min(1e12,profiles*values.length);bits+=Math.log2(values.length);}
 if(space.allowed_talents.includes('battlefield_musician')){
  const leadership=space.leadership||[3,4,5],hands=space.musician_instrument_hands||[1,2];
  if(!Array.isArray(leadership)||!leadership.length||leadership.some(value=>!Number.isSafeInteger(value)||value<2||value>6)||!Array.isArray(hands)||!hands.length||hands.some(value=>value!==1&&value!==2))throw Error('Проверьте Лидерство (Leadership) и хват инструментов (Musician’s Gear) NPC.');
  profiles=Math.min(1e12,profiles*leadership.length*hands.length);bits+=Math.log2(leadership.length)+Math.log2(hands.length);
 }
 // Upper bound only: Requirements filter the sampled subsets on the server.
 profiles=Math.min(1e12,profiles*Math.pow(2,space.allowed_talents.length));bits+=space.allowed_talents.length;
 const cost=executionCostEstimate(data);
 if(!cost)throw Error('Проверьте состав, цели боя и режим исполнения для оценки стоимости.');
 const capacity=Math.max(searchCostModel.minTrials,Math.min(searchCostModel.maxTrials,Math.floor((searchCostModel.targetSeconds-cost.startupSeconds)/cost.seconds)));
 const variance=4*p*(1-p),preferredExploration=8+4*Math.round(variance);
 const desired=Math.min(64,4*Math.ceil((8+bits+2*Math.log2(max-min+1)+Math.log2(max))/4));
 // More uncertainty reserves more independent validation, while 50–60% of
 // ordinary capacity stays available to propose different compositions.
 const explorationShare=.6-.1*variance;
 // Retain useful breadth when expensive encounters cannot afford eight
 // candidates at the preferred precision. Never reduce screening below 8.
 const exploration=preferredExploration>8&&capacity*explorationShare<Math.min(8,desired)*preferredExploration?8:preferredExploration;
 const affordable=Math.max(1,Math.floor(capacity*explorationShare/exploration));
 let candidates=Math.min(desired,affordable),available=0;
 // Saturating space bound: at most 64 iterations, even for a huge count range.
 for(let count=min;count<=max&&available<candidates;count++)available+=Math.min(candidates,Math.pow(profiles,count));
 candidates=Math.max(1,Math.min(candidates,available));
 const top=Math.min(2,candidates),wanted=16*Math.ceil((64+192*variance)/16);
 const finals=Math.max(1,Math.min(wanted,Math.floor((capacity-candidates*exploration)/top)));
 return {max_candidates:candidates,exploration_trials:exploration,top_k:top,finalist_trials:finals};
}
function applySearchPlan(data){
 planningError=null;if(data.kind!=='dynamic_encounter_search')return;
 try{
  if(!data.search||typeof data.search!=='object'||Array.isArray(data.search))throw Error('В запросе отсутствует раздел search.');
  if(byId('auto-search').checked)Object.assign(data.search,automaticSearchPlan(data));
  const s=data.search;
  for(const key of ['max_candidates','exploration_trials','top_k','finalist_trials'])if(!Number.isSafeInteger(s[key])||s[key]<1)throw Error('Параметры поиска должны быть положительными целыми.');
  if(s.top_k>s.max_candidates)throw Error('Финалистов не может быть больше, чем кандидатов.');
  const total=s.max_candidates*s.exploration_trials+s.top_k*s.finalist_trials;
  if(!Number.isSafeInteger(total))throw Error('План симуляций слишком велик.');
  s.max_total_trials=total;
 }catch(error){planningError=error.message;throw error;}
}
function updatePlanControls(){
 for(const id of precisionIds)byId(id).disabled=busy||byId('auto-search').checked;
 byId('seed').disabled=busy;
}
byId('auto-search').onchange=()=>{try{syncForm();message(byId('auto-search').checked?'План обновлён автоматически.':'Ручная настройка поиска. Общий бюджет всё равно вычисляется автоматически.');}catch(error){message(error.message,'error');}};
