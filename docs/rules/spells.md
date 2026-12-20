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

Подключены все четыре уровня с обязательным `tier` в общем объявлении. Старшие уровни используют книжный порог Мага (Wizard) и фактически известное Знание магии (Magic Lore). Cardinal может охватить Близкую группу (Close) от опорной цели. Advanced и Master могут охватить основную зону (Zone). Дополнительные состояния и раны проходят обычные боевые обработчики. Ведущий может задать мастерскую базу от 12. Повествовательное объявление связывает текст, цель, дату выпуска и, если указан, срок. [Решения](../decisions/ADR-0164-improvised-spell-tiers.md), [JSON1](../examples/dynamic/README.md#старшие-уровни-импровизации).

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
| Билокация (Bilocation) | 5 | сам колдующий (You) / Близкая (Close) / бой (Battle) | Оба тела действуют. Физически взаимодействовать за ход может одно. Первая рана (Wound) или смерть раскрывает иллюзию. Резерв осечки (Miscast Pool) общий, Осечка (Miscast) происходит в обеих точках. Повтор запрещён до конца боя. Player’s Guide 1.4, гл. VIII, с. 168. |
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

По согласованному решению успешное Рассеивание (Dispelling) Билокации (Bilocation) сохраняет тело, назначенное для физического взаимодействия в текущем раунде, и снова разрешает выпуск. Раскрытие от раны (Wound) или гибели сохраняет запрет до конца боя. Источник — Player’s Guide 1.4, гл. III, с. 74 и гл. VIII, с. 168. [Решение](../decisions/ADR-0158-bilocation.md).

Оба тела используют собственное попутное перемещение и проходят фактические Опасности (Hazards) маршрута. При Пороге портала (Portal’s Threshold) ведутся стороны и Истощение (Drained) каждого тела. Тело без права физического взаимодействия может достать общий гримуар (Grimoire), который маг несёт, и провести свою Проверку колдовства (Casting Test). Передача книги через Фамильяра (Familiar) производится на этапе тела с правом взаимодействия. Player’s Guide 1.4, гл. V, с. 115–116, гл. VII, с. 145 и гл. VIII, с. 160 и 168. [Решение](../decisions/ADR-0158-bilocation.md).

Тело без права физического взаимодействия может потратить своё действие на Бег (Run), «Двигаться осторожно» (Move Carefully) или Восстановление (Recover) на себе. Обычное Восстановление снимает устранимое Пошатывание (Staggered), Падение (Prone) и один кубик общего Резерва осечки (Miscast Pool). Альтернативное Восстановление тратит действие на проверку для снятия одного состояния (Condition). Если тело накапливало успехи и вместо Колдовства (Casting) выполнило другое действие, пропуск даёт один кубик в общий резерв. Player’s Guide 1.4, гл. V, с. 117–118, 122–123 и гл. VIII, с. 156, 168. [Решение](../decisions/ADR-0158-bilocation.md).

Оба тела могут «Двигаться тихо» (Move Quietly). Проверка Скрытности (Stealth) относится к телу, которое её прошло. После успеха оно использует своё свободное перемещение и укрытие (Cover) или сокрытие (Concealment). При смене действующего тела преимущество скрытой атаки остаётся у тела, занявшего укрытие. Для обработки собственной раны (Treat a Wound) оба тела используют одну запись раны (Wound), реальные принадлежности и обычную проверку Вспоминания (Recall) либо автоматический успех за Анатомию (Anatomy Lore). Player’s Guide 1.4, гл. V, с. 117–118, 121 и гл. VIII, с. 168. [Решение](../decisions/ADR-0158-bilocation.md).

Прицеливание (Aim) и платная Перезарядка (Reload) доступны обоим телам. Только прицелившееся тело получает бонус к своему следующему дальнему выстрелу по выбранной цели. Удерживаемое оружие сохраняет один прогресс Перезарядки (Reload), и его готовность сразу видна обоим телам. Player’s Guide 1.4, гл. IV, с. 94, гл. V, с. 116 и гл. VIII, с. 168. [Решение](../decisions/ADR-0158-bilocation.md).

В общем бою Огненный шар (Fireball), Огненное дыхание (Fire Breath) и Порыв ветра (Wind Blast) определяют попадание по позиции каждого тела Билокации (Bilocation). Если первое воздействие раскрывает одно тело, последующие воздействия на него пропускаются. Выжившее тело получает назначенные ему Урон (Damage) и состояния (Conditions). Источник — Player’s Guide 1.4, гл. VIII, с. 162, 165–166 и 168. [Решение](../decisions/ADR-0158-bilocation.md).

Сверкающая мантия (Glittering Robe) выигрывает положительные ничьи во встречной проверке против атаки. Скрытность (Stealth) под мантией автоматически даёт ноль успехов. Лезвие разума (Mind Razor) наносит `3 + Potency` Урона (Damage) сквозь броню (Armour). Затем цель проходит Силу воли (Willpower) против Сломленного духа (Broken). Психологический иммунитет (Psychological Immunity) блокирует обе части. Player’s Guide 1.4, гл. V, с. 109 и 119, гл. VIII, с. 169–170. Gamemaster’s Guide 1.1, гл. VII, с. 130 и 168. [Решение](../decisions/ADR-0154-robe-and-mind-razor.md).

Кристальная преграда (Column of Crystal) перекрывает видимость и добровольный проход через выбранную границу. Принудительное движение проходит, дальняя атака по объявленной известной позиции Мрачная (Grim), а переход самого колдующего прекращает эффект. Мерцающий зверь (Shimmering Beast) движется по объявлению ведущего. Видимого Зверя распознают попутной проверкой Бдительности (Awareness) против Потенциала (Potency). Объявленная рукопашная атака или Стрельба (Shooting) по Зверю использует обычный слот и расход оружия. Player’s Guide 1.4, гл. III, с. 81 и гл. VIII, с. 168 и 170. [Решение](../decisions/ADR-0155-spatial-illusions.md).

Дружеское лицо (Friendly Face) даёт колдующему Потенциал (Potency) кубиков в объявленной проверке Общительности (Fellowship) перед очарованным собеседником. Для снятия Маг (Wizard) сначала обнаруживает ложную память Бдительностью (Awareness). Золото дураков (Fool’s Gold) меняет вид предмета до конца боя, распознавание учитывается отдельно по наблюдателям. Очарование (Glamour) даёт назначенный модификатор в пределах Потенциала (Potency) и с подходящей одеждой меняет воспринимаемое общественное положение (Status) на одну ступень. Player’s Guide 1.4, гл. III, с. 74 и 81, гл. VIII, с. 168–169. [Решение](../decisions/ADR-0156-social-illusions.md).

Бросить голос (Throw Voice) переносит мгновенную реплику в выбранную зону. Дальность увеличивается от Средней (Medium) на одну зону за Потенциал (Potency). Видение Морра (Morr’s Apparition) использует 3d10 для мнимой раны (Wound) персонажа и объявленную реакцию. Распознавание использует Силу воли (Willpower) в конце хода. Близкий союзник может потратить действие на Лидерство (Leadership). Обе проверки требуют успехов по Потенциалу (Potency). Player’s Guide 1.4, гл. VIII, с. 170, приложение, с. 190–191. [Решение](../decisions/ADR-0157-voice-and-apparition.md).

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

Источник — Player’s Guide 1.4, гл. VIII, с. 172–174.

В общем бою Уничтожение нежити (Destroy Undead) применяет одно последствие к каждой подтверждённой цели. Прямое уничтожение оставляет ноль новых ран (Wounds). Урон (Damage) для разумной нежити и Чудовищ (Monstrosities) проходит обычную Стойкость (Resilience). Танец Ванхеля (Vanhel’s Danse Macabre) повышает Скорость (Speed) Скелета (Skeleton) или Зомби (Zombie) на один шаг до Быстрой (Fast) и добавляет +1d к атакам Ближнего боя (Melee). Каждый источник действует и рассеивается отдельно. [Решение](../decisions/ADR-0159-necromancy-undead-creatures.md).

Последний акт (The Final Act) воспроизводит объявленные действия доступных останков. Поднять мёртвых (Raise the Dead) создаёт полноправных участников с книжным профилем Скелета (Skeleton Warrior), ограничивая число целей свободными местами управления. Срок, Рассеивание (Dispelling) и Порча (Corruption) привязаны к фактическому выпуску. Player’s Guide 1.4, гл. VIII, с. 172–173. Gamemaster’s Guide 1.1, гл. V, с. 71–72 и гл. VII, с. 168. [Решение](../decisions/ADR-0161-necromancy-confirmed-remains.md).

Живительную кровь (Invigorating Vitae) выпивает сам маг за Восстановление (Recover). Она снимает устранимые Истощение (Drained) и Обременение (Burdened), обрабатывает открытые записи ран (Wounds), а объявленная Порча (Corruption) учитывается при фактическом питье. Кричащий череп (Screaming Skull) атакует голосом мага в его ход. При попадании остаётся Горение (Ablaze), даже если Стойкость (Resilience) остановила рану. Атака (Attack) по самому черепу разрушает его одним успехом. Player’s Guide 1.4, гл. V, с. 116–122 и гл. VIII, с. 172–173. Gamemaster’s Guide 1.1, гл. V, с. 71–72. [Решение](../decisions/ADR-0162-necromantic-items.md).

Проклятие лет (Curse of Years) записывает бросок и накопленный возраст. Срок Истощения (Drained) зависит от объявленного порога. Сеанс украденного голоса (Seance of the Stolen Voice) проверяет удерживаемый предмет и разыгрывает объявленные вопросы в пределах Потенциала (Potency). Призрачный скакун (Spectral Steed) использует обычную посадку и полёт при подтверждённой видимости Моррслиба (Morrslieb). Его исчезновение в воздухе запускает обычное падение. Player’s Guide 1.4, гл. V, с. 115–118 и 123–124, гл. VIII, с. 172–173. [Решение](../decisions/ADR-0163-ageing-seance-and-spectral-steed.md).

До начала боя ведущий может подтвердить прежние результаты Проклятия лет (Curse of Years) в `initial_ageing` и действующую потерю голоса от Сеанса украденного голоса (Seance of the Stolen Voice) в `initial_stolen_voices`. Прибавленные годы, независимые причины Истощения (Drained), окончание боя и восход Маннслиба (Mannslieb) используют общие владельцы. Player’s Guide 1.4, гл. VIII, с. 172–173. [Решение](../decisions/ADR-0163-ageing-seance-and-spectral-steed.md#старение-и-потеря-голоса-к-началу-боя).

## Реализационная граница

Обитатели глубин (The Dwellers Below) используют общую проверку Сложной местности (Difficult Terrain) и блокируют подъём из положения Ничком (Prone), пока боец в действующей зоне. Подтверждённая гибель в зоне добавляет в журнал запись погребения. Лик смерти (Face of Death) накладывает Сломленный дух (Broken) после фактического Отхода (Give Ground) от Ближнего боя (Melee) или Мощи (Brawn). Наибольший применённый Потенциал (Potency) задаёт порог собственной Силы воли (Willpower) и Лидерства (Leadership) союзника. Player’s Guide 1.4, гл. V, с. 114–123 и гл. VIII, с. 172. [Решение](../decisions/ADR-0160-necromancy-terrain-and-fear.md).

### Мгновенные боевые заклинания (Formal Spells)

Огненный шар (Fireball) поражает цель и всех существ на Ближней дистанции (Close) от неё. Урон (Damage) `5 + Potency` считается по каждому существу. Все затронутые, кроме Чудовищ (Monstrosities), оказываются Ничком (Prone) до расчёта последствий урона. Самовозгорание (Spontaneous Combustion) накладывает Горение (Ablaze). Рейтинг периодической Опасности (Hazard) равен эффективному Потенциалу (Potency). Для предмета Потенциал (Potency) должен достигнуть объявленного порога размера. Порыв ветра (Wind Blast) действует на всех не укрытых от ветра существ в связной группе зон, числом до Потенциала (Potency), в пределах Дальней дистанции (Long). Сопротивление магии (Magic Resistance) при нуле отменяет воздействие на конкретное существо. Источники — Player’s Guide 1.4, гл. III, с. 78, гл. V, с. 119 и 122–123 и гл. VIII, с. 162 и 166. [Решение](../decisions/ADR-0145-instant-formal-spells.md), [ввод](../examples/dynamic/README.md#мгновенные-боевые-заклинания-formal-spells).

### Погода и вода (Elementalism)

Комфорт (Comfort) меняет температуру выбранных зон до ближайшего восхода или заката. Око бури (Eye of the Storm) защищает выбранные зоны от ненастья до восхода и даёт Укрытие (Cover) и Сокрытие (Concealment) против атак извне. Создать источник (Create Spring) даёт чистую воду до рассвета. Повтор в той же местности доступен после дождя. Player’s Guide 1.4, гл. V, с. 115 и гл. VIII, с. 165. [Решение](../decisions/ADR-0152-elemental-weather.md).

### Чума ржавчины (Plague of Rust)

Потенциал (Potency) ограничивает число обычных предметов одной зоны на Дальней дистанции (Long). Оружие теряет 1 Урон (Damage), часть брони теряет 1 Стойкость (Resilience) до нуля, механизм останавливается. Повторное сотворение уничтожает ранее повреждённый предмет. Подтверждённый обычный ремонт между боями снимает ржавчину. Player’s Guide 1.4, гл. IV, с. 92 и 97–98, гл. VIII, с. 166. [Решение](../decisions/ADR-0151-plague-of-rust.md).

Начальные материальные последствия Чумы ржавчины (Plague of Rust), Разрушения (Smash) и Самовозгорания (Spontaneous Combustion) сохраняют подтверждённое повреждение, утрату функции, горящие предметы и действующее Горение (Ablaze). Оружие, броня, щит и Конская броня (Barding) используют общие правила инвентаря, реального рейтинга Опасности (Hazard) и снятия состояния. Player’s Guide 1.4, гл. V, с. 122, гл. VIII, с. 163 и 166. [Ввод JSON1](../examples/dynamic/README.md#начальные-материальные-последствия).

### Яма отчаяния (Pit of Despair)

В выбранной наземной зоне каждый присутствующий проверяет Атлетику (Athletics) против своего эффективного Потенциала (Potency). Успех роняет Ничком (Prone), провал погребает по плечи. Другой боец может выкопать обычное существо проверкой Мощи (Brawn) за действие. Чудовище (Monstrosity) сохраняет атаки и может потратить ход на выход. Срок гибели обычного существа объявляет ведущий. Player’s Guide 1.4, гл. VIII, с. 163. [Решение](../decisions/ADR-0149-pit-of-despair.md).

В начале боя погребённые могут быть объявлены ведущим через `initial_pit_burials`. Результат прежней проверки подтверждён, а дальнейшие действия и освобождение используют тот же источник погребения. Остаток срока задаётся каждому обычному существу отдельно; при отсутствии срока гибель не назначается. [Ввод JSON1](../examples/dynamic/README.md#начальное-погребение-в-яме-отчаяния).

### Боеприпасы и предметы (Battle Magic)

Поджечь боеприпасы (Ignite Missiles) даёт +1 к Урону (Damage) каждого выстрела из объявленного запаса. Пошатывание (Staggered) или принятая рана (Wound) накладывают Горение (Ablaze). Промах расходует выстрел. Разрушение (Smash) выводит из строя или уничтожает обычный предмет либо его часть по объявленным порогам. Удерживаемый предмет даёт владельцу встречную Атлетику (Athletics). Player’s Guide 1.4, гл. IV, с. 94–95, гл. V, с. 108–110, 119 и 122, гл. VIII, с. 155–157 и 163. [Решение](../decisions/ADR-0148-battle-object-spells.md), [JSON1](../examples/dynamic/README.md#боеприпасы-и-предметы-battle-magic).

### Проклятие и лечение (Battle Magic)

Проклятие трусливого бегства (Curse of Cowardly Flight) затрагивает всех врагов в выбранной зоне. Сначала выполняются доступные Отступления (Give Ground). Затем каждая подверженная цель проверяет Силу воли (Willpower) против собственного эффективного Потенциала (Potency). Остановка кровотечения (Staunch) обрабатывает одну рану или, при Потенциале (Potency) выше числа незаживших ран, исцеляет одну рану без требования Операции (Surgery). Оба заклинания используют Дальнюю дистанцию (Long). Player’s Guide 1.4, гл. VIII, с. 162–163. [Профильные раны и исполнение](../decisions/ADR-0147-cowardly-flight-and-staunch.md).

### Длительные боевые заклинания (Battle Magic)

Дубовый щит (Oaken Shield) защищает колдующего и до Потенциала (Potency) союзников на Короткой дистанции (Short). Быстроногость (Fleetfoot) и Сплочение (Rally) выбирают до Потенциала (Potency) существ в одной зоне в пределах Дальней дистанции (Long). Автоматическая тактика выбирает союзников и отдаёт приоритет тем, кому эффект полезен. Сопротивление магии (Magic Resistance) применяется к каждой выбранной цели. Нулевой итог отменяет эффект. Player’s Guide 1.4, гл. III, с. 78, гл. VIII, с. 162–163. [Длительность и эффекты](magic.md#длительные-формальные-заклинания-formal-spells), [JSON1](../examples/dynamic/README.md#длительные-боевые-заклинания-battle-magic).

В PC/Dynamic JSON1 подключены Lightning Blast и Fire Breath (RULE-SPELL-003, PG1.4 VIII165): полные definitions/CV2/preflight/last-roll Potency и прямой Damage. Lightning Blast:4+Potency, armoured5+Potency; Fire Breath:доPotency разных foes в выбранной Zone,3Damage или4при unarmoured. Fire Breath не поражает союзников именно по своему тексту. Любой допустимый Wizard Level может сотворить CV2 при достаточных накопленных успехах. [Факты/формулы](../../src/towr/domain/pc_magic_source_models.py), [native исполнение](../../src/towr/domain/pc_magic_models.py), [проверки](../../tests/unit/test_pc_magic_execution.py), [публичный вход](../examples/dynamic/README.md#магия-персонажей), [ADR-0120](../decisions/ADR-0120-pc-elemental-magic-in-dynamic-encounters.md). Остальные заклинания Стихийной магии (Elementalism) описаны выше и подключены через собственные факты сцены и обработчики.

В отдельной M8 family Curse of Cowardly Flight подключён от typed definition/preflight через общий target-scoped casting follow-up и stable Zone context batch к полному узкому effect reducer; Magic Resistance изменяет его Potency на общей target-фазе. Общий Give Ground executor меняет размещение, после чего movement-completion gate требует все успешные spatial results из выбранной Zone до стабильной Willpower-фазы. Preflight проверяет `Zone` и внешний Long Range факт, но выбор Zone, расчёт дальности, создание enemy/path context и выбор destination остаются spatial orchestration. Остальные spells требуют собственных definitions, typed target selection, duration ownership, spatial state, summon/control, object/inventory или campaign effects. Табличный каталог из 42 spells не означает, что общий «универсальный spell interpreter» одобрен архитектурой.

M8: [ADR-0035](../decisions/ADR-0035-cowardly-flight-casting-boundary.md) и [probe](../examples/m8/README.md) описывают первый planned boundary одного Casting-действия с Curse of Cowardly Flight. Input/preflight реализован: [typed модели](../../src/towr/domain/cowardly_flight_casting_models.py) и [23 tests](../../tests/unit/test_m8_cowardly_flight_casting_models.py) проверяют explicit facts, slot/Lore/Miscast threshold и полный target snapshot до RNG. Правила K1 сохранены; [M8 executor](../../src/towr/engine/cowardly_flight_casting.py) теперь связывает один Casting action с WAIT/CAST/pending Miscast и конкретным Curse effect. Result проверяет полные фазовые связи; 26 новых tests. Canonical definition перенесён в domain с прежним rules реэкспортом. Full magic encounter ещё не реализован.

Граница M8 одного Casting-действия закрыта [аудитом ADR-0035](../audits/m8-casting-readiness.md): production-пример, 50 tests M8 и installed wheel проверены. Книжные правила и production-код в аудите не менялись. Полный magic encounter требует следующего контракта.
