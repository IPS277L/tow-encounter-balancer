# Religion, Faith, Prayers и Miracles

Источник: `BOOK-PLAYER-GUIDE`, версия 1.4, глава Religion and Belief, страницы 137–151. Статус области: `in_progress`; Human Faith catalog проверен полностью. Текущий source/ресурс и изолированные Favour/numeric-Prayer компоненты подготовлены; боевой runtime и допуск Faith ещё не подключены.

## RULE-FAITH-001 — progression и совместимость

Faith выбирает ровно одного бога и недоступна персонажу, touched by the Winds либо иначе способному cast spells. Покупка требует не только XP, но и всё более значительного trial of faith.

- первая покупка даёт Favour;
- вторая даёт все три Prayers выбранного бога без общего лимита использований;
- третья даёт одно использование Miracle;
- каждая последующая покупка даёт ещё одно использование Miracle.

Prayer требует action и явного обращения к богу; ongoing Prayer по умолчанию длится до конца battle либо несколько минут. Miracle не имеет универсального числового resolver: игрок обсуждает допустимое domain-appropriate вмешательство с GM, после использования заряд расходуется.

Источник: страницы 75, 138–139.

## RULE-FAITH-002 — Strictures

Нарушение Stricture немедленно лишает всех выгод Faith до завершения согласованного trial/amends. Систематические нарушения могут навсегда удалить доступ к Talent.

Краткий нормативный реестр:

- Ulric: obey betters; принимать challenges/защищать honour; не обманывать вне ambush; носить pelts собственноручно убитых wolves; без blackpowder/helmets/crossbows/technology.
- Taal: prayer за добытое животное; неделя одиночества в wilds ежегодно; только hide вместо metal armour; без gunpowder/technology; не вредить animal кроме defence/food/sacrifice.
- Rhya: защищать families/children/crops; не стыдиться тела; не вредить кроме спасения другого; делиться достатком.
- Sigmar: obey orders; помогать Dwarfs; единство Empire; верность throne; без mercy Orcs/dark-god worshippers/witches.
- Manann: не whistle/swear at sea/holy ground; не вредить albatross; first catch богу; silver+fish каждому shrine; охотиться на servants of Stromfels.
- Morr: уважать dead; не вредить raven; охотиться на Necromancers/undead; внимать dreams; не мешать/refuse funeral; не поднимать dead без разрешения Morr.
- Ranald: one coin in ten; не inform authorities; violence только self-defence; freedom выше жизни; honour among Ranaldans.
- Verena: всегда arbitrate по просьбе; truth без страха/предвзятости; защищать knowledge; combat last resort; не служить injustice/heresy.
- Myrmidia: honour/dignity; уважать prisoners и не убивать surrender; no mercy unrepentant enemies of humanity; obey honourable orders; защищать weak от war.
- Shallya: aid без judgement; не убивать кроме self-defence/followers Fly Lord; охотиться на gods of suffering/decay; без self-indulgence; не брать оружие, кроме walking stick.

Источник: страницы 140–149. Для обычного верующего это roleplay guidance; механическая потеря применяется носителю Faith.

## RULE-FAITH-003 — Favour и Prayer catalog

