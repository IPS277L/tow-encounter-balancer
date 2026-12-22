# Mounts и Vehicles

Источник: `BOOK-PLAYER-GUIDE`, версия 1.4, глава Rules — Mounts & Vehicles, страницы 124–127. Общая область остаётся неполной. Компонент обученной лошади (Horse) имеет один ход всадника, Fast, +1 Resilience и Noble Steed. Применимые зависимости остальных маунтов (Mounts), брони и полёта перечислены в [покрытии](../implementation-coverage.md). Исходная GM-policy ухода после спешивания и принятая позднее политика сохранённого спутника имеют отдельные источники; выбранное поведение не создаёт лишний ход верховой пары. [Исходное решение](../decisions/ADR-0138-all-two-handed-weapons.md), [модель](../../src/towr/domain/pc_mount_models.py), [реальный бой](../../tests/integration/test_pc_mounted_battlefield.py).

## RULE-MOUNT-001 — mounted entity

Обученные mount и rider обычно считаются одной сущностью: используются Characteristics/Skills/Abilities rider с добавленными Abilities mount. Mount не получает отдельный turn. Сложный физический манёвр rider проверяет Athletics, испуг mount — Leadership.

По принятому [C13](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#c13-состояния-маунта-после-remount--принято) состояния (Conditions) всадника и животного сохраняются раздельно. Натиск (Charge) принадлежит всаднику и его оплаченному действию; если после движения атакует животное своей способностью (Ability), Пошатывание (Staggered) атакующего берётся из фактического состояния животного. Совпадение этого состояния со всадником не требуется; источник движения, цель и слот действия остаются прежними.

Rider атакует своим weapon/Abilities либо атакой mount с profile mount. Входящая attack обычно направлена в rider. Только Monstrosity mount можно явно выбрать отдельной целью, после чего оно защищается собственными Abilities.

Dismount возможен в составе move; Prone, стаскивание или провал Athletics при прыжке dismount принудительно. После этого mount становится отдельным GM-controlled участником.

В закрытом исполнении Веры (Faith) принятое C47 реализует настоящее наземное спешивание перед Порогом портала (Portal’s Threshold) в составе одного свободного перемещения. Животное сохраняет исходные ID, здоровье, собственные состояния (Conditions) и отдельную позицию; пеший всадник использует свою скорость без маунта. Талант Снова в седле (Back in the Saddle) для такого сохранения тела не требуется, его особые преимущества не выдаются. Политика ожидания и собственного восстановления (Recover) допускает первый ход животного со следующего раунда; по умолчанию оно не даёт преимущество численности (Outnumbering). Верхом тело по-прежнему не получает отдельную позицию, ход или цель атаки. [Решение C47](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#c47-верховая-пара-и-порог-портала-portals-threshold--принято), [исполнение](../../src/towr/domain/pc_portal_dismount_models.py).

Источник: страница 124.

## RULE-MOUNT-002 — Horse

Horse: `WS 3, BS 0, S 3, T 3, I 3, Ag 4, Re 2, Fel 1`; Speed Fast, Resilience 3, Minion; Hooves `Close, 3d/3, Damage 3`; Protection Athletics `4d/4`.

Noble Steed даёт rider `+1 Resilience`, Speed Fast и на successful Charge против non-Monstrosity применяет Prone до возможного Give Ground. Bretonnian Warhorse игнорирует Agility penalties heavy armour/barding для control/opposition; Elven Steed даёт `+1d` соответствующим Athletics.

Источник: страница 124.

## RULE-MOUNT-003 — rider на Monstrosity

Rider на Monstrosity получает общие свойства Monstrosity, но Attack action имеет особый выбор:

- использовать все attacks профиля Monstrosity; либо
- использовать одну собственную attack и одну attack Monstrosity.

Входящие Wounds применяются к rider по его обычной модели, пока attack явно не нацелена на Monstrosity; в последнем случае используется injury/reaction policy самой Monstrosity. Это уточняет общее правило `RULE-MOUNT-001` и не объединяет Wounds rider и mount.

Источник: Gamemaster’s Guide 1.1, страница 92.

Книжные верховые источники (GM1.1 VII174,177,179–180) подключены. Костяной дракон (Bone Dragon), Грифон (Griffon), Лесной дракон (Forest Dragon) и Виверна (Wyvern) имеют отдельные раны и собственную защиту. Пока маунт присоединён, его положение связано с всадником. Реакция при ударе по всаднику исполняется на фактическом маунте, обычная рана сохраняется на всаднике. При спешивании или гибели всадника живой маунт получает самостоятельный ход со следующего раунда. Отдельная рана маунта может лишить его полёта, а ближайший собственный ход пары требует действительной посадки. Обе ветви атак доступны в Натиске (Charge). Принятые решения, специальные эффекты и текущие границы — [ADR-0185](../decisions/ADR-0185-generated-brutes-and-npc-types.md#верховые-чудовища-mounted-monstrosities).

## RULE-MOUNT-004 — применимые зависимости брони маунтов

Источник: Player’s Guide1.4, IV Clothing & Armour97–98, V Mounted Combat124; Gamemaster’s Guide1.1, VII Bestiary135/175–176.

Конская броня (Barding) — отдельный предмет: +1 защищённости (Resilience) маунту и всаднику, −1d к проверкам Ловкости (Agility). Она доступна лошади (Horse), включая бретонскую боевую лошадь (Bretonnian Warhorse), эльфийского скакуна (Elven Steed) и скелетного скакуна (Skeletal Steed), а также демигрифу (Demigryph) и пегасу (Pegasus). То же ограничение действует для упряжи. Перевозка снятой брони допускается без бонусов. При спешивании вклад маунта и Barding снимается со всадника; его собственная броня (Armour), шлем (Helmet) и щит (Shield) сохраняют отдельные источники.

Бретонская боевая лошадь (Bretonnian Warhorse) отменяет только названные штрафы тяжёлой брони (Heavy Armour)/Barding при управлении и противопоставлениях; полного латного доспеха (Full Plate Armour) это исключение не касается по принятому решению пользователя. Эльфийский скакун (Elven Steed) даёт +1d к соответствующим проверкам Атлетики (Athletics). Скелетный скакун (Skeletal Steed) сохраняет свойства обученной лошади и Пугающий (Frightening): применимый отступивший через Give Ground противник получает Сломлен (Broken), если не защищён Страшным (Fearsome).

Преимущества Demigryph доступны Человеку (Human): Fast, +2 Resilience, отмена штрафов Heavy/Full Plate при верховой езде. Штраф Barding этим исключением не отменяется. В одном действии Атаки (Attack) можно соединить удар всадника и удар когтями (Claws); одна из этих атак становится Мрачной (Grim). Это одно оплаченное действие, не два хода. Fearsome накладывает Broken при применимом Give Ground от атаки демигрифа/всадника. Отдельный Натиск (Charge) не получает бесплатную пару ударов.

Преимущества Pegasus доступны Human/Эльфу (Elf): Fast, +1 Resilience, Полёт (Fly); успешный Charge применяет Падение ничком (Prone) до Give Ground. Fly разрешает вертикальное движение и обход наземных препятствий; из Close с наземным врагом нельзя сразу выйти в воздушную зону (Zone). Применяется реальный бюджет движения.

Исходное условие GM — уход маунта после вынужденного спешивания; принятое сохранение спутника в C11/C47 является отдельной явной политикой сцены. Воздух доступен только при явно включённом `scene.airspace`; иначе сцена наземная. Вынужденное падение приземляет прямо под собой и проходит настоящую проверку Athletics против Hazard с рейтингом GM; провал причиняет рану (Wound) и Prone по PG116. Начальное значение рейтинга2 взято из примера и не задаёт общее правило высоты. [Контракт и решения](../decisions/ADR-0139-all-armour-and-protection.md), [фактическое покрытие](../implementation-coverage.md).

## RULE-VEHICLE-001 — управление и turn

Vehicle без driver не движется/не действует. Обычно Test не нужна; на пределе применяется контекстный driving Skill/Lore. В battle driver перемещает vehicle со всеми animals/passengers своим free move либо Manoeuvre; Athletics заменяется driving Skill. Только один driver и одно движение vehicle за turn.

Driver атакует своим weapon, attack тянущего animal либо profile vehicle; Ram доступен только при Charge. Attacker выбирает видимого passenger либо vehicle/animals. Prone passenger может упасть согласно закреплению.

Коллективный Порог портала (Portal’s Threshold), PG1.4 V125, VII145 и GM1.1 VII135,168: свободное перемещение (Free Move), манёвр (Manoeuvre) и таран (Ram) используют собственную скорость транспорта и подтверждённые сухопутные пути. Каждое тело экипажа и упряжи независимо проверяется по своей природе. Скелетная лошадь (Skeletal Steed) не пересекает действующую линию; разумная нежить проходит встречную проверку Воли (Willpower). При отказе весь транспорт сохраняет достигнутое положение и оплачивает попытку, недостигнутый таран отменяется. Истощение (Drained) принадлежит телу, действительно пересёкшему границу. Полный состав упряжи, стороны и геометрия обязательны. [Принятое решение](../decisions/ADR-0185-generated-brutes-and-npc-types.md#коллективный-порог-портала-portals-threshold--принято).

Посадка и сход у Порога портала (Portal’s Threshold), PG1.4 V124–125, VII145: по принятому решению требуют подтверждённой одинаковой стороны шасси и участника для каждой линии в зоне. Сторона шасси сохраняется после ухода экипажа; начальная сторона выводится из присоединённого пассажира, водителя или упряжи. Посадка расходует Восстановление (Recover), сход — свободное перемещение (Free Move). Пересечение выполняется отдельной обычной фазой движения. Неизвестная сторона исключает контакт.

В водной зоне (Water) сухопутный транспорт движется по подтверждённому сухому пути с обычной скоростью, проверками управления и коллективным префиксом (PG1.4 V114–116,125). Посадка и сход требуют сухого положения экипажа и шасси; водные опасности не достигают сухого участка. [Решение](../decisions/ADR-0185-generated-brutes-and-npc-types.md#сухое-движение-в-водных-зонах-water--принято).

В текущем сценарии ведущий объявляет переход колесницы (Chariot) через смежные наземные зоны со сложной местностью (Difficult Terrain) и подтверждает полный упряжный состав. Водитель и один или два пассажира — настоящие бойцы одной стороны. Если все на месте, водитель тратит Манёвр (Manoeuvre) и свободное перемещение на проверку Ловкости рук (Dexterity). При успехе участники вместе занимают конечную зону. При провале они остаются в исходной зоне. [Объявление сценария](../examples/dynamic/README.md#управление-колесницей-chariot).

Источник — Player’s Guide 1.4, гл. V, с. 124–126.

### Помощь (Help) при управлении

Союзник может потратить Помощь (Help) с подтверждённым ведущим навыком. Кубики получает одна предстоящая проверка управления: Ловкость рук (Dexterity) для объявленного перехода колесницы (Chariot) либо Атлетика (Athletics) на подходящем верховом Манёвре (Manoeuvre). В текущем бою поддержаны дальний Натиск (Charge), дополнительный переход Бега (Run) и пересечение сложной местности (Difficult Terrain) в составе этих действий. Успешная проверка сохраняет применение Осторожного управления (Steer Clear) по собственному источнику таланта.

Источники — Player’s Guide 1.4, гл. III, с. 73 и 80, гл. V, с. 108, 115–117 и 123–126. [Контракт Помощи (Help)](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#помощь-при-управлении-скакуном-steed-и-колесницей-chariot).

## RULE-VEHICLE-002 — Damage, Faults и wreck

Attack по vehicle unopposed: любой success — hit. Vehicle immune ко всем Conditions кроме Ablaze. Damage должен превышать Resilience и тогда создаёт один Fault; `ignores armour` вместо обычной семантики даёт `+1 Damage` armoured vehicle.

При достижении Max Faults vehicle wrecked: все на борту получают Staggered+Prone, а при движении делают Endurance против Hazard (2). Иначе бросается `1d10` Fault:

- `1–3` Scratched Paintwork — superficial;
- `4–5` Rough Ride — каждый passenger Endurance или Staggered;
- `6–7` Lost Luggage — GM выбирает trapping/Asset, свободные руки могут поймать Dexterity;
- `8–9` Fallen Passenger — случайный passenger Staggered+Prone и при скорости Endurance Hazard (2);
- `10` Locomotive Failure — Speed на step ниже; уже Slow перестаёт двигаться.

Bonus dice Wounds Table не влияют на Fault roll. Repair в downtime оплачивается; в adventure подходящий Lore+tools и несколько часов могут позволить Toil снять Fault(s).

Источник: страница 125.

## RULE-VEHICLE-003 — profiles

| Vehicle | Animals / occupants | Speed | Resilience | Max Faults | Ram |
|---|---:|---|---:|---:|---:|
| Trade cart | 1 / 6 | Normal | 5 | 3 | 3 |
| Light chariot | 2 / 2 | Fast | 6 armoured | 4 | 4 |
| Chariot | 2+ / 3 | Fast | 7 armoured | 5 | 5 |
| Personal coach | 2 / 6 | Fast | 5 | 4 | 4 |
| Stagecoach | 2+ / 8 | Fast | 6 | 4 | 5 |
| Travelling stage | 2 / 6 | Normal | 5 | 5 | 3 |
| Baggage wagon | 2+ / 8 | Normal | 5 | 6 | 3 |

Missing animal снижает carriage Speed на step; Slow затем не движется. Enclosed carriage защищает passengers от ranged пока не потерял все Wounds (то есть не wrecked); open platform обычно даёт cover. Ram использует Dexterity driver.

| Boat | Occupants | Row/Sail crew | Speed | Resilience | Max Faults | Ram |
|---|---:|---|---|---:|---:|---:|
| Rowboat | 3 | 1 / n/a | Slow row | 6 | 2 | n/a |
| River ferry | 12 | 2 / n/a | Slow row | 6 | 3 | 3 |
| River barge | 8 | 4 / 3 | Slow row/sail | 6 | 4 | 4 |
| Patrol boat | 15 | 12 / 4 | Normal row/sail | 9 armoured | 5 | 5 |
| Longboat | 32 | 30 / 4 | Fast row, Normal sail | 7 armoured | 5 | 6 |
| Trade cog | 15 | n/a / 8 | Fast sail | 8 | 6 | 5 |
| War galley | 50 | 30 / 16 | Fast sail, Normal row | 10 armoured | 8 | 6 |

Недостаточный dedicated crew запрещает движение. Rowing накладывает Drained без exceptional strength/breaks; weather может снижать sail Speed. Большие boats сами могут быть Zones.

Источник: страницы 126–127.
