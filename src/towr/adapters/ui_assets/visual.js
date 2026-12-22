
let requestView='visual', resultView='visual', visualEditError=null;
const characteristicTerms={
 weapon_skill:{name:'Боевое мастерство',original:'Weapon Skill',short:'WS'},ballistic_skill:{name:'Меткость',original:'Ballistic Skill',short:'BS'},
 strength:{name:'Сила',original:'Strength',short:'S'},toughness:{name:'Стойкость',original:'Toughness',short:'T'},
 initiative:{name:'Инициатива',original:'Initiative',short:'I'},agility:{name:'Ловкость',original:'Agility',short:'Ag'},
 reason:{name:'Разум',original:'Reason',short:'Re'},fellowship:{name:'Обаяние',original:'Fellowship',short:'Fel'}};
// PG14/68: official Characteristic abbreviations; Skills use full originals.
const skillTerms={
 melee:{name:'Ближний бой',original:'Melee'},defence:{name:'Защита',original:'Defence'},
 shooting:{name:'Стрельба',original:'Shooting'},throwing:{name:'Метание',original:'Throwing'},
 brawn:{name:'Грубая сила',original:'Brawn'},toil:{name:'Тяжёлый труд',original:'Toil'},
 survival:{name:'Выживание',original:'Survival'},endurance:{name:'Выносливость',original:'Endurance'},
 awareness:{name:'Внимательность',original:'Awareness'},dexterity:{name:'Ловкость рук',original:'Dexterity'},
 athletics:{name:'Атлетика',original:'Athletics'},stealth:{name:'Скрытность',original:'Stealth'},
 willpower:{name:'Сила воли',original:'Willpower'},recall:{name:'Память',original:'Recall'},
 leadership:{name:'Лидерство',original:'Leadership'},charm:{name:'Обаяние',original:'Charm'}};
const termLabels=(terms,style)=>Object.fromEntries(Object.entries(terms).map(([key,term])=>[key,term.name+' ('+term[style]+')']));
const characteristicNames=termLabels(characteristicTerms,'short'),characteristicFullNames=termLabels(characteristicTerms,'original');
const statLabels={...characteristicNames,...termLabels(skillTerms,'original'),armour_bonus:'Бонус брони (Armour Bonus)'};
const statFullNames={...characteristicFullNames,...termLabels(skillTerms,'original')};
const weaponNames={staff:'Посох (Staff)',sword:'Меч (Sword)',dagger:'Кинжал (Dagger)',axe:'Топор (Axe)',warhammer:'Боевой молот (Warhammer)',
 knuckledusters:'Кастеты (Knuckledusters)',cavalry_spear:'Кавалерийное копьё (Cavalry Spear)',lance:'Пика (Lance)',
 morning_star:'Моргенштерн (Morning Star)',foot_spear:'Пешее копьё (Foot Spear)',polearm:'Древковое оружие (Polearm)',pickaxe:'Клевец (Pickaxe)',flail:'Цеп (Flail)',billhook:'Гвизарма (Billhook)',halberd:'Алебарда (Halberd)',glaive:'Глефа (Glaive)',greataxe:'Двуручный топор (Greataxe)',greatsword:'Двуручный меч (Greatsword)',greathammer:'Двуручный молот (Greathammer)',weighted_net:'Утяжелённая сеть (Weighted Net)'};