| Бог (Lore) | Favour | Prayers |
|---|---|---|
| Ulric (Mountaineering) | Нет cold penalties; wolves признают hunter/rival; после Wound следующая Melee в battle Glorious | Hoarfrost’s Chill: ваш Staggered требует Willpower или Broken; Howl of the Wolf: White Wolf до end battle; Winter’s Bite: held axe `+1 Damage`, magical |
| Taal (Woodcraft) | Hunt/track/wilderness Stealth Tests Glorious; всегда знает о слежке в wild | Lord of the Wild: Willpower command beast в пределах понимания; Stag’s Leap: Speed Fast и высокий jump; Tanglefoot: vegetated Zone Long становится Difficult Terrain кроме favoured of Taal |
| Rhya (Farming/Cooking) | Достаточно одной скромной meal/day; знает самый welcoming home | Rhya’s Shelter: nearby natural shelter до ухода; Rhya’s Harvest: еда для небольшой группы, нельзя снова до consumption/return; Rhya’s Children: living beings Short, Willpower расширяет по Zone/success и даёт count/location/species |
| Sigmar (History/Orc & Goblin Tribes) | Раз/battle free Staggered recovery на своём turn; любой hammer `+1 Damage` | Hammer of Sigmar: held hammer magical и first foe Ablaze; Heed Not the Witch: spell affecting вас/ally Short становится Grim; Beacon: снять Broken всем Short, Willpower снимает Staggered с одной цели/success |
| Manann (Waterways/Sailing) | Нет seasickness/drowning; течение спасает castaway; ловит fish руками без penalty | Drowned Man’s Face: Long Willpower vs Endurance, Staggered и запрет Give Ground до end next turn; Winds Fair & Foul: safe natural next voyage либо видимый sail ship becalmed минимум час после LOS; Waterwalk |
| Morr (The Undead) | Чувствует близость смерти; касанием corpse знает время; weapons `+1 Damage` undead | Last Rites: corpse не raised; undead Minion Close уничтожен, иной undead получает Wound; Stay Morr’s Hand: touch+consciousness запрещают смерть, но не harm; Portal’s Threshold: линия до 2 Zones, mindless не проходят, sentient Willpower opposed и Drained после crossing |
| Ranald (Criminal Underworld) | Всегда находит gambling; fall Hazard вдвое с округлением вниз, минимум0; свидетели crime не согласуют description | An Invitation: Short knot/lock/latch opens; Rich Man…: вписывается в social setting, Willpower добавляет ally Short/success; Ranald’s Luck: start session game with GM за 1 temporary spend-only Fate |
| Verena (Law) | Пока говорит только truth, слушатели знают это; всегда находит reference в library | Shackles of Truth: gaze+Short запрещает прямую ложь; Sword of Justice: sword ignores armour, Wounded criminal Defenceless/defeated by GM; Truth Will Out: обнаруживает любое nearby deception, но не раскрывает truth |
| Myrmidia (Military) | Со shield не считается outnumbered; spear `+1 Damage` | Eagle’s Eyes: remote vision через spectral eagle до mile; Blazing Sun: все остальные в Zone Blinded до end next turn; Shield: self/allies Short `+1 Resilience` до end battle |
| Shallya (Anatomy/Concoction) | Human attackers выбирают другую доступную victim; injury/illness identification/treatment Tests Glorious | Bitter Carthasis: touch+Endurance, poison/disease cured per success, Complication переносит symptoms до dawn; Martyr: Long target’s Wounds Table rolls переносятся на caster до end battle; Shallya’s Tears: Close Wounded target+Willpower по отдельной таблице |

