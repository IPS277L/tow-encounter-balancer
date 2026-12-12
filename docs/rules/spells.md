# Improvised и Formal Spells

Источник: `BOOK-PLAYER-GUIDE`, версия 1.4, глава Magic in the Old World, страницы 160–174. Статус области: `partially implemented`. [Покрытие по слоям](../implementation-coverage.md#magic-and-faith).

## RULE-SPELL-001 — improvised spell scale

| Scale | Base CV | Typical Damage / effect | Requirement |
|---|---:|---|---|
| Petty | 2 | `4+Potency` single либо condition | Wizard 1 или Touched by the Winds |
| Cardinal | 4 | `5+Potency` single либо `3+Potency` target+Close; может condition | Wizard 2 |
| Advanced | 8 | `6+Potency` single либо `4+Potency` Zone; может `+1d` Wounds Table/multiple conditions | Wizard 3 |
| Master | 12+ | `8+Potency` single либо `6+Potency` Zone; multiple Wounds/several conditions | Wizard 4 |

Harmful improvised Range по умолчанию Close, прочий — Short. Модификаторы cumulative: `+1 CV` до Medium либо minor condition; `+2` до Long, Hazard либо serious condition; `+3` area ещё на Zone; extraordinary удваивает CV после остальных modifiers.

Каждая Lore разрешает Creation, Control и Divination в пределах своих примеров/тематики. Точный новый effect согласуется с GM; example tables не являются автоматическими разрешениями обойти listed CV/Level или фиксированными spells. GM может полностью запретить improvisation, ограничить её downtime либо потребовать заранее определить effect.

Источник: страницы 160–161 и Lore tables 164, 167, 171, 174.

Для Прикосновения Ветров (Touched by the Winds) подключены объявленные Малые импровизированные заклинания (Petty Improvised Spells). Мгновенное заклинание применяет урон (Damage) `4+Potency`, Пошатывание (Staggered), объявленное состояние (Condition), опасность (Hazard) или записывает согласованный исход без числовых последствий. Одна дополнительная связанная зона (Zone) добавляет `+3` к Стоимости колдовства (Casting Value). Опасность добавляет `+2` и требует настоящей проверки избегания; при провале разница между рейтингом и успехами определяет цену раны, если она объявлена. Ведущий задаёт эффект, цель, дальность, серьёзность состояния и наличие принадлежностей для колдовства (Arcane Paraphernalia). Допуски знания, руки, цели и общего колдовства проверяет движок. [Оставшаяся граница](../project-status.md#в-работе-видящий-духов-spiteseer-и-прикосновение-ветров-touched-by-the-winds).

Маг (Wizard) может использовать тот же объявленный малый эффект из действительно известного ему Знания магии (Magic Lore). Источник — Player’s Guide 1.4, гл. III, с. 81, гл. VIII, с. 161.

Ведущий задаёт прибавку к Стоимости колдовства (Casting Value) за длительность состояния или повествовательного эффекта. Прибавка применяется до удвоения. Эффект истекает после указанного числа будущих ходов колдующего либо в конце боя (Battle). При подтверждённом доступе Рассеиватель (Dispeller) может закончить действующее заклинание раньше. Источники — Player’s Guide 1.4, гл. III, с. 74, гл. VIII, с. 155 и 161. [Текущий ввод](../examples/dynamic/README.md#духи-и-малые-импровизированные-заклинания).

Ведущий выбирает одну или несколько проверок длительной Опасности (Hazard) в закреплённой области при появлении, входе и конце хода. Повторный вход после выхода запускает новую проверку, а рассеивание прекращает будущие воздействия. Разовый эффект и все триггеры Опасности (Hazard) используют один выбор целей, объявленный до броска. [Трактовка и источники](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#цели-расширенного-малого-заклинания), [текущий ввод](../examples/dynamic/README.md#духи-и-малые-импровизированные-заклинания).

## RULE-SPELL-002 — Battle Magic formal spells

| Spell | CV | Target / Range / Duration | Effect (сокращённо) |
|---|---:|---|---|
| Curse of Cowardly Flight | 3 | Zone / Long / Instant | enemies Give Ground if able; Willpower successes < Potency → Broken |
| Fireball | 3 | Creature / Long / Instant | target+all Close `5+Potency Damage`; non-Monstrosity Prone before Give Ground |
| Fleetfoot | 2 | Zone / Long / Potency turns | до Potency creatures получают Fast |
| Hammerhand | 1 | Self / Self / Potency turns | unarmed становится magical `S+Potency Damage` вместо Staggered |
| Ignite Missiles | 2 | handful ammo / Close / Potency turns | `+1 Damage`; Staggered/Wounded target получает Ablaze |
| Oaken Shield | 3 | Self / Short / Battle | self+Potency allies Short: unarmoured `+2 Resilience`, armoured `+1`; не мешает casting |
| Pit of Despair | 4 | Zone / Long / varies | Athletics требует Potency; pass → Prone, fail trapped; ordinary dug Brawn, Monstrosity тратит turn на выход |
| Rally | 2 | Zone / Long / Potency turns | до Potency creatures немедленно Willpower снять Broken и могут Recover Broken рядом с enemy |
| Smash | 1 | Object / Close / Instant | mundane object до размера caster повреждён по Potency; held object позволяет Athletics oppose Casting |
| Staunch | 2 | Creature / Long / Instant | treat одну Wound; если Potency > число Wounds, можно heal non-surgery Wound |

Источник: страницы 162–164. Каталог содержит 10 записей: ранний подсчёт 9 был исправлен после построчной сверки.

## RULE-SPELL-003 — Elementalism formal spells

| Spell | CV | Target / Range / Duration | Effect (сокращённо) |
|---|---:|---|---|
| Comfort | 1 | Potency Zones / Medium / next sunrise or sunset | комфортное тепло либо холод |
| Create Spring | 1 | Zone / Short / dawn | clean water, объём по Potency; повтор после rainfall |
| Eye of the Storm | 2 | Potency Zones / Medium / next sunrise | подавляет weather; cover+concealment от outside ranged |
| Fire Breath | 2 | Zone / Medium / Instant | до Potency foes: 3 Damage, unarmoured 4 |
| Fiery Aegis | 1 | Creature / Close / Battle | immunity mundane fire/fire Hazards; magical fire Damage `-Potency` |
| Flaming Sword | 2 | Object / Short / Potency turns | melee weapon: Staggered/Wounded target получает Ablaze |
| Lightning Blast | 2 | Creature / Long / Instant | `4+Potency Damage`, armoured `5+Potency` |
| Plague of Rust | 2 | Zone / Long / Permanent | до Potency mundane objects: weapon `-1 Damage`, armour `-1 Resilience`, mechanism stops; repeat destroys |
| Summon Earth Spirit | 5 | Zone / Long / Battle | command terrain/cover/Athletics Hazard(Potency); action Leadership move/other, fail GM moves spirit |
| Spontaneous Combustion | 2 | creature/object / Medium / Instant | Ablaze с Hazard rating Potency; object size ограничен Potency |
| Wind Blast | 3 | до Potency adjacent Zones / Long / Instant | все несокрытые существа получают Prone |

Источник: страницы 165–167.

Огненная эгида (Fiery Aegis) применяет наибольший действующий Потенциал (Potency) к числовому Урону (Damage) магического огня. Обычный огонь и жар не причиняют вреда под Эгидой. Магическое Горение (Ablaze) проходит отдельную проверку по своему рейтингу Опасности (Hazard). Пылающий меч (Flaming Sword) накладывает Горение (Ablaze) от фактического оружия после Пошатывания (Staggered) или ранения врага. Player’s Guide 1.4, гл. V, с. 115 и 122, гл. VIII, с. 165. [Решение](../decisions/ADR-0150-elemental-fire.md).

Призыв духа земли (Summon Earth Spirit) создаёт духа до конца боя (Battle). По слову колдующего его зона становится Сложной местностью (Difficult Terrain), получает Укрытие (Cover) или Опасность (Hazard) с Атлетикой (Athletics) и рейтингом по Потенциалу (Potency). Для перехода в соседнюю зону или иной одобренной команды требуется действие с Лидерством (Leadership). При провале ведущий выбирает зону перехода. По принятому решению зональный эффект следует за духом, а провал затрагивает отдельную команду. Player’s Guide 1.4, гл. V, с. 115–116 и гл. VIII, с. 166. [Решение](../decisions/ADR-0153-earth-spirit.md).

## RULE-SPELL-004 — Illusion formal spells

| Spell | CV | Target / Range / Duration | Effect (сокращённо) |
|---|---:|---|---|
| Bilocation | 5 | caster / Close / Battle | две instances действуют, но одна physical interaction/turn; общий Miscast Pool; первая Wound/death уничтожает illusion; Miscast происходит в обеих точках |
| Column of Crystal | 2 | caster / Close / Potency turns | illusory opaque barrier между 2 Zones; projectiles проходят; подозревающий может пройти; caster crossing dispels |
| Friendly Face | 3 | Creature / Close / Permanent | jovial touch создаёт false acquaintance; plausible social Tests получают `+Potency dice`, без control |
| Fool’s Gold | 1 | Object / Close / Battle | false value; Awareness successes >= Potency замечает, magic sight Glorious |
| Glamour | 2 | Creature / Close / Battle | attractiveness modifier до Potency по GM; wardrobe позволяет apparent Status ±1, не identity/behaviour |
| Glittering Robe | 1 | caster / Close / Potency turns | выигрывает ties при opposition входящей attack; Stealth auto-fail |
| Mind Razor | 2 | Creature / Long / Instant | psychological `3+Potency Damage`, ignores armour; failed Willpower → Broken |
| Morr’s Apparition | 3 | Creature / Short / varies | character симулирует `3d10` Wound; end-turn Willpower >= Potency прекращает, magic sight Glorious; ally Leadership также выводит |
| Shimmering Beast | 1–4 | Zone / Long / Battle | intangible illusory creature size by CV; Awareness >= Potency распознаёт, magic sight Glorious |
| Throw Voice | 1 | Zone / Medium / Instant | thought speech из Zone; Range +1 Zone/Potency |

Источник: страницы 168–171. Improvised Illusion Control detection также требует successes не меньше Potency и становится Glorious при magic sight, когда illusion outlandish/suspicious.

## RULE-SPELL-005 — Necromancy formal spells

| Spell | CV | Target / Range / Duration | Effect (сокращённо) |
|---|---:|---|---|
| Curse of Years | 3 | Creature / Short / Instant | roll Potency d10: столько лет aging; Drained до end battle либо пожизненно при достаточном aging |
| Destroy Undead | 3 | Potency undead / Short / Battle | mindless destroyed; sentient/Monstrosity `8+Potency Damage` |
| The Dwellers Below | 1 | Zone / Long / Potency turns | Difficult Terrain; Prone не может встать; погибший утянут под землю |
| Face of Death | 2 | Self / Self / Battle | Melee/Brawn forced Give Ground также Broken; remove Willpower требует Potency successes |
| The Final Act | 2 | Corpse / Close / Instant | до Potency corpses воспроизводят dying moments без речи/ответов |
| Invigorating Vitae | 3 | vial blood / Close / Potency days | same-species drink снимает Drained/Burdened и treats все untreated Wounds; corruption source |
| Raise the Dead | 3 | Potency corpses/skeletons / Close / Potency days | создаёт commanded skeletons; control cap = Wizard Level; corruption source |
| Screaming Skull | 3 | Potency skulls / Close / Battle | раз/turn один skull free attack `Long 3d/3 Damage 6 + Ablaze`; hit уничтожает, miss возвращает; incoming 1 success уничтожает |
| Seance of the Stolen Voice | 3 | named spirit / special / Instant | нужен valued object; attendees задают до Potency вопросов, spirit может лгать и не говорит о Morr’s realm; риск потери голоса при затягивании |
| Spectral Steed | 2 | Object / Close / next sunrise | до Potency mounts при наличии skull для unusual beast; Fast и `+1 Resilience`, полёт при visible Morrslieb; recast заменяет |
| Vanhel’s Danse Macabre | 2 | Potency undead / Long / Battle | Zombies/Skeletons Speed +1 step до Fast и `+1d` Melee |

Источник: страницы 172–174.

## Реализационная граница

### Мгновенные боевые заклинания (Formal Spells)

Огненный шар (Fireball) поражает цель и всех существ на Ближней дистанции (Close) от неё. Урон (Damage) `5 + Potency` считается по каждому существу. Все затронутые, кроме Чудовищ (Monstrosities), оказываются Ничком (Prone) до расчёта последствий урона. Самовозгорание (Spontaneous Combustion) накладывает Горение (Ablaze). Рейтинг периодической Опасности (Hazard) равен эффективному Потенциалу (Potency). Для предмета Потенциал (Potency) должен достигнуть объявленного порога размера. Порыв ветра (Wind Blast) действует на всех не укрытых от ветра существ в связной группе зон, числом до Потенциала (Potency), в пределах Дальней дистанции (Long). Сопротивление магии (Magic Resistance) при нуле отменяет воздействие на конкретное существо. Источники — Player’s Guide 1.4, гл. III, с. 78, гл. V, с. 119 и 122–123 и гл. VIII, с. 162 и 166. [Решение](../decisions/ADR-0145-instant-formal-spells.md), [ввод](../examples/dynamic/README.md#мгновенные-боевые-заклинания-formal-spells).

### Погода и вода (Elementalism)

Комфорт (Comfort) меняет температуру выбранных зон до ближайшего восхода или заката. Око бури (Eye of the Storm) защищает выбранные зоны от ненастья до восхода и даёт Укрытие (Cover) и Сокрытие (Concealment) против атак извне. Создать источник (Create Spring) даёт чистую воду до рассвета. Повтор в той же местности доступен после дождя. Player’s Guide 1.4, гл. V, с. 115 и гл. VIII, с. 165. [Решение](../decisions/ADR-0152-elemental-weather.md).

### Чума ржавчины (Plague of Rust)

Потенциал (Potency) ограничивает число обычных предметов одной зоны на Дальней дистанции (Long). Оружие теряет 1 Урон (Damage), часть брони теряет 1 Стойкость (Resilience) до нуля, механизм останавливается. Повторное сотворение уничтожает ранее повреждённый предмет. Подтверждённый обычный ремонт между боями снимает ржавчину. Player’s Guide 1.4, гл. IV, с. 92 и 97–98, гл. VIII, с. 166. [Решение](../decisions/ADR-0151-plague-of-rust.md).

### Яма отчаяния (Pit of Despair)

В выбранной наземной зоне каждый присутствующий проверяет Атлетику (Athletics) против своего эффективного Потенциала (Potency). Успех роняет Ничком (Prone), провал погребает по плечи. Другой боец может выкопать обычное существо проверкой Мощи (Brawn) за действие. Чудовище (Monstrosity) сохраняет атаки и может потратить ход на выход. Срок гибели обычного существа объявляет ведущий. Player’s Guide 1.4, гл. VIII, с. 163. [Решение](../decisions/ADR-0149-pit-of-despair.md).

### Боеприпасы и предметы (Battle Magic)

Поджечь боеприпасы (Ignite Missiles) даёт +1 к Урону (Damage) каждого выстрела из объявленного запаса. Пошатывание (Staggered) или принятая рана (Wound) накладывают Горение (Ablaze). Промах расходует выстрел. Разрушение (Smash) выводит из строя или уничтожает обычный предмет либо его часть по объявленным порогам. Удерживаемый предмет даёт владельцу встречную Атлетику (Athletics). Player’s Guide 1.4, гл. IV, с. 94–95, гл. V, с. 108–110, 119 и 122, гл. VIII, с. 155–157 и 163. [Решение](../decisions/ADR-0148-battle-object-spells.md), [JSON1](../examples/dynamic/README.md#боеприпасы-и-предметы-battle-magic).

### Проклятие и лечение (Battle Magic)

Проклятие трусливого бегства (Curse of Cowardly Flight) затрагивает всех врагов в выбранной зоне. Сначала выполняются доступные Отступления (Give Ground). Затем каждая подверженная цель проверяет Силу воли (Willpower) против собственного эффективного Потенциала (Potency). Остановка кровотечения (Staunch) обрабатывает одну рану или, при Потенциале (Potency) выше числа незаживших ран, исцеляет одну рану без требования Операции (Surgery). Оба заклинания используют Дальнюю дистанцию (Long). Player’s Guide 1.4, гл. VIII, с. 162–163. [Профильные раны и исполнение](../decisions/ADR-0147-cowardly-flight-and-staunch.md).

### Длительные боевые заклинания (Battle Magic)

Дубовый щит (Oaken Shield) защищает колдующего и до Потенциала (Potency) союзников на Короткой дистанции (Short). Быстроногость (Fleetfoot) и Сплочение (Rally) выбирают до Потенциала (Potency) существ в одной зоне в пределах Дальней дистанции (Long). Автоматическая тактика выбирает союзников и отдаёт приоритет тем, кому эффект полезен. Сопротивление магии (Magic Resistance) применяется к каждой выбранной цели. Нулевой итог отменяет эффект. Player’s Guide 1.4, гл. III, с. 78, гл. VIII, с. 162–163. [Длительность и эффекты](magic.md#длительные-формальные-заклинания-formal-spells), [JSON1](../examples/dynamic/README.md#длительные-боевые-заклинания-battle-magic).

В PC/Dynamic JSON1 подключены Lightning Blast и Fire Breath (RULE-SPELL-003, PG1.4 VIII165): полные definitions/CV2/preflight/last-roll Potency и прямой Damage. Lightning Blast:4+Potency, armoured5+Potency; Fire Breath:доPotency разных foes в выбранной Zone,3Damage или4при unarmoured. Fire Breath не поражает союзников именно по своему тексту. Любой допустимый Wizard Level может сотворить CV2 при достаточных накопленных успехах. [Факты/формулы](../../src/towr/domain/pc_magic_source_models.py), [native исполнение](../../src/towr/domain/pc_magic_models.py), [проверки](../../tests/unit/test_pc_magic_execution.py), [публичный вход](../examples/dynamic/README.md#магия-персонажей), [ADR-0120](../decisions/ADR-0120-pc-elemental-magic-in-dynamic-encounters.md). Остальные Elementalism spells не подключены автоматически.

В отдельной M8 family Curse of Cowardly Flight подключён от typed definition/preflight через общий target-scoped casting follow-up и stable Zone context batch к полному узкому effect reducer; Magic Resistance изменяет его Potency на общей target-фазе. Общий Give Ground executor меняет размещение, после чего movement-completion gate требует все успешные spatial results из выбранной Zone до стабильной Willpower-фазы. Preflight проверяет `Zone` и внешний Long Range факт, но выбор Zone, расчёт дальности, создание enemy/path context и выбор destination остаются spatial orchestration. Остальные spells требуют собственных definitions, typed target selection, duration ownership, spatial state, summon/control, object/inventory или campaign effects. Табличный каталог из 42 spells не означает, что общий «универсальный spell interpreter» одобрен архитектурой.

M8: [ADR-0035](../decisions/ADR-0035-cowardly-flight-casting-boundary.md) и [probe](../examples/m8/README.md) описывают первый planned boundary одного Casting-действия с Curse of Cowardly Flight. Input/preflight реализован: [typed модели](../../src/towr/domain/cowardly_flight_casting_models.py) и [23 tests](../../tests/unit/test_m8_cowardly_flight_casting_models.py) проверяют explicit facts, slot/Lore/Miscast threshold и полный target snapshot до RNG. Правила K1 сохранены; [M8 executor](../../src/towr/engine/cowardly_flight_casting.py) теперь связывает один Casting action с WAIT/CAST/pending Miscast и конкретным Curse effect. Result проверяет полные фазовые связи; 26 новых tests. Canonical definition перенесён в domain с прежним rules реэкспортом. Full magic encounter ещё не реализован.

Граница M8 одного Casting-действия закрыта [аудитом ADR-0035](../audits/m8-casting-readiness.md): production-пример, 50 tests M8 и installed wheel проверены. Книжные правила и production-код в аудите не менялись. Полный magic encounter требует следующего контракта.