const generatedWeaponNames={...weaponNames,dragon_bow:'Лук дракона (Dragon Bow)',duellist_blades:'Клинки дуэлянта (Duellist Blades)',grotarggs_hammer:'Молот Гротаргга (Grotargg’s Hammer)',headsmans_axe:'Топор палача (Headsman’s Axe)',morning_star_of_fracasse:'Моргенштерн Фракасса (Morning Star of Fracasse)',scarab_knife:'Нож скарабея (Scarab Knife)',sword_of_justice:'Меч правосудия (Sword of Justice)',trickster_blade:'Клинок обманщика (Trickster Blade)',unwavering_spear:'Непоколебимое копьё (Unwavering Spear)',ogre_pistol:'Огрский пистолет (Ogre Pistol)',rock:'Камень (Rock)',throwing_spear:'Метательное копьё (Throwing Spear)',throwing_axe:'Метательный топор (Throwing Axe)',throwing_knives:'Метательные ножи (Throwing Knives)',oil_flask:'Масляная склянка (Oil Flask)',blasting_charge:'Подрывной заряд (Blasting Charge)',sling:'Праща (Sling)',pistol:'Пистолет (Pistol)',repeater_pistol:'Многозарядный пистолет (Repeater Pistol)',repeater_handbow:'Многозарядный ручной арбалет (Repeater Handbow)',shortbow:'Короткий лук (Shortbow)',warbow:'Боевой лук (Warbow)',longbow:'Длинный лук (Longbow)',crossbow:'Арбалет (Crossbow)',repeater_crossbow:'Многозарядный арбалет (Repeater Crossbow)',handgun:'Ружьё (Handgun)',repeater_handgun:'Многозарядное ружьё (Repeater Handgun)',blunderbuss:'Мушкетон (Blunderbuss)',hochland_long_rifle:'Хохландская длинная винтовка (Hochland Long Rifle)'};
const playerWeaponNames={...generatedWeaponNames,sling:'Праща (Sling)'},pcCloseRangedWeapons=new Set(['pistol','repeater_pistol','repeater_handbow','ogre_pistol']);
generatedWeaponNames.hochland_sharpshooter_rifle='Винтовка хохландского стрелка (Hochland Sharpshooter Rifle)';
const pcRangedWeapons=new Set([...pcCloseRangedWeapons,'shortbow','warbow','longbow','crossbow','repeater_crossbow','handgun','repeater_handgun','blunderbuss','hochland_long_rifle','hochland_sharpshooter_rifle','sling','dragon_bow']);
const pcFreeReloadWeapons=new Set(['shortbow','warbow','longbow','sling','dragon_bow']),pcFirearms=new Set(['pistol','repeater_pistol','handgun','repeater_handgun','blunderbuss','hochland_long_rifle','hochland_sharpshooter_rifle','ogre_pistol']);
const pcExactingWeapons=new Set([...pcRangedWeapons].filter(weapon=>!pcFreeReloadWeapons.has(weapon)));
const pcRepeaterWeapons=new Set(['repeater_pistol','repeater_handbow','repeater_crossbow','repeater_handgun']);
const pcThrowingWeapons=new Set(['weighted_net','rock','throwing_spear','throwing_axe','throwing_knives','oil_flask','blasting_charge']);
const pcFiniteThrowingWeapons=new Set([...pcThrowingWeapons].filter(kind=>kind!=='throwing_knives'));
function playerThrowingWeapons(member){return (member.equipment?.weapons||[]).filter(item=>pcThrowingWeapons.has(item.weapon));}
function playerBrawnRequired(member){const weapons=member.equipment?.weapons||[];return !weapons.some(item=>item.location!=='carried')||weapons.some(item=>['knuckledusters','grotarggs_hammer'].includes(item.weapon));}
function playerRangedRequirements(member){
 const weapons=(member.equipment?.weapons||[]).filter(item=>pcRangedWeapons.has(item.weapon));
 if(!weapons.length)return null;
 return {weapons,exacting:weapons.some(item=>pcExactingWeapons.has(item.weapon)),firearm:weapons.some(item=>pcFirearms.has(item.weapon)),repeater:weapons.some(item=>pcRepeaterWeapons.has(item.weapon)),requiresAim:weapons.some(item=>item.weapon==='hochland_long_rifle')};
}
const twoHandedWeaponHints={
 dragon_bow:'Магический Урон (Damage)6; Optimum Medium–Extreme, две руки. Без отрицательных кубов и Мрачного (Grim); невидимую цель атаковать нельзя. Одна огненная стрела за бой.',
 scarab_knife:'Магический Урон (Damage) S+1; попадание даёт Истощение (Drained), причинённая Рана (Wound) — заряд. Три заряда лечат одну собственную рану через Восстановление (Recover).',
 ogre_pistol:'Урон (Damage)5, игнорирует броню (Armour); Optimum Close–Medium, maximum Long, Перезарядка (Reload)3. Требует подтверждения GM о пригодности владельцу.',
 rock:'Метание (Throwing), нужна одна пригодная рука. Попадание даёт Пошатнувшийся (Staggered) вместо Урона (Damage); повторное Staggered может дать Рану (Wound). Optimum Short–Medium; при Силе (S)≥4 верхняя граница увеличена. Предмет падает у исходной позиции цели и может быть подобран.',
 throwing_spear:'Одноручное Метание (Throwing); Урон (Damage) = Сила (Strength). Optimum Close–Medium, при S≥4 верхняя граница увеличена. Конечный подбираемый предмет.',
 throwing_axe:'Одноручное Метание (Throwing); Урон (Damage) = Сила (Strength) +1, ещё +1 против бронированной цели. Optimum Short, при S≥4 верхняя граница увеличена. Конечный подбираемый предмет.',
 throwing_knives:'Одноручное Метание (Throwing); Урон (Damage) = Сила (Strength). Optimum Short, при S≥4 верхняя граница увеличена. Один комплект содержит достаточно ножей на весь бой.',
 oil_flask:'Одноручное Метание (Throwing); Optimum Short–Medium. При попадании Горит (Ablaze) получает цель и все существа рядом (Close). Расходуется при броске; не подбирается.',
 blasting_charge:'Одноручное Метание (Throwing); Optimum Short–Medium. Попадание создаёт Опасность (Hazard)3 для всех в зоне (Zone) цели; промах — в зоне атакующего. Сопротивление Выносливостью (Endurance). Расходуется при броске.',
 sling:'Одноручная Стрельба (Shooting); Урон (Damage) = Сила (Strength). Optimum Medium, maximum Long; нельзя стрелять рядом с Close enemy. Зарядка бесплатна как часть Attack, без отдельного Reload.',
 foot_spear:'Дальность (Range) Close–Short. Урон (Damage) = Сила (Strength), +1 при двуручном хвате. +1d к Защите (Defence) против настоящего Натиска (Charge).',
 polearm:'Дальность (Range) Close–Short. Урон (Damage) = Сила (Strength), +2 при двуручном хвате.',
 shortbow:'Двуручное. Урон (Damage)3; оптимальная дальность (Optimum Range) Short–Medium. Свободная перезарядка (Free Reload); нельзя стрелять рядом с противником (Close enemy).',
 warbow:'Двуручное. Урон (Damage)3; оптимальная дальность (Optimum Range) Medium–Long. Свободная перезарядка (Free Reload); нельзя стрелять рядом с противником (Close enemy).',
 longbow:'Двуручное. Урон (Damage)4; оптимальная дальность (Optimum Range) Medium–Long. Свободная перезарядка (Free Reload); нельзя стрелять рядом с противником (Close enemy).',
 crossbow:'Двуручное. Урон (Damage)4, +1 против бронированной цели. Оптимальная дальность (Optimum Range) Short–Long; Перезарядка (Reload)2 успеха.',
 repeater_crossbow:'Двуручное. Урон (Damage)4; оптимальная дальность (Optimum Range) Short–Medium. Дополнительный залп +2d открывает Перезарядку (Reload)3 успеха.',
 handgun:'Двуручное. Урон (Damage)5, игнорирует броню. Оптимальная дальность (Optimum Range) Medium–Long, −1d на Short; Перезарядка (Reload)3 успеха.',
 repeater_handgun:'Двуручное. Урон (Damage)5, игнорирует броню. Оптимальная дальность (Optimum Range) Short–Long; дополнительный залп +3d открывает Перезарядку (Reload)5 успехов.',
 blunderbuss:'Двуручное. Урон (Damage)4; оптимальная дальность (Optimum Range) Short, максимум Medium. Попадание накладывает Ошеломление (Staggered) на остальные близкие цели. Перезарядка (Reload)3 успеха.',
 hochland_sharpshooter_rifle:'Двуручное. Урон (Damage) 6, игнорирует броню; +1d к таблице ран (Wounds Table). Medium–Extreme. Без прицеливания (Aim) — Мрачная (Grim) атака. Перезарядка (Reload) — 3 успеха. Требует подтверждённых способностей стрелка.',
 hochland_long_rifle:'Двуручное. Урон (Damage)6, игнорирует броню; +2 к проверке Раны (Wound). Оптимальная дальность (Optimum Range) Medium–Extreme. Обязательно Прицеливание (Aim); Перезарядка (Reload)4 успеха.',
 weighted_net:'Двуручное Метание (Throwing), использует Меткость (BS). Урона и раны не наносит: попадание даёт Перегруженность (Burdened). Оптимум Close–Short, при Силе (S)≥4 — Close–Medium. Конечный предмет; освобождение одной сети — отдельный Recover/Brawn, затем возможен подбор.'
};
function node(tag,text,classes){const element=document.createElement(tag);if(text!==undefined)element.textContent=String(text);if(classes)element.className=classes;return element;}
function card(title){const element=node('section',undefined,'visual-card');element.append(node('h3',title));return element;}
function canonical(value){if(Array.isArray(value))return '['+value.map(canonical).join(',')+']';if(value&&typeof value==='object')return '{'+Object.keys(value).sort().map(k=>JSON.stringify(k)+':'+canonical(value[k])).join(',')+'}';return JSON.stringify(value);}
function markResultStale(){
 let stale=false;if(lastResult){try{stale=canonical(read())!==canonical(lastResult.source_request);}catch(_){stale=true;}}
 byId('result-stale').classList.toggle('hidden',!stale);
}
function editRequest(path,value){
 if(busy)return;
 try{const before=read(),data=path.length?before:value;const oldId=path[0]==='party'&&path[2]==='actor_id'?data.party[path[1]].actor_id:null;if(path.length)put(data,path,value);if(path[0]==='party'&&data.player_side_activation_order){if(oldId)data.player_side_activation_order=data.player_side_activation_order.map(id=>id===oldId?value:id);const ids=[...data.party.map(m=>m.actor_id),...(data.npc_allies||[]).map(m=>m.actor_id)];data.player_side_activation_order=[...data.player_side_activation_order.filter(id=>ids.includes(id)),...ids.filter(id=>!data.player_side_activation_order.includes(id))];}byId('request').value=pretty(data);syncForm();message('Запрос изменён. Новый расчёт — по кнопке «Запустить генератор».');}
 catch(error){message(error.message,'error');}
}
function monsterNaturalAttacks(parent,path,source,{brute=false,natural=false}={}){
 const group=node('div');group.append(node('h4','Естественные атаки (Natural Attacks)'));
 if(source&&!brute&&!natural){
  inputField(group,'Скорость (Speed)',[...path,'speed'],source.speed??'default',{default:'По профилю',slow:'Медленная (Slow)',normal:'Обычная (Normal)',fast:'Быстрая (Fast)'},value=>editRequest([...path,'speed'],value==='default'?null:value));
  inputField(group,'Полёт (Fly)',[...path,'fly'],source.fly??false);
  const flight=inputField(group,'Утрата полёта от ран (Wounds)',[...path,'flight_lost_from_wounds'],source.flight_lost_from_wounds??'',null,value=>editRequest([...path,'flight_lost_from_wounds'],value===''?null:integer(value)));flight.type='number';flight.min='1';
  inputField(group,'Ужасающий (Terrifying)',[...path,'terrifying'],source.terrifying??false);
  inputField(group,'Таблица атак Великана (Giant Attacks)',[...path,'giant_attacks'],source.giant_attacks??false);
  inputField(group,'+1d Колдовство при 0 ран (Casting)',[...path,'unwounded_casting_bonus'],source.unwounded_casting_bonus??false);
 }
 const attackKey=natural?'attacks':'natural_attacks',attacks=source?.[attackKey]||[];
 for(const [index,attack] of attacks.entries()){
  const row=node('div',undefined,'visual-fields');const fields=[...path,attackKey,index];
  inputField(row,'Название / ID',[...fields,'id'],attack.id);
  inputField(row,'Навык (Skill)',[...fields,'skill'],attack.skill,{melee:'Ближний бой (Melee)',brawn:'Грубая сила (Brawn)'});
  inputField(row,'Урон (Damage), прибавка к S',[...fields,'damage_modifier'],attack.damage_modifier);
  inputField(row,'Базовые кубики (Dice), поправка',[...fields,'base_dice_modifier'],attack.base_dice_modifier??0);
  inputField(row,'Грубый толчок (Rough Shove)',[...fields,'rough_shove'],attack.rough_shove??false);
  inputField(row,'Бонус натиска (Charge)',[...fields,'charge_bonus'],attack.charge_bonus??false);
  const threshold=inputField(row,'Отключение от ран (Wounds)',[...fields,'disabled_from_wounds'],attack.disabled_from_wounds??'',null,value=>editRequest([...fields,'disabled_from_wounds'],value===''?null:integer(value)));threshold.type='number';threshold.min='1';
  for(const [key,label] of Object.entries({prone_only:'Только лежащие (Prone)',untargeted_enemies:'Все ещё не атакованные враги',prone_on_hit:'Лежащий при попадании (Prone)',drained_on_hit:'Истощение при попадании (Drained)',forbids_give_ground:'Запрещает отступление (Give Ground)'})){
   inputField(row,label,[...fields,key],attack[key]??false);
  }
  if(!brute)inputField(row,'Проглотить целиком (Swallow Whole)',[...fields,'swallow_whole'],attack.swallow_whole??false);
  const remove=actionButton('remove','Удалить атаку',true);remove.onclick=()=>editRequest([...path,attackKey],attacks.filter((_,i)=>i!==index));row.append(remove);group.append(row);
 }
 const add=actionButton('add','Добавить естественную атаку',true);add.onclick=()=>editRequest([...path,attackKey],[...attacks,{id:'natural-'+(attacks.length+1),skill:'melee',damage_modifier:0}]);group.append(add);parent.append(group);
}
const bruteConditionThresholds={broken_from_wounds:'Сломленный дух (Broken)',staggered_from_wounds:'Пошатывание (Staggered)',prone_from_wounds:'Ничком (Prone)',drained_from_wounds:'Истощение (Drained)',flight_lost_from_wounds:'Утрата полёта (Fly)'};
const bruteWoundFlags={cancel_aim:'Потеря прицеливания (Aim)',distract_attacker:'Отвлечение (Distracted) на атакующего при первой ране',glorious_next_attack:'Блистательная (Glorious) следующая атака после первой раны',melee_die_per_wound:'+1d к Ближнему бою (Melee) за рану',must_choose_wound_at_zero:'Принять первую рану (Wound)',feel_no_pain:'Не чувствует боли (Feel No Pain)',fly:'Полёт (Fly)',fearsome:'Страшный (Fearsome)',stupidity:'Тупость (Stupidity)',vomit:'Рвота (Vomit)',stone_troll:'Каменный тролль (Stone Troll)',river_troll:'Речной тролль (River Troll)',quickening_storm:'Пробуждающая буря (Quickening Storm)',undead_warlord:'Неживой полководец (Undead Warlord)',sundering_blow:'Сокрушающий удар (Sundering Blow)'};
const bruteSpeedNames={default:'По профилю',slow:'Медленная (Slow)',normal:'Обычная (Normal)',fast:'Быстрая (Fast)'};
const bruteRegenerationNames={default:'Без регенерации',troll:'Регенерация тролля (Troll Regeneration)',warped_form:'Искажённый облик (Warped Form)'};
const npcSupportFlags={noble_service:'Благородная служба (Noble Service)',cooler_heads:'Хладнокровие (Cooler Heads Prevail)',heard_it_all_before:'Уже слышал всё это (Heard It All Before)',look_out_sir:'Берегитесь, господин (Look Out Sir!)',martial_prowess:'Воинское мастерство (Martial Prowess)',ladys_grace:'Милость Владычицы (Lady’s Grace)',paragons:'Образцы доблести (Paragons)',unbreakable:'Несломимые (Unbreakable)',supporting_action:'Поддерживающее действие (Supporting Action)',detachment:'Отряд поддержки (Detachment)',whistleblower:'Свисток стражника (Whistleblower)',my_will_be_done:'Да будет воля моя (My Will Be Done)',for_the_order:'За орден (For the Order)',pass_sentence:'Вынести приговор (Pass Sentence)',fight_dirty:'Грязный бой (Fight Dirty)',waaagh:'Вааагх! (Waaagh!)',furious_charge:'Яростный натиск (Furious Charge)',orc:'Орк (Orc)',battle_howl:'Боевой вой (Battle Howl)',magic_resistance:'Сопротивление магии (Magic Resistance)',ulrics_favour:'Благосклонность Ульрика (Ulric’s Favour)',sigmars_favour:'Благосклонность Сигмара (Sigmar’s Favour)',beacon_of_righteous_virtue:'Маяк праведной добродетели (Beacon of Righteous Virtue)',nehekharan_immortal:'Нехекхарский бессмертный (Nehekharan Immortal)',curse_of_necropolis:'Проклятие некрополя (Curse of the Necropolis)',goblin:'Гоблин (Goblin)',cunning_plan:'Хитрый план (Cunning Plan)',skulking_menace:'Затаившаяся угроза (Skulking Menace)',backstabba:'Удар в спину (Backstabba)',taals_favour:'Благосклонность Таала (Taal’s Favour)',tanglefoot:'Путы (Tanglefoot)',child_of_the_forest:'Дитя леса (Child of the Forest)',snipers_nest:'Снайперское гнездо (Sniper’s Nest)',rapid_reload:'Быстрая перезарядка (Rapid Reload)',scitter_scatter:'Юркий паук (Scitter-Scatter)',primal_spite:'Первобытная злоба (Primal Spite)',primal_rage:'Первобытная ярость (Primal Rage)',blood_rage:'Кровавая ярость (Blood Rage)',foe_render:'Раздирающий врагов (Foe Render)',devour_the_fallen:'Пожирающий павших (Devour the Fallen)',craven_opportunist:'Трусливый оппортунист (Craven Opportunist)',drunken_rampage:'Пьяный разгром (Drunken Rampage)',charging_bull:'Атакующий бык (Charging Bull)',dirty_coward:'Грязный трус (Dirty Coward)',brayhorn:'Рог зверолюдей (Brayhorn)',beastman:'Зверолюд (Beastman)',dark_spirit:'Тёмный дух (Dark Spirit)',down_in_the_dark:'В подземной тьме (Down in the Dark)',grudges_to_settle:'Свести счёты (Grudges to Settle)',now_you_see_me:'Теперь ты меня видишь (Now You See Me)',thieving_blighter:'Ловкий вор (Thieving Blighter)',streetwise:'Уличная смекалка (Streetwise)',professional_pride:'Профессиональная гордость (Professional Pride)',lurker:'Затаившийся (Lurker)',hard_bargain:'Жёсткий торг (Hard Bargain)'};
const npcAutomaticHelp={none:'Нет',torches_and_pitchforks:'Факелы и вилы (Torches and Pitchforks)',strength_in_numbers:'Сила в численности (Strength in Numbers)',horde:'Орда (Horde)',power_of_the_waaagh:'Сила Ваагх! (Power of the Waaagh!)'};
function npcSupportFields(parent,path,source){
 const group=node('div',undefined,'visual-fields');
 inputField(group,'Подтверждение ведущего (GM)',[...path,'gm_confirmation_id'],source.gm_confirmation_id??'').required=true;
 inputField(group,'Автоматическая помощь (Help)',[...path,'automatic_help'],source.automatic_help??'none',npcAutomaticHelp,value=>editRequest([...path,'automatic_help'],value==='none'?null:value));
 inputField(group,'Врождённая магия (Spellcaster)',[...path,'spellcasting'],source.spellcasting??'none',{none:'Нет',necromancer:'Некромант (Necromancer)',mortuary_cultist:'Жрец культа смерти (Mortuary Cultist)',vampire:'Вампир (Vampire)',weirdboy:'Орочий шаман (Weirdboy)',oddgit:'Гоблинский шаман (Oddgit)',bray_shaman:'Шаман зверолюдей (Bray-Shaman)',troll_hag:'Троллиха (Troll Hag)',court_astronomer:'Придворный астроном (Court Astronomer)',hermit_witch:'Ведьма-отшельница (Hermit Witch)',daemonologist:'Демонолог (Daemonologist)'},value=>editRequest([...path,'spellcasting'],value==='none'?null:value));
 if(['court_astronomer','daemonologist'].includes(source.spellcasting)){
  const spells=source.spellcasting==='court_astronomer'?['hammerhand','fireball','oaken_shield']:['the_summoning','gathering_darkness','daemonic_vessel'];
  inputField(group,'Гримуар (Grimoire), ID инструмента',[...path,'grimoire','tool_source_id'],source.grimoire?.tool_source_id??'',null,id=>editRequest([...path,'grimoire'],{tool_source_id:id,spells,own:true,literacy_confirmed:true}));
 }
 inputField(group,'Магические принадлежности (Arcane Paraphernalia)',[...path,'arcane_paraphernalia'],source.arcane_paraphernalia??false);
 for(const [key,label] of Object.entries(npcSupportFlags))inputField(group,label,[...path,key],source[key]??false);
 parent.append(group);
}
function npcSupportTags(source){
 return [...(source.automatic_help?[[npcAutomaticHelp[source.automatic_help],'Врождённая помощь (Help)']]:[]),...Object.entries(npcSupportFlags).filter(([key])=>source[key]).map(([,label])=>[label,'Врождённая способность (Ability)'])];
}
function bruteWoundFields(parent,path,source){
 const group=node('div',undefined,'visual-fields');
 inputField(group,'Подтверждение ведущего (GM)',[...path,'gm_confirmation_id'],source.gm_confirmation_id??'').required=true;
 for(const [key,label] of Object.entries(bruteConditionThresholds)){
  const field=inputField(group,label+' от ран (Wounds)',[...path,key],source[key]??'',null,raw=>{const value=raw===''?null:integer(raw);if(value!==null&&value<1)throw Error('Порог ран должен быть положительным.');editRequest([...path,key],value);});
  field.type='number';field.min='1';field.placeholder='Не задано';
 }
 for(const [key,label] of Object.entries(bruteWoundFlags))inputField(group,label,[...path,key],source[key]??false);
 for(const [key,label] of [['speed','Скорость (Speed)'],['wounded_speed','Скорость с раной (Wound)']])inputField(group,label,[...path,key],source[key]??'default',bruteSpeedNames,value=>editRequest([...path,key],value==='default'?null:value));
 inputField(group,'Регенерация (Regeneration)',[...path,'regeneration'],source.regeneration??'default',bruteRegenerationNames,value=>editRequest([...path,'regeneration'],value==='default'?null:value));
 parent.append(group);monsterNaturalAttacks(parent,path,source,{brute:true});
}
function naturalCombatFields(parent,path,source){
 const group=node('div',undefined,'visual-fields');
 inputField(group,'Подтверждение ведущего (GM)',[...path,'gm_confirmation_id'],source.gm_confirmation_id??'');
 inputField(group,'Скорость (Speed)',[...path,'speed'],source.speed??'normal',{slow:'Медленная (Slow)',normal:'Обычная (Normal)',fast:'Быстрая (Fast)'});
 inputField(group,'Природная броня (Armour)',[...path,'natural_armour'],source.natural_armour??0).min='0';
 for(const [key,label] of Object.entries({usable_hands:'Пользуется руками (Hands)',enduring_strength:'Неутомимая сила (Enduring Strength)',crown_of_antlers:'Корона рогов (Crown of Antlers)',fearsome:'Страшный (Fearsome)'}))inputField(group,label,[...path,key],source[key]??false);
 inputField(group,'Захват и разрыв (Pin and Tear), ID двух атак',[...path,'pin_and_tear'],(source.pin_and_tear||[]).join(', '),null,raw=>editRequest([...path,'pin_and_tear'],raw.trim()?raw.split(',').map(item=>item.trim()):null));
 parent.append(group);monsterNaturalAttacks(parent,path,source,{natural:true});
}
function bruteWoundTags(source){
 if(!source)return [];
 const tags=[];
 for(const [key,label] of Object.entries(bruteConditionThresholds))if(source[key]!=null)tags.push([label,'От '+source[key]+' ран (Wounds)']);
 for(const [key,label] of Object.entries(bruteWoundFlags))if(source[key])tags.push([label,'Подтверждение: '+source.gm_confirmation_id]);
 if(source.speed)tags.push(['Скорость (Speed)',bruteSpeedNames[source.speed]]);
 if(source.wounded_speed)tags.push(['Скорость с раной (Wound)',bruteSpeedNames[source.wounded_speed]]);
 if(source.regeneration)tags.push([bruteRegenerationNames[source.regeneration],'Подтверждение: '+source.gm_confirmation_id]);
 return tags;
}
function inputField(parent,title,path,value,choices=null,onChange=null){
 const label=node('label',title);let input;
 if(choices){input=node('select');for(const [key,name] of Object.entries(choices)){const option=node('option',name);option.value=key;input.append(option);}if(!(value in choices)){const option=node('option',String(value));option.value=value;input.append(option);}input.value=value;input.title=characteristicFullNames[value]||choices[value]||String(value);}
 else{input=node('input');input.type=typeof value==='boolean'?'checkbox':typeof value==='number'?'number':'text';if(input.type==='checkbox'){input.checked=value;label.classList.add('toggle-field');}else input.value=value??'';if(input.type==='number')input.step='1';}
 const fullName=statFullNames[path.at(-1)];if(fullName){label.title=fullName;input.title=fullName;input.setAttribute('aria-label',fullName);}
 input.dataset.path=path.join('/');input.addEventListener('change',()=>{try{if(onChange){onChange(input.type==='checkbox'?input.checked:input.value);return;}editRequest(path,input.type==='checkbox'?input.checked:typeof value==='number'?integer(input.value):input.value);}catch(error){visualEditError=error.message;message(error.message,'error');}});
 label.append(input);parent.append(label);return input;
}
function playerStatInput(parent,member,index,section,key){
 const values=member[section]||{},terms=section==='characteristics'?characteristicTerms:skillTerms,supported=section==='characteristics'?['weapon_skill','strength','toughness','agility','initiative','reason']:['melee','defence','endurance','athletics','brawn','awareness','recall','dexterity','willpower','stealth'];
 if(playerMusicRelevant(member)||member.equipment?.enchanted_items?.silver_horn||playerHasTalent(member,'hold_the_line')||Object.hasOwn(values,section==='characteristics'?'fellowship':'leadership'))supported.push(section==='characteristics'?'fellowship':'leadership');
 if(section==='skills'&&(member.scrutiny||Object.hasOwn(values,'charm')))supported.push('charm');
 if(section==='characteristics'&&member.scrutiny&&!supported.includes('fellowship'))supported.push('fellowship');
 if(section==='characteristics'&&(member.consumables||[]).some(item=>item.characteristic===key))supported.push(key);
 const rangedStat=(section==='characteristics'?['ballistic_skill']:['shooting','throwing','brawn']).includes(key);
 const ranged=playerRangedRequirements(member);
 if(ranged)supported.push(...(section==='characteristics'?['ballistic_skill']:['shooting',...(ranged.exacting?['dexterity']:[])]));
 if(playerThrowingWeapons(member).length)supported.push(section==='characteristics'?'ballistic_skill':'throwing');
 if(Object.hasOwn(terms,key)&&!supported.includes(key)){
  const label=node('label',statLabels[key]),input=node('input');input.type='text';input.value=values[key]??'—';input.disabled=true;input.className='stat-placeholder';input.dataset.stat=key;input.title=statFullNames[key]+(rangedStat?' · Не используется с этим снаряжением; сохранённое значение остаётся в персонаже':' · Пока не подключено к симуляции');input.setAttribute('aria-label',input.title);label.append(input);parent.append(label);
 }else if(key==='fellowship'||key==='leadership'||key==='charm'||key==='stealth'){const path=['party',index,section,key],input=inputField(parent,statLabels[key],path,values[key]??'',null,value=>editRequest(path,value===''?undefined:integer(value)));input.type='number';input.step='1';input.min='1';if(section==='skills')input.max='10';input.placeholder='Не задано';}
 else if(rangedStat||['initiative','awareness','reason','recall','dexterity','willpower'].includes(key)){const doctor=playerHasTalent(member,'combat_surgeon'),optional=key==='brawn'&&!playerBrawnRequired(member)||key==='awareness'&&!ranged?.requiresAim||key==='initiative'&&!ranged?.exacting&&!ranged?.requiresAim&&!member.skills?.awareness&&!member.skills?.dexterity||key==='reason'&&!member.magic&&!member.skills?.recall&&!member.skills?.willpower&&!doctor&&!playerHasTalent(member,'dispeller')||key==='willpower'&&!member.magic&&!playerHasTalent(member,'dispeller')||key==='recall'&&!doctor||key==='dexterity'&&!ranged?.exacting&&!doctor;const path=['party',index,section,key],input=inputField(parent,statLabels[key],path,values[key]??'',null,raw=>editRequest(path,optional&&raw===''?undefined:integer(raw)));input.type='number';input.step='1';input.min='1';if(section==='skills')input.max='10';input.required=!optional;input.placeholder=optional?({brawn:'Безоружная атака / освобождение',reason:'Для Recall',recall:'Для обработки ран',dexterity:'Для Reload / операции',initiative:'Для Aim / Dexterity'}[key]||'Для Aim'):'Обязательно';}
 else inputField(parent,statLabels[key]||key,['party',index,section,key],values[key]);
}
function appendNpcAlly(npc){
 const data=read(),allies=data.npc_allies||[],ids=new Set([...data.party.map(m=>m.actor_id),...allies.map(m=>m.actor_id)]);let ordinal=allies.length+1;while(ids.has('npc-ally:'+ordinal))ordinal++;const actor_id='npc-ally:'+ordinal;
 data.npc_allies=[...allies,{actor_id,npc}];if(data.player_side_activation_order)data.player_side_activation_order.push(actor_id);editRequest([],data);
}
function defaultNpcAlly(){return {weapon_skill:3,strength:3,toughness:3,agility:3,melee:4,athletics:3,defence:3,endurance:null,abilities:[],talents:[],ranged:null,mount:null,throwing:null,brawn:null,ballistic_skill:null,reason:null,recall:null,dexterity:null,injury_policy:'minion',rider_kind:null,agilulf_code_confirmed:null,armour:{body:[],benefit:null,helmet:null,shield:null,barding:false},weapons:[{id:'item:1',weapon:'staff',location:'held',hand:'left'}]};}
function renderNpcAllies(parent,data){
 const allies=data.npc_allies||[],section=node('details',undefined,'visual-card');section.open=allies.length>0;section.append(node('summary','Союзные NPC (Allied NPCs) — необязательно'));section.append(node('p','Фиксированные участники на стороне игроков. Генератор меняет только противников; Судьба (Fate) союзным NPC не выдаётся.','visual-note'));
 for(const [index,ally] of allies.entries()){
  const npc=ally.npc,person=card('Союзник '+(index+1)+' · '+ally.actor_id);person.classList.add('npc-card');const path=['npc_allies',index,'npc'];
  const heading=person.querySelector('h3');heading.classList.add('character-heading');const actions=npcAllyFileControls(index),remove=actionButton('remove','Удалить союзного NPC '+ally.actor_id,true);remove.disabled=busy;remove.onclick=()=>{const current=read();current.npc_allies=current.npc_allies.filter((_,i)=>i!==index);if(current.player_side_activation_order)current.player_side_activation_order=current.player_side_activation_order.filter(id=>id!==ally.actor_id);editRequest([],current);};actions.append(remove);heading.append(actions);
  const identity=node('div',undefined,'visual-fields character-identity');inputField(identity,'Имя / ID',['npc_allies',index,'actor_id'],ally.actor_id,null,value=>{const current=read();if([...current.party,...current.npc_allies.filter((_,i)=>i!==index)].some(m=>m.actor_id===value))throw Error('Этот ID уже занят.');const old=current.npc_allies[index].actor_id;current.npc_allies[index].actor_id=value;if(current.player_side_activation_order)current.player_side_activation_order=current.player_side_activation_order.map(id=>id===old?value:id);editRequest([],current);});inputField(identity,'Тип NPC',[...path,'injury_policy'],npc.injury_policy||'minion',{minion:'Приспешник (Minion)',brute:'Брут (Brute)',champion:'Чемпион (Champion)',monstrosity:'Чудовище (Monstrosity)'},value=>{const current=read().npc_allies[index].npc;current.injury_policy=value;if(!['brute','monstrosity'].includes(value))delete current.wound_limit;if(value!=='monstrosity')delete current.monstrosity;if(value!=='brute')delete current.brute_wounds;if(value!=='minion')delete current.swarm;editRequest(path,current);});
  if(npc.support){npcSupportFields(identity,[...path,'support'],npc.support);const clear=actionButton('remove','Удалить способности (Abilities)',true);clear.onclick=()=>{const current=read().npc_allies[index].npc;delete current.support;editRequest(path,current);};identity.append(clear);}
  else{const addSupport=actionButton('add','Добавить способности (Abilities)',true);addSupport.onclick=()=>editRequest([...path,'support'],{gm_confirmation_id:'',automatic_help:'horde'});identity.append(addSupport);}
  if(npc.injury_policy!=='monstrosity'){
   inputField(identity,'Природный бой (Natural Attacks)',[...path,'natural_combat'],Boolean(npc.natural_combat),null,enabled=>editRequest([...path,'natural_combat'],enabled?{gm_confirmation_id:'',attacks:[{id:'claws',skill:'melee',damage_modifier:0}]}:undefined));
   if(npc.natural_combat)naturalCombatFields(identity,[...path,'natural_combat'],npc.natural_combat);
  }
  if((npc.injury_policy||'minion')==='minion'){
   inputField(identity,'Рой (Swarm)',[...path,'swarm'],Boolean(npc.swarm),null,enabled=>{const current=read().npc_allies[index].npc;if(enabled)current.swarm={extermination_successes:5,gm_confirmation_id:''};else delete current.swarm;editRequest(path,current);});
   if(npc.swarm){
    inputField(identity,'Необходимые успехи (Exacting Test)',[...path,'swarm','extermination_successes'],npc.swarm.extermination_successes).min='1';
    inputField(identity,'Подтверждение ведущего (GM)',[...path,'swarm','gm_confirmation_id'],npc.swarm.gm_confirmation_id);
   }
  }
  if(['brute','monstrosity'].includes(npc.injury_policy)){const limit=inputField(identity,'Предел ран (Wounds)',[...path,'wound_limit'],npc.wound_limit??'',null,raw=>{const value=integer(raw);if(value<2)throw Error('Профиль требует не менее двух ран (Wounds).');editRequest([...path,'wound_limit'],value);});limit.type='number';limit.min='2';limit.required=true;}
  if(npc.injury_policy==='brute'){
   inputField(identity,'Подтверждённые эффекты ран (Wounds)',[...path,'brute_wounds'],Boolean(npc.brute_wounds),null,enabled=>editRequest([...path,'brute_wounds'],enabled?{gm_confirmation_id:''}:undefined));
   if(npc.brute_wounds)bruteWoundFields(identity,[...path,'brute_wounds'],npc.brute_wounds);
  }
  if(npc.injury_policy==='monstrosity'){
   inputField(identity,'Размер (Size)',[...path,'monstrosity','size'],npc.monstrosity?.size??'',null,raw=>{const value=integer(raw);if(value<1)throw Error('Размер должен быть положительным.');editRequest([...path,'monstrosity'],{...npc.monstrosity,size:value,reaction:npc.monstrosity?.reaction||'undead_monstrosity'});});
   inputField(identity,'Подтверждение ведущего (GM)',[...path,'monstrosity','gm_confirmation_id'],npc.monstrosity?.gm_confirmation_id??'',null,raw=>editRequest([...path,'monstrosity'],{...npc.monstrosity,gm_confirmation_id:raw,reaction:npc.monstrosity?.reaction||'undead_monstrosity'}));
   inputField(identity,'Реакция (Reaction)',[...path,'monstrosity','reaction'],npc.monstrosity?.reaction||'undead_monstrosity',{undead_monstrosity:'Неживое чудовище (Undead Monstrosity)',monstrous_flight:'Чудовищный полёт (Monstrous Flight)',unsteady:'Нетвёрдая опора (Unsteady)',monstrous_regeneration:'Чудовищная регенерация (Monstrous Regeneration)'});
   monsterNaturalAttacks(identity,[...path,'monstrosity'],npc.monstrosity);
  }
  person.append(identity);
  for(const [keys,title] of [[Object.keys(characteristicTerms),'Характеристики (Characteristics)'],[Object.keys(skillTerms),'Навыки (Skills)']]){
   person.append(node('h4',title));const grid=node('div',undefined,'visual-fields character-stats'+(title.startsWith('Навыки')?' skill-stats':''));
   const supported=new Set(['weapon_skill','ballistic_skill','strength','toughness','initiative','agility','reason','fellowship','melee','defence','athletics','endurance','throwing','brawn','shooting','dexterity','recall','awareness','leadership','charm','stealth','willpower']);
   for(const key of keys){const nested=npc.ranged&&['ballistic_skill','shooting'].includes(key),value=(nested?npc.ranged:npc)[key],statPath=nested?[...path,'ranged',key]:[...path,key];
    if(!supported.has(key)||(key==='shooting'&&!npc.ranged)){const label=node('label',statLabels[key]),input=node('input');input.value='—';input.disabled=true;input.className='stat-placeholder';input.title=statFullNames[key];label.append(input);grid.append(label);continue;}
    const required=['weapon_skill','strength','toughness','agility','melee','athletics'].includes(key)||key==='endurance'&&npc.injury_policy==='champion';const input=inputField(grid,statLabels[key],statPath,value??'',null,raw=>editRequest(statPath,raw===''?null:integer(raw)));input.type='number';input.min='1';if(Object.hasOwn(skillTerms,key)){input.min=key==='willpower'?'1':'2';input.max=key==='willpower'?'10':'6';}input.required=required;input.placeholder=required?'Обязательно':'Не задано';
   }person.append(grid);
  }
  person.append(node('h4','Снаряжение и таланты (Equipment and Talents)'));const tags=[];for(const item of npc.weapons||[])tags.push([generatedWeaponNames[item.weapon]||item.weapon,(item.location==='held'?'В руках (Held)':'При себе (Carried)')+' · '+(item.hand||'')]);for(const kind of [...(npc.armour?.body||[]),npc.armour?.helmet,npc.armour?.shield,npc.armour?.barding?'barding':null].filter(Boolean))tags.push([armourNames[kind]||kind,armourHints[kind]||kind]);for(const item of npc.tools||[])tags.push([item.kind==='physickers_kit'?'Набор лекаря (Physicker’s Kit)':'Инструменты музыканта (Musician’s Gear)',item.location+' · '+item.hands_required+' рук']);for(const talent of npc.talents||[])tags.push([talentLabel(talent.id),talentHint(talent.id)]);person.append(resultItemTags(tags,'Предметы и таланты не заданы'));
  renderTalisman(person,[...path,'talisman'],npc.talisman);
  renderEnchantedDrinks(person,[...path,'enchanted_items'],npc.enchanted_items);
  renderItemSourceJson(person,'Зелья (Potions)',[...path,'consumables'],npc.consumables||[]);
  if(npc.magic)renderArcaneItems(person,[...path,'magic'],npc.magic,[...path,'tools']);
  renderMedicalPreparation(person,[...path,'medical'],npc.medical||null,value=>editRequest([...path,'medical'],value));
  const details=node('details');details.append(node('summary','Полный источник NPC (JSON)'));const editor=node('textarea');editor.value=pretty(npc);editor.rows=9;editor.style.width='100%';editor.setAttribute('aria-label','Полный источник союзного NPC');editor.disabled=busy;const apply=node('button','Применить JSON');apply.type='button';apply.disabled=busy;apply.onclick=async()=>{try{const snapshot=canonical(read().npc_allies[index].npc),parsed=await validateCharacterText('npc',editor.value);if(canonical(read().npc_allies[index].npc)!==snapshot)throw Error('Карточка изменилась; откройте редактор заново.');editRequest(path,parsed);}catch(error){message(error.message,'error');}};details.append(editor,apply);person.append(details);section.append(person);
 }
 const actions=node('div',undefined,'player-actions'),add=actionButton('add','Добавить союзного NPC');add.disabled=busy;add.onclick=()=>appendNpcAlly(defaultNpcAlly());actions.append(add,addNpcAllyFileControls());section.append(actions);
 if(allies.length){const order=node('details');order.append(node('summary','Порядок ходов стороны игроков (Activation Order)'));const label=node('label','Задать явный порядок','toggle-field'),toggle=node('input');toggle.type='checkbox';toggle.checked=!!data.player_side_activation_order;toggle.onchange=()=>editRequest(['player_side_activation_order'],toggle.checked?[...read().party.map(m=>m.actor_id),...(read().npc_allies||[]).map(m=>m.actor_id)]:null);label.prepend(toggle);order.append(label);if(data.player_side_activation_order){const input=inputField(order,'ID участников по порядку, через запятую',['player_side_activation_order'],data.player_side_activation_order.join(', '),null,value=>editRequest(['player_side_activation_order'],value.split(',').map(s=>s.trim()).filter(Boolean)));input.title='Каждый игрок и союзный NPC ровно один раз.';}else order.append(node('p','По умолчанию игроки, затем союзные NPC в порядке карточек.','visual-note'));section.append(order);}
 parent.append(section);
}
function renderRequestVisual(data){
 visualEditError=null;
 if(requestView!=='visual')return;
 hideTagTooltip();
 const root=byId('request-visual');root.replaceChildren();
 for(const [index,member] of (data.party||[]).entries()){
  const person=card('Игрок '+(index+1)+' · '+member.actor_id);person.classList.add('player-card');
  const identity=node('div',undefined,'visual-fields character-identity');inputField(identity,'Имя / ID',['party',index,'actor_id'],member.actor_id);
  inputField(identity,'Судьба (Fate)',['party',index,'resources','fate'],member.resources?.fate);person.append(identity);
  for(const [section,title] of [['characteristics','Характеристики (Characteristics)'],['skills','Навыки (Skills)']]){
   person.append(node('h4',title));const stats=node('div',undefined,'visual-fields character-stats'+(section==='skills'?' skill-stats':'')),terms=section==='characteristics'?characteristicTerms:skillTerms;
   for(const key of [...Object.keys(terms),...Object.keys(member[section]||{}).filter(key=>!Object.hasOwn(terms,key))])playerStatInput(stats,member,index,section,key);person.append(stats);
  }
  renderInventory(person,member,index);
  renderPlayerRangedPreparation(person,member,index);
  renderTalentTags(person,member,index);
  renderPlayerMagic(person,member,index);
  const remove=actionButton('remove','Удалить игрока '+member.actor_id,true);remove.dataset.action='remove-player';remove.disabled=busy||(data.party||[]).length<=1;remove.onclick=()=>editRequest(['party'],read().party.filter((_,i)=>i!==index));const actions=playerFileControls(index);actions.append(remove);person.querySelector('h3').classList.add('character-heading');person.querySelector('h3').append(actions);root.append(person);
 }
 const add=actionButton('add','Добавить игрока');add.dataset.action='add-player';add.disabled=busy;add.onclick=()=>{
  const data=read(),members=data.party||[];let id='pc:'+(members.length+1),suffix=members.length+1;while([...members,...(data.npc_allies||[])].some(m=>m.actor_id===id))id='pc:'+(++suffix);
  const member=JSON.parse(JSON.stringify(members[0]||{characteristics:{weapon_skill:3,strength:3,toughness:3,agility:3},skills:{melee:4,defence:4,athletics:4,endurance:4,brawn:4},equipment:{weapons:[{id:'weapon:1',weapon:'staff',location:'right_hand'}],armour:[]},consumables:[],talents:[],resources:{fate:2}}));member.actor_id=id;editRequest(['party'],[...members,member]);
 };const playerActions=node('div',undefined,'player-actions');playerActions.append(add,addPlayerFileControls());root.append(playerActions);
 renderNpcAllies(root,data);
 const scene=card('Сцена'),sceneGrid=node('div',undefined,'visual-fields');
 const ranges={close:'Ближняя (Close)',short:'Короткая (Short)',medium:'Средняя (Medium)',long:'Дальняя (Long)',extreme:'Предельная (Extreme)'};
 for(const [key,title,choices] of [['range','Начальная дистанция (Range)',ranges],['two_handed_max_range','Предел стрельбы 2H (Maximum Range)',Object.fromEntries(Object.entries(ranges).filter(([key])=>key!=='close'))],['ambush','Засада (Ambush)',{none:'Нет',players_and_allies:'Со стороны игроков и союзников',opposition:'Со стороны противников'}],['terrain','Местность (Terrain)',{open:'Открытая по умолчанию'}]])inputField(sceneGrid,title,['scene',key],data.scene?.[key],choices);
 inputField(sceneGrid,'Воздушное пространство (Airspace)',['scene','airspace'],data.scene?.airspace?'open':'none',{none:'Только наземные зоны',open:'Открытое небо'},value=>editRequest(['scene','airspace'],value==='open'?{open_sky_confirmed:true,fall_hazard_rating:2}:null));
 if(data.scene?.airspace)inputField(sceneGrid,'Опасность падения (Hazard Rating)',['scene','airspace','fall_hazard_rating'],data.scene.airspace.fall_hazard_rating).min='1';
 const blocking=node('div',undefined,'scene-blocking'),blockingInput=inputField(blocking,'Враги перекрывают проходы',['scene','enemy_zone_blocking'],data.scene?.enemy_zone_blocking??false);
 const blockingHint=node('p','Решение ведущего (GM): враги в Ближней дистанции (Close Range) перекрывают узкие выходы из исходной Зоны (Zone) и проходы через промежуточные Зоны (Zones).','visual-note');blockingHint.id='scene-enemy-zone-blocking-hint';blockingInput.setAttribute('aria-describedby',blockingHint.id);blocking.append(blockingHint);sceneGrid.append(blocking);
 const obstacles=node('div',undefined,'scene-blocking');obstacles.append(node('h4','Физические препятствия (Obstacles)'));
 const obstacleRows=data.scene?.physical_obstacles||[];
 for(const [index,obstacle] of obstacleRows.entries()){
  const row=node('div',undefined,'visual-fields'),path=['scene','physical_obstacles',index];
  inputField(row,'ID препятствия',[...path,'id'],obstacle.id);
  inputField(row,'Первая зона (Zone)',[...path,'first_zone'],obstacle.first_zone);
  inputField(row,'Вторая зона (Zone)',[...path,'second_zone'],obstacle.second_zone);
  inputField(row,'Категория размера (Size)',[...path,'size'],obstacle.size).min='1';
  inputField(row,'Подтверждение ведущего (GM)',[...path,'gm_confirmation_id'],obstacle.gm_confirmation_id);
  inputField(row,'Можно пролететь (Flight)',[...path,'fly_over'],obstacle.fly_over??false);
  const remove=actionButton('remove','Удалить препятствие',true);remove.onclick=()=>editRequest(['scene','physical_obstacles'],obstacleRows.filter((_,i)=>i!==index));row.append(remove);obstacles.append(row);
 }
 const addObstacle=actionButton('add','Добавить физическое препятствие');addObstacle.onclick=()=>{
  let number=1;while(obstacleRows.some(row=>row.id==='obstacle-'+number))number++;
  editRequest(['scene','physical_obstacles'],[...obstacleRows,{id:'obstacle-'+number,first_zone:0,second_zone:1,size:1,gm_confirmation_id:''}]);
 };obstacles.append(addObstacle,node('p','Ведущий задаёт соседние наземные зоны и сравнимую с Чудовищами (Monstrosities) категорию размера.','visual-note'));sceneGrid.append(obstacles);
 const water=data.scene?.water;
 const waterBlock=node('div',undefined,'scene-blocking');waterBlock.append(node('h4','Вода (Water)'));
 if(!water){const enable=actionButton('add','Добавить водную геометрию');enable.onclick=()=>editRequest(['scene','water'],{zones:[],passages:[],hazards:[],rescues:[]});waterBlock.append(enable);}
 else{
  for(const [index,zone] of (water.zones||[]).entries()){
   const path=['scene','water','zones',index],row=node('div',undefined,'visual-fields');
   inputField(row,'Факт ID',[...path,'id'],zone.id);
   inputField(row,'Подтверждение ведущего (GM)',[...path,'gm_confirmation_id'],zone.gm_confirmation_id);
   inputField(row,'Водная зона ID',[...path,'zone_id'],zone.zone_id);
   inputField(row,'Открытая вода (Open Water)',[...path,'open_water'],zone.open_water);
   inputField(row,'Сухое начальное положение, ID участников',[...path,'initial_dry_actor_ids'],(zone.initial_dry_actor_ids||[]).join(', '),null,raw=>editRequest([...path,'initial_dry_actor_ids'],raw.split(',').map(id=>id.trim()).filter(Boolean)));
   waterBlock.append(row);
  }
  const addZone=actionButton('add','Добавить водную зону');addZone.onclick=()=>{const rows=water.zones||[];let i=1;while(rows.some(row=>row.id==='water-'+i))i++;editRequest(['scene','water','zones'],[...rows,{id:'water-'+i,gm_confirmation_id:'',zone_id:'arena:zone:1',open_water:true,initial_dry_actor_ids:[]}]);};waterBlock.append(addZone);
  for(const [index,passage] of (water.passages||[]).entries()){
   const path=['scene','water','passages',index],row=node('div',undefined,'visual-fields');
   for(const [key,label] of Object.entries({id:'Переход ID',gm_confirmation_id:'Подтверждение ведущего (GM)',origin_zone_id:'Исходная зона ID',destination_zone_id:'Конечная зона ID',water_zone_id:'Водная зона ID'}))inputField(row,label,[...path,key],passage[key]);
   inputField(row,'Сухой переход (Dry)',[...path,'dry'],passage.dry??false,null,dry=>editRequest(path,{...passage,dry,...(dry?{swimmable:false,swimming_test:null}:{})}));
   const remove=actionButton('remove','Удалить переход',true);remove.onclick=()=>editRequest(['scene','water','passages'],water.passages.filter((_,i)=>i!==index));row.append(remove);waterBlock.append(row);
  }
  const add=actionButton('add','Добавить сухой переход');add.onclick=()=>{const rows=water.passages||[];let i=1;while(rows.some(row=>row.id==='dry-'+i))i++;editRequest(['scene','water','passages'],[...rows,{id:'dry-'+i,gm_confirmation_id:'',origin_zone_id:'arena:zone:0',destination_zone_id:'arena:zone:1',water_zone_id:'arena:zone:1',swimmable:false,dry:true}]);};waterBlock.append(add);
  const json=node('textarea');json.value=pretty(water);json.rows=5;json.setAttribute('aria-label','Водная геометрия (JSON)');const apply=node('button','Применить JSON');apply.type='button';apply.onclick=()=>{try{editRequest(['scene','water'],JSON.parse(json.value));}catch(error){message(error.message,'error');}};waterBlock.append(json,apply);
 }
 sceneGrid.append(waterBlock);
 for(const [path,title,fields,defaults] of [
  [['mounted_monster_targets'],'Атака по верховому чудовищу (Mounted Monstrosity)',{actor_id:'Атакующий ID',rider_id:'Всадник ID',round_number:'Раунд (Round)',gm_confirmation_id:'Подтверждение ведущего (GM)'},{actor_id:data.party[0]?.actor_id||'',rider_id:'generated-npc:1',round_number:1,gm_confirmation_id:''}],
  [['scene','monster_breaths'],'Дыхание чудовища (Monster Breath)',{actor_id:'Всадник или отделившийся дракон ID',round_number:'Раунд (Round)',zone:'Зона (Zone)',gm_confirmation_id:'Подтверждение ведущего (GM)'},{actor_id:'generated-npc:1',round_number:1,zone:0,gm_confirmation_id:''}],
  [['scene','wyvern_stench_drops'],'Зловоние (Foul Stench)',{wyvern_id:'Виверна / речной тролль ID',target_id:'Цель ID',round_number:'Раунд (Round)',item_id:'Сбрасываемый предмет ID'},{wyvern_id:'generated-npc:1',target_id:data.party[0]?.actor_id||'',round_number:1,item_id:'shield'}],
  [['scene','noble_service_links'],'Благородная служба (Noble Service)',{helper_id:'Оруженосец ID',knight_id:'Рыцарь ID',gm_confirmation_id:'Подтверждение ведущего (GM)'},{helper_id:'generated-npc:1',knight_id:'generated-npc:2',gm_confirmation_id:''}],
  [['scene','zone_features'],'Особенности зоны (Zone Features)',{index:'Индекс зоны',difficult_terrain:'Сложная местность (Difficult Terrain)',underground_difficult_terrain:'Подземная сложность (Difficult Terrain)',cover:'Укрытие (Cover)',concealment:'Сокрытие (Concealment)'},{index:0,difficult_terrain:false,underground_difficult_terrain:false,cover:false,concealment:false}],
  [['scene','thievable_items'],'Предметы для кражи (Trappings)',{id:'Предмет ID',owner_id:'Владелец ID',owner_arrival_source:'Прибывший владелец (JSON)',kind:'Тип (trapping/asset/coin)',physical:'Физический предмет (JSON kind, unit_id или source_item_id, unit_index)',gm_confirmation_id:'Подтверждение ведущего (GM)'},{id:'purse',owner_id:data.party[0]?.actor_id||'',kind:'coin',physical:null,gm_confirmation_id:''}],
  [['scene','thieving_blighter_attempts'],'Ловкий вор (Thieving Blighter)',{thief_id:'Вор ID',thief_arrival_source:'Прибывший вор (JSON)',owner_id:'Владелец ID',owner_arrival_source:'Прибывший владелец (JSON)',item_id:'Предмет ID',round_number:'Раунд (Round)',gm_confirmation_id:'Подтверждение ведущего (GM)'},{thief_id:'generated-npc:1',owner_id:data.party[0]?.actor_id||'',item_id:'purse',round_number:1,gm_confirmation_id:''}],
  [['scene','stolen_item_pickups'],'Подбор похищенного предмета (Pick Up)',{actor_id:'Подбирающий ID',actor_arrival_source:'Прибывший подбирающий (JSON)',item_id:'Предмет ID',round_number:'Раунд (Round)',gm_confirmation_id:'Подтверждение ведущего (GM)'},{actor_id:data.party[0]?.actor_id||'',item_id:'loot',round_number:1,gm_confirmation_id:''}],
  [['scene','trained_pets'],'Обученные питомцы (Trained Pets)',{owner_id:'Владелец ID',kind:'Вид животного (Kind)',gm_confirmation_id:'Подтверждение ведущего (GM)',zone_id:'Воздушная зона ID (для птицы)',body:'Тело (Body)'},{owner_id:data.party[0]?.actor_id||'',kind:'dog',gm_confirmation_id:'',zone_id:null,body:null}],
  [['scene','prebattle_spots'],'Обнаружение в засаде (Lurker)',{id:'Объявление ID',observer_id:'Наблюдатель ID',footpad_id:'Разбойник ID',gm_confirmation_id:'Подтверждение ведущего (GM)',opposed:'Встречная проверка (Opposed)'},{id:'spot:1',observer_id:data.party[0]?.actor_id||'',footpad_id:'generated-npc:1',gm_confirmation_id:'',opposed:true}],
  [['scene','prebattle_pickpockets'],'Карманная кража (Pickpocket)',{id:'Объявление ID',thief_id:'Вор ID',owner_id:'Владелец ID',item_id:'Предмет ID',gm_confirmation_id:'Подтверждение ведущего (GM)'},{id:'pickpocket:1',thief_id:data.party[0]?.actor_id||'',owner_id:'generated-npc:1',item_id:'purse',gm_confirmation_id:''}],
  [['scene','prebattle_barters'],'Торг (Barter)',{id:'Объявление ID',buyer_id:'Покупатель ID',merchant_id:'Купец ID',gm_confirmation_id:'Подтверждение ведущего (GM)',purchase_id:'Покупка ID',buyer_status:'Положение покупателя (Status)',price_status:'Цена (Status)',hidden_cost:'Скрытая цена (Hidden Cost)'},{id:'barter:1',buyer_id:data.party[0]?.actor_id||'',merchant_id:'generated-npc:1',gm_confirmation_id:'',purchase_id:'purchase:1',buyer_status:'silver',price_status:'silver',hidden_cost:'favour'}],
  [['scene','persuade_opportunities'],'Убеждение (Persuade)',{id:'Объявление ID',actor_id:'Говорящий ID',target_id:'NPC ID',round_number:'Раунд (Round)',gm_confirmation_id:'Подтверждение ведущего (GM)',reason:'Причина',skill:'Навык (charm/leadership)',outcome:'Исход (agreement/withdraw)',opposed:'Встречная проверка (Opposed)',dice_modifier:'Модификатор кубиков',bribe_confirmed:'Взятка подтверждена'},{id:'persuade:1',actor_id:data.party[0]?.actor_id||'',target_id:'generated-npc:1',round_number:1,gm_confirmation_id:'',reason:'',skill:'charm',outcome:'agreement',opposed:true,dice_modifier:0,bribe_confirmed:false}],
  [['scene','professional_pride_purchases'],'Профессиональная гордость (Professional Pride)',{id:'Покупка ID',buyer_id:'Покупатель ID',artisan_id:'Ремесленник ID',item_id:'Физический предмет ID',gm_confirmation_id:'Подтверждение ведущего (GM)'},{id:'purchase:1',buyer_id:data.party[0]?.actor_id||'',artisan_id:'generated-npc:1',item_id:'',gm_confirmation_id:''}],
  [['scene','combat_vehicles'],'Боевой транспорт (Vehicles)',{id:'Транспорт ID',gm_confirmation_id:'Подтверждение ведущего (GM)',kind:'Вид (Kind)',driver_id:'Возница ID',passenger_ids:'Пассажиры ID через запятую',secure_passenger_ids:'Закреплённые пассажиры ID',traction_required:'Требуемые животные (Animals)',traction_present:'Имеющиеся животные (Animals)',traction_animals:'Фактическая упряжь (JSON)',initial_faults:'Поломки (Faults)',initial_speed_loss:'Потеря скорости (Speed)',initial_ablaze_rating:'Горение (Ablaze)',profile_defeat_disposition:'Исход поражения (killed/knocked_out)'},{id:'vehicle:1',gm_confirmation_id:'',kind:'chariot',driver_id:data.party[0]?.actor_id||'',passenger_ids:[],secure_passenger_ids:[],traction_required:2,traction_present:2,traction_animals:[],initial_faults:0,initial_speed_loss:0,initial_ablaze_rating:0,profile_defeat_disposition:'knocked_out'}],
  [['scene','vehicle_drives'],'Управление транспортом (Drive)',{id:'Объявление ID',vehicle_id:'Транспорт ID',round_number:'Раунд (Round)',driver_id:'Возница ID',destination_zone:'Индекс зоны',mode:'Режим (Movement)',target_id:'Цель тарана ID',intermediate_zone:'Промежуточная зона'},{id:'drive:1',vehicle_id:'vehicle:1',round_number:1,driver_id:data.party[0]?.actor_id||'',destination_zone:0,mode:'free',target_id:null,intermediate_zone:null}],
  [['scene','vehicle_attacks'],'Атака транспорта (Attack)',{id:'Объявление ID',vehicle_id:'Транспорт ID',round_number:'Раунд (Round)',attacker_id:'Атакующий ID'},{id:'vehicle-attack:1',vehicle_id:'vehicle:1',round_number:1,attacker_id:'generated-npc:1'}],
  [['scene','vehicle_animal_attacks'],'Атака животного упряжи (Attack)',{id:'Объявление ID',vehicle_id:'Транспорт ID',round_number:'Раунд (Round)',driver_id:'Возница ID',animal_id:'Животное ID',target_id:'Цель ID',gm_confirmation_id:'Подтверждение ведущего (GM)'},{id:'animal-attack:1',vehicle_id:'vehicle:1',round_number:1,driver_id:data.party[0]?.actor_id||'',animal_id:'',target_id:'generated-npc:1',gm_confirmation_id:''}],
  [['scene','vehicle_traction_losses'],'Потеря тяги (Fault)',{vehicle_id:'Транспорт ID',round_number:'Раунд (Round)',animal_id:'Животное ID',gm_confirmation_id:'Подтверждение ведущего (GM)'},{vehicle_id:'vehicle:1',round_number:1,animal_id:'',gm_confirmation_id:''}],
  [['scene','vehicle_skittish'],'Испуганная упряжь (Skittish)',{id:'Объявление ID',vehicle_id:'Транспорт ID',round_number:'Раунд (Round)',driver_id:'Возница ID',animal_ids:'Животные ID',gm_confirmation_id:'Подтверждение ведущего (GM)'},{id:'skittish:1',vehicle_id:'vehicle:1',round_number:1,driver_id:data.party[0]?.actor_id||'',animal_ids:[],gm_confirmation_id:''}],
  [['scene','vehicle_traction_recoveries'],'Восстановление животного (Recover)',{id:'Объявление ID',vehicle_id:'Транспорт ID',round_number:'Раунд (Round)',driver_id:'Возница ID',animal_id:'Животное ID',condition:'Состояние (staggered/blinded)',gm_confirmation_id:'Подтверждение ведущего (GM)'},{id:'animal-recover:1',vehicle_id:'vehicle:1',round_number:1,driver_id:data.party[0]?.actor_id||'',animal_id:'',condition:'staggered',gm_confirmation_id:''}],
  [['scene','vehicle_boardings'],'Посадка и сход (Boarding)',{id:'Объявление ID',vehicle_id:'Транспорт ID',round_number:'Раунд (Round)',actor_id:'Участник ID',mode:'Режим (board/leave)',gm_confirmation_id:'Подтверждение ведущего (GM)'},{id:'boarding:1',vehicle_id:'vehicle:1',round_number:1,actor_id:data.party[0]?.actor_id||'',mode:'board',gm_confirmation_id:''}],
  [['scene','vehicle_douses'],'Тушение транспорта (Douse)',{id:'Объявление ID',vehicle_id:'Транспорт ID',round_number:'Раунд (Round)',actor_id:'Участник ID',gm_confirmation_id:'Подтверждение ведущего (GM)'},{id:'douse:1',vehicle_id:'vehicle:1',round_number:1,actor_id:data.party[0]?.actor_id||'',gm_confirmation_id:''}],
  [['scene','vehicle_luggage'],'Потерянный багаж (Lost Luggage)',{vehicle_id:'Транспорт ID',round_number:'Раунд (Round)',owner_id:'Владелец ID',weapon_id:'Физический предмет ID',catcher_id:'Ловящий ID'},{vehicle_id:'vehicle:1',round_number:1,owner_id:data.party[0]?.actor_id||'',weapon_id:'',catcher_id:null}],
  [['scene','npc_grudge_policies'],'Свести счёты (Grudges to Settle)',{actor_id:'Шахтёр ID',focus_actor_id:'Противник ID'},{actor_id:'generated-npc:1',focus_actor_id:data.party[0]?.actor_id||''}],
  [['scene','wilderness_zones'],'Дикая местность (Wilderness)',{index:'Индекс зоны',gm_confirmation_id:'Подтверждение ведущего (GM)',wilderness:'Дикая местность (Wilderness)',woodland:'Лес (Woodland)',vegetation:'Растительность (Vegetation)',woodland_difficult_terrain:'Лесная сложная местность (Difficult Terrain)',ruins_difficult_terrain:'Руины (Difficult Terrain)',vertical_difficult_terrain:'Вертикальное препятствие (Difficult Terrain)'},{index:0,gm_confirmation_id:'',wilderness:true,woodland:false,vegetation:false,woodland_difficult_terrain:false,ruins_difficult_terrain:false,vertical_difficult_terrain:false}],
  [['scene','innate_tanglefoot'],'Путы (Tanglefoot)',{actor_id:'Жрец ID',round_number:'Раунд (Round)',zone:'Индекс зоны',gm_confirmation_id:'Подтверждение ведущего (GM)'},{actor_id:'generated-npc:1',round_number:1,zone:0,gm_confirmation_id:''}],
  [['scene','vampire_sunlight'],'Солнечный свет (Sunlight)',{caster_id:'Вампир ID',gm_confirmation_id:'Подтверждение ведущего (GM)',zones:'Зоны через запятую',rounds:'Раунды через запятую'},{caster_id:'generated-npc:1',gm_confirmation_id:'',zones:[0],rounds:[1]}],
  [['scene','vampire_weaknesses'],'Уязвимость вампира (Weakness)',{caster_id:'Вампир ID',gm_confirmation_id:'Подтверждение ведущего (GM)',kind:'Источник слабости',round_number:'Раунд (Round)',source_id:'Источник ID'},{caster_id:'generated-npc:1',gm_confirmation_id:'',kind:'silver',round_number:1,source_id:''}],
  [['scene','vampire_dark_master_choices'],'Тёмный владыка ночи (Night’s Dark Master)',{caster_id:'Вампир ID',round_number:'Раунд (Round)',kind:'Выбранная слабость',gm_confirmation_id:'Подтверждение ведущего (GM)'},{caster_id:'generated-npc:1',round_number:1,kind:'sunlight',gm_confirmation_id:''}],
  [['scene','npc_dwellers_hazards'],'Обитатели глубин (Dwellers Below)',{caster_id:'Некромант ID',gm_confirmation_id:'Подтверждение ведущего (GM)',triggers:'Моменты воздействия через запятую',profile_defeat_disposition:'Исход поражения (killed/knocked_out)'},{caster_id:'generated-npc:1',gm_confirmation_id:'',triggers:['appearance'],profile_defeat_disposition:'knocked_out'}],
  [['scene','swarm_environmental_tests'],'Уничтожение роя (Swarm Extermination)',{actor_id:'Действующий ID',target_id:'Рой ID',round_number:'Раунд (Round)',skill:'Навык (Skill)',gm_confirmation_id:'Подтверждение ведущего (GM)'},{actor_id:'pc',target_id:'generated-npc:1',round_number:1,skill:'brawn',gm_confirmation_id:''}],
  [['scene','brayhorn_uses'],'Рог зверолюдей (Brayhorn)',{id:'Объявление ID',actor_id:'Вождь ID',round_number:'Раунд (Round)',recipients:'Получатели и выбор (JSON)'},{id:'brayhorn:1',actor_id:'generated-npc:1',round_number:1,recipients:[{actor_id:'generated-npc:1',choice:'remove_staggered'}]}],
  [['scene','changelings'],'Подменыш (Changeling)',{actor_id:'NPC ID',gm_confirmation_id:'Подтверждение ведущего (GM)',humanoid_identity_id:'Личность ID',murder_aspect_round:'Раунд смены облика (необязательно)',disguise_round:'Раунд возврата (необязательно)',observations:'Наблюдения (JSON)'},{actor_id:'generated-npc:1',gm_confirmation_id:'',humanoid_identity_id:'',observations:[]}],
  [['scene','shimmering_twins'],'Мерцающий двойник (Shimmering Twin)',{caster_id:'Ведьма ID',zone:'Индекс зоны',gm_confirmation_id:'Подтверждение ведущего (GM)'},{caster_id:'generated-npc:1',zone:0,gm_confirmation_id:''}],
  [['scene','charging_bulls'],'Атака быка (Charging Bull)',{actor_id:'Минотавр ID',round_number:'Раунд (Round)',zone_id:'Целевая зона ID',gm_confirmation_id:'Подтверждение ведущего (GM)'},{actor_id:'generated-npc:1',round_number:1,zone_id:'arena:zone:0',gm_confirmation_id:''}],
  [['scene','ogre_throws'],'Могучий бросок (Mighty Throw)',{actor_id:'Огр ID',round_number:'Раунд (Round)',zone_id:'Зона приземления ID',gm_confirmation_id:'Подтверждение ведущего (GM)'},{actor_id:'generated-npc:1',round_number:1,zone_id:'arena:zone:0',gm_confirmation_id:''}],
  [['scene','giant_throws'],'Бросок Великана (Get Lost)',{actor_id:'Великан ID',round_number:'Раунд (Round)',zone_id:'Зона приземления ID',gm_confirmation_id:'Подтверждение ведущего (GM)',on_top_actor_id:'Цель приземления ID (необязательно)',on_top_body:'Тело цели (first/second)'},{actor_id:'generated-npc:1',round_number:1,zone_id:'arena:zone:0',gm_confirmation_id:''}],
  [['scene','cunning_plans'],'Хитрый план (Cunning Plan)',{actor_id:'Гоблин ID',round_number:'Раунд (Round)',zone_id:'Зона ID',gm_confirmation_id:'Подтверждение ведущего (GM)'},{actor_id:'generated-npc:1',round_number:1,zone_id:'arena:zone:0',gm_confirmation_id:''}],
  [['scene','battle_howls'],'Боевой вой (Battle Howl)',{actor_id:'Говорящий ID',round_number:'Раунд (Round)',listener_ids:'Слышащие союзники через запятую',gm_confirmation_id:'Подтверждение ведущего (GM)'},{actor_id:'generated-npc:1',round_number:1,listener_ids:['generated-npc:2'],gm_confirmation_id:''}],
  [['scene','cooler_heads_uses'],'Хладнокровие (Cooler Heads Prevail)',{id:'ID действия',actor_id:'Говорящий ID',round_number:'Раунд (Round)',target_ids:'Цели по порядку, через запятую',target_bodies:'Тела Билокации (Bilocation, JSON)',gm_confirmation_id:'Подтверждение ведущего (GM)'},{id:'cooler-heads-1',actor_id:'generated-npc:1',round_number:1,target_ids:['generated-npc:2'],target_bodies:[],gm_confirmation_id:''}]
 ]){
  const section=node('div',undefined,'scene-blocking');section.append(node('h4',title));
  const rows=path.reduce((value,key)=>value?.[key],data)||[];
  for(const [index,value] of rows.entries()){
   const row=node('div',undefined,'visual-fields');
   for(const [key,label] of Object.entries(fields)){
    if(['target_ids','listener_ids','passenger_ids','secure_passenger_ids','animal_ids'].includes(key))inputField(row,label,[...path,index,key],(value[key]||[]).join(', '),null,raw=>editRequest([...path,index,key],raw.split(',').map(id=>id.trim()).filter(Boolean)));
    else if(key==='physical')inputField(row,label,[...path,index,key],value[key]==null?'':JSON.stringify(value[key]),null,raw=>editRequest([...path,index,key],raw.trim()===''?null:JSON.parse(raw)));
    else if(key.endsWith('_arrival_source'))inputField(row,label,[...path,index,key],value[key]==null?'':JSON.stringify(value[key]),null,raw=>{
     const next={...value},identifier=key.replace(/_arrival_source$/,'_id');
     if(raw.trim()==='')delete next[key];else{next[key]=JSON.parse(raw);delete next[identifier];}
     editRequest([...path,index],next);
    });
    else if(Object.hasOwn(fields,key.replace(/_id$/,'_arrival_source'))&&key.endsWith('_id'))inputField(row,label,[...path,index,key],value[key]??'',null,raw=>{
     const next={...value};
     if(raw.trim()==='')delete next[key];else{next[key]=raw.trim();delete next[key.replace(/_id$/,'_arrival_source')];}
     editRequest([...path,index],next);
    });
    else if(key==='recipients'||key==='observations'||key==='target_bodies'||key==='traction_animals')inputField(row,label,[...path,index,key],JSON.stringify(value[key]||[]),null,raw=>{const parsed=JSON.parse(raw);if(!Array.isArray(parsed))throw Error('Ожидается массив.');editRequest([...path,index,key],parsed);});
    else if(key==='zones'||key==='rounds'||key==='triggers')inputField(row,label,[...path,index,key],(value[key]||[]).join(', '),null,raw=>editRequest([...path,index,key],raw.split(',').map(item=>item.trim()).filter(Boolean).map(item=>key==='triggers'?item:integer(item))));
    else if(path[1]==='trained_pets'&&key==='kind')inputField(row,label,[...path,index,key],value[key],{dog:'Собака (Dog)',hunting_bird:'Ловчая птица (Hunting Bird)'});
    else if(path[1]==='combat_vehicles'&&key==='kind')inputField(row,label,[...path,index,key],value[key],{trade_cart:'Торговая телега (Trade Cart)',light_chariot:'Лёгкая колесница (Light Chariot)',chariot:'Колесница (Chariot)',personal_coach:'Личная карета (Personal Coach)',stagecoach:'Дилижанс (Stagecoach)',travelling_stage:'Передвижная сцена (Travelling Stage)',baggage_wagon:'Повозка (Baggage Wagon)',pump_wagon:'Помповая повозка (Pump Wagon)'},kind=>editRequest([...path,index],{...value,kind,traction_required:kind==='pump_wagon'?null:kind==='trade_cart'?1:2,traction_present:kind==='pump_wagon'?null:kind==='trade_cart'?1:2,traction_animals:[]}));
    else if(path[1]==='vehicle_drives'&&key==='mode')inputField(row,label,[...path,index,key],value[key],{free:'Свободное перемещение (Free)',manoeuvre:'Манёвр (Manoeuvre)',ram:'Таран (Ram)'});
    else if(['intermediate_zone','traction_required','traction_present','murder_aspect_round','disguise_round'].includes(key))inputField(row,label,[...path,index,key],String(value[key]??''),null,raw=>editRequest([...path,index,key],raw.trim()===''?null:integer(raw)));
    else if(defaults[key]===null)inputField(row,label,[...path,index,key],value[key]??'',null,raw=>editRequest([...path,index,key],raw||null));
    else if(typeof defaults[key]==='number')inputField(row,label,[...path,index,key],value[key]??defaults[key],null,raw=>editRequest([...path,index,key],integer(raw)));
    else if(typeof defaults[key]==='boolean')inputField(row,label,[...path,index,key],value[key]??defaults[key]);
    else if(key==='on_top_body')inputField(row,label,[...path,index,key],value[key]??'',{ '':'Обычная цель', first:'Первое тело', second:'Второе тело'},raw=>editRequest([...path,index,key],raw||null));
    else if(key==='on_top_actor_id')inputField(row,label,[...path,index,key],value[key]??'',null,raw=>editRequest([...path,index,key],raw||null));
    else inputField(row,label,[...path,index,key],value[key]);
   }
   const remove=actionButton('remove','Удалить объявление',true);remove.onclick=()=>editRequest(path,rows.filter((_,i)=>i!==index));row.append(remove);section.append(row);
  }
  const add=actionButton('add','Добавить объявление');add.onclick=()=>editRequest(path,[...rows,defaults]);section.append(add);sceneGrid.append(section);
 }
 {
  const group=node('div',undefined,'scene-blocking'),retreat=data.scene?.group_retreat;
  group.append(node('h4','Групповое отступление (Retreat)'));
  inputField(group,'Объявлено (Retreat)',['scene','group_retreat'],Boolean(retreat),null,enabled=>editRequest(['scene','group_retreat'],enabled?{id:'retreat:1',gm_confirmation_id:'',round_number:1,initiator_id:data.party[0]?.actor_id||'',consenting_pc_ids:data.party.map(row=>row.actor_id)}:null));
  if(retreat){
   for(const [key,label] of Object.entries({id:'ID',gm_confirmation_id:'Подтверждение ведущего (GM)',initiator_id:'Инициатор ID',rearguard_id:'Арьергард ID',price_actor_id:'PC для цены ID',valuable_weapon_id:'Ценный предмет ID',misfortune_id:'Несчастье (Misfortune) ID'}))inputField(group,label,['scene','group_retreat',key],retreat[key]??'',null,raw=>editRequest(['scene','group_retreat',key],raw||null));
   inputField(group,'Раунд (Round)',['scene','group_retreat','round_number'],retreat.round_number??1);
   inputField(group,'Цена (Alternative Price)',['scene','group_retreat','alternative_price'],retreat.alternative_price??'none',{none:'Нет',blood:'Кровь (Blood)',materiel:'Снаряжение (Materiel)',misfortune:'Несчастье (Misfortune)'},raw=>editRequest(['scene','group_retreat','alternative_price'],raw==='none'?null:raw));
   for(const [key,label] of Object.entries({consenting_pc_ids:'Согласившиеся PC',pursuer_ids:'Преследователи (Pursuers)',watch_call_ids:'Вызовы стражи ID'}))inputField(group,label,['scene','group_retreat',key],(retreat[key]||[]).join(', '),null,raw=>editRequest(['scene','group_retreat',key],raw.split(',').map(id=>id.trim()).filter(Boolean)));
   for(const [key,label] of Object.entries({escape_choices:'Выборы побега (Escape Choices)',ally_fates:'Исходы союзников (JSON)',arrival_pursuers:'Прибывшие преследователи (JSON)'}))inputField(group,label,['scene','group_retreat',key],JSON.stringify(retreat[key]||[]),null,raw=>editRequest(['scene','group_retreat',key],JSON.parse(raw)));
   inputField(group,'Бросок осложнений (Run For Your Lives)',['scene','group_retreat','roll_multiple_complications'],retreat.roll_multiple_complications??false);
  }
  sceneGrid.append(group);
 }
 const companions=node('div',undefined,'scene-blocking'),companionsInput=inputField(companions,'Спешенные животные (Mounts) — участники боя',['scene','dismounted_mounts_are_combatants'],data.scene?.dismounted_mounts_are_combatants??false);
 const companionsHint=node('p','Решение ведущего (GM): учитывать оставшихся без всадника животных (Mounts) как участников боя. Обычные животные используют ожидание и восстановление (Recover). Отделившиеся Чудовища (Monstrosities) продолжают бой самостоятельно.','visual-note');companionsHint.id='scene-dismounted-mount-combatants-hint';companionsInput.setAttribute('aria-describedby',companionsHint.id);companions.append(companionsHint);sceneGrid.append(companions);
 const acoustics=node('div',undefined,'scene-blocking'),music=data.scene?.music_acoustics;
 inputField(acoustics,'Слышимость музыки (Battlefield Musician)',['scene','music_acoustics'],music==null?'none':'configured',{none:'Факт не задан',configured:'Задать условия слышимости'},value=>editRequest(['scene','music_acoustics'],value==='none'?null:{audible_confirmed:true,blocked_zone_pairs:[]}));
 if(music!=null){
  inputField(acoustics,'Музыка слышна (Battlefield Musician)',['scene','music_acoustics','audible_confirmed'],music.audible_confirmed);
  for(const [i,pair] of (music.blocked_zone_pairs||[]).entries()){
   const row=node('div',undefined,'talent-owner-row');
   for(let side=0;side<2;side++){const input=inputField(row,'Зона (Zone) '+(side+1),['scene','music_acoustics','blocked_zone_pairs',i,side],pair[side]);input.title='Относительный ID зоны: zone:0, zone:1 или air:0. Зона должна существовать в этой сцене.';}
   const remove=actionButton('remove','Удалить акустическую преграду',true);remove.onclick=()=>editRequest(['scene','music_acoustics','blocked_zone_pairs'],read().scene.music_acoustics.blocked_zone_pairs.filter((_,j)=>j!==i));row.append(remove);acoustics.append(row);
  }
  const add=actionButton('add','Добавить акустическую преграду');add.onclick=()=>editRequest(['scene','music_acoustics','blocked_zone_pairs'],[...(read().scene.music_acoustics.blocked_zone_pairs||[]),['zone:0','zone:1']]);acoustics.append(add);
 }
 acoustics.append(node('p','Явное решение ведущего (GM) о слышимости по сцене; указанные пары Зон (Zones) исключаются. Средняя дистанция (Medium Range) ограничивает вдохновение, а слышимость сигналов задаётся отдельно от дальности.','visual-note'));sceneGrid.append(acoustics);
 const platterLabel=node('label','Блюдо мира (Platter of Peace)'),platterEditor=node('textarea');platterEditor.rows=3;platterEditor.value=pretty(data.scene?.platter_of_peace||null);platterEditor.dataset.path='scene/platter_of_peace';platterEditor.setAttribute('aria-label','Блюдо мира (Platter of Peace)');
 platterEditor.onchange=()=>{try{const value=JSON.parse(platterEditor.value),current={...read().scene};if(value===null)delete current.platter_of_peace;else current.platter_of_peace=value;editRequest(['scene'],current);}catch(error){message(error.message,'error');}};platterLabel.append(platterEditor);sceneGrid.append(platterLabel);
 const watchLabel=node('label','Подкрепление стражника (Whistleblower)'),watchEditor=node('textarea');watchEditor.rows=4;watchEditor.value=pretty(data.scene?.whistleblower_calls||[]);watchEditor.dataset.path='scene/whistleblower_calls';watchEditor.setAttribute('aria-label','Подкрепление стражника (Whistleblower)');
 watchEditor.onchange=()=>{try{const value=JSON.parse(watchEditor.value);if(!Array.isArray(value))throw new Error('Ожидается список объявлений (Array)');editRequest(['scene','whistleblower_calls'],value);}catch(error){message(error.message,'error');}};watchLabel.append(watchEditor);sceneGrid.append(watchLabel);
 renderSurgeryRiskPolicy(sceneGrid,data.scene||{});
 scene.append(sceneGrid);scene.append(node('p','Начало новой сессии: персонажи здоровы, Судьба (Fate) и талант Удачливый (Lucky) доступны полностью. Решения и расход ресурсов рассчитываются в каждом бою.','visual-note'));root.append(scene);
 const advanced=node('details',undefined,'visual-card');advanced.open=!!data.search_space;advanced.append(node('summary','Ограничения генерации NPC — необязательно'));
 const automatic=node('label','Автоматические диапазоны по партии','toggle-field automatic-npc-toggle'),automaticInput=node('input');automaticInput.type='checkbox';automaticInput.checked=!data.search_space;automaticInput.dataset.path='automatic-npc-space';
 automaticInput.onchange=()=>editRequest(['search_space'],automaticInput.checked?null:planningSearchSpace({...read(),search_space:null}));automatic.prepend(automaticInput);advanced.append(automatic);
 if(!data.search_space){advanced.append(node('p','Генератор сам задаёт диапазоны характеристик и навыков вокруг партии. Составы проверяются по вашим целям боя.','visual-note'));root.append(advanced);return;}
 const space=card('Возможные параметры противников');space.append(node('p','Разрешённые значения через запятую. Генератор выбирает из них новые сочетания.','visual-note'));
 const grid=node('div',undefined,'visual-fields');
 const hornAllowed=(data.search_space?.enchanted_items||[]).some(row=>row.silver_horn),musicAllowed=(data.search_space?.allowed_talents||[]).includes('battlefield_musician'),holdLineAllowed=(data.search_space?.allowed_talents||[]).includes('hold_the_line');
 const medicalAllowed=!!data.search_space?.allowed_medical_sources?.length;
 const retreatTalents=data.search_space?.allowed_talents||[];
 const valourAllowed=retreatTalents.includes('valour_of_ages'),longbeardAllowed=retreatTalents.includes('longbeard'),vouchAllowed=retreatTalents.includes('vouch_for_them');
 const standAndShootAllowed=retreatTalents.includes('stand_and_shoot');
 const rangeDefaults={...(data.search_space?.allowed_magic_sources?.length||valourAllowed||longbeardAllowed?{reason:[3,4,5],willpower:[3,4,5]}:{}),...(medicalAllowed?{reason:[3,4,5],recall:[3,4,5],initiative:[2,3,4],dexterity:[3,4,5]}:{}),...((musicAllowed||holdLineAllowed||hornAllowed)?{fellowship:[2,3,4],leadership:[3,4,5]}:{}),...(retreatTalents.some(id=>id==='careful_aim'||id==='resolute')?{reason:[3,4,5]}:{}),...((data.search_space?.allowed_talents||[]).includes('exceptional_hearing')?{initiative:[2,3,4]}:{})};
 if(retreatTalents.includes('lightning_reflexes'))rangeDefaults.initiative??=[3,4,5];
 if(vouchAllowed)rangeDefaults.fellowship??=[2,3,4];
 if(retreatTalents.some(id=>id==='polymath'||id==='thirst_for_knowledge'))rangeDefaults.reason??=[3,4,5];
 if(standAndShootAllowed){rangeDefaults.initiative??=[2,3,4];rangeDefaults.awareness=[3,4,5];}
 for(const key of ['weapon_skill','ballistic_skill','strength','toughness','initiative','agility','reason','fellowship','melee','defence','shooting','throwing','brawn','dexterity','recall','awareness','athletics','endurance','leadership','charm','stealth','willpower','weapon_count'])if(Array.isArray(data.search_space?.[key]||rangeDefaults[key])){
  const label=node('label',key==='weapon_count'?'Количество оружия (Weapons)':statLabels[key]),input=node('input');label.title=key==='weapon_count'?'Допустимое число отдельных предметов у каждого противника; 0 — безоружный бой (Unarmed)':statFullNames[key]||statLabels[key];input.title=label.title;input.type='text';input.dataset.path='search_space/'+key;
  input.value=(data.search_space[key]||rangeDefaults[key]).join(', ');
  input.addEventListener('change',()=>{try{const values=input.value.trim().split(/[,;\s]+/).map(integer);if(new Set(values).size!==values.length)throw Error('Значения не должны повторяться.');editRequest(['search_space',key],values);}catch(error){visualEditError=error.message;message(error.message,'error');}});label.append(input);grid.append(label);
 }
 space.append(grid);
 const choices=node('div',undefined,'visual-fields');
 const bodyChoices=Object.fromEntries(bodyArmourIds.map(key=>[key,armourNames[key]]));
 const choiceDefaults={injury_policy:['minion'],secondary_armour:[null],helmet:[null],barding:[false],initial_loaded:[true],weapon_grip:['1h','2h'],mount:[null],rider_kind:Object.keys(riderKindNames).filter(id=>id!=='none'),allowed_origins:[null],allowed_statuses:[null],musician_instrument_hands:[1,2]};
 const choiceTitles={injury_policy:'Тип ранений NPC (NPC Wounds)',weapon:'Оружие (Weapons)',armour:'Броня (Armour)',secondary_armour:'Дополнительный комплект (Layered Armour)',helmet:'Шлем (Helmet)',shield:'Щит (Shield)',barding:'Конская броня (Barding)',initial_loaded:'Начальный заряд (Loaded)',weapon_grip:'Хват копья / древкового оружия (Grip)',mount:'Ездовое животное (Mount)',rider_kind:'Происхождение всадника (Rider)',allowed_origins:'Происхождение (Origin)',allowed_statuses:'Общественное положение (Status)',musician_instrument_hands:'Хват инструментов (Musician’s Gear)'};
 for(const [key,options] of [['injury_policy',{minion:'Миньон (Minion)',brute:'Брут (Brute)',champion:'Чемпион (Champion)',monstrosity:'Чудовище (Monstrosity)'}],['weapon',Object.fromEntries(generatedWeaponIds.map(key=>[key,generatedWeaponNames[key]]))],['armour',{none:'Без брони',...bodyChoices}],['secondary_armour',{none:'Без второго комплекта',...bodyChoices}],['helmet',{none:'Без шлема',helmet:armourNames.helmet,helm_of_the_hunt:armourNames.helm_of_the_hunt}],['shield',{none:'Без щита',shield:armourNames.shield,briarroot_shield:armourNames.briarroot_shield}],['barding',{'false':'Без конской брони','true':armourNames.barding}],['initial_loaded',{'false':'Не заряжено (Unloaded)','true':'Заряжено (Loaded)'}],['weapon_grip',{'1h':'Одна рука (1H)','2h':'Две руки (2H)'}],['mount',combatMountNames],['rider_kind',Object.fromEntries(Object.entries(riderKindNames).filter(([id])=>id!=='none'))],['allowed_origins',talentOriginNames],['allowed_statuses',talentStatusNames],['musician_instrument_hands',{'1':'Одна рука (1H)','2':'Две руки (2H)'}]]){
  if(key==='allowed_origins'&&!valourAllowed&&!longbeardAllowed&&!Array.isArray(data.search_space?.[key]))continue;
  if(key==='allowed_statuses'&&!vouchAllowed&&!Array.isArray(data.search_space?.[key]))continue;
  if(key==='musician_instrument_hands'&&!musicAllowed&&!Array.isArray(data.search_space?.[key]))continue;
  const group=node('div');group.append(node('h4',choiceTitles[key]));
  for(const [raw,name] of Object.entries(options)){
   const value=key==='musician_instrument_hands'?Number(raw):['barding','initial_loaded'].includes(key)?raw==='true':raw==='none'?null:raw,label=node('label',name,'toggle-field'),input=node('input');input.type='checkbox';input.checked=(data.search_space?.[key]||choiceDefaults[key]||[]).includes(value);input.dataset.path='search_space/'+key+'/'+raw;if(armourHints[raw])label.title=armourHints[raw];
   input.addEventListener('change',()=>{const current=read().search_space,values=[...(current[key]||choiceDefaults[key]||[])];current[key]=input.checked?[...values,value]:values.filter(v=>v!==value);if(['armour','secondary_armour'].includes(key)&&!['armour','secondary_armour'].some(axis=>(current[axis]||[]).includes('armour_of_agilulf')))current.agilulf_code_confirmed=null;if(key==='weapon'&&!current.weapon.includes('ogre_pistol'))current.ogre_fit_confirmed=null;if(key==='injury_policy'&&!current.injury_policy.includes('brute'))delete current.allowed_brute_wound_sources;if(key==='injury_policy'&&!current.injury_policy.includes('minion'))delete current.allowed_swarm_sources;editRequest(['search_space'],current);});label.prepend(input);group.append(label);
  }choices.append(group);
 }
 if((data.search_space?.injury_policy||[]).some(role=>['brute','monstrosity'].includes(role))){
  const limit=inputField(choices,'Допустимые пределы профильных ран (Wounds)',['search_space','wound_limit'],(data.search_space.wound_limit||[]).join(', '),null,raw=>{const values=raw.trim().split(/[,;\s]+/).map(integer);if(!values.length||values.some(value=>value<2)||new Set(values).size!==values.length)throw Error('Укажите различные пределы ран от двух.');editRequest(['search_space','wound_limit'],values);});limit.required=true;
 }
 {
  const group=node('div');group.append(node('h4','Врождённые способности (Abilities)'));
  const sources=data.search_space?.allowed_support_sources||[];
  for(const [index,source] of sources.entries()){
   const profile=node('div');npcSupportFields(profile,['search_space','allowed_support_sources',index],source);
   const remove=actionButton('remove','Удалить источник',true);remove.onclick=()=>editRequest(['search_space','allowed_support_sources'],sources.filter((_,i)=>i!==index));profile.append(remove);group.append(profile);
  }
  const add=actionButton('add','Добавить источник',true);add.onclick=()=>editRequest(['search_space','allowed_support_sources'],[...sources,{gm_confirmation_id:'',automatic_help:'horde'}]);group.append(add);choices.append(group);
 }
 if((data.search_space?.injury_policy||[]).includes('minion')){
  const group=node('div');group.append(node('h4','Рои (Swarms)'));const sources=data.search_space.allowed_swarm_sources||[];
  for(const [index,source] of sources.entries()){
   const path=['search_space','allowed_swarm_sources',index];
   inputField(group,'Необходимые успехи (Exacting Test)',[...path,'extermination_successes'],source.extermination_successes).min='1';
   inputField(group,'Подтверждение ведущего (GM)',[...path,'gm_confirmation_id'],source.gm_confirmation_id);
   const remove=actionButton('remove','Удалить источник роя',true);remove.onclick=()=>editRequest(['search_space','allowed_swarm_sources'],sources.filter((_,i)=>i!==index));group.append(remove);
  }
  const add=actionButton('add','Добавить рой (Swarm)',true);add.onclick=()=>editRequest(['search_space','allowed_swarm_sources'],[...sources,{extermination_successes:5,gm_confirmation_id:''}]);group.append(add);choices.append(group);
 }
 {
  const group=node('div');group.append(node('h4','Природный бой (Natural Attacks)'));
  const sources=data.search_space.allowed_natural_combat_sources||[];
  for(const [index,source] of sources.entries()){
   const profile=node('div');naturalCombatFields(profile,['search_space','allowed_natural_combat_sources',index],source);
   const remove=actionButton('remove','Удалить профиль',true);remove.onclick=()=>editRequest(['search_space','allowed_natural_combat_sources'],sources.filter((_,i)=>i!==index));profile.append(remove);group.append(profile);
  }
  const add=actionButton('add','Добавить профиль',true);add.onclick=()=>editRequest(['search_space','allowed_natural_combat_sources'],[...sources,{gm_confirmation_id:'',attacks:[{id:'claws',skill:'melee',damage_modifier:0}]}]);group.append(add);choices.append(group);
 }
 if((data.search_space?.injury_policy||[]).includes('brute')){
  const group=node('div');group.append(node('h4','Эффекты ран Брутов (Brutes)'));
  group.append(node('p','Базовый профиль без особых эффектов включён. Дополнительные варианты требуют подтверждения ведущего.','visual-note'));
  const sources=data.search_space.allowed_brute_wound_sources||[];
  for(const [index,source] of sources.entries()){
   const profile=node('div');bruteWoundFields(profile,['search_space','allowed_brute_wound_sources',index],source);
   const remove=actionButton('remove','Удалить профиль',true);remove.onclick=()=>editRequest(['search_space','allowed_brute_wound_sources'],sources.filter((_,i)=>i!==index));profile.append(remove);group.append(profile);
  }
  const add=actionButton('add','Добавить профиль',true);add.onclick=()=>editRequest(['search_space','allowed_brute_wound_sources'],[...sources,{gm_confirmation_id:''}]);group.append(add);choices.append(group);
 }
 if((data.search_space?.injury_policy||[]).includes('monstrosity')){
  const group=node('div');group.append(node('h4','Чудовища (Monstrosities)'));
  const sources=data.search_space.allowed_monstrosity_sources||[];
  for(const [index,source] of sources.entries()){
   inputField(group,'Размер (Size)',['search_space','allowed_monstrosity_sources',index,'size'],source.size,null,raw=>{const value=integer(raw);if(value<1)throw Error('Размер должен быть положительным.');editRequest(['search_space','allowed_monstrosity_sources',index,'size'],value);});
   inputField(group,'Подтверждение ведущего (GM)',['search_space','allowed_monstrosity_sources',index,'gm_confirmation_id'],source.gm_confirmation_id);
   inputField(group,'Реакция (Reaction)',['search_space','allowed_monstrosity_sources',index,'reaction'],source.reaction,{undead_monstrosity:'Неживое чудовище (Undead Monstrosity)',monstrous_flight:'Чудовищный полёт (Monstrous Flight)',unsteady:'Нетвёрдая опора (Unsteady)',monstrous_regeneration:'Чудовищная регенерация (Monstrous Regeneration)'});
   monsterNaturalAttacks(group,['search_space','allowed_monstrosity_sources',index],source);
   const remove=actionButton('remove','Удалить профиль',true);remove.onclick=()=>editRequest(['search_space','allowed_monstrosity_sources'],sources.filter((_,i)=>i!==index));group.append(remove);
  }
  const add=actionButton('add','Добавить профиль',true);add.onclick=()=>editRequest(['search_space','allowed_monstrosity_sources'],[...sources,{size:1,reaction:'undead_monstrosity',gm_confirmation_id:''}]);group.append(add);choices.append(group);
 }
 const talismans=node('div');talismans.append(node('h4','Талисманы (Talismans)'));
 const talismanOptions=[null,...Object.keys(talismanNames).filter(kind=>kind!=='none'&&kind!=='luckstone').map(kind=>({kind,initial_lucky_dice:0})),...[0,1,2,3].map(initial_lucky_dice=>({kind:'luckstone',initial_lucky_dice})),...(data.search_space?.talisman||[]).filter(source=>source?.uses?.length)];
 const sameTalisman=(first,second)=>first?.kind===second?.kind&&(first?.initial_lucky_dice??0)===(second?.initial_lucky_dice??0)&&canonical(first?.uses||[])===canonical(second?.uses||[]);
 for(const [index,source] of talismanOptions.entries()){
  const label=node('label',talismanLabel(source),'toggle-field'),input=node('input');input.type='checkbox';input.checked=(data.search_space?.talisman||[null]).some(item=>sameTalisman(item,source));input.dataset.path='search_space/talisman/'+(source?.kind||'none')+(source?.kind==='luckstone'?'/' + source.initial_lucky_dice:'')+(source?.uses?.length?'/declared/'+index:'');
  if(source?.uses?.length)label.title=source.uses.map(use=>use.test_id+' · '+use.count+'d · '+use.timing).join('\n');
  input.onchange=()=>{const current=read().search_space.talisman||[null],values=current.filter(item=>!sameTalisman(item,source));if(input.checked)values.push(source);editRequest(['search_space','talisman'],values);};label.prepend(input);talismans.append(label);
 }
 choices.append(talismans);
 const enchanted=node('details');enchanted.append(node('summary','Разрешённые зачарованные предметы (Enchanted Items)'));
 renderItemSourceJson(enchanted,'Варианты запасов зелий (Potions)',['search_space','consumables'],data.search_space?.consumables||[[]]);
 renderItemSourceJson(enchanted,'Варианты зачарованных предметов (Enchanted Items)',['search_space','enchanted_items'],data.search_space?.enchanted_items||[{}]);
 if(hornAllowed)renderItemSourceJson(enchanted,'Разрешённые знания (Lores)',['search_space','allowed_lore_sets'],data.search_space?.allowed_lore_sets||[]);
 choices.append(enchanted);
 if(['armour','secondary_armour'].some(key=>(data.search_space?.[key]||[]).includes('armour_of_agilulf')))inputField(choices,'GM подтвердил рыцарский кодекс для Доспеха Агилульфа (Armour of Agilulf)',['search_space','agilulf_code_confirmed'],data.search_space.agilulf_code_confirmed===true,null,value=>editRequest(['search_space','agilulf_code_confirmed'],value?true:null));
 if((data.search_space?.weapon||[]).includes('ogre_pistol'))inputField(choices,'GM подтвердил пригодность Огрского пистолета (Ogre Pistol)',['search_space','ogre_fit_confirmed'],data.search_space.ogre_fit_confirmed===true,null,value=>editRequest(['search_space','ogre_fit_confirmed'],value?true:null));
 if((data.search_space?.weapon||[]).includes('scarab_knife')){const label=node('label','Начальные заряды Ножа скарабея (Scarab Knife)'),input=node('input');input.type='text';input.dataset.path='search_space/scarab_initial_charges';input.value=(data.search_space.scarab_initial_charges||[0]).join(', ');input.onchange=()=>{try{const values=input.value.trim().split(/[,;\s]+/).map(integer);if(values.some(v=>v<0)||new Set(values).size!==values.length)throw Error('Заряды должны быть различными неотрицательными целыми числами.');editRequest(['search_space','scarab_initial_charges'],values);}catch(error){message(error.message,'error');}};label.append(input);choices.append(label);}
 const ability=node('div');ability.append(node('h4','Способности (Abilities)'));
 const select=node('select');select.setAttribute('aria-label','Допустимые способности NPC');select.dataset.path='search_space/abilities';
 const abilityOptions=[['Без способностей',[[]]],['Без способностей или Истощение (Drained) при попадании',[[],['drained_on_hit']]],['Только Истощение (Drained) при попадании',[['drained_on_hit']]]];
 const current=JSON.stringify(data.search_space?.abilities);for(const [name,value] of abilityOptions){const option=node('option',name);option.value=JSON.stringify(value);select.append(option);}
 if(!abilityOptions.some(([,value])=>JSON.stringify(value)===current)){const option=node('option','Пользовательский набор · см. JSON');option.value=current||'[]';select.append(option);}select.value=current;
 select.onchange=()=>editRequest(['search_space','abilities'],JSON.parse(select.value));ability.append(select);choices.append(ability);
 const talents=node('div');talents.append(node('h4','Разрешённые таланты (Talents)'));
 for(const value of generatedExecutableTalentIds){
  const label=node('label',talentLabel(value),'toggle-field'),input=node('input');input.type='checkbox';input.checked=(data.search_space?.allowed_talents||[]).includes(value);input.dataset.path='search_space/allowed_talents/'+value;label.title=talentHint(value);
  input.onchange=()=>{const source=read().search_space,values=source.allowed_talents,next=input.checked?[...values,value]:values.filter(t=>t!==value),fact={allies_in_arms:'fellowship',hold_the_line:'fellowship',careful_aim:'reason',resolute:'reason'}[value];if(input.checked&&fact&&!Array.isArray(source[fact]))editRequest(['search_space'],{...source,allowed_talents:next,[fact]:planningSearchSpace({...read(),search_space:null})[fact]});else editRequest(['search_space','allowed_talents'],next);};label.prepend(input);talents.append(label);
 }
 talents.append(node('p','Генератор выбирает допустимые сочетания с учётом требований. Снимите все флажки для составов без талантов.','visual-note'));choices.append(talents);renderGeneratedOathSources(choices,data.search_space||{});renderGeneratedMedicalSources(choices,data.search_space||{});renderGeneratedMagicSources(choices,data.search_space||{});space.append(choices);advanced.append(space);root.append(advanced);

}
function setRequestView(view){
 hideTagTooltip();
 const previous=requestView;
 if(view==='visual'){try{syncForm();const data=read();requestView=view;renderRequestVisual(data);}catch(error){requestView=previous;message('Сначала исправьте JSON: '+error.message,'error');return;}}
 else{requestView=view;visualEditError=null;}
 byId('request').classList.toggle('hidden',view!=='json');byId('visual-request-controls').classList.toggle('hidden',view!=='visual');
 for(const mode of ['visual','json'])byId('request-'+mode+'-tab').setAttribute('aria-pressed',String(mode===view));
 updateFileActions();
}
function setResultView(view){hideTagTooltip();resultView=view;byId('result').classList.toggle('hidden',view!=='json');byId('result-visual').classList.toggle('hidden',view!=='visual');for(const mode of ['visual','json'])byId('result-'+mode+'-tab').setAttribute('aria-pressed',String(mode===view));updateFileActions();}
function updateFileActions(){
 updateResultHeadingVisibility();
 byId('format').classList.toggle('hidden',requestView!=='json');
 byId('format-result').classList.toggle('hidden',resultView!=='json');byId('format-result').disabled=busy||!lastResult;
 byId('load-result').disabled=busy;byId('result-file').disabled=busy;
 byId('download').disabled=busy||!lastResult;
 for(const control of document.querySelectorAll('[data-character-control]'))control.disabled=busy;
}
function updateResultHeadingVisibility(){
 const slot=byId('result-card-heading'),invisible=resultView!=='visual';slot.classList.toggle('hidden',!slot.hasChildNodes());slot.classList.toggle('heading-spacer',invisible);slot.setAttribute('aria-hidden',String(invisible));slot.inert=invisible;
}
function syncResultCardHeading(){
 const slot=byId('result-card-heading');slot.replaceChildren();const heading=byId('result-visual').querySelector(':scope>.result-card>.result-heading');if(heading)slot.append(heading);updateResultHeadingVisibility();
}
function resultIconButton(action,title,path){
 const button=node('button',undefined,'icon-button');button.type='button';button.title=title;button.setAttribute('aria-label',title);button.dataset.action=action;
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg'),shape=document.createElementNS('http://www.w3.org/2000/svg','path');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');svg.setAttribute('focusable','false');shape.setAttribute('d',path);svg.append(shape);button.append(svg);return button;
}
function npcStatTable(title,keys,npc){
 const table=node('table',undefined,'npc-stat-table');table.append(node('caption',title));const columns=node('colgroup');for(let i=0;i<2;i++)columns.append(node('col'),node('col',undefined,'stat-value'));table.append(columns);const body=node('tbody');
 for(let i=0;i<keys.length;i+=2){const row=node('tr');for(const key of keys.slice(i,i+2)){const label=node('th',statLabels[key]),value=node('td',npc[key]??'—');label.id=tableStatId();value.setAttribute('headers',label.id);label.title=statFullNames[key];value.dataset.stat=key;value.classList.toggle('unavailable',npc[key]==null);if(npc[key]==null)value.title='Значение пока не задано';row.append(label,value);}body.append(row);}table.append(body);return table;
}
let statCellSequence=0;
function tableStatId(){return 'npc-stat-'+(++statCellSequence);}
function resultItemTags(items,emptyHint){
 const tags=node('div',undefined,'item-tags');for(const [label,hint] of items.length?items:[['—',emptyHint]]){const tag=node('span',label,'item-tag'+(items.length?'':' empty'));attachTagTooltip(tag,hint);tags.append(tag);}return tags;
}
function validateTargetMetadata(result){
 const fail=()=>{throw Error('JSON результата должен содержать согласованную оценку совместных целей текущего формата.');};
 const exactKeys=(value,keys)=>value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).sort().join(',')===keys.slice().sort().join(',');
 const criteria=result.target_criteria;
 if(!exactKeys(criteria,['basis','win_rate_tolerance','started_rounds_tolerance'])||criteria.basis!=='point_estimates'||criteria.win_rate_tolerance!==.1||criteria.started_rounds_tolerance!==1||typeof result.target_match_found!=='boolean')fail();
 const fraction=value=>value&&typeof value.numerator==='number'&&Number.isFinite(value.numerator)&&typeof value.denominator==='number'&&Number.isFinite(value.denominator)&&value.denominator>0?value.numerator/value.denominator:NaN;
 const targets=result.source_request?.targets,winTarget=fraction(targets?.win_rate),roundTarget=fraction(targets?.started_rounds);
 if(!Number.isFinite(winTarget)||winTarget<0||winTarget>1||!Number.isFinite(roundTarget)||roundTarget<1||!Number.isSafeInteger(result.source_request.max_rounds)||result.source_request.max_rounds<1||roundTarget>result.source_request.max_rounds||!Array.isArray(result.explored)||!Array.isArray(result.validations)||!Array.isArray(result.selected))fail();
 const same=(left,right)=>Math.abs(left-right)<=1e-10*Math.max(1,Math.abs(left),Math.abs(right));
 const normalized=value=>Math.abs(value-1)<=1e-12?1:Math.round(value*1e12)/1e12;
 for(const candidate of [...result.explored,...result.validations]){
  const assessment=candidate?.target_assessment;
  if(!exactKeys(assessment,['status','win_rate_in_range','started_rounds_in_range','win_rate_deviation','started_rounds_deviation','normalized_max_deviation','normalized_total_deviation'])||typeof assessment.win_rate_in_range!=='boolean'||typeof assessment.started_rounds_in_range!=='boolean'||!Number.isFinite(candidate.win_rate)||candidate.win_rate<0||candidate.win_rate>1||!Number.isFinite(candidate.mean_started_rounds)||candidate.mean_started_rounds<1||candidate.mean_started_rounds>result.source_request.max_rounds||!Number.isSafeInteger(candidate.trials)||candidate.trials<1||!candidate.outcomes||['objective_achieved','party_defeated','round_limit','unsupported_path'].some(key=>!Number.isSafeInteger(candidate.outcomes[key])||candidate.outcomes[key]<0)||!same(candidate.win_rate,candidate.outcomes.objective_achieved/candidate.trials)||['objective_achieved','party_defeated','round_limit','unsupported_path'].reduce((sum,key)=>sum+candidate.outcomes[key],0)!==candidate.trials)fail();
  for(const key of ['win_rate_deviation','started_rounds_deviation','normalized_max_deviation','normalized_total_deviation'])if(typeof assessment[key]!=='number'||!Number.isFinite(assessment[key])||assessment[key]<0)fail();
  const winDeviation=Math.abs(candidate.win_rate-winTarget),roundDeviation=Math.abs(candidate.mean_started_rounds-roundTarget);
  const winNormalized=normalized(winDeviation/criteria.win_rate_tolerance),roundNormalized=normalized(roundDeviation/criteria.started_rounds_tolerance);
  const winInRange=winNormalized<=1,roundInRange=roundNormalized<=1,status=candidate.outcomes.unsupported_path?'unsupported':winInRange&&roundInRange?'within_targets':'outside_targets';
  if(assessment.status!==status||assessment.win_rate_in_range!==winInRange||assessment.started_rounds_in_range!==roundInRange||!same(assessment.win_rate_deviation,winDeviation)||!same(assessment.started_rounds_deviation,roundDeviation)||!same(assessment.normalized_max_deviation,Math.max(winNormalized,roundNormalized))||!same(assessment.normalized_total_deviation,winNormalized+roundNormalized))fail();
 }
 const supported=result.validations.filter(candidate=>candidate.target_assessment.status!=='unsupported').map(candidate=>candidate.replay?.scenario?.id);
 if(result.target_match_found!==result.validations.some(candidate=>candidate.target_assessment.status==='within_targets')||supported.some(id=>typeof id!=='string')||JSON.stringify(result.selected)!==JSON.stringify(supported))fail();
 const score=candidate=>[Number(candidate.target_assessment.status==='unsupported'),candidate.target_assessment.normalized_max_deviation,candidate.target_assessment.normalized_total_deviation];
 for(let index=1;index<result.validations.length;index++){
  const previous=score(result.validations[index-1]),next=score(result.validations[index]);
  for(let axis=0;axis<previous.length;axis++){if(previous[axis]<next[axis])break;if(previous[axis]>next[axis])fail();}
 }
}
function targetAssessmentBadge(candidate,validated){
 const status=candidate.target_assessment.status;
 const label=status==='unsupported'?'Неподдержанные исходы':status==='within_targets'?(validated?'Обе цели в допуске · по выборке':'Предварительно обе цели в допуске'):(validated?'Лучший найденный · вне допусков':'Предварительно вне допусков');
 const badge=node('span',label,'badge'+(status==='outside_targets'?' outside-badge':status==='unsupported'?' unsupported-badge':''));badge.dataset.targetStatus=status;
 attachTagTooltip(badge,'Совместные допуски: победы ±10 п.п. и средняя длительность ±1 раунд. Сравниваются точечные оценки выборки; это не подтверждение попадания всего доверительного интервала в допуски.');
 return badge;
}
function renderResultVisual(result,root=byId('result-visual')){
 hideTagTooltip();
 if(root===byId('result-visual')){byId('result-card-heading').replaceChildren();byId('result-card-heading').classList.add('hidden');}
 root.replaceChildren();
 if(!result){root.append(node('p','Результат появится после расчёта.','visual-empty'));return;}
 if(result.error){root.append(node('p',[result.error.path,result.error.message].filter(Boolean).join(': '),'visual-note'));return;}
 validateTargetMetadata(result);
 const percent=n=>Number.isFinite(n)?(n*100).toFixed(1)+'%':'—';
 function candidateView(candidate,number,validated=false){
  const id=candidate.replay?.scenario?.id,box=node('section',undefined,'result-card'),npcs=draftNpcs(candidate,result),dirty=npcs!==candidate.npcs;box.dataset.candidateId=id;
  const heading=node('div',undefined,'result-heading'),actions=node('div',undefined,'file-actions');actions.setAttribute('role','group');actions.setAttribute('aria-label','Действия с составом '+number);heading.append(node('h3','Состав '+number),actions);box.append(heading);
  if(dirty){const reset=resultIconButton('reset-npc-draft','Сбросить черновик состава','M3 11a9 9 0 1 1 2 7M3 4v7h7');reset.dataset.characterControl='';reset.disabled=busy;reset.onclick=()=>resetNpcDraft(candidate);actions.append(reset);}
  const replay=resultIconButton('download-replay','Скачать бой','M12 4v12m-5-5 5 5 5-5M4 15v5h16v-5');replay.disabled=dirty;if(dirty)replay.title='Бой черновика пока не пересчитывается; сбросьте изменения для скачивания исходного боя.';replay.onclick=()=>{if(!dirty)download(pretty(candidate.replay),'encounter-replay.json');};actions.append(replay);
  const statistics=card(dirty?'Статистика исходного состава':'Статистика');statistics.classList.add('result-statistics');
  if(dirty)statistics.append(node('span','Черновик · оценки неактуальны','badge draft-badge'));
  else statistics.append(targetAssessmentBadge(candidate,validated));
  const metrics=node('div',undefined,'result-metrics');for(const [title,value] of [['Победы игроков',percent(candidate.win_rate)],['Средние раунды',Number(candidate.mean_started_rounds).toFixed(2)],['Симуляций',candidate.trials]]){const item=node('div',title);item.append(node('strong',value));metrics.append(item);}if(candidate.party_retreated_count){const item=node('div','Отступления (Retreat)');item.append(node('strong',candidate.party_retreated_count));metrics.append(item);}statistics.append(metrics);
  if(candidate.win_interval_95)statistics.append(node('p','Интервал оценки побед (95%): '+candidate.win_interval_95.map(percent).join(' — '),'visual-note'));
  const assessment=candidate.target_assessment;
  const targetNote=node('p',(dirty?'Исходные оценки':assessment.status==='unsupported'?'Оценки с неподдержанными исходами':'По оценкам выборки')+': победы '+(assessment.win_rate_in_range?'в допуске':'вне допуска')+' ±10 п.п. · раунды '+(assessment.started_rounds_in_range?'в допуске':'вне допуска')+' ±1.','visual-note target-assessment-note');
  targetNote.dataset.targetBasis=result.target_criteria.basis;statistics.append(targetNote);
  if(candidate.potion_use_counts)statistics.append(node('p','Использовано зелий (Potions), в среднем за бой: '+(candidate.potion_use_counts.reduce((sum,item)=>sum+item.count,0)/candidate.trials).toFixed(2),'visual-note'));
  if(candidate.magic_counts){const mean=key=>(candidate.magic_counts.reduce((sum,item)=>sum+item[key],0)/candidate.trials).toFixed(2);statistics.append(node('p','Магия (Magic), в среднем за бой: сотворения (Casting) '+mean('casting_actions')+' · заклинания (Spells) '+mean('spell_casts')+' · ошибки (Miscasts) '+mean('miscasts')+' · неподдержанные Miscasts '+mean('unsupported_miscasts'),'visual-note'));}
  if(candidate.pc_ranged_counts){const mean=key=>(candidate.pc_ranged_counts.reduce((sum,item)=>sum+item[key],0)/candidate.trials).toFixed(2);statistics.append(node('p','Игроки: выстрелы (Shots) '+mean('shots')+' · Помощь стрелку (Shooting Help) '+mean('shooting_help_tests')+' · Перезарядка (Reload) '+mean('reload_actions')+' · Смена оружия (Weapon Swap) '+mean('weapon_swaps')+' — в среднем за бой','visual-note'));}
  if(candidate.npc_ranged_counts){const mean=key=>(candidate.npc_ranged_counts.reduce((sum,item)=>sum+item[key],0)/candidate.trials).toFixed(2);statistics.append(node('p','Стрельба NPC (Shooting), в среднем за бой: выстрелы '+mean('shots')+' · залпы '+mean('bonus_shots')+' · действия перезарядки (Reload) '+mean('reload_actions'),'visual-note'));}
  if(candidate.npc_ally_counts?.length)statistics.append(node('p','Союзные NPC, в среднем за бой: '+candidate.npc_ally_counts.map(row=>row.actor_id+' — действий '+(row.actions/candidate.trials).toFixed(2)+', атак '+(row.attacks/candidate.trials).toFixed(2)+', восстановлений (Recover) '+(row.recover_actions/candidate.trials).toFixed(2)).join(' · '),'visual-note'));
  for(const row of candidate.aftermath_counts||[]){
   const details=[];
   if(row.treated_wounds||row.healed_wounds)details.push('ран (Wounds) обработано '+row.treated_wounds+', исцелено '+row.healed_wounds);
   if(row.accelerated_uses)details.push('Ускоренное восстановление (Accelerated Recovery) ×'+row.accelerated_uses);
   if(row.corruption_checks)details.push('провалов против порчи (Corruption) '+row.corruption_failures+' из '+row.corruption_checks+', новых случаев Уязвимости (Vulnerable) '+row.newly_vulnerable);
   if(details.length)statistics.append(node('p',row.opportunity_id+' — '+details.join(' · '),'visual-note'));
  }
  const outcomes=candidate.outcomes||{};statistics.append(node('p','Победы: '+outcomes.objective_achieved+' · Поражения: '+outcomes.party_defeated+' · Лимит раундов: '+outcomes.round_limit+' · Неподдержанные ситуации: '+outcomes.unsupported_path,'visual-note'));box.append(statistics);
  for(const [index,npc] of (npcs||[]).entries()){
   const creature=card('Противник '+(index+1));creature.classList.add('npc-card');creature.querySelector('h3').classList.add('npc-heading');creature.querySelector('h3').append(npcFileControls(candidate,index,result));const tables=node('div',undefined,'npc-stat-tables');tables.append(npcStatTable('Характеристики (Characteristics)',Object.keys(characteristicTerms),{...(npc.talent_facts||{}),...npc,...(npc.ranged||{})}),npcStatTable('Навыки (Skills)',Object.keys(skillTerms),{...(npc.talent_facts||{}),...npc,...(npc.ranged||{})}));creature.append(tables);
   const role=npc.injury_policy||'minion';creature.append(node('p',({minion:'Приспешник (Minion)',brute:'Брут (Brute)',champion:'Чемпион (Champion)',monstrosity:'Чудовище (Monstrosity)'}[role]||role)+(['brute','monstrosity'].includes(role)?' · Предел ран (Wounds): '+npc.wound_limit:''),'visual-note'));
   const loadout=node('dl',undefined,'npc-loadout');
   const weaponTags=(npc.weapons||[]).map(item=>{const weapon=generatedWeaponNames[item.weapon]||item.weapon;
   const weaponHint=twoHandedWeaponHints[item.weapon]||{pistol:'Одноручное, оптимальная дальность (Optimum Range) Close–Short; Урон (Damage)5, игнорирует броню; Перезарядка (Reload)3 успеха.',repeater_pistol:'Одноручное, оптимальная дальность (Optimum Range) Close–Short; Урон (Damage)5, игнорирует броню. Возможный залп +2d открывает Перезарядку (Reload)3 успеха; режим выбирается автоматически.',repeater_handbow:'Одноручное, оптимальная дальность (Optimum Range) Close–Short; Урон (Damage)4. Возможный залп +1d открывает Перезарядку (Reload)3 успеха; режим выбирается автоматически.',knuckledusters:'Одноручное (1H), атака Грубой силой (Brawn); Damage = Strength − 1. Не даёт Защиту (Defence). +1d к Скрытности (Stealth) для сокрытия.',cavalry_spear:'Одноручное (1H), дальность Close–Short; Damage = Strength. +1d к Ближнему бою (Melee) при верховом Натиске (Charge).',lance:'Одноручное (1H), Close Range; Damage = Strength + 1. Верховой Натиск (Charge) даёт +1d к Melee и +1 Damage; нельзя применять Dual Wield.',dagger:'Одноручное, Close Range; Damage = Strength − 1. +1d к Stealth для сокрытия.',staff:'Одноручное, Close Range; Damage = Strength. +1d к Athletics при пересечении Difficult Terrain.',axe:'Одноручное, Close Range; Damage = Strength. +1 Damage против бронированной (armoured) цели.',sword:'Одноручное, Close Range; Damage = Strength. +1d к Защите (Defence), пока владелец не Ошеломлён (Staggered).',warhammer:'Одноручное, Close Range; Damage = Strength. +1d к Ближнему бою (Melee) против Ошеломлённой (Staggered) цели.',morning_star:'Одноручное, Close Range; Damage = Strength + 1. −1d к Ближнему бою (Melee), пока владелец Ошеломлён (Staggered); нельзя применять dual wield.',pickaxe:'Двуручное (2H), Close Range; Damage = Strength + 1. +1d к Труду (Toil) при добыче ресурсов.',flail:'Двуручное (2H), Close Range; Damage = Strength + 3. −2d к Ближнему бою (Melee) при Staggered.',billhook:'Двуручное (2H), Close Range; Damage = Strength + 2. +1d к Ближнему бою (Melee) против верховой цели (mounted enemy).',halberd:'Двуручное (2H), Close Range; Damage = Strength + 2. +1 Damage против бронированной (armoured) цели.',glaive:'Двуручное (2H), Close Range; Damage = Strength + 2. +1d к Защите (Defence) при отсутствии Staggered.',greataxe:'Двуручное (2H), Close Range; Damage = Strength + 3. −1d к Ближнему бою (Melee); +1 Damage против бронированной (armoured) цели.',greatsword:'Двуручное (2H), Close Range; Damage = Strength + 3. −1d к Ближнему бою (Melee); +1d к Защите (Defence) при отсутствии Staggered.',greathammer:'Двуручное (2H), Close Range; Damage = Strength + 3. −1d к Ближнему бою (Melee); +1d против Staggered enemy.'}[item.weapon]||weapon;const pose=item.location==='carried'?'При себе (Carried)':item.hand==='both'?'В обеих руках (Both Hands)':item.hand==='right'?'В правой руке (Right Hand)':'В левой руке (Left Hand)';return [weapon+(item.quantity>1?' × '+item.quantity:''),weaponHint+' '+pose+'.'+(typeof item.initially_loaded==='boolean'?(item.initially_loaded?' Заряжено (Loaded).':' Не заряжено (Unloaded).'):'')];});
   if(!(npc.weapons||[]).some(item=>item.location==='held')&&!(npc.monstrosity||npc.brute_wounds)?.natural_attacks?.length&&!npc.natural_combat&&Number.isInteger(npc.brawn))weaponTags.unshift(['Безоружный бой (Unarmed)','Режим атаки Грубой силой (Brawn), не предмет. Успех накладывает Ошеломлён (Staggered); отдельного Damage нет.']);
   const armourTags=[],protection=npc.armour;
   for(const kind of protection?.body||[])armourTags.push([armourNames[kind]||kind,(armourHints[kind]||kind)+(protection.benefit!==kind?' Преимущества этого комплекта не выбраны; его штрафы сохраняются.':'')]);
   for(const kind of [protection?.helmet,protection?.shield,protection?.barding?'barding':null])if(kind)armourTags.push([armourNames[kind]||kind,armourHints[kind]||kind]);
   const toolTags=(npc.tools||[]).map(item=>[item.instrument_name||(item.kind==='grimoire'?'Гримуар (Grimoire)':'Инструменты музыканта (Musician’s Gear)'),item.hands_required+' рук · '+(heldLocations[item.location]||item.location)]);
   const groups=[['Оружие (Weapons)',weaponTags,'Оружие не задано'],['Инструменты (Trade Tools)',toolTags,'Инструменты не заданы'],['Броня (Armour)',armourTags,'Броня не надета'],['Расходники (Consumables)',[],'Генератор пока не выдаёт расходники'],['Таланты (Talents)',(npc.talents||[]).map(t=>[talentLabel(t.id),talentHint(t.id)+(['honour_bound','blessings_of_the_lady'].includes(t.id)&&npc.oath_context?' '+oathContextHint(npc.oath_context):'')]),'Таланты не выбраны']];
   const natural=[...((npc.monstrosity||npc.brute_wounds)?.natural_attacks||[]),...(npc.natural_combat?.attacks||[])];
   if(natural.length)groups.push(['Естественные атаки (Natural Attacks)',natural.map(attack=>[attack.id,(skillTerms[attack.skill]?.original||attack.skill)+' · Урон (Damage) '+(npc.strength+attack.damage_modifier)+(attack.disabled_from_wounds!=null?' · отключается от '+attack.disabled_from_wounds+' ран (Wounds)':'')]),'']);
   if(npc.support)groups.push(['Способности (Abilities)',npcSupportTags(npc.support),'Подтверждение: '+npc.support.gm_confirmation_id]);
   if(npc.brute_wounds)groups.push(['Эффекты ран (Wounds)',bruteWoundTags(npc.brute_wounds),'Подтверждение: '+npc.brute_wounds.gm_confirmation_id]);
   if(arcaneItemTags(npc.magic?.arcane_items).length)groups.push(['Магические приспособления (Arcane Items)',arcaneItemTags(npc.magic.arcane_items),'']);
   if(npc.consumables?.length)groups.push(['Зелья (Potions)',npc.consumables.map(item=>[(consumableNames[item.kind]||item.kind)+' ×'+item.quantity,item.characteristic?enhancementNames[item.characteristic]:item.id]),'']);
   const enchantedTags=[],enchanted=npc.enchanted_items;
   if(enchanted?.tankard)enchantedTags.push(['Кружка клана (Clanner’s Tankard)','Кружка']);
   if(enchanted?.whisper_uses?.length)enchantedTags.push(['Шёпот утопленника (Drowned Man’s Whisper)','Дозы: '+enchanted.whisper_uses.length]);
   if(enchanted?.flying_carpet)enchantedTags.push(['Летающий ковёр (Flying Carpet)','Полёт']);
   if(enchanted?.gauntlet)enchantedTags.push(['Перчатка дуэли (Gauntlet of the Duel)','Вызов']);
   if(enchanted?.hail_arrows?.length)enchantedTags.push(['Стрела рокового града (Hail of Doom Arrow)','Запас: '+enchanted.hail_arrows.length]);
   if(enchanted?.ring_of_taal)enchantedTags.push(['Кольцо Таала (Ring of Taal)','Дубовый щит (Oaken Shield)']);
   if(enchanted?.silver_horn)enchantedTags.push(['Серебряный рог (Silver Horn)','Лидерство (Leadership)']);
   if(enchantedTags.length)groups.push(['Зачарованные предметы (Enchanted Items)',enchantedTags,'']);
   if(npc.talisman)groups.push(['Талисман (Talisman)',[[talismanLabel(npc.talisman),talismanNames[npc.talisman.kind]]],'Без талисмана']);
   if(npc.mount)groups.push(['Ездовое животное (Mount)',[[combatMountNames[npc.mount]||npc.mount,'Собственный источник эффектов маунта; броня всадника и Конская броня (Barding) учитываются отдельно. При спешивании маунт покидает поле.']],'Пешком']);
   if((npc.abilities||[]).length)groups.push(['Способности (Abilities)',npc.abilities.map(a=>[a==='drained_on_hit'?'Истощение при попадании (Drained)':a,a==='drained_on_hit'?'При попадании цель получает Истощение (Drained). Отдельно разрешённая способность, не книжный талант.':a]),'Способности не заданы']);
   for(const [title,items,emptyHint] of groups){const values=node('dd');values.append(resultItemTags(items,emptyHint));loadout.append(node('dt',title),values);}creature.append(loadout);box.append(creature);
  }
  return box;
 }
 const finals=result.validations||[];
 if(!finals.length)root.append(node('p','В этом запуске нет проверенных финалистов. См. исследованные составы ниже.','visual-note'));
 finals.forEach((candidate,index)=>root.append(candidateView(candidate,index+1,true)));
 const explored=node('details',undefined,'visual-card');explored.append(node('summary','Исследованные составы'));(result.explored||[]).forEach((candidate,index)=>explored.append(candidateView(candidate,index+1)));root.append(explored);
 if(root===byId('result-visual'))syncResultCardHeading();
}
for(const mode of ['visual','json']){byId('request-'+mode+'-tab').onclick=()=>setRequestView(mode);byId('result-'+mode+'-tab').onclick=()=>setResultView(mode);}
renderResultVisual(null);