Округление Благосклонности Ранальда (Ranald’s Favour), PG146, подтверждено пользователем: опасность падения (Hazard)5→2, минимум0. Книга не задаёт округление; это явная трактовка [ADR-0141 C4](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#ranald-favour-rounding), не errata. Написание Bitter Carthasis сохраняет печатное название PG149.

Shallya’s Tears: `0` — повтор не раньше dawn; `1` — выбранная injury восстановится next downtime без Rest and Recovery; `2` — после night; `3+` — немедленно heal одну выбранную Wound. Successful use доступен один раз на конкретную injury; severed limb не восстанавливает.

Источник: страницы 140–149. Summons, spatial effects, transferred injury, temporary Fate и truth/command effects требуют отдельных typed resolvers и policy inputs.

## RULE-FAITH-004 — Priest и Favoured Lore

Стартовый Priest знает Favoured Lore своего бога. При Change Career в Priest этот Lore является prerequisite до ordination. Priest Career сам даёт первый Faith rank и снижает следующую покупку Faith на `1 XP`.

Источник: страницы 44 и 137.

## Граница с лором иных народов

Страницы 150–151 описывают Lady of the Lake, Elven pantheon, Dwarf Ancestor Gods и Halfling attitudes. Они являются `LORE/DEFINITION`: Lady связана с отдельными Bretonnian Talents, а Elven/Dwarf priests прямо не perform Miracles этой Human Faith system. Из текста нельзя создавать новые Favours/Prayers для Asuryan, Isha, Grungni и других без отдельного нормативного источника.

## Принятые условия исполнения C33

2026-11-22 пользователь явно принял [ADR-0141 C33](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#c33-вера-faith-текущий-источник-и-исполнение--принято):

- Текущее состояние Веры (Faith) задаётся отдельно от давних приобретений: подтверждение GM, соблюдение предписаний (Strictures) и исходный пожизненный расход чудес (Miracles). Бог и возможности выводятся из полных приобретений. При `strictures_observed=false` преимущества не действуют, но приобретения и расход не стираются.
- Источники Faith для генератора разрешаются явно. GM задаёт необходимые факты сцены и конкретные исполняемые Miracle offers; действия/цели остаются автоматическими. Это не каталог магических заклинаний (Spells).
- Одинаковый постоянный бонус одной молитвы (Prayer) берётся по максимуму, источники/сроки остаются независимыми. Два Winter’s Bite дают +1 Damage, не +2; отдельные призванные существа не сливаются.
- Белый волк (White Wolf) появляется рядом с призывателем (Close), получает собственный ход начиная со следующего раунда после призывателя и исчезает в конце боя. Немедленного дополнительного действия нет.

Последние два пункта — подтверждённая конкретизация неоговорённого порядка/наложения, а не исправление печатного текста. C4 об округлении Ranald’s Favour сохраняется.

Подготовленные компоненты не открывают Faith в бою: источник проверяется по полным требованиям/совместимости; Sigmar recovery не тратит/не выдаёт действие и ограничен одним разом за бой; оружейные бонусы относятся к фактическому основному оружию, не складывают базовый урон двух рук; Taal/Shallya сохраняют независимые Grim и ограничения Drained. Сам Favour не превращает оружие в magical — это отдельные Prayer effects.

## Принятые C34/C35 и текущие компоненты исполнения

[C34](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#c34-вера-faith-скорость-перенос-ран-и-аура-защиты--принято) и [C35](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#c35-мученик-martyr-получатель-без-таблицы-ран--принято) явно приняты пользователем2026-11-22:

- Прыжок оленя (Stag’s Leap) не снимает Slow от реальной раны; само повреждение не лечится.
- Мученик (Martyr) переносит одну будущую табличную рану последовательно по порядку активации, каждый источник — не более одного раза для этой входящей раны. Конечный PC/Champion использует собственный подготовленный пул. Профильный NPC получает одну рану по собственному типу, с собственными защитами и W1/defeat последствиями; табличная цепочка заканчивается. Не возникает новой атаки или дополнительного PC Fate. Изначально нетабличные/фиксированные раны не превращаются в бросок таблицы.
- Щит Мирмидии (Shield of Myrmidia) — аура по действительной текущей стороне и Short/Close. Выход убирает бонус, возвращение и новый союзник в дальности его дают. Сам источник молитвы не переписывается при каждом движении.

Для четырёх подготовленных постоянных молитв есть настоящий платный action owner: Winter’s Bite, Shield of Myrmidia, Stag’s Leap, Martyr. Invocation потребляет существующий ordinary/Fate slot, не создаёт новый. Общий Faith ledger проверяет текущие Strictures и пожизненный расход в порядке событий; Faith restoration не пополняет Miracles. Это ещё не полный native Faith/генератор и не исполнение всех30Prayers.

## Удержать руку Морра (Stay Morr’s Hand): C36 принят

Пользователь2026-11-27 принял [обе трактовки C36](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#c36-удержать-руку-морра-stay-morrs-hand-контакт-и-отложенная-смерть--принято). PG1.4 VII145: сознательный молящийся поддерживает настоящий контакт двумя свободными пригодными руками. Состояние Беспомощный (Defenceless) само по себе не доказывает потерю сознания. Удерживаемые оружие, щит и инструменты занимают руки; компонент не освобождает их бесплатно. Последствия использования травмированной руки должен исполнить владелец реального действия.

Молитва предотвращает смерть, сохраняя раны, боль и дальнейшие повреждения. Каждая смертельная причина хранится отдельно; при прекращении защиты оставшаяся причина исполняется без нового броска. Настоящее лечение снимает лишь доказанно устранённую причину. Уже подтверждённая смерть необратима для этой молитвы. Физический разрыв контакта прекращает экземпляр: возвращение рядом не возобновляет его. Приостановка Веры (Faith) выключает защиту; последующее искупление не скрывает уже наступившую смерть. Условный срок молитвы не заканчивается автоматически только потому, что завершился бой.

Подготовленный журнал принимает канонические табличные/фиксированные раны, проверки Критически ранен (Critically Injured), профильные раны с реальным решением GM и платное применение Зелья лечения (Healing Potion)/Обработки раны (Wound Treatment). Treatment снимает лишь фактически прекращённые временные последствия; не превращается в полное исцеление раны. Настоящие исходы риска операции (Surgery) сохраняют смертельную причину либо независимое обезображивание и проверяют явные GM-веса, не создавая универсальных процентов. Поражение профильного NPC само по себе не равно смерти. Последующие несмертельные раны и фактический ежедневный учёт сохраняются. Компоненты ещё не связывают все источники смерти/лечения и не открывают общий native Faith: полные последствия выживания после строк24+, остальные семейства смерти/лечения и тактика остаются зависимостями области. В [C37](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#c37-удержать-руку-морра-stay-morrs-hand-и-уничтожение-тела--принято)2026-11-27 принято немедленное прекращение контакта при уничтожении тела: настоящий Catastrophic Death39+ прекращает защиту и причиняет смерть, сохраняя физическое уничтожение и запрет reanimation. Существующие кубы/исходный pool остаются в полном источнике; дополнительная рана или бросок не создаются.


## GM-факты терминальных ран: C38 принят

[Принято2026-11-28](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#c38-физические-последствия-смертельных-ран-под-защитой-морра--принято): Временная жизнь под Удержать руку Морра (Stay Morr’s Hand) не отменяет вреда строк24–27+ (PG1.4 V121/Wounds Table191 и VII145). `MorrTerminalWoundFacts` задаёт конкретные повреждения, сознание и функциональность, без универсального случайного выбора. Journal требует эти факты для соответствующего фактического terminal Wound; отсутствие фактов не оставляет полностью пригодное тело. Строки20/21 не подставляются целиком, дополнительные состояния и числовые штрафы не придумываются.

Несколько повреждений сохраняют независимые источники; новая рана не возвращает ранее потерянную пригодность руки или возможность движения/действия. Неспособный к добровольному действию пациент не получает права сам выпить зелье лишь из факта сохранённой жизни. Его бессознательность не прекращает молитву сознательного другого молящегося. Раздробление костей и полное уничтожение тела различаются: последнее — отдельный явный GM-факт с прекращением контакта по C37. Запрет возвращения к жизни PG159 не переносится на каждую смертельную рану.

Типизированные факты и их применение к каноническому Wound/мortal ledger подготовлены. Полное влияние на native journal, сцену JSON/тактику и допуск всей Faith ещё не открыто. Общая физическая подготовка рук уже используется медицинскими действиями и музыкой для PC/Champion/Profile, сохраняя фактические Critical цены и медицинское подавление без исцеления.

По [принятому C39](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#c39-предметы-в-непригодных-руках-после-терминальной-раны--принято) фактические оружие (Weapons), щит (Shield) и инструменты (Tools) автоматически выпадают из каждой непригодной C38 руки. Двуручный предмет падает при потере любой руки; предметы здоровой руки и переносимые вещи сохраняются. Это источник реального размещения на земле, с прежними зарядами и боезапасом, а не удаление предмета или новое действие. Трактовка явно принята пользователем: PG191 отдельно не определяет хват чудесно выжившего. Фактическая потеря оружия меняет лишь собственную причину Обременён (Burdened) от Переноса оружия (Carrying), PG92; независимые причины от ран, брони (Armour), сети (Weighted Net) и других источников сохраняются.

В ограниченном native-журнале тело пациента хранит полные источники C38; действующие руки пересекаются с обычными последствиями ран. Отсутствие разрешения на добровольное движение запрещает маршрут без выдуманного штрафа/Condition. Настоящий следующий native ход принимает пустой clock при C38 запрете действий либо фактическом Беспомощный (Defenceless), без бесплатного Восстановления (Recover)/лечения. Обязательная проверка Выносливости (Endurance) при Критически ранен (Critically Injured), PG123, исполняется до окончания временных эффектов: первый провал добавляет Defenceless, провал уже Defenceless причиняет смерть. Mortality получает фактический результат до создания after-state; защита откладывает подтверждение смерти, сохраняя реальный вред. Причина отсутствия действия берётся до этой проверки. Истечение Drained/Blinded не лечит ран и смертельных причин. Автоматический оплаченный Recover пациента теперь связан: снятие Prone от раны13 сохраняет Critically Injured, а NEXT_TEST_IS_GRIM от раны10 расходуется ровно следующей фактической проверкой. Остальные hand/action prices и полная тактика остаются зависимостями общего Faith consumer.


## Начальная привязка к реальным бойцам

Текущий native Faith bank строится из действительных приобретений, происхождения, current GM source и расхода Miracles каждого PC или generated NPC своей роли/стороны. Явный начальный факт сознания привязан к actor/scene; неизвестное значение не выводится из Defenceless. Описание и подготовка источника разрешены до полноты эффекта; whole-battle execution gate Веры (Faith) остаётся закрытым.

Первый платный компонент Удержать руку Морра (Stay Morr’s Hand) принимает точный начальный native source и сохраняет реальные начало хода, standard slot и Prayer action. Действуют настоящие Close/инвентарь/обе руки/доступ/GM consciousness, без бесплатного сброса предметов и нового Fate. Его результат включён в настоящий native-журнал вместе с явными GM judgement/consciousness observations и добровольным снятием рук: один оплаченный slot, независимые источники и проверяемый порядок сохраняются. Физический разрыв необратим для этой активации; нарушение предписаний и искупление меняют лишь действующее преимущество при сохранённом контакте. В эту ограниченную последовательность включено настоящее свободное перемещение (free move), PG1.4 V116: один K1 route расходует движение, сохраняет оплаченный slot и немедленно обновляет Close/contact. Последующие GM observations используют новую позицию; движение к собственной защищаемой цели-себе не разрывает контакт автоматически. Явно бессознательный боец добровольно не движется. Полная поддержка Attack/Wound/Recover, поздние Prayer, несколько одновременных защит и автоматическая тактика ещё не подключены; terrain Test и новая цена Critically Injured этим компонентом не обходятся. Если молящийся защищает себя и реальная терминальная рана лишает нужных рук/сознания, собственный контакт прекращается до подтверждения смерти по уже принятым C36/C38. Другая действующая защита должна учитываться будущим общим владельцем, а не отменяться этим отдельным компонентом.


Обычное Восстановление (Recover), PG1.4 V118, не лечит смертельную причину: в mortality сохраняются настоящее оплаченное действие, выбранный получатель и только его фактические Condition benefits/UNTIL_REMOVED cleanup. Окончание временного Истощения (Drained) или Ослепления (Blinded), Wounds Table190, снимает лишь соответствующий timed effect. Независимые Wound/внешние причины Condition сохраняются; раны и смертельные причины не удаляются. [Общий timed expiry](../../src/towr/domain/wound_expiry_models.py) связан с реальным ordinary closing turn; source/deadline приложения должен доказывать combat owner. MorrStandardRecover также сохраняет фактические Prone/hand Critical prices, body facts и полные before/after inventories при подборе оружия/щита. Заряды и боезапас не восстанавливаются; здоровый хват не переносит цену травмированной руки. Помощь не считается действием пациента. Его native автоматический Recover без pickup связан; остальные late inventory/hand continuations ещё не означают полноту Faith.


Ограниченная native связь ран: после настоящей оплаченной молитвы отдельного неподвижного жреца сохраняются реальные ходы/резервации, атаки и Wound completion PC пациента. До окончания Fate window бросок остаётся provisional; после принятия раны её полный source передаётся mortality до создания native after-state и исключения погибших. Снятие защиты в следующем настоящем ходе подтверждает оставшуюся смертельную причину без новой раны/кубов. Исходные K1 proofs остаются в журнале, отдельный before-source bank проверяет их точную последовательность. C38-рана сохраняет настоящую анатомию и потери C39; запрет добровольных действий не даёт нового slot/Attack/Recover, запрет движения закрывает маршрут. Полное продолжение пациента после такой раны, изменения рук/предметов жреца и ещё не связанные самостоятельные aftermath владельцы остаются в работе; полный боевой допуск Faith закрыт.


PG1.4 IV92 разрешает безоружный удар ногой/телом (Unarmed). В ограниченной native защите отдельный жрец Морра может атаковать при фактически пустом списке используемых рук (Brawn), явном сознании и неизменённых теле/предметах; это сохраняет контакт двух свободных рук. При подготовленном оружии реальное использование рук и прекращение контакта требуют отдельного перехода. Указанный путь не создаёт новую тактику поддержания молитвы или бесплатное действие.
