
const armourNames={light_armour:'Лёгкая броня (Light Armour)',heavy_armour:'Тяжёлая броня (Heavy Armour)',full_plate_armour:'Полный латный доспех (Full Plate Armour)',armour_of_agilulf:'Доспех Агилульфа (Armour of Agilulf)',armour_of_meteoric_iron:'Доспех из метеоритного железа (Armour of Meteoric Iron)',mantle_of_ithilmar:'Мантия из итильмара (Mantle of Ithilmar)',helmet:'Обычный шлем (Helmet)',helm_of_the_hunt:'Шлем охоты (Helm of the Hunt)',shield:'Щит (Shield)',briarroot_shield:'Щит живых корней (Briarroot Shield)',barding:'Конская броня (Barding)'};
const bodyArmourIds=Object.freeze(['light_armour','heavy_armour','full_plate_armour','armour_of_agilulf','armour_of_meteoric_iron','mantle_of_ithilmar']);
const shieldArmourIds=new Set(['shield','briarroot_shield']);
const armourHints={light_armour:'Стойкость (Toughness) +1 к защищённости (Resilience).',heavy_armour:'Toughness +2 к Resilience; −1d к Ловкости (Agility), Обременён (Burdened) при Силе (Strength) ниже 3.',full_plate_armour:'Toughness +3 к Resilience; −1d к Ловкости (Agility), Обременён (Burdened) при Силе (Strength) ниже 4.',armour_of_agilulf:'Toughness +2 к Resilience; Боевое мастерство (WS), Ближний бой (Melee) и Защита (Defence) ровно 5. Требует соблюдения рыцарского кодекса.',armour_of_meteoric_iron:'Toughness +3 к Resilience; отменяет немагическое игнорирование брони и немагический бонус урона против бронированной цели.',mantle_of_ithilmar:'Toughness +3 к Resilience; +1d против опасностей среды (Environmental Hazards). Сама мантия не делает сотворение заклинаний (Casting) Мрачным (Grim).',helmet:'Часть защитного комплекта; не даёт дополнительного бонуса к защищённости (Resilience).',helm_of_the_hunt:'+1 Resilience; атака при Натиске (Charge) и преследование Блистательны (Glorious). Запрещает сжигание Судьбы (Fate) для Near Miss.',shield:'+1 Resilience при удержании пригодной рукой; Защита (Defence) против Стрельбы (Shooting) и Метания (Throwing).',briarroot_shield:'Обычная защита щита; выигранная Защита (Defence) против Ближнего боя (Melee) опутывает оружие врага и накладывает Обременён (Burdened).',barding:'+1 Resilience маунту и всаднику; −1d к Ловкости (Agility), пока всадник верхом. При спешивании бонусы всадника снимаются.'};
const combatMountNames={none:'Пешком',horse:'Лошадь (Horse)',bretonnian_warhorse:'Бретонская боевая лошадь (Bretonnian Warhorse)',elven_steed:'Эльфийская лошадь (Elven Steed)',skeletal_steed:'Скелетная лошадь (Skeletal Steed)',demigryph:'Демигриф (Demigryph)',pegasus:'Пегас (Pegasus)',great_stag:'Большой олень (Great Stag)',bone_dragon:'Костяной дракон (Bone Dragon)',griffon:'Грифон (Griffon)',forest_dragon:'Лесной дракон (Forest Dragon)',wyvern:'Виверна (Wyvern)',giant_wolf:'Гигантский волк (Giant Wolf)',giant_spider:'Гигантский паук (Giant Spider)',giant_boar:'Гигантский кабан (Giant Boar)'};
const riderKindNames={none:'Укажите происхождение',human:'Человек (Human)',elf:'Эльф (Elf)',other:'Другое происхождение',wood_elf:'Лесной эльф (Wood Elf)',liche:'Лич (Liche)',tomb_king:'Царь гробниц (Tomb King)',orc_boss:'Орочий вожак (Orc Boss)',goblin:'Гоблин (Goblin)',orc:'Орк (Orc)'};
const mountRiderKinds={demigryph:['human'],pegasus:['human','elf'],great_stag:['human','elf'],griffon:['human','elf'],forest_dragon:['wood_elf'],bone_dragon:['liche','tomb_king'],wyvern:['orc_boss'],giant_wolf:['goblin'],giant_spider:['goblin'],giant_boar:['orc','orc_boss']};
const pcCombatMountNames=Object.fromEntries(Object.entries(combatMountNames).filter(([kind])=>!['giant_wolf','giant_spider','giant_boar'].includes(kind)));
const consumableNames={healing_potion:'Зелье лечения (Healing Potion)',enhancement_potion:'Зелье усиления (Enhancement Potion)'};
const talismanNames={none:'Без талисмана',glamourweave:'Сияющий узор (Glamourweave)',luckstone:'Камень удачи (Luckstone)',obsidian_lodestone:'Обсидиановый магнит (Obsidian Lodestone)',runic_passkey:'Рунный ключ (Runic Passkey)',talisman_of_protection:'Талисман защиты (Talisman of Protection)'};
function talismanLabel(source){return talismanNames[source?.kind||'none']+(source?.kind==='luckstone'?' · '+(source.initial_lucky_dice??0)+' куб.'+(source.uses?.length?' · назначено проверок '+source.uses.length:''):'');}
function renderTalisman(parent,path,source){
 inputField(parent,'Талисман (Talisman)',[...path,'kind'],source?.kind||'none',talismanNames,kind=>editRequest(path,kind==='none'?null:{kind,initial_lucky_dice:kind==='luckstone'?3:0}));
 if(source?.kind!=='luckstone')return;
 inputField(parent,'Остаток кубиков удачи (Lucky Dice)',[...path,'initial_lucky_dice'],source.initial_lucky_dice??0,{'0':'0','1':'1','2':'2','3':'3'},value=>editRequest([...path,'initial_lucky_dice'],integer(value)));
 const uses=source.uses||[],used=uses.filter(row=>!row.dawn_id).reduce((sum,row)=>sum+row.count,0);
 for(const [index,use] of uses.entries()){
  const row=node('div',undefined,'inventory-row'),usePath=[...path,'uses',index];
  const identifier=inputField(row,'ID проверки (Test)',[...usePath,'test_id'],use.test_id);identifier.title='ID проверки (Test) из журнала боя без префикса сценария, например r1:pc:attack.';
  inputField(row,'Кубики удачи (Lucky Dice)',[...usePath,'count'],use.count,{'1':'1','2':'2','3':'3'},value=>editRequest([...usePath,'count'],integer(value)));
  inputField(row,'Момент броска',[...usePath,'timing'],use.timing,{before:'До (Before)',after:'После (After)'});
  const dawn=inputField(row,'ID рассвета (Dawn)',[...usePath,'dawn_id'],use.dawn_id||'',null,value=>{const current={...get(read(),usePath)};if(value.trim())current.dawn_id=value;else delete current.dawn_id;editRequest(usePath,current);});dawn.title='Оставьте пустым для исходного запаса кубиков или укажите объявленный ID рассвета для нового запаса.';
  const remove=actionButton('remove','Удалить назначение проверки',true);remove.onclick=()=>editRequest([...path,'uses'],get(read(),[...path,'uses']).filter((_,i)=>i!==index));row.append(remove);parent.append(row);
 }
 const add=actionButton('add','Назначить кубик удачи (Lucky Die)');add.onclick=()=>editRequest([...path,'uses'],[...(get(read(),[...path,'uses'])||[]),{test_id:'',count:1,timing:'after'}]);parent.append(add);
 if(used>(source.initial_lucky_dice??0))parent.append(node('p','Назначено больше кубиков удачи (Lucky Dice), чем доступно.','visual-note'));
}
function renderItemSourceJson(parent,title,path,value){
 const label=node('label',title),editor=node('textarea');editor.rows=3;editor.value=pretty(value);editor.dataset.path=path.join('/');editor.setAttribute('aria-label',title);
 editor.onchange=()=>{try{editRequest(path,JSON.parse(editor.value));}catch(error){message(error.message,'error');}};
 label.append(editor);parent.append(label);
}
function renderEnchantedDrinks(parent,path,source){
 const detail=node('details');detail.append(node('summary','Зачарованные предметы (Enchanted Items)'));
 inputField(detail,'Кружка клана (Clanner’s Tankard)',[...path,'tankard'],source?.tankard===true,null,value=>editRequest(path,{...(get(read(),path)||{}),tankard:value}));
 for(const [key,title] of [['flying_carpet','Летающий ковёр (Flying Carpet)'],['gauntlet','Перчатка дуэли (Gauntlet of the Duel)'],['silver_horn','Серебряный рог (Silver Horn)']])
  inputField(detail,title,[...path,key],source?.[key]===true,null,value=>editRequest(path,{...(get(read(),path)||{}),[key]:value}));
 if(source?.flying_carpet)inputField(detail,'Тело Билокации (Bilocation)',[...path,'carpet_body'],source.carpet_body||'none',{none:'Одно тело',first:'Первое',second:'Второе'},value=>{const current={...(get(read(),path)||{})};if(value==='none')delete current.carpet_body;else current.carpet_body=value;editRequest(path,current);});
 for(const [key,title] of [['tankard_events','Наполнение, питьё и переливание (Tankard)'],['whisper_uses','Вдох (Drowned Man’s Whisper)'],['whisper_breaths','Выдох и дыхание (Whisper)'],['carpet_mount_rounds','Раунды посадки (Flying Carpet)'],['carpet_dismount_rounds','Раунды спешивания (Flying Carpet)'],['gauntlet_challenges','Вызовы (Gauntlet of the Duel)'],['gauntlet_pickups','Подбор (Gauntlet of the Duel)'],['hail_arrows','Выстрелы (Hail of Doom Arrow) — window: ordinary, stand_and_shoot, detachment'],['silver_horn_uses','Получатели (Silver Horn)']]){
  const label=node('label',title),editor=node('textarea');editor.rows=2;editor.value=pretty(source?.[key]||[]);editor.dataset.path=[...path,key].join('/');editor.setAttribute('aria-label',title);
  editor.onchange=()=>{try{const rows=JSON.parse(editor.value);if(!Array.isArray(rows))throw Error('Требуется JSON-массив.');editRequest(path,{...(get(read(),path)||{}),[key]:rows});}catch(error){message(error.message,'error');}};label.append(editor);detail.append(label);
 }
 const ringLabel=node('label','Кольцо Таала (Ring of Taal)'),ringEditor=node('textarea');ringEditor.rows=3;ringEditor.value=pretty(source?.ring_of_taal||null);ringEditor.dataset.path=[...path,'ring_of_taal'].join('/');ringEditor.setAttribute('aria-label','Кольцо Таала (Ring of Taal)');
 ringEditor.onchange=()=>{try{const current={...(get(read(),path)||{})},value=JSON.parse(ringEditor.value);if(value===null)delete current.ring_of_taal;else current.ring_of_taal=value;editRequest(path,current);}catch(error){message(error.message,'error');}};ringLabel.append(ringEditor);detail.append(ringLabel);
 parent.append(detail);
}
const enhancementNames=characteristicNames;
const talentMetadata=__TALENT_METADATA__;
const talentNames=Object.fromEntries(Object.entries(talentMetadata).map(([id,value])=>[id,value.label]));
const pcCombatTalentIds=['defensive_stance','wild_attack'],supportedPlayerTalents=Object.keys(talentMetadata).filter(id=>talentMetadata[id].pc_executable),defaultGeneratedTalentIds=Object.keys(talentMetadata).filter(id=>talentMetadata[id].generated_order!==null).sort((a,b)=>talentMetadata[a].generated_order-talentMetadata[b].generated_order);
const generatedExecutableTalentIds=[...defaultGeneratedTalentIds,'longbeard','vouch_for_them','polymath','thirst_for_knowledge','accelerated_recovery','resistance_to_corruption','spiteseer','lucky'].filter(id=>talentMetadata[id]?.generated_executable);
const pcCombatTalentHints={golden_voice:'Точная имитация слышанного звука; Музыкальное ремесло (Music Trade Lore) без снаряжения музыканта (Musician’s Gear). Не даёт знания языка или автоматического успеха обмана. Условия голоса и конкретные возможности задаются GM в voice.',questing_vow:'Иммунитет к Отвлечён (Distracted). Полученный Сломлен (Broken) можно снять общим ресурсом Связанный честью (Honour Bound) либо настоящей Судьбой (Fate) PC. До Обета Грааля (The Grail Vow) сохраняется отказ от Копья (Lance).',grail_vow:'Требует завершённого поиска Грааля. Иммунитет к Сломлен (Broken), собственные атаки магические, все восемь максимумов характеристик +2. Постоянное Благословение Леди (Blessings of the Lady) запрещено после нарушения обета до искупления; дополнительные отмены ран оплачивает Судьба (Fate) PC.',dispeller:'Раз за раунд (Round) противодействует сотворению (Casting) проверкой Силы воли (Willpower). Рассеивание действующего заклинания оплачивается действиями; девятки создают собственные осечки (Miscasts). Нужны настоящие Разум (Reason) и Сила воли (Willpower); бесплатное приобретение не даёт талант Маг (Wizard).',deep_formation:'Удерживаемое копьё (Spear) или другое оружие Ближнего боя (Melee) с дальностью Short даёт +1d к защите союзника в той же зоне (Zone) против Натиска (Charge).',combat_surgeon:'Знание анатомии (Anatomy Lore). После обработки раны — отдельная проверка Вспоминания (Recall): временные последствия подавляются до конца боя, рана не заживает. Операция (Surgery) — 8 успехов Ловкости рук (Dexterity), со специальными инструментами и явным риском GM.',cleaving_blow:'Сила (S) 5+. Каждая фактическая рана (Wound) от двуручного оружия и его непосредственных свойств накладывает Пошатывание (Staggered) на остальных врагов рядом с владельцем (Close). Раны самой волны не запускают новую волну.',careful_aim:'Разум (Re) 4+. Успешное прицеливание (Aim) снимает собственное допустимое Пошатывание (Staggered) после проверки Внимательности (Awareness). Постоянная причина состояния сохраняется.',acrobatic:'Ловкость (Ag) 4+. Враги не перекрывают перемещение и Отступление (Give Ground); опасность падения (Hazard) уменьшается вдвое вниз до 0. Остальные препятствия и требования Полёта (Fly) сохраняются.',bash_attack:'Сила (S) 5+. Новое Пошатывание (Staggered) через Мощь (Brawn) разрешает немедленный удар реальным оружием Ближнего боя (Melee) по той же цели. Без нового обычного действия и без наследования Натиска (Charge).',allies_in_arms:'Обаяние (Fel) 4+. После окончательной проверки Помощи (Help) снимает одно доступное Пошатывание (Staggered) с помощника или союзника, даже при нуле успехов. Постоянная причина состояния сохраняется.',armour_bane:'Попадание подходящим оружием снижает Стойкость к урону (Resilience) на 1 после сравнения урона, минимум до Стойкости (Toughness). Потеря сохраняется до конца боя; отменённое свойство оружия не действует.',mighty_blow:'Игнорирует собственные штрафы двуручного оружия к Ближнему бою (Melee). Внешние штрафы сохраняются.',hardy:'На один куб меньше в таблице ран (Wounds Table), минимум один. Не меняет профильные раны NPC.',rapid_reload:'Успешная перезарядка (Reload) разрешает вторым действием прицелиться (Aim) или выстрелить (Attack). Нельзя после движения или при Пошатывании (Staggered); для выстрела нужен заряд.',defensive_stance:'Боевое мастерство (WS) 3+. Успешная Защита (Defence) может снять собственное Пошатывание (Staggered) вместо доступного нового Staggered атакующему. Постоянная причина состояния сохраняется.',wild_attack:'Сила (S) 4+. Автоматический выбор для атаки или Помощи (Help) в Ближнем бою (Melee): получить Пошатывание (Staggered) до проверки ради Блистательного (Glorious) Test. Не используется при Staggered или Истощении (Drained).'};
const talentLabel=value=>talentNames[value]||value;
const playerTalentIds=member=>(member.talents||[]).map(entry=>entry.id),playerHasTalent=(member,id)=>playerTalentIds(member).includes(id);
const playerMusicRelevant=member=>playerHasTalent(member,'battlefield_musician')||(member.equipment?.tools||[]).some(item=>item.kind==='musicians_gear');
const wizardUiAdditions=new Map();
const expandedTalentDetails=new Set();
function rememberTalentDetails(details,key){details.open=expandedTalentDetails.has(key);details.ontoggle=()=>{if(!details.isConnected)return;if(details.open)expandedTalentDetails.add(key);else expandedTalentDetails.delete(key);};}
const talentOriginNames={none:'Не указано',human:'Человек (Human)',empire_human:'Человек Империи (Empire Human)',bretonnian_human:'Бретонец (Bretonnian Human)',dwarf:'Гном (Dwarf)',high_elf:'Высший эльф (High Elf)',wood_elf:'Лесной эльф (Wood Elf)',halfling:'Полурослик (Halfling)',ogre:'Огр (Ogre)'};
const talentStatusNames={none:'Не указан',brass:'Медь (Brass)',silver:'Серебро (Silver)',gold:'Золото (Gold)'};
const talentEquipmentNames={musicians_gear:'Инструменты музыканта (Musician’s Gear)',grooming_kit:'Набор для ухода (Grooming Kit)'};
const deityNames={none:'Выберите божество (Deity)',ulric:'Ульрик (Ulric)',taal:'Таал (Taal)',rhya:'Рия (Rhya)',sigmar:'Сигмар (Sigmar)',manann:'Мананн (Manann)',morr:'Морр (Morr)',ranald:'Ранальд (Ranald)',verena:'Верена (Verena)',myrmidia:'Мирмидия (Myrmidia)',shallya:'Шаллия (Shallya)'};
const familiarEffectNames={none:'Выберите эффект (Familiar Effect)',armoured:'Бронированный (Armoured)',babbler:'Болтун (Babbler)',bookrest:'Подставка для книги (Bookrest)',chaos_sink:'Поглотитель Хаоса (Chaos Sink)',combatant:'Боец (Combatant)',flight:'Полёт (Flight)',linked:'Связанный (Linked)',poison_tongue:'Ядовитый язык (Poison Tongue)',skulker:'Скрытный (Skulker)'};
const magicLoreNames={battle_magic:'Боевая магия (Battle Magic)',elementalism:'Стихийная магия (Elementalism)',illusion:'Иллюзии (Illusion)',necromancy:'Некромантия (Necromancy)'};
const talentChoiceFields={deity:{key:'deity',label:'Божество (Deity)',choices:deityNames},familiar_effect:{key:'effect',label:'Эффект фамильяра (Familiar Effect)',choices:familiarEffectNames},hated_group:{key:'group_id',label:'Группа ненависти (Hatred Group)'},oath:{key:'oath_id',label:'Клятва (Oath)'},secret_bloodline:{key:'bloodline_id',label:'Родословная (Bloodline)'},magic_lore:{key:'lore_id',label:'Знание магии (Magic Lore)',choices:{none:'Выберите Знание магии (Magic Lore)',...magicLoreNames}}};
function talentHint(id){
 const metadata=talentMetadata[id];if(!metadata)return 'Неизвестный талант (Talent).';
 const requirements=Object.entries(metadata.characteristics).map(([key,value])=>(characteristicFullNames[key]||key)+' ≥'+value);
 if(metadata.origins.length)requirements.push(metadata.origins.map(value=>talentOriginNames[value]).join(' / '));
 if(metadata.excluded_origins.length)requirements.push('кроме '+metadata.excluded_origins.map(value=>talentOriginNames[value]).join(', '));
 requirements.push(...metadata.talents.map(talentLabel),...metadata.equipment.map(value=>talentEquipmentNames[value]),...metadata.lores.map(value=>({anatomy:'Анатомия (Anatomy Lore)',high_society:'Высшее общество (High Society Lore)',any_magic_lore:'Магическое знание (Magic Lore)'})[value]));
 if(metadata.status)requirements.push(talentStatusNames[metadata.status]+'+');
 if(metadata.creation_only)requirements.push('только создание (Character Creation)');
 return 'Player’s Guide1.4, '+metadata.page+' · базовая цена '+metadata.xp+' XP'+(requirements.length?' · '+requirements.join(', '):'')+'. '+(id==='lucky'?'Первая трата Судьбы (Fate) за сессию бесплатна для PC. Проверки в азартных играх Блистательные (Glorious), если боец не Истощён (Drained).':id==='wizard'?'Уровень мага (Wizard Level) равен числу приобретений.':pcCombatTalentHints[id]||(id==='magic_resistance'?'Сила (Potency) затрагивающего заклинания уменьшается на1; при0 эффекта нет.':'Эффект пока не подключён к расчёту.'));
}
pcCombatTalentHints.interceptor='Ловкость (Ag) 5+. Раз за раунд после настоящего Отступления (Give Ground) врага в свою зону или из неё: перемещение в Close и немедленная Melee-атака готовым оружием. Недоступно при Пошатывании (Staggered) или близком враге; движение и последствия сохраняются.';
pcCombatTalentHints.iron_gut='Пища и вода не вызывают нового заболевания. Проверки сопротивления проглоченному яду, включая алкоголь, получают Превосходный (Glorious), кроме Истощён (Drained). Существующие болезни и переданные симптомы не лечатся; конкретные воздействия задаёт GM.';
pcCombatTalentHints.keen_eyed='Инициатива (I) 4+. Без Ослеплён (Blinded) разрешены исключительные зрительные проверки Внимательности (Awareness) и чтение губ знакомого языка. Правдивые сведения, языки и условия наблюдения задаются в perception; бонус к кубам не добавляется.';
pcCombatTalentHints.resolute='Разум (Re) 4+. Отступление (Give Ground) может закончиться на короткой дистанции (Short) в той же зоне. При входе во вражескую зону состояние Сломлен (Broken) возникает, только если боец оказался на близкой дистанции (Close) от врага.';
pcCombatTalentHints.unbreakable='Требуется Стойкий (Resolute). Иммунитет к состоянию Сломлен (Broken).';
pcCombatTalentHints.valour_of_ages='Происхождение Высший эльф (High Elf). Союзник в той же зоне защищает от Сломлен (Broken) при входе туда через Отступление (Give Ground) и разрешает Восстановление (Recover) при наличии врагов.';
pcCombatTalentHints.quick_throw='После метательной атаки (Throwing) в Натиске (Charge) разрешает второе действие — атаку ближнего боя (Melee) доступным оружием.';
pcCombatTalentHints.riposte='Раз за раунд после успешного противостояния Защитой (Defence) атаке ближнего боя (Melee) атакующий выбирает Отступление (Give Ground), падение (Prone) или рану (Wound).';
pcCombatTalentHints.stand_and_shoot='При Натиске (Charge) врага, по которому боец Прицелился (Aim) на прошлом ходу, разрешает выстрел (Shooting) с бонусом Прицеливания в доступной точке маршрута.';
pcCombatTalentHints.lightning_reflexes='Первый ход раньше противников без таланта, включая Засаду (Ambush). Позволяет противостоять атаке Атлетикой (Athletics), даже если боец застигнут врасплох.';
pcCombatTalentHints.night_dweller='Видит в темноте до дальней дистанции (Long). Если боец ясно видит врага, который не видит его, атака в темноте получает +1d, а рана (Wound) или вынужденное Отступление (Give Ground) вызывает Сломлен (Broken).';
pcCombatTalentHints.snake_charmer='Позволяет противостоять отвлечённому вами существу тем же навыком (Skill). Против подтверждённого зверя или чудовища эта проверка Блистательная (Glorious).';
pcCombatTalentHints.taunter='Атака отвлечённого вами врага по другой цели становится Мрачной (Grim).';
pcCombatTalentHints.vanguard='Даёт один дополнительный переход в соседнюю зону при действиях Двигаться тихо (Move Quietly) и Двигаться осторожно (Move Carefully).';
pcCombatTalentHints.steer_clear='Успешное управление в Манёвре (Manoeuvre) снимает Пошатывание (Staggered) у одного участника в седле или на борту.';
pcCombatTalentHints.longbeard='Даёт +1d к проверкам снятия состояний (Conditions) с себя или союзника. У NPC-дварфов действуют особые общественные ожидания.';
pcCombatTalentHints.vouch_for_them='После представления союзника NPC судит о нём по вашему общественному положению (Status). Подтверждённая потеря репутации отражается на обоих.';
pcCombatTalentHints.quick_change='Подтверждённая минута, Набор для ухода (Grooming Kit) и успешная Ловкость рук (Dex) позволяют временно выдать себя за человека другого общественного положения (Status).';
pcCombatTalentHints.secret_bloodline='После подтверждённого раскрытия родословной NPC оценивает поведение по ожиданиям, связанным с предком.';
pcCombatTalentHints.polymath='Позволяет обменять все бонусные кубики от двух и более применимых Знаний (Lores) на Блистательную (Glorious) проверку.';
pcCombatTalentHints.thirst_for_knowledge='Сохраняет кубики Знаний (Lores) при Истощении (Drained). При проверке на Сведения (Insight) игнорирует Истощение и Отвлечение (Distracted). Открытие Зацепки (Clue) снимает устранимые причины этих состояний.';
pcCombatTalentHints.accelerated_recovery='При передышке (Catch Your Breath) исцеляет одну рану Ночного отдыха (A Night’s Respite). Повторное применение доступно после периода между приключениями (Downtime).';
pcCombatTalentHints.resistance_to_corruption='Даёт Блистательную (Glorious) проверку Силы воли (Willpower) в конце дня после заявленного воздействия Хаоса (Exposure to Chaos).';
pcCombatTalentHints.spiteseer='Замечает духов (Spites) на Средней дистанции (Medium). При иллюзии нужна Бдительность (Awareness), а для помощи — Убеждение (Persuade) и плата.';
pcCombatTalentHints.touched_by_the_winds='Даёт восприятие магии, Малые импровизированные заклинания (Petty Improvised Spells) и +2d на Изучение знания (Study Lore) выбранного Знания магии (Magic Lore). Каждый последующий платный уровень Мага (Wizard) дешевле на 1 XP.';
pcCombatTalentHints.short_size='Только при создании персонажа (Character Creation). Меняет ничьи в проверках Ловкости (Ag) и Силы (S). Позволяет использовать подтверждённые узкие проходы и укрываться от более крупного врага. Двуручное оружие ближнего боя (2H Melee) даёт Обременение (Burdened).';
pcCombatTalentHints.hatred='Группа Ненависти (Hatred) задаётся при приобретении; фактическая принадлежность участников — в groups. +1d к Ближнему бою (Melee) против этой группы; видимый враг вызывает Отвлечён (Distracted).';
pcCombatTalentHints.hold_the_line='Обаяние (Fel) 4+. После обычных преимуществ Восстановления (Recover) проверяет Лидерство (Leadership): каждый успех снимает Пошатывание (Staggered) с другого слышащего союзника в Средней (Medium) дальности.';
pcCombatTalentHints.intense_scrutiny='Инициатива (I) 4+. Открывает особые вопросы Изучения (Scrutinise). Конкретные возможности, способ и правдивые ответы GM задаются в scrutiny; действие использует Внимательность (Awareness) либо Обаяние (Charm).';
pcCombatTalentHints.exceptional_hearing='Инициатива (I) 4+. Пока слух доступен, Ослеплён (Blinded) не штрафует атаки Ближнего боя (Melee) и противостояние атакам. Помощь (Help), прицеливание (Aim) и другие штрафы сохраняются. Тихие звуки задаются через perception с видом faint_sound. Бдительность (Awareness) использует обычный пул. Оглохший (Deafened) этим не пользуется.';
pcCombatTalentHints.feigned_flight='После успешного противостояния атаке позволяет настоящее Отступление (Give Ground), максимум раз за раунд. Автоматика отступает, когда это уменьшает число близких противников без выхода в зону другого врага; препятствия, раны и Порог портала (Portal’s Threshold) сохраняют действие.';
pcCombatTalentHints.fight_as_one='Верховая атака разрешает отдельную атаку другим оружием маунта по другой цели. Третье действие возможно только совместно с действительным разрешением Короны рогов (Crown of Antlers) Большого оленя (Great Stag).';
pcCombatTalentHints.frightening='Настоящее отступление врага от атаки Ближнего боя (Melee) или Мощи (Brawn) накладывает Сломлен (Broken). Не действует на Устрашающее (Fearsome) существо и не делает владельца таким существом.';
const heldLocations={carried:'Убрано / за спиной',left_hand:'В левой руке',right_hand:'В правой руке',both_hands:'В обеих руках'};
const twoHandedInventoryWeapons=new Set(['pickaxe','flail','billhook','halberd','glaive','greataxe','greatsword','greathammer','shortbow','warbow','longbow','crossbow','repeater_crossbow','handgun','repeater_handgun','blunderbuss','hochland_long_rifle','weighted_net','dragon_bow','duellist_blades','grotarggs_hammer','headsmans_axe','unwavering_spear']);
function actionButton(kind,title,iconOnly=false){
 const button=node('button',undefined,kind==='add'?'action-add':'action-remove');button.type='button';button.title=title;button.setAttribute('aria-label',title);
 if(kind==='add'){button.textContent='Добавить';return button;}
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg'),path=document.createElementNS('http://www.w3.org/2000/svg','path');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');svg.setAttribute('focusable','false');
 path.setAttribute('d','M6 6l12 12M6 18 18 6');svg.append(path);button.append(svg);if(!iconOnly)button.append(node('span',title));return button;
}
function inventoryId(member,prefix){const ids=new Set([...(member.equipment?.weapons||[]),...(member.equipment?.armour||[]),...(member.equipment?.tools||[]),...(member.consumables||[])].map(i=>i.id));let n=1;while(ids.has(prefix+':'+n))n++;return prefix+':'+n;}
function syncPlayerArmourFacts(member){const body=(member.equipment?.armour||[]).filter(item=>item.location==='worn'&&bodyArmourIds.includes(item.kind));if(!body.some(item=>item.id===member.equipment.armour_benefit_id))delete member.equipment.armour_benefit_id;if(!body.some(item=>item.kind==='armour_of_agilulf'))delete member.agilulf_code_confirmed;}
function inventoryRemove(row,path,index,title){const remove=actionButton('remove','Удалить '+title,true);remove.classList.add('inventory-remove');remove.dataset.action='remove-item';remove.dataset.path=[...path,index].join('/');remove.onclick=()=>{const values=get(read(),path).filter((_,i)=>i!==index);if(path.at(-1)==='weapons'){const member=read().party[path[1]];member.equipment.weapons=values;syncPlayerRangedPreparation(member);editRequest(['party',path[1]],member);}else if(path.at(-1)==='armour'){const member=read().party[path[1]];member.equipment.armour=values;syncPlayerArmourFacts(member);editRequest(['party',path[1]],member);}else editRequest(path,values);};row.append(remove);}
function inventoryAdd(parent,title,path,make){const button=actionButton('add',title);button.classList.add('inventory-add');button.dataset.action='add-'+path.at(-1);button.onclick=()=>{const data=read(),member=data.party[path[1]];editRequest(path,[...(get(data,path)||[]),make(member)]);};parent.append(button);}
function renderInventory(parent,member,index){
 const gear=member.equipment||{};
 inputField(parent,'Ездовое животное (Mount)',['party',index,'mount'],member.mount||'none',pcCombatMountNames,value=>{const current=read().party[index];current.mount=value==='none'?null:value;if(!mountRiderKinds[value]?.includes(current.rider_kind))delete current.rider_kind;editRequest(['party',index],current);});
 if(mountRiderKinds[member.mount])inputField(parent,'Происхождение всадника (Rider)',['party',index,'rider_kind'],member.rider_kind||'none',riderKindNames,value=>editRequest(['party',index,'rider_kind'],value==='none'?null:value));
 parent.append(node('h4','Оружие (Weapons)'));
 parent.append(node('p','Каждая строка — отдельный предмет. Первое оружие в руках — основное на начало боя; остальные предметы сохраняют своё положение.','visual-note'));
 for(const [i,item] of (gear.weapons||[]).entries()){
  const row=node('div',undefined,'inventory-row'),path=['party',index,'equipment','weapons',i];
  inputField(row,'Оружие '+(i+1),[...path,'weapon'],item.weapon,playerWeaponNames,value=>setPlayerWeapon(index,i,'weapon',value));
  inputField(row,'На начало боя',[...path,'location'],item.location,heldLocations,value=>setPlayerWeapon(index,i,'location',value));
  if(pcExactingWeapons.has(item.weapon)){row.classList.add('has-charge');const loaded=inputField(row,'Заряжено (Loaded)',[...path,'initially_loaded'],item.initially_loaded===true,null,value=>setPlayerWeapon(index,i,'initially_loaded',value));loaded.title='Начальный заряд именно этого предмета. Незаряженное оружие требует Перезарядки (Reload).';}
  if(pcFiniteThrowingWeapons.has(item.weapon)){row.classList.add('has-quantity');const quantity=inputField(row,'Количество',[...path,'quantity'],item.quantity??1,null,value=>setPlayerWeapon(index,i,'quantity',integer(value)));quantity.min='1';quantity.title='Конечное число отдельных метательных предметов (Throwing Weapons). Каждый экземпляр сохраняет собственное положение.';}
  if(item.weapon==='scarab_knife'){row.classList.add('has-charge');const charges=inputField(row,'Начальные заряды (Charges)',[...path,'initial_charges'],item.initial_charges??0,null,value=>setPlayerWeapon(index,i,'initial_charges',integer(value)));charges.min='0';charges.title='Фактический запас этого Ножа скарабея (Scarab Knife) на начало боя. Не пополняется при смене оружия.';}
  inventoryRemove(row,['party',index,'equipment','weapons'],i,'оружие '+(i+1));parent.append(row);
  if(item.weapon==='ogre_pistol')inputField(parent,'GM подтвердил пригодность Огрского пистолета (Ogre Pistol)',['party',index,'equipment','weapons',i,'gm_fit_confirmed'],item.gm_fit_confirmed===true,null,value=>setPlayerWeapon(index,i,'gm_fit_confirmed',value?true:null));
 }
 inventoryAdd(parent,'Добавить оружие',['party',index,'equipment','weapons'],m=>({id:inventoryId(m,'weapon'),weapon:'sword',location:'carried'}));
 parent.append(node('h4','Инструменты (Trade Tools)'));
 for(const [i,item] of (gear.tools||[]).entries()){
  const row=node('div',undefined,'inventory-row tool-row'),path=['party',index,'equipment','tools',i];
  inputField(row,'Инструмент '+(i+1),[...path,'kind'],item.kind,{musicians_gear:'Инструменты музыканта (Musician’s Gear)',physickers_kit:'Набор лекаря (Physicker’s Kit)',grooming_kit:'Набор для ухода (Grooming Kit)'});
  inputField(row,'Рук',[...path,'hands_required'],String(item.hands_required),{'1':'1','2':'2'},value=>editRequest([...path,'hands_required'],integer(value)));
  const locations=Object.fromEntries(Object.entries(heldLocations).filter(([key])=>key==='carried'||(item.hands_required===2?key==='both_hands':key!=='both_hands')));
  inputField(row,'На начало боя',[...path,'location'],item.location,locations);
  inventoryRemove(row,['party',index,'equipment','tools'],i,'инструмент '+(i+1));parent.append(row);
  const name=node('div',undefined,'tool-name');inputField(name,'Название инструмента (необязательно)',[...path,'instrument_name'],item.instrument_name??'',null,value=>editRequest([...path,'instrument_name'],value===''?undefined:value));parent.append(name);
 }
 inventoryAdd(parent,'Добавить инструмент',['party',index,'equipment','tools'],m=>({id:inventoryId(m,'tool'),kind:'musicians_gear',hands_required:1,location:'carried'}));
 if(playerMusicRelevant(member)){
  const known=(member.talent_facts?.lores||[]).some(lore=>lore.id==='music'&&lore.magic===false);
  inputField(parent,'Знание музыки (Music Lore)',['party',index,'talent_facts','lores','music'],known,null,value=>editPlayerTalentFacts(index,facts=>{const lores=(facts.lores||[]).filter(lore=>lore.id!=='music');facts.lores=value?[...lores,{id:'music',magic:false}]:lores;if(!facts.lores.length)delete facts.lores;}));
  parent.append(node('p','Для игры нужны настоящее удерживаемое снаряжение музыканта (Musician’s Gear), пригодные руки и Знание музыки (Music Lore). Обаяние (Fel) и Лидерство (Leadership) редактируются в общих характеристиках и навыках.','visual-note'));
 }
 renderMedicalPreparation(parent,['party',index,'medical'],member.medical,next=>editRequest(['party',index,'medical'],next));
 parent.append(node('h4','Броня (Armour) и защитное снаряжение'));
 for(const [i,item] of (gear.armour||[]).entries()){
  const row=node('div',undefined,'inventory-row'),path=['party',index,'equipment','armour',i];
  inputField(row,'Предмет '+(i+1),[...path,'kind'],item.kind,armourNames,value=>{
   const current=read().party[index];current.equipment.armour[i]={...current.equipment.armour[i],kind:value,location:shieldArmourIds.has(value)?'carried':'worn'};syncPlayerArmourFacts(current);editRequest(['party',index],current);
  });
  const locations=shieldArmourIds.has(item.kind)?{carried:'Убрано',left_hand:'В левой руке',right_hand:'В правой руке'}:{worn:item.kind==='barding'?'На маунте':'Надето',carried:'Убрано'};
  inputField(row,'На начало боя',[...path,'location'],item.location,locations,value=>{const current=read().party[index];current.equipment.armour[i].location=value;syncPlayerArmourFacts(current);editRequest(['party',index],current);});
  inventoryRemove(row,['party',index,'equipment','armour'],i,'защитный предмет '+(i+1));parent.append(row);
 }
 inventoryAdd(parent,'Добавить защиту',['party',index,'equipment','armour'],m=>({id:inventoryId(m,'armour'),kind:'light_armour',location:'worn'}));
 const wornBody=(gear.armour||[]).filter(item=>item.location==='worn'&&bodyArmourIds.includes(item.kind));
 if(wornBody.length>1){
  const sources=Object.fromEntries([['none','Выберите источник преимуществ'],...wornBody.map(item=>[item.id,armourNames[item.kind]+' · '+item.id])]);
  inputField(parent,'Преимущества комплекта (Armour Benefits)',['party',index,'equipment','armour_benefit_id'],gear.armour_benefit_id||'none',sources,value=>{const current=read().party[index];if(value==='none')delete current.equipment.armour_benefit_id;else current.equipment.armour_benefit_id=value;editRequest(['party',index],current);});
  parent.append(node('p','При сочетании обычной и магической брони действуют преимущества выбранного комплекта; штрафы обоих сохраняются.','visual-note'));
 }
 const wearingAgilulf=wornBody.some(item=>item.kind==='armour_of_agilulf');
 if(wearingAgilulf)inputField(parent,'GM подтвердил применимость рыцарского кодекса (Code Chivalric)',['party',index,'agilulf_code_confirmed'],member.agilulf_code_confirmed===true,null,value=>editRequest(['party',index,'agilulf_code_confirmed'],value?true:null));
 parent.append(node('p','Щит (Shield) занимает руку. Обычный шлем (Helmet) не добавляет отдельного бонуса поверх комплекта брони (Armour).','visual-note'));
 renderTalisman(parent,['party',index,'equipment','talisman'],gear.talisman);
 renderEnchantedDrinks(parent,['party',index,'equipment','enchanted_items'],gear.enchanted_items);
 parent.append(node('h4','Расходники'));
 for(const [i,item] of (member.consumables||[]).entries()){
  const box=node('div',undefined,'consumable-item');box.dataset.itemId=item.id;box.setAttribute('role','group');box.setAttribute('aria-label',(consumableNames[item.kind]||item.kind)+' · '+(i+1));
  const row=node('div',undefined,'inventory-row consumable'),path=['party',index,'consumables',i];
  inputField(row,'Предмет',[...path,'kind'],item.kind,consumableNames,value=>editRequest(path,{...get(read(),path),kind:value,characteristic:value==='enhancement_potion'?'strength':null}));
  const count=inputField(row,'Количество',[...path,'quantity'],item.quantity);count.min='1';
  inventoryRemove(row,['party',index,'consumables'],i,'расходник '+(i+1));
  box.append(row);
  if(item.kind==='enhancement_potion'){
   const details=node('div',undefined,'consumable-details');inputField(details,'Характеристика (Characteristic)',[...path,'characteristic'],item.characteristic,enhancementNames);
   details.append(node('p','+1 до заката','visual-note'));box.append(details);
  }else if(item.kind==='healing_potion'){
   const summary=node('p','Лечит одну рану (Wound).','visual-note consumable-summary');summary.title='Лечит одну рану (Wound) и связанные с ней последствия.';box.append(summary);
  }
  parent.append(box);
 }
 inventoryAdd(parent,'Добавить расходник',['party',index,'consumables'],m=>({id:inventoryId(m,'consumable'),kind:'healing_potion',quantity:1,characteristic:null}));
 const warnings=[],active=(gear.weapons||[]).filter(w=>w.location!=='carried');
 if(!active.length)parent.append(node('p','На начало боя — безоружный бой (Unarmed): проверка Грубой силы (Brawn), без предмета и обязательного использования рук.','visual-note'));
 if(playerBrawnRequired(member)&&!Number.isSafeInteger(member.skills?.brawn))warnings.push('Для безоружного боя (Unarmed), кастетов (Knuckledusters) и Молота Гротаргга (Grotargg’s Hammer) укажите Грубую силу (Brawn).');
 if((gear.armour||[]).some(a=>a.kind==='barding'&&a.location==='worn')&&
    !['horse','bretonnian_warhorse','elven_steed','skeletal_steed','demigryph','pegasus'].includes(member.mount))
   warnings.push('Конская броня (Barding) требует лошадь (Horse), демигрифа (Demigryph) или пегаса (Pegasus).');
 if(wornBody.length>1&&!wornBody.some(item=>item.id===gear.armour_benefit_id))warnings.push('Выберите комплект, дающий преимущества брони (Armour Benefits).');
 if(wearingAgilulf&&member.agilulf_code_confirmed!==true)warnings.push('Для Доспеха Агилульфа (Armour of Agilulf) требуется подтверждение GM о рыцарском кодексе.');
 if(mountRiderKinds[member.mount]&&!mountRiderKinds[member.mount].includes(member.rider_kind))warnings.push('Происхождение всадника должно соответствовать требованиям маунта (Mount).');
 if((member.consumables||[]).some(item=>item.kind==='enhancement_potion'&&!member.characteristics?.[item.characteristic]))warnings.push('Укажите исходную характеристику (Characteristic) для Зелья усиления (Enhancement Potion).');
 if(warnings.length)parent.append(node('p',warnings.join(' ')+' Инвентарь можно редактировать и сохранять; неподдержанные возможности блокируют расчёт.','inventory-warning'));
}
function syncPlayerRangedPreparation(member){
 const requirements=playerRangedRequirements(member);if(!requirements){delete member.ranged;return;}
 const current=member.ranged&&typeof member.ranged==='object'&&!Array.isArray(member.ranged)?member.ranged:{};
 member.ranged={ammunition_supply_confirmed:current.ammunition_supply_confirmed??false,has_blackpowder_lore:requirements.firearm?(current.has_blackpowder_lore??false):null,has_blackpowder_kit:requirements.firearm?(current.has_blackpowder_kit??false):null};
}
function setPlayerWeapon(index,itemIndex,key,value){const member=read().party[index],item=member.equipment.weapons[itemIndex];item[key]=value;if(key==='weapon'){if(pcExactingWeapons.has(value)){if(typeof item.initially_loaded!=='boolean')item.initially_loaded=true;}else delete item.initially_loaded;if(!pcFiniteThrowingWeapons.has(value))delete item.quantity;if(value==='scarab_knife')item.initial_charges=item.initial_charges??0;else delete item.initial_charges;if(value!=='ogre_pistol')delete item.gm_fit_confirmed;}syncPlayerRangedPreparation(member);editRequest(['party',index],member);}
function renderPlayerRangedPreparation(parent,member,index){
 const requirements=playerRangedRequirements(member);if(!requirements)return;
 parent.append(node('h4','Подготовка к стрельбе (Ranged Preparation)'));
 const prep=member.ranged||{},grid=node('div',undefined,'visual-fields'),path=['party',index,'ranged'];
 for(const [key,title] of [['ammunition_supply_confirmed','Боезапас подготовлен (Ammunition)'],...(requirements.firearm?[['has_blackpowder_lore','Знание пороха (Lore: Blackpowder)'],['has_blackpowder_kit','Пороховой набор (Blackpowder Kit)']]:[])]){
  const input=inputField(grid,title,[...path,key],prep[key]===true,null,value=>{const current=read().party[index];syncPlayerRangedPreparation(current);current.ranged[key]=value;editRequest(['party',index],current);});input.title='Факт персонажа или подготовки сцены. Не добавляет бонусный куб.';
 }
 parent.append(grid);parent.append(node('p',requirements.exacting?'Перезарядка (Reload) использует Инициативу (I) и Ловкость рук (Dexterity). Начальный заряд задаётся отдельно у каждого предмета.':'Выстрел включает подготовку снаряда. Инициатива (I) и Внимательность (Awareness) нужны для Прицеливания (Aim).','visual-note'));
 if(!member.ranged || !prep.ammunition_supply_confirmed || (requirements.firearm&&(!prep.has_blackpowder_lore||!prep.has_blackpowder_kit)))parent.append(node('p','Для расчёта подтвердите боезапас и необходимые Lore/Kit для всего стрелкового снаряжения; неполный черновик можно сохранить.','inventory-warning'));
 if(requirements.weapons.some(item=>pcExactingWeapons.has(item.weapon)&&typeof item.initially_loaded!=='boolean'))parent.append(node('p','Укажите начальный заряд (Loaded) каждого оружия с Перезарядкой (Reload).','inventory-warning'));
}
function newTalentAcquisition(id,previous=null,purchase=0){
 const metadata=talentMetadata[id],field=talentChoiceFields[metadata.selection];
 return {phase:previous?.phase||'creation',funding:'xp',choice:field&&(purchase===0||metadata.progression==='familiar_effects')?{[field.key]:''}:null,devotion_confirmed:null};
}
function resizeTalentAcquisitions(member,talent,count){
 const metadata=talentMetadata[talent.id],maximum=metadata.progression==='familiar_effects'?9:metadata.maximum;
 if(!Number.isSafeInteger(count)||count<1||maximum!==null&&count>maximum)throw Error('Проверьте число приобретений таланта (Talent Purchases).');
 const values=talent.acquisitions.slice(0,count);
 while(values.length<count)values.push(newTalentAcquisition(talent.id,values.at(-1),values.length));
 talent.acquisitions=values;
 if(talent.id==='wizard'&&member.magic)member.magic.wizard_level=count;
}
function setPlayerTalentCount(index,id,count){const member=read().party[index],talent=member.talents.find(value=>value.id===id);if(!talent)throw Error('Талант (Talent) не выбран.');resizeTalentAcquisitions(member,talent,integer(count));editRequest(['party',index],member);}
function setPlayerTalentAcquisition(index,talentIndex,purchase,key,value){
 const member=read().party[index],talent=member.talents[talentIndex],acquisition=talent.acquisitions[purchase];
 talent.acquisitions[purchase]={...acquisition,[key]:value};syncPlayerOathContext(member);editRequest(['party',index],member);
}
function renderTalentAcquisitions(parent,member,index,talent,talentIndex){
 const metadata=talentMetadata[talent.id],details=node('details',undefined,'talent-source');details.dataset.talentId=talent.id;
 rememberTalentDetails(details,member.actor_id+':talent:'+talent.id);
 const field=talentChoiceFields[metadata.selection],missingChoice=field&&talent.acquisitions.some((value,i)=>(i===0||metadata.progression==='familiar_effects')&&!String(value.choice?.[field.key]||'').trim());
 details.append(node('summary',talentLabel(talent.id)+' · приобретений: '+talent.acquisitions.length+(missingChoice?' · требуется выбор':'')));
 if(metadata.progression!=='single'){
  const count=inputField(details,'Приобретения (Purchases)',['party',index,'talents',talentIndex,'purchase_count'],talent.acquisitions.length,null,value=>setPlayerTalentCount(index,talent.id,value));count.min='1';if(metadata.maximum!==null)count.max=String(metadata.maximum);if(metadata.progression==='familiar_effects')count.max='9';count.dataset.role='talent-purchases';count.dataset.talentId=talent.id;
 }
 for(const [purchase,acquisition] of talent.acquisitions.entries()){
  const row=node('div',undefined,'talent-acquisition'),fields=node('div',undefined,'visual-fields talent-source-grid'),path=['party',index,'talents',talentIndex,'acquisitions',purchase];
  if(talent.acquisitions.length>1)row.append(node('p','Приобретение '+(purchase+1),'visual-note'));
  const phases=metadata.creation_only?{creation:'Создание (Character Creation)'}:{creation:'Создание (Character Creation)',advancement:'Развитие (Advancement)'};
  inputField(fields,'Когда получен',[...path,'phase'],acquisition.phase,phases,value=>setPlayerTalentAcquisition(index,talentIndex,purchase,'phase',value));
  inputField(fields,'Оплата',[...path,'funding'],acquisition.funding,{xp:'За опыт (XP)',free:'Бесплатно (Free)'},value=>setPlayerTalentAcquisition(index,talentIndex,purchase,'funding',value));
  const choiceField=talentChoiceFields[metadata.selection],requiresChoice=choiceField&&(purchase===0||metadata.progression==='familiar_effects');
  if(requiresChoice){
   let choices=choiceField.choices;
   if(metadata.progression==='familiar_effects'){const others=new Set(talent.acquisitions.filter((_,i)=>i!==purchase).map(value=>value.choice?.effect));choices=Object.fromEntries(Object.entries(familiarEffectNames).filter(([id])=>id==='none'||id===acquisition.choice?.effect||!others.has(id)));}
   const value=acquisition.choice?.[choiceField.key]||'',input=inputField(fields,choiceField.label,[...path,'choice',choiceField.key],choices?(value||'none'):value,choices||null,value=>setPlayerTalentAcquisition(index,talentIndex,purchase,'choice',{[choiceField.key]:value==='none'?'':value}));input.parentElement.classList.add('talent-choice');
   if(!value)row.append(node('p','Укажите обязательный выбор таланта (Talent Choice). Пока это неполный черновик.','inventory-warning'));
  }
  if(talent.id==='faith'&&acquisition.phase==='advancement')inputField(fields,'Испытание преданности (Trial of Devotion) подтверждено',[...path,'devotion_confirmed'],acquisition.devotion_confirmed===true,null,value=>setPlayerTalentAcquisition(index,talentIndex,purchase,'devotion_confirmed',value));
  row.prepend(fields);
  if(acquisition.funding==='free'&&acquisition.phase!=='creation')row.append(node('p','Бесплатное получение (Free) допустимо только при создании персонажа (Character Creation).','inventory-warning'));
  const free=acquisition.phase==='creation'&&acquisition.funding==='free';
  const missing=Object.entries(metadata.characteristics).filter(([key,value])=>Number(member.characteristics?.[key]??member.talent_facts?.[key]??0)<value);
  if(!free&&missing.length)row.append(node('p','Не выполнены требования (Requirements): '+missing.map(([key,value])=>(characteristicNames[key]||key)+' ≥'+value).join(', ')+'. Бесплатное получение указывается только как реальный факт создания персонажа.','inventory-warning'));
  details.append(row);
 }
 details.append(node('p',talentHint(talent.id),'visual-note'));parent.append(details);
}
function editPlayerTalentFacts(index,apply){const member=read().party[index],facts={...(member.talent_facts||{})};apply(facts);if(Object.keys(facts).length)member.talent_facts=facts;else delete member.talent_facts;editRequest(['party',index],member);}
function renderTalentOwnerFacts(parent,member,index){
 if(!(member.talents||[]).length&&!member.talent_facts)return;
 const details=node('details',undefined,'talent-owner-facts'),facts=member.talent_facts||{},path=['party',index,'talent_facts'];details.append(node('summary','Факты требований (Talent Requirements)'));
 rememberTalentDetails(details,member.actor_id+':talent-facts');
 details.append(node('p','Дополнительные исходные факты персонажа. Базовые характеристики, известные заклинания и снаряжение сохраняются в своих разделах. Подтверждения указывайте только для действительно выполненных условий.','visual-note'));
 const grid=node('div',undefined,'visual-fields talent-source-grid');
 for(const [key,label,choices] of [['origin','Происхождение (Origin)',talentOriginNames],['status','Статус (Status)',talentStatusNames]])inputField(grid,label,[...path,key],facts[key]||'none',choices,value=>editPlayerTalentFacts(index,values=>{if(value==='none')delete values[key];else values[key]=value;}));
 for(const key of ['initiative','reason','fellowship'])if(!Object.hasOwn(member.characteristics||{},key)){const input=inputField(grid,characteristicNames[key],[...path,key],facts[key]??'',null,value=>editPlayerTalentFacts(index,values=>{if(value==='')delete values[key];else values[key]=integer(value);}));input.type='number';input.min='1';input.step='1';input.title=characteristicFullNames[key];input.setAttribute('aria-label',characteristicFullNames[key]);}
 details.append(grid,node('p','Знания (Lores)','visual-note'));
 for(const [position,lore] of (facts.lores||[]).entries()){
  const row=node('div',undefined,'talent-owner-row');
  inputField(row,'Знание (Lore)',[...path,'lores',position,'id'],lore.id,null,value=>editPlayerTalentFacts(index,values=>{values.lores=values.lores.map((item,i)=>i===position?{...item,id:value}:item);}));
  const check=inputField(row,'Магическое (Magic Lore)',[...path,'lores',position,'magic'],lore.magic===true,null,value=>editPlayerTalentFacts(index,values=>{values.lores=values.lores.map((item,i)=>i===position?{...item,magic:value}:item);}));check.parentElement.classList.add('toggle-field');
  const remove=actionButton('remove','Удалить знание (Lore)',true);remove.onclick=()=>editPlayerTalentFacts(index,values=>{values.lores=values.lores.filter((_,i)=>i!==position);if(!values.lores.length)delete values.lores;});row.append(remove);details.append(row);
 }
 const add=actionButton('add','Добавить знание (Lore)');add.onclick=()=>editPlayerTalentFacts(index,values=>{values.lores=[...(values.lores||[]),{id:'',magic:false}];});details.append(add);
 const confirmations=node('div',undefined,'visual-fields talent-source-grid');
 for(const [id,label] of Object.entries(talentEquipmentNames)){if(id==='musicians_gear'&&!(member.talents||[]).some(talent=>talent.id==='battlefield_musician'&&talent.acquisitions.some(acquisition=>acquisition.funding==='xp')))continue;const input=inputField(confirmations,id==='musicians_gear'?'Инструменты при приобретении таланта (Musician’s Gear)':label,[...path,'equipment',id],(facts.equipment||[]).includes(id),null,value=>editPlayerTalentFacts(index,values=>{const items=values.equipment||[];values.equipment=value?[...items.filter(item=>item!==id),id]:items.filter(item=>item!==id);if(!values.equipment.length)delete values.equipment;}));input.parentElement.classList.add('toggle-field');}
 for(const [key,label] of [['grail_quest_completed','Поиск Грааля (Grail Quest) завершён'],['can_cast_spells','Иное сотворение заклинаний (Spellcasting) подтверждено']]){const input=inputField(confirmations,label,[...path,key],facts[key]===true,null,value=>editPlayerTalentFacts(index,values=>{values[key]=value;}));input.parentElement.classList.add('toggle-field');}
 details.append(confirmations);parent.append(details);
}
function renderTalentTags(parent,member,index){
 parent.append(node('h4','Таланты (Talents)'));const tags=node('div',undefined,'talent-tags');
 if((member.talents||[]).some(entry=>!entry||typeof entry!=='object'||Array.isArray(entry)||!Object.hasOwn(talentMetadata,entry.id)||!Array.isArray(entry.acquisitions))){parent.append(node('p','Проверьте объекты приобретённых талантов (Talents) в JSON: нужны известный талант и список приобретений.','inventory-warning'));return;}
 for(const [i,talent] of (member.talents||[]).entries()){
  const supported=supportedPlayerTalents.includes(talent.id),tag=node('span',talentLabel(talent.id),'talent-tag'+(supported?'':' pending'));attachTagTooltip(tag,talentHint(talent.id));
  const remove=actionButton('remove','Удалить талант '+talentLabel(talent.id),true);remove.onclick=()=>setPlayerTalents(index,read().party[index].talents.filter((_,j)=>j!==i));tag.append(remove);tags.append(tag);
 }parent.append(tags);
 const entry=node('div',undefined,'talent-entry'),picker=node('div',undefined,'talent-picker'),input=node('input');input.type='text';input.placeholder='Найдите талант в книжном каталоге…';input.setAttribute('aria-label','Добавить талант персонажу '+(index+1));input.dataset.role='talent-entry';input.dataset.member=String(index);input.autocomplete='off';
 const options=node('div',undefined,'talent-suggestions hidden');options.id='talent-options-'+index;options.setAttribute('role','listbox');options.setAttribute('aria-label','Подсказки талантов');
 input.setAttribute('role','combobox');input.setAttribute('aria-autocomplete','list');input.setAttribute('aria-controls',options.id);input.setAttribute('aria-expanded','false');let selectedIndex=-1;
 const close=()=>{options.classList.add('hidden');input.setAttribute('aria-expanded','false');input.removeAttribute('aria-activedescendant');selectedIndex=-1;};
 const commit=id=>{
  if(!Object.hasOwn(talentMetadata,id)){message('Выберите талант (Talent) из книжного каталога.','error');return;}
  const values=read().party[index].talents||[];if(values.some(value=>value.id===id)){message('Этот талант уже добавлен.','error');close();return;}
  if(talentMetadata[id].selection)expandedTalentDetails.add(read().party[index].actor_id+':talent:'+id);
  close();setPlayerTalents(index,[...values,{id,acquisitions:[newTalentAcquisition(id)]}]);document.querySelector('[data-role="talent-entry"][data-member="'+index+'"]').focus();
 };
 const suggest=()=>{
  options.replaceChildren();selectedIndex=-1;input.removeAttribute('aria-activedescendant');const query=input.value.trim().toLowerCase(),owned=new Set(playerTalentIds(read().party[index]));
  const ids=[...supportedPlayerTalents,...Object.keys(talentMetadata).filter(id=>!supportedPlayerTalents.includes(id))],choices=ids.filter(id=>!owned.has(id)&&[id,talentMetadata[id].name,talentLabel(id)].some(name=>name.toLowerCase().includes(query)));
  if(!choices.length){close();return;}
  for(const [i,id] of choices.entries()){
   const option=node('button',talentLabel(id),'talent-option');option.type='button';option.id=options.id+'-'+i;option.setAttribute('role','option');option.setAttribute('aria-selected','false');option.tabIndex=-1;
   option.append(node('small',talentHint(id)));option.onmousedown=event=>event.preventDefault();option.onclick=()=>commit(id);options.append(option);
  }options.classList.remove('hidden');input.setAttribute('aria-expanded','true');
 };
 input.onfocus=suggest;input.oninput=suggest;input.onblur=()=>setTimeout(()=>{if(!picker.contains(document.activeElement))close();},0);
 input.onkeydown=event=>{
  if(event.key==='Escape'){close();return;}
  if(event.key==='ArrowDown'||event.key==='ArrowUp'){
   event.preventDefault();if(options.classList.contains('hidden'))suggest();const rows=[...options.querySelectorAll('[role="option"]')];if(!rows.length)return;
   selectedIndex=event.key==='ArrowDown'?(selectedIndex+1)%rows.length:(selectedIndex<0?rows.length-1:(selectedIndex+rows.length-1)%rows.length);rows.forEach((row,i)=>row.setAttribute('aria-selected',String(i===selectedIndex)));input.setAttribute('aria-activedescendant',rows[selectedIndex].id);return;
  }
  if(event.key==='Enter'){event.preventDefault();const rows=options.querySelectorAll('[role="option"]'),selected=rows[selectedIndex]||(input.value.trim()?rows[0]:null);if(selected&&!options.classList.contains('hidden'))selected.click();}
 };picker.append(input,options);entry.append(picker);parent.append(entry);
 for(const [talentIndex,talent] of (member.talents||[]).entries())renderTalentAcquisitions(parent,member,index,talent,talentIndex);
 renderTalentOwnerFacts(parent,member,index);
 renderPlayerOathContext(parent,member,index);
 const pending=(member.talents||[]).filter(talent=>!supportedPlayerTalents.includes(talent.id));
 if(pending.length)parent.append(node('p','Эффекты ещё не подключены к расчёту: '+pending.map(talent=>talentLabel(talent.id)).join(', ')+'. Источник можно редактировать и сохранять как черновик.','inventory-warning'));
}
function setPlayerTalents(index,talents){
 const member=read().party[index],previous=playerHasTalent(member,'wizard');member.talents=talents;const wizard=talents.find(value=>value.id==='wizard');
 if(wizard){
  if(!member.magic){member.magic={origin:'human',wizard_level:wizard.acquisitions.length,lores:['elementalism'],memorised_spells:[],arcane_paraphernalia:false};const additions={};if(!Object.hasOwn(member.characteristics,'reason')){member.characteristics.reason=3;additions.reason=3;}if(!Object.hasOwn(member.skills,'willpower')){member.skills.willpower=3;additions.willpower=3;}wizardUiAdditions.set(member.actor_id,additions);}
  member.magic.wizard_level=wizard.acquisitions.length;
 }else if(previous){delete member.magic;wizardUiAdditions.delete(member.actor_id);}
 if(playerHasTalent(member,'dispeller')){if(!Object.hasOwn(member.characteristics,'reason'))member.characteristics.reason=3;if(!Object.hasOwn(member.skills,'willpower'))member.skills.willpower=3;}
 syncPlayerOathContext(member);editRequest(['party',index],member);
}
function oathContextHint(context){
 if(!context)return '';
 const yes=value=>value?'да':'нет',forbidden=(context.forbidden_attack_skills||[]).map(skill=>statFullNames[skill]||skill).join(', ')||'нет';
 return 'Исходные GM-факты сцены. '+(context.oath_id?'Обет (Oath): '+context.oath_id+'. ':'')+'Подтверждение GM: '+context.gm_confirmation_id+'. Обет соблюдён: '+yes(context.in_good_standing_confirmed)+'. Боевые проверки служат обету: '+yes(context.combat_tests_fulfil_oath_confirmed)+'. Исход Безоговорочного успеха (Unmitigated Success) подтверждён: '+yes(context.unmitigated_success_scope_confirmed)+'. Запрещённые атаки: '+forbidden+'. Бегство нарушает обет: '+yes(context.fleeing_breaks_oath)+'. Молитва перед боем (Lady Prayer): '+yes(context.lady_prayer_before_battle_confirmed)+'. Активация уже использована до боя в этой сессии (Session): '+yes(context.honour_bound_used_this_session)+'.';
}
function blankOathContext(oathId=null){return {gm_confirmation_id:'',in_good_standing_confirmed:false,oath_id:oathId,combat_tests_fulfil_oath_confirmed:false,forbidden_attack_skills:[],fleeing_breaks_oath:false,lady_prayer_before_battle_confirmed:false,honour_bound_used_this_session:false,unmitigated_success_scope_confirmed:false};}
function hasKnightlyVow(member){return playerHasTalent(member,'questing_vow')||playerHasTalent(member,'grail_vow');}
function syncPlayerOathContext(member){
 const honour=(member.talents||[]).find(talent=>talent.id==='honour_bound'),vow=hasKnightlyVow(member),lady=playerHasTalent(member,'blessings_of_the_lady')||playerHasTalent(member,'grail_vow');
 if(!honour&&!lady&&!vow){delete member.oath_context;return;}
 if(!member.oath_context)member.oath_context=blankOathContext();
 member.oath_context.oath_id=honour?.acquisitions[0]?.choice?.oath_id||null;
 if(!honour&&!vow){member.oath_context.unmitigated_success_scope_confirmed=false;member.oath_context.combat_tests_fulfil_oath_confirmed=false;member.oath_context.honour_bound_used_this_session=false;}
 if(!lady)member.oath_context.lady_prayer_before_battle_confirmed=false;
}
function renderOathContextFields(parent,context,path,change,{honour,lady}){
 const grid=node('div',undefined,'visual-fields talent-source-grid');
 inputField(grid,'Подтверждение GM',[...path,'gm_confirmation_id'],context.gm_confirmation_id||'',null,value=>change('gm_confirmation_id',value));
 for(const [key,title] of [['in_good_standing_confirmed','Обет соблюдён к началу сцены (Oath)'],...(honour?[['combat_tests_fulfil_oath_confirmed','Боевые проверки служат обету (Oath Tests)'],['unmitigated_success_scope_confirmed','GM подтвердил область Безоговорочного успеха (Unmitigated Success)'],['honour_bound_used_this_session','Активация уже использована в сессии (Session)']]:[]),...(lady?[['lady_prayer_before_battle_confirmed','Молитва действительно совершена перед боем (Lady Prayer)']]:[]),['fleeing_breaks_oath','Бегство нарушает обет (Oath)']]){
  const input=inputField(grid,title,[...path,key],context[key]===true,null,value=>change(key,value));input.parentElement.classList.add('toggle-field');
 }
 parent.append(grid);const restrictions=node('div',undefined,'visual-fields talent-source-grid');
 for(const [skill,title] of [['melee','Ближний бой (Melee)'],['brawn','Мощь (Brawn)'],['shooting','Стрельба (Shooting)'],['throwing','Метание (Throwing)']]){
  const input=inputField(restrictions,'Запрещены атаки: '+title,[...path,'forbidden_attack_skills',skill],(context.forbidden_attack_skills||[]).includes(skill),null,value=>change('forbidden_attack_skills',value?[...(context.forbidden_attack_skills||[]).filter(id=>id!==skill),skill]:(context.forbidden_attack_skills||[]).filter(id=>id!==skill)));input.parentElement.classList.add('toggle-field');
 }
 parent.append(restrictions);
 if(!String(context.gm_confirmation_id||'').trim())parent.append(node('p','Укажите источник подтверждения GM. Имя обета само по себе не определяет его исполнение или запреты.','inventory-warning'));
}
function renderPlayerOathContext(parent,member,index){
 const honour=playerHasTalent(member,'honour_bound')||hasKnightlyVow(member),lady=playerHasTalent(member,'blessings_of_the_lady')||playerHasTalent(member,'grail_vow');if(!honour&&!lady)return;
 const details=node('details',undefined,'talent-owner-facts');details.dataset.role='oath-context';details.append(node('summary','Обет и сцена (Oath)'));rememberTalentDetails(details,member.actor_id+':oath-context');
 const context=member.oath_context||blankOathContext(),path=['party',index,'oath_context'];
 renderOathContextFields(details,context,path,(key,value)=>{const current=read().party[index];syncPlayerOathContext(current);current.oath_context[key]=value;editRequest(['party',index],current);},{honour,lady});
 details.append(node('p','Подтверждаются исходные факты этой сцены. Молитву, применение таланта и расход Судьбы (Fate) выбирает симуляция.','visual-note'));parent.append(details);
}
function editGeneratedOathSource(index,change){const space=read().search_space,sources=space.allowed_oath_sources||[];change(sources[index]);editRequest(['search_space','allowed_oath_sources'],sources);}
function renderGeneratedOathSources(parent,space){
 const section=node('div');section.append(node('h4','Разрешённые обеты NPC (Oaths)'),node('p','Генератор может выбрать один из явно подтверждённых источников или NPC без обета. Требования не создаются автоматически.','visual-note'));
 for(const [index,source] of (space.allowed_oath_sources||[]).entries()){
  const details=node('details',undefined,'talent-owner-facts');rememberTalentDetails(details,'generated:oath:'+index);details.append(node('summary','Обет NPC '+(index+1)));
  const honour=(source.talents||[]).find(t=>t.id==='honour_bound'),lady=(source.talents||[]).find(t=>t.id==='blessings_of_the_lady'),grid=node('div',undefined,'visual-fields talent-source-grid');
  const vows=(source.talents||[]).filter(t=>t.id==='questing_vow'||t.id==='grail_vow'),mode=honour?(lady?'both':'honour'):(lady?'lady':'vows_only');
  inputField(grid,'Таланты (Talents)',['search_space','allowed_oath_sources',index,'talents'],mode,{...(vows.length?{vows_only:'Только рыцарские обеты (Knightly Vows)'}:{}),honour:'Связанный честью (Honour Bound)',both:'Honour Bound + Blessings of the Lady',lady:'Благословения Леди (Blessings of the Lady)'},value=>editGeneratedOathSource(index,current=>{
   const existing=new Map(current.talents.map(t=>[t.id,t]));current.talents=[...(value!=='lady'&&value!=='vows_only'?[existing.get('honour_bound')||{id:'honour_bound',acquisitions:[{phase:'advancement',funding:'xp',choice:{oath_id:''},devotion_confirmed:null}]}]:[]),...(value!=='honour'&&value!=='vows_only'?[existing.get('blessings_of_the_lady')||{id:'blessings_of_the_lady',acquisitions:[{phase:'advancement',funding:'xp',choice:null,devotion_confirmed:null}]}]:[]),...vows];
   current.context.oath_id=current.talents.find(t=>t.id==='honour_bound')?.acquisitions[0]?.choice?.oath_id||null;
   if(value==='lady'&&!vows.length){current.context.unmitigated_success_scope_confirmed=false;current.context.honour_bound_used_this_session=false;current.context.combat_tests_fulfil_oath_confirmed=false;}if(value==='honour')current.context.lady_prayer_before_battle_confirmed=false;
  }));
  if(honour)inputField(grid,'Обет (Oath)',['search_space','allowed_oath_sources',index,'oath_id'],honour.acquisitions[0]?.choice?.oath_id||'',null,value=>editGeneratedOathSource(index,current=>{current.talents.find(t=>t.id==='honour_bound').acquisitions[0].choice={oath_id:value};current.context.oath_id=value;}));
  inputField(grid,'Происхождение (Origin)',['search_space','allowed_oath_sources',index,'talent_facts','origin'],source.talent_facts?.origin||'none',talentOriginNames,value=>editGeneratedOathSource(index,current=>{current.talent_facts.origin=value==='none'?null:value;}));details.append(grid);
  for(const [talentIndex,talent] of (source.talents||[]).entries()){
   const fields=node('div',undefined,'visual-fields talent-source-grid'),acquisition=talent.acquisitions[0];fields.append(node('p',talentLabel(talent.id),'visual-note'));
   for(const [key,title,choices] of [['phase','Приобретение (Acquisition)',{creation:'Создание (Character Creation)',advancement:'Развитие (Advancement)'}],['funding','Оплата (Funding)',{xp:'За опыт (XP)',free:'Бесплатно (Free)'}]])inputField(fields,title,['search_space','allowed_oath_sources',index,'talents',talentIndex,'acquisitions',0,key],acquisition[key],choices,value=>editGeneratedOathSource(index,current=>{current.talents[talentIndex].acquisitions[0][key]=value;}));details.append(fields);
  }
  const lore=inputField(details,'Знание высшего общества (High Society Lore)',['search_space','allowed_oath_sources',index,'talent_facts','high_society'],(source.talent_facts?.lores||[]).some(l=>l.id==='high_society'&&!l.magic),null,value=>editGeneratedOathSource(index,current=>{const lores=current.talent_facts.lores||[];current.talent_facts.lores=value?[...lores.filter(l=>l.id!=='high_society'),{id:'high_society',magic:false}]:lores.filter(l=>l.id!=='high_society');}));lore.parentElement.classList.add('toggle-field');
  if(vows.length){const completed=inputField(details,'Поиск Грааля (Grail Quest) завершён',['search_space','allowed_oath_sources',index,'talent_facts','grail_quest_completed'],source.talent_facts?.grail_quest_completed===true,null,value=>editGeneratedOathSource(index,current=>{current.talent_facts.grail_quest_completed=value;}));completed.parentElement.classList.add('toggle-field');}
  renderOathContextFields(details,source.context||blankOathContext(),['search_space','allowed_oath_sources',index,'context'],(key,value)=>editGeneratedOathSource(index,current=>{current.context[key]=value;}),{honour:!!honour||!!vows.length,lady:!!lady||vows.some(t=>t.id==='grail_vow')});
  const remove=actionButton('remove','Удалить источник обета (Oath)',true);remove.onclick=()=>editRequest(['search_space','allowed_oath_sources'],(read().search_space.allowed_oath_sources||[]).filter((_,i)=>i!==index));details.append(remove);section.append(details);
 }
 const add=actionButton('add','Добавить источник обета (Oath)');add.dataset.role='add-oath-source';add.onclick=()=>editRequest(['search_space','allowed_oath_sources'],[...(read().search_space.allowed_oath_sources||[]),{talents:[{id:'honour_bound',acquisitions:[{phase:'advancement',funding:'xp',choice:{oath_id:''},devotion_confirmed:null}]}],context:blankOathContext(),talent_facts:{}}]);section.append(add);parent.append(section);
}
const formalSpellNames=Object.freeze({lightning_blast:'Удар молнии (Lightning Blast)',fire_breath:'Огненное дыхание (Fire Breath)',hammerhand:'Молотобой (Hammerhand)',fireball:'Огненный шар (Fireball)',spontaneous_combustion:'Самовозгорание (Spontaneous Combustion)',wind_blast:'Порыв ветра (Wind Blast)',oaken_shield:'Дубовый щит (Oaken Shield)',fleetfoot:'Быстроногость (Fleetfoot)',rally:'Сплочение (Rally)',curse_of_cowardly_flight:'Проклятие трусливого бегства (Curse of Cowardly Flight)',staunch:'Остановка кровотечения (Staunch)',ignite_missiles:'Поджечь боеприпасы (Ignite Missiles)',smash:'Разрушение (Smash)',pit_of_despair:'Яма отчаяния (Pit of Despair)',fiery_aegis:'Огненная эгида (Fiery Aegis)',flaming_sword:'Пылающий меч (Flaming Sword)',plague_of_rust:'Чума ржавчины (Plague of Rust)',comfort:'Комфорт (Comfort)',create_spring:'Создать источник (Create Spring)',eye_of_the_storm:'Око бури (Eye of the Storm)',summon_earth_spirit:'Призыв духа земли (Summon Earth Spirit)',glittering_robe:'Сверкающая мантия (Glittering Robe)',mind_razor:'Лезвие разума (Mind Razor)',column_of_crystal:'Кристальная преграда (Column of Crystal)',shimmering_beast:'Мерцающий зверь (Shimmering Beast)',friendly_face:'Дружеское лицо (Friendly Face)',fools_gold:'Золото дураков (Fool’s Gold)',glamour:'Очарование (Glamour)',morrs_apparition:'Видение Морра (Morr’s Apparition)',throw_voice:'Бросить голос (Throw Voice)',bilocation:'Билокация (Bilocation)',destroy_undead:'Уничтожение нежити (Destroy Undead)',vanhels_danse_macabre:'Танец Ванхеля (Vanhel’s Danse Macabre)',the_dwellers_below:'Обитатели глубин (The Dwellers Below)',face_of_death:'Лик смерти (Face of Death)',the_final_act:'Последний акт (The Final Act)',raise_the_dead:'Поднять мёртвых (Raise the Dead)',invigorating_vitae:'Живительная кровь (Invigorating Vitae)',screaming_skull:'Кричащий череп (Screaming Skull)',curse_of_years:'Проклятие лет (Curse of Years)',seance_of_the_stolen_voice:'Сеанс украденного голоса (Seance of the Stolen Voice)',spectral_steed:'Призрачный скакун (Spectral Steed)'});
const arcaneItemNames={book_of_ashur:'Книга Ашура (Book of Ashur)',crystal_ball:'Хрустальный шар (Crystal Ball)',dispel_scrolls:'Свиток рассеивания (Dispel Scroll)',staff_of_power:'Посох силы (Staff of Power)',wyrdstone:'Варп-камень (Wyrdstone)'};
function arcaneItemTags(items){
 if(!items)return [];
 const tags=[];
 for(const key of ['book_of_ashur','staff_of_power'])if(items[key])tags.push([arcaneItemNames[key],items[key]]);
 if(items.crystal_ball)tags.push([arcaneItemNames.crystal_ball,'Назначено изучений: '+(items.crystal_ball_studies?.length||0)]);
 for(const key of ['dispel_scrolls','wyrdstone'])if(items[key]?.length)tags.push([arcaneItemNames[key]+' ×'+items[key].length,'Конечные объявленные применения']);
 return tags;
}
function renderArcaneItems(parent,path,magic,toolsPath=null){
 const items=magic.arcane_items||{},itemPath=[...path,'arcane_items'];
 const box=node('details');box.open=arcaneItemTags(items).length>0;box.append(node('summary','Магические приспособления (Arcane Items)'));
 const change=(key,value)=>{const updated={...(get(read(),itemPath)||{})};if(value===null||value===false||Array.isArray(value)&&!value.length)delete updated[key];else updated[key]=value;if(key==='book_of_ashur'&&!value)delete updated.book_literacy_confirmed;if(key==='crystal_ball'&&!value)delete updated.crystal_ball_studies;editRequest(itemPath,updated);};
 inputField(box,arcaneItemNames.book_of_ashur+' — ID книги',itemPath,items.book_of_ashur||'',null,value=>change('book_of_ashur',value.trim()||null));
 if(items.book_of_ashur){
  inputField(box,'Грамотность подтверждена (Literacy)',itemPath,items.book_literacy_confirmed||false,null,value=>change('book_literacy_confirmed',value));
  if(toolsPath&&!(get(read(),toolsPath)||[]).some(tool=>tool.id===items.book_of_ashur)){
   const add=actionButton('add','Добавить физическую книгу');add.onclick=()=>editRequest(toolsPath,[...(get(read(),toolsPath)||[]),{id:items.book_of_ashur,kind:'grimoire',hands_required:1,location:'carried'}]);box.append(add);
  }
 }
 inputField(box,arcaneItemNames.staff_of_power+' — ID посоха',itemPath,items.staff_of_power||'',null,value=>change('staff_of_power',value.trim()||null));
 inputField(box,arcaneItemNames.crystal_ball,itemPath,items.crystal_ball||false,null,value=>change('crystal_ball',value));
 const lists=[['dispel_scrolls',arcaneItemNames.dispel_scrolls+' — ID проверок'],['wyrdstone',arcaneItemNames.wyrdstone+' — порции (test_id, successes)']];
 if(items.crystal_ball)lists.push(['crystal_ball_studies','Изучения шара (round_number, attack_id, body)']);
 for(const [key,title] of lists){const label=node('label',title),editor=node('textarea');editor.rows=2;editor.value=pretty(items[key]||[]);editor.setAttribute('aria-label',title);editor.onchange=()=>{try{const rows=JSON.parse(editor.value);if(!Array.isArray(rows))throw Error('Требуется JSON-массив.');change(key,rows);}catch(error){message(error.message,'error');}};label.append(editor);box.append(label);}
 parent.append(box);
}
function renderPlayerMagic(parent,member,index){
 if(!member.magic)return;
 const magic=member.magic,path=['party',index,'magic'];parent.append(node('h4','Магия (Magic)'));
 const fields=node('div',undefined,'visual-fields');
 const level=inputField(fields,'Уровень мага (Wizard Level)',[...path,'wizard_level'],magic.wizard_level,null,value=>setPlayerTalentCount(index,'wizard',value));level.min='1';level.max='4';
 inputField(fields,'Происхождение (Origin)',[...path,'origin'],magic.origin,{human:'Человек (Human)',dwarf:'Гном (Dwarf)',halfling:'Полурослик (Halfling)',high_elf:'Высший эльф (High Elf)',wood_elf:'Лесной эльф (Wood Elf)',ogre:'Огр (Ogre)'});
 inputField(fields,'Магические принадлежности (Arcane Paraphernalia)',[...path,'arcane_paraphernalia'],magic.arcane_paraphernalia);parent.append(fields);
 renderMagicLores(parent,path,magic);
 renderArcaneItems(parent,path,magic,['party',index,'equipment','tools']);
 const spells=node('div',undefined,'magic-spells');spells.setAttribute('role','group');spells.setAttribute('aria-label','Запомненные заклинания (Memorised Spells)');
 for(const [id,title] of Object.entries(formalSpellNames)){
  const label=node('label'),box=node('input');box.type='checkbox';box.checked=(magic.memorised_spells||[]).includes(id);box.dataset.spell=id;box.dataset.member=String(index);
  box.onchange=()=>{const selected=read().party[index].magic.memorised_spells;editRequest([...path,'memorised_spells'],box.checked?[...selected,id]:selected.filter(value=>value!==id));};label.append(box,node('span',title));spells.append(label);
 }parent.append(spells);
 parent.append(node('p','Каждый бросок сотворения (Casting) занимает действие. Броня (Armour) и щит (Shield) делают проверку мрачной (Grim); Мантия из итильмара (Mantle of Ithilmar) сама этого штрафа не даёт. Принадлежности не добавляют отдельный бонусный куб.','visual-note'));
 const wizard=(member.talents||[]).find(value=>value.id==='wizard');
 if(wizard&&wizard.acquisitions.length!==magic.wizard_level)parent.append(node('p','Уровень мага (Wizard Level) не совпадает с числом приобретений таланта (Talent Purchases). Исправьте исходные факты; загрузка JSON не изменяет их автоматически.','inventory-warning'));
 if(['dwarf','halfling'].includes(magic.origin)&&wizard?.acquisitions.some(value=>value.funding==='xp'))parent.append(node('p','Для платного приобретения таланта Маг (Wizard) не выполнены требования происхождения (Origin).','inventory-warning'));
 if(!magic.arcane_paraphernalia)parent.append(node('p','Для расчёта нужны магические принадлежности (Arcane Paraphernalia); импровизированный комплект пока не поддержан.','inventory-warning'));

}
function renderMagicLores(parent,path,magic){
 const grid=node('div',undefined,'magic-spells');
 for(const [id,title] of Object.entries(magicLoreNames)){
  const label=node('label',title),input=node('input');input.type='checkbox';input.checked=magic.lores.includes(id);input.onchange=()=>editRequest([...path,'lores'],input.checked?[...magic.lores,id]:magic.lores.filter(value=>value!==id));label.prepend(input);grid.append(label);
 }parent.append(grid);
}
function renderGeneratedMagicSources(parent,space){
 const box=node('details',undefined,'generated-magic-sources');box.open=!!space.allowed_magic_sources?.length;box.append(node('summary','Разрешённая магия NPC (Magic Sources)'));
 for(const [index,source] of (space.allowed_magic_sources||[]).entries()){
  const card=node('div',undefined,'visual-card'),path=['search_space','allowed_magic_sources',index];card.append(node('h4','Источник '+(index+1)));
  renderMagicLores(card,[...path,'magic'],source.magic);
  renderArcaneItems(card,[...path,'magic'],source.magic,[...path,'tools']);
  inputField(card,'Происхождение (Origin)',[...path,'magic','origin'],source.magic.origin,{human:'Человек (Human)',dwarf:'Гном (Dwarf)',halfling:'Полурослик (Halfling)',high_elf:'Высший эльф (High Elf)',wood_elf:'Лесной эльф (Wood Elf)',ogre:'Огр (Ogre)'});
  inputField(card,'Магические принадлежности (Arcane Paraphernalia)',[...path,'magic','arcane_paraphernalia'],source.magic.arcane_paraphernalia);
  const level=inputField(card,'Уровень мага (Wizard Level)',[...path,'magic','wizard_level'],source.magic.wizard_level,null,value=>{const data=read(),current=data.search_space.allowed_magic_sources[index],count=integer(value);if(count<1||count>4)throw Error('Wizard Level: 1–4');current.magic.wizard_level=count;const acquisitions=current.talent.acquisitions;while(acquisitions.length<count)acquisitions.push({phase:'advancement',funding:'xp'});acquisitions.length=count;editRequest([],data);});level.min='1';level.max='4';
  inputField(card,'Первое приобретение (Acquisition)',[...path,'talent','acquisitions',0,'funding'],source.talent.acquisitions[0].funding,{xp:'Оплачено XP',free:'Бесплатное при создании (Character Creation)'},value=>{const data=read(),first=data.search_space.allowed_magic_sources[index].talent.acquisitions[0];first.funding=value;first.phase=value==='free'?'creation':'advancement';editRequest([],data);});
  for(const [id,title] of Object.entries(formalSpellNames)){const label=node('label',title),input=node('input');input.type='checkbox';input.checked=source.magic.memorised_spells.includes(id);input.onchange=()=>editRequest([...path,'magic','memorised_spells'],input.checked?[...source.magic.memorised_spells,id]:source.magic.memorised_spells.filter(value=>value!==id));label.prepend(input);card.append(label);}
  const remove=actionButton('remove','Удалить источник');remove.onclick=()=>editRequest(['search_space','allowed_magic_sources'],read().search_space.allowed_magic_sources.filter((_,i)=>i!==index));card.append(remove);box.append(card);
 }
 const add=actionButton('add','Добавить источник магии');add.onclick=()=>editRequest(['search_space','allowed_magic_sources'],[...(read().search_space.allowed_magic_sources||[]),{magic:{origin:'human',wizard_level:1,lores:['elementalism'],memorised_spells:[],arcane_paraphernalia:false},talent:{id:'wizard',acquisitions:[{phase:'advancement',funding:'xp'}]},talent_facts:{}}]);box.append(add);parent.append(box);
}
function emptyMedicalPreparation(){return {anatomy_lore:false,treatment_supplies:false,surgery_supplies:false,recovery_supports:[],self_treatment_modifier:0,makeshift_modifier:null};}
function renderMedicalPreparation(parent,path,medical,update,optional=true){
 const box=node('details',undefined,'medical-preparation');box.open=!!medical;box.append(node('summary','Медицинская подготовка (Medical Preparation)'));
 if(optional){const label=node('label','Задать знание и принадлежности','toggle-field'),input=node('input');input.type='checkbox';input.checked=!!medical;input.onchange=()=>update(input.checked?emptyMedicalPreparation():null);label.prepend(input);box.append(label);}
 if(medical){
  const grid=node('div',undefined,'visual-fields');
  for(const [key,title] of [['anatomy_lore','Знание анатомии (Anatomy Lore)'],['treatment_supplies','Принадлежностей достаточно на бой (Treatment Supplies)'],['surgery_supplies','Специальные принадлежности для операции (Surgery Supplies)']])inputField(grid,title,[...path,key],medical[key]===true,null,value=>update({...medical,[key]:value}));
  const self=inputField(grid,'Штраф GM при самолечении, кубы (Self-treatment)',[...path,'self_treatment_modifier'],medical.self_treatment_modifier??0,null,value=>update({...medical,self_treatment_modifier:integer(value)}));self.max='0';self.step='1';
  const makeshift=inputField(grid,'Штраф GM для подручных средств (Makeshift)',[...path,'makeshift_modifier'],medical.makeshift_modifier??'',null,value=>update({...medical,makeshift_modifier:value===''?null:integer(value)}));makeshift.type='number';makeshift.max='-1';makeshift.step='1';makeshift.placeholder='Не разрешены';
  box.append(grid);
  const supports=node('div');supports.append(node('p','Средства восстановления после операции (Recovery Supports)','visual-note'));
  const options={severed_arm:'Отсечённая рука (Severed Arm)',severed_leg:'Отсечённая нога (Severed Leg)',ruptured_organs:'Разорванные органы (Ruptured Organs)',ruined_eyes:'Разрушенные глаза (Ruined Eyes)'};
  for(const [value,title] of Object.entries(options)){const label=node('label',title,'toggle-field'),input=node('input');input.type='checkbox';input.checked=(medical.recovery_supports||[]).includes(value);input.onchange=()=>update({...medical,recovery_supports:input.checked?[...(medical.recovery_supports||[]),value]:(medical.recovery_supports||[]).filter(id=>id!==value)});label.prepend(input);supports.append(label);}
  box.append(supports,node('p','Набор лекаря (Physicker’s Kit) — отдельный физический предмет в инструментах. Знание, запасы и средства восстановления не появляются от тега таланта (Talent).','visual-note'));
 }
 parent.append(box);
}
function renderSurgeryRiskPolicy(parent,scene){
 const policy=scene.surgery_risk,box=node('details',undefined,'surgery-risk');box.open=!!policy;box.append(node('summary','Риск операции (Surgery Risk)'));
 const label=node('label','Явная модель риска ведущего (GM)','toggle-field'),toggle=node('input');toggle.type='checkbox';toggle.checked=!!policy;
 toggle.onchange=()=>editRequest(['scene','surgery_risk'],toggle.checked?{id:'gm:surgery-risk',no_complication:0,permanent_disfigurement:0,death:0}:null);label.prepend(toggle);box.append(label);
 if(policy){
  const grid=node('div',undefined,'visual-fields');
  for(const [key,title] of [['no_complication','Без осложнения (No Complication)'],['permanent_disfigurement','Постоянное обезображивание (Permanent Disfigurement)'],['death','Смерть (Death)']]){
   const input=inputField(grid,title,['scene','surgery_risk',key],policy[key],null,value=>{const next={...read().scene.surgery_risk,[key]:integer(value)};if(key==='permanent_disfigurement'&&next[key]===0)delete next.disfigurement_description;editRequest(['scene','surgery_risk'],next);});input.min='0';input.step='1';input.title='Относительный вес исхода, заданный GM; не книжная вероятность.';
  }
  box.append(grid);
  if(policy.permanent_disfigurement>0){const input=inputField(box,'Описание постоянного последствия от GM',['scene','surgery_risk','disfigurement_description'],policy.disfigurement_description??'');input.required=true;}
  const total=['no_complication','permanent_disfigurement','death'].reduce((sum,key)=>sum+Number(policy[key]||0),0);
  box.append(node('p',total>0?'Заданные GM вероятности: '+['no_complication','permanent_disfigurement','death'].map(key=>(100*policy[key]/total).toFixed(1)+'%').join(' / '):'Задайте хотя бы один положительный вес. Книга не задаёт проценты этих исходов.','visual-note'));
 }
 parent.append(box);
}
function renderGeneratedMedicalSources(parent,space){
 const box=node('details',undefined,'generated-medical-sources');box.open=!!space.allowed_medical_sources?.length;box.append(node('summary','Медицинские источники NPC (Medical Sources)'));
 for(const [index,source] of (space.allowed_medical_sources||[]).entries()){
  const card=node('div',undefined,'visual-card'),path=['search_space','allowed_medical_sources',index];card.append(node('h4','Источник '+(index+1)));
  renderMedicalPreparation(card,[...path,'medical'],source.medical,next=>editRequest([...path,'medical'],next),false);
  for(const [toolIndex,item] of (source.tools||[]).entries()){
   const row=node('div',undefined,'inventory-row tool-row'),toolPath=[...path,'tools',toolIndex];
   inputField(row,'Инструмент (Tool)',[...toolPath,'kind'],item.kind,{physickers_kit:'Набор лекаря (Physicker’s Kit)',musicians_gear:'Инструменты музыканта (Musician’s Gear)'});
   inputField(row,'Рук',[...toolPath,'hands_required'],String(item.hands_required),{'1':'1','2':'2'},value=>{const next={...item,hands_required:integer(value)};if(next.location!=='carried')next.location='carried';editRequest(toolPath,next);});
   const locations=Object.fromEntries(Object.entries(heldLocations).filter(([key])=>key==='carried'||(item.hands_required===2?key==='both_hands':key!=='both_hands')));
   inputField(row,'На начало боя',[...toolPath,'location'],item.location,locations);inventoryRemove(row,[...path,'tools'],toolIndex,'инструмент');card.append(row);
  }
  const addTool=actionButton('add','Добавить инструмент');addTool.onclick=()=>{const tools=read().search_space.allowed_medical_sources[index].tools||[],ids=new Set(tools.map(item=>item.id));let number=1;while(ids.has('medical-tool:'+number))number++;editRequest([...path,'tools'],[...tools,{id:'medical-tool:'+number,kind:'physickers_kit',hands_required:1,location:'carried'}]);};card.append(addTool);
  const remove=actionButton('remove','Удалить источник');remove.onclick=()=>editRequest(['search_space','allowed_medical_sources'],read().search_space.allowed_medical_sources.filter((_,i)=>i!==index));card.append(remove);box.append(card);
 }
 const add=actionButton('add','Добавить источник');add.onclick=()=>editRequest(['search_space','allowed_medical_sources'],[...(read().search_space.allowed_medical_sources||[]),{medical:emptyMedicalPreparation(),tools:[]}]);box.append(add);
 box.append(node('p','GM разрешает физические инструменты и подготовку; генератор независимо выбирает характеристики, навыки и допустимые таланты (Talents). Пустой список не добавляет медицинские запасы.','visual-note'));parent.append(box);
}

