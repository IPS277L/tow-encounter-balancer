# Раны и состояния

Чудесное исцеление Шалльи (Miracle of Shallya), PG1.4 VII149, сохраняет собственный тип тела: выбранные записи ран (Wounds) у Character либо явное числовое восстановление Profile. Новые получатели связаны с настоящим сохранённым маунтом, оплаченной молитвой или прибывшим подкреплением по [C56](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#c56-получатель-исцеления-среди-новых-тел--принято). Ссылка не создаёт тело, не возвращает ушедшего и не воскрешает подтверждённо погибшего; исходный сценарий не переписывается.

Профильные последствия определяются текущим числом ран: GM1.1 VII93 (Understanding NPC Profiles), VII136 (White Wolf) и VII175 (Demigryph). После законного исцеления `1→0` прекращается собственная причина Истощён (Drained) Белого волка (White Wolf), включая оплаченный призыв, и Демигрифа (Demigryph); при `2→1` у Демигрифа она остаётся. Это применение общей семантики таблицы, а не новая универсальная процедура Recover. Реальные независимые причины сохраняют Drained; прочие состояния автоматически не снимаются. Повторное получение раны снова включает свой диапазон. Транспорт хранит только разрешение GM, а завершённый переход — выбранное реальное тело, исходные раны и отдельные причины состояний.

M12 подключает все PC Wounds11–23 к ограниченному melee owner с выбранным продолжением боя, bound body/hand consequences, Critical end phase и живыми Defenceless turns. [Контракт ADR-0068](../decisions/ADR-0068-pc-heavy-wound-continuation.md), [текущий пример](../examples/m12/README.md). Лечение/campaign не добавлены; старые M8 записи ниже сохраняют свои исторические границы.

2026-11-03: [generation шаг ADR-0058](../decisions/ADR-0058-crushed-rib-generation-and-magic-json-v5.md) сохраняет отдельное Crushed Rib разрешение во всех подходящих generated subsets. Книжная механика, native57 injury/phase scope и обязательные последствия неизменны. [Finite proof](../examples/m8/crushed_rib_transport_contract_probe.py) исполняет настоящий generator и native runner; wire5 остаётся manual oracle до codec/schema реализации.

[ADR-0057](../decisions/ADR-0057-native-crushed-rib-continuation.md) реализует native включение56: независимый opt-in, actual next Protection/Casting из собственного prefix, первый полный consuming witness и обязательные pending до следующего context. [Actual274d10/приёмка](../audits/m8-native-crushed-rib-readiness.md). Нового правила/расширения injury scope нет. [Исторический59d10](../examples/m8/crushed_rib_native_contract_probe.py) отделяет standalone compatibility от membership и теперь проверяет отказ для закрытого permission gap. None/native generation/JSON границы сохраняются.

[ADR-0056](../decisions/ADR-0056-source-bound-crushed-rib-owner-bridge.md) реализует ручной typed M8 bridge: actual Protection completion до Stagger/Wound consequences, actual Casting completion до pool/follow-ups, полный pre/post-Test owner и первый consumed witness для remaining Drained. [Actual63d10/приёмка](../audits/m8-crushed-rib-owner-readiness.md). Новая рана после Test сохраняется и останавливает узкий последующий context; новая10 не расходуется предыдущей Protection. Strict source/Result/apply закрывают stripped10 и missing-context bypass. Native dispatcher/journal/policy подключены отдельным57; K1 scope55 ниже сохранён.

## Crushed Rib10: ближайшая Test и длительный Drained

Статус: K1 ordinary/Casting next-Test consumer [ADR-0055](../decisions/ADR-0055-source-bound-crushed-rib-test.md) реализован; [actual пример](../examples/m8/crushed_rib_test.py) и [installed audit](../audits/m8-crushed-rib-test-readiness.md) проверены; full4110tests/33known errors/0failures завершён.

Crushed Rib создаёт два независимых эффекта: ближайшая Test становится Grim; Drained от этой раны действует до treatment. Ближайшей может оказаться Protection до собственного Casting. Подготовка или объявление действия ещё не являются Test; Wounds Table dice и действия без Test не расходуют NEXT_TEST. Провал и нулевые первоначальные успехи не отменяют факт выполненной проверки. Несколько Grim не складываются; после расхода одноразового effect Drained и запись Wound сохраняются.

Первый контракт55 ограничен одной canonical resolved/untreated/unhealed rolled10 и ordinary/Casting K1 Test. Несколько pending10, treatment/healing, Fate/Lucky/Talent proofs и coexistence9/6 не открываются автоматически. Полный M8-owner и журнал ещё не связываются новым consumer; [actual consumer33d10](../examples/m8/crushed_rib_test.py) использует preparation/completion/apply55, а исторический finite proof40d10 сохраняет свой помеченный ручной injury-only oracle. M8 сохраняет ACTOR_INJURY stop.

Источники: BOOK-PLAYER-GUIDE1.4, гл.V Grim & Glorious108 / Attack Tests118 / Conditions, Drained123; гл.VIII Casting156–157; приложение Wounds Table190, строка10. BOOK-GM-GUIDE1.1, гл.VII Champions92. Связанные правила: RULE-HEALTH-005/008, RULE-TEST-004, RULE-MAGIC-004. Общая cancellation алгебра не означает поддержку Fate в первом consumer.

## Доставка native permission: контракт ADR-0054

[ADR-0054](../decisions/ADR-0054-repeated-leg-spasm-generation-and-magic-json-v4.md) передаёт native53 permission через matching generation assertion и Magic JSON4. Новое nullable разрешение требует base stationary policy; Miscast независим. Правила/источники и scope stand52 прежние: третья9, несовместимые6/Wind при stand и другие consumers не добавлены. JSON1/2/3 новое поле запрещают даже null и отказывают при encoding native nonNone.

## Native повторный stand, ADR-0053

[ADR-0053](../decisions/ADR-0053-native-repeated-leg-spasm-continuation.md) включает existing52 в runner при отдельной explicit permission и точных journal witnesses. Нормативные источники/Rule IDs строки9 прежние, нового поведения сверх52 нет. Один repeated stand снимает только новый Prone cause; terrain/history остаются, третья9 даёт stop. Поддержанная Wound6 после stand сохраняет expiry через49. Прежняя stationary policy/None сохраняют свои stops; [аудит](../audits/m8-native-repeated-leg-spasm-readiness.md).

## Повторная Leg Spasm: контракт ADR-0052

Уточнение существующих RULE-HEALTH-005/008 и RULE-COMBAT-014, источник BOOK-PLAYER-GUIDE1.4, гл.V Free Actions116/Conditions122/Prone123 и приложение Wounds Table190; BOOK-GM-GUIDE1.1, гл.VII Champions92. Новая9 снова даёт Prone; предыдущая9 после stand сохраняет только terrain. Один self-stand снимает Condition, расходует одну free move при отсутствии enemy Close и не отменяет terrain до treatment. [ADR-0052](../decisions/ADR-0052-source-bound-repeated-leg-spasm-stand.md) реализован отдельным low-level переходом с доказанными old/new causes, [actual пример и аудит](../audits/m8-repeated-leg-spasm-stand-readiness.md). Automatic runner/policy и старые48/49 validators не расширены; arbitrary Prone causes этим не разрешаются.

## Native policy для существующих consumers, ADR-0050

[ADR-0050](../decisions/ADR-0050-native-stationary-wound-policy.md) подключает stand48/context49 к journal/diagnosis/runner только при отдельной native policy. Источники PG1.4 Rules115–116/119/121–123, Magic156–157/159, Wounds190; GM1.1 Champions92. Canonical first9 stand тратит free move; terrain и Wounds остаются, Give Ground запрещён, Drained6 истекает по bound clock. Повторная9 после уже снятого cause, Wind Prone при terrain и другие раны не становятся supported. Generation/JSON разрешение policy отдельно; Rule IDs/house rules не добавляются.

## Stationary Leg Spasm и Give Ground, ADR-0049

Источник: BOOK-PLAYER-GUIDE1.4, гл.V Rules / Difficult Terrain115, Attack Tests118/Giving Ground119, Conditions122/Drained123; приложение Wounds Table190, строки6/9; BOOK-GM-GUIDE1.1, гл.VII Champions92. После stand terrain9 сохраняется; обычный stationary Test не является crossing. Give Ground через эту местность запрещён до treatment, хотя ordinary movement имеет собственный Athletics/terrain путь. Drained6 снимается только в конце следующего собственного хода при отсутствии другого сохраняющегося источника, не вместе с terrain. Все Wound records и их provenance остаются.

[ADR-0049](../decisions/ADR-0049-stationary-leg-spasm-continuation.md) задаёт typed full-owner admission для Casting/Protection/end, canonical active/expired6, строгий факт отсутствия внешних causes и normal Tests без бонусов/Glorious/Fate. Low-level consumer реализован; [actual mixed flow и installed check](../audits/m8-stationary-leg-spasm-readiness.md) прошли, full regression завершена без новых errors/failures. Automatic policy/runner, movement/Give Ground execution и wire propagation не включаются. Это уточнение существующих RULE-HEALTH-003/005/008, не новое house rule.

## Уточнение RULE-HEALTH-005/008: Leg Spasm9

Источник: BOOK-PLAYER-GUIDE1.4, приложение / Wounds Table190; гл.V Rules / Free Actions116, Conditions122, Prone123. Leg Spasm даёт Prone, явно снимаемый free move либо Recover, и отдельное ограничение Difficult Terrain до treatment. Self-stand без enemy Close расходует free movement вместо перемещения; он не лечит/заживляет Wound и не отменяет ограничение движения. Это специальное разрешение строки9, не общий обход ongoing Wound causes. Crushed rib10 (next-Test Grim), Torn leg13 (Critical при снятии Prone до лечения) и Shattered knee17 требуют иных consumers.

K1 canonical effects уже реализованы. [ADR-0048](../decisions/ADR-0048-source-bound-leg-spasm-stand.md) реализует отдельный full-owner self-stand с exact wound/effect provenance; реализация и [public/installed/full audit](../audits/m8-leg-spasm-stand-readiness.md) завершены. [Actual-bound example](../examples/m8/leg_spasm_stand.py) вызывает новый полный переход. [Finite proof](../examples/m8/leg_spasm_contract_probe.py) воспроизводит текущий честный actor-injury stop и отдельный K1 primitive. Automatic runner, Casting/Protection/end-turn с retained restriction, treatment и crossing Difficult Terrain этим контрактом не открыты.

Источник: `BOOK-PLAYER-GUIDE`, преимущественно страницы 74, 110, 119–123, 136 и 190–191. Статус: Staggered, базовая Wound policy, эффекты строк таблицы, Recover treatment, три healing tiers, ordinary downtime surgery и Combat Surgeon battle proof для строк `20–23`, обе rules-boundaries Combat Surgeon и suppression aggregate/effective view implemented в K1; остальные внешние последствия, Infection state и применение риска остаются partial/draft.

## RULE-HEALTH-001 — Resilience

Resilience обычно равен Toughness с добавлением защиты брони, щитов и других Abilities. Эффект, игнорирующий броню, уменьшает Resilience до Toughness для конкретной атаки.

Источник: страницы 97, 119.

## RULE-HEALTH-002 — результат Damage

- `Damage > Resilience` наносит Wound.
- `Damage <= Resilience` накладывает Staggered.

Для успешной Damage Attack по Defenceless применяется Wound вместо обычного результата сравнения. Подтверждённая physical Attack, которая дала бы Staggered, также наносит Wound при активном permanent restriction22/Ruptured Organs. Исходные Damage/Resilience и Attack Test не подменяются; актуальные K1 consumers связывают исключение с target source. Источник: Conditions/Defenceless123 и Wounds Table191/22; M12 не исполняет post-healing optional Endurance ветвь22, поскольку лечение вне scope.

Источник: страница 119.

## RULE-HEALTH-003 — повторный Staggered

Если уже Staggered персонаж снова должен получить это состояние, он выбирает один допустимый результат:

- Give Ground в соседнюю Zone, не чаще одного раза за раунд;
- получить Prone;
- получить Wound.

Если персонаж уже Prone, повторно выбрать Prone нельзя. Ограничения позиции могут запретить Give Ground. Если допустимым остаётся только Wound, персонаж получает Wound.

Источник: страницы 119–120, 122–123.

## RULE-HEALTH-004 — взаимодействие Wound и Staggered

Получение Wound немедленно удаляет Staggered. Если Wound позднее отменён через Near Miss, ранее имевшийся Staggered сохраняется.

Исключение источника: Wounds15/19 задают ongoing Staggered until healed. По PG122 такую Condition нельзя снять до устранения причины; специализированный срок сохраняется при новой Wound и ordinary Recover. Это сохранение существующей Condition, не повторное получение Staggered. `wound_adrenaline_conditions` используется и исполнением, и canonical roll/fixed validators. Аналогично W17 Prone until treated не снимается обычным Recover; независимые источники не стираются.

Источник: страницы 112 и 121.

## RULE-HEALTH-005 — Wounds игроков и Champions

При каждом Wound бросается один d10 плюс ещё один d10 за каждую уже имеющуюся untreated Wound; результаты суммируются и определяют эффект по таблице Wounds. Результат может создать временные или постоянные последствия, состояние Critically Injured, Defenceless либо смерть.

Если правило вместо броска прямо назначает конкретную строку Wounds Table, K1 сохраняет `FIXED_ENTRY` без синтетических d10. Такая Wound всё равно проходит отдельную pending → completion границу, чтобы сначала попасть в дневной журнал и лишь затем применить эффект. Near Miss для неё не открывается: правило Fate на странице 112 требует решения после фактического броска по Wounds Table.

Источник: страницы 112, 121, 159, 190–191.

### Wound5 Battered Leg: Endurance follow-up

Player’s Guide 1.4, Abilities / Characteristics & Skills, страницы 67–72; Rules / Wounds & Conditions, страница 121; Appendix / Wounds Table, строка5, страница 190; Conditions / Prone, страница 123. Battered Leg создаёт Endurance Test после результата таблицы; failure добавляет Prone, success предотвращает его. Стандартный профиль использует Toughness/Endurance; если GM заранее назначил иную Characteristic, она передаётся явно вместе с authored Test profile. Строка5 явно разрешает снять Prone free move либо Recover, сохраняя Wound. Free self-stand требует собственного хода, unused free move и отсутствия enemy Close (Free Actions116); Recover допускается при enemy Close как отдельная combat action (Recover118). Таблица не задаёт отдельного срока или action cost для Endurance Test.

K1 consumer: `domain/battered_leg_models.py`, `rules/battered_leg_resolution.py`; [ADR-0059](../decisions/ADR-0059-battered-leg-endurance-test.md), [tests](../../tests/unit/test_k1_battered_leg_resolution.py). Первая граница — одна resolved/untreated/unhealed rolled5 без Conditions/active effects, explicit unmounted actor и normal Test без modifiers. Consumer сверяет полный WoundEffect witness, follow-up и trace относительно authored profile, затем применяет только sourced Prone при failure. Это ограничение реализации; сочетания Conditions, mounts, native runner/journal, generation и JSON остаются отдельными срезами.

[ADR-0060](../decisions/ADR-0060-battered-leg-owner-bridge.md) добавляет manual full-owner M8 transition после actual ordinary wounding Attack. Caller предоставляет Endurance InlineProfile и unmounted/no-external-Conditions facts. Test берётся из exact pending Wound5 и сохраняется в completion witness; pending очищается без новой action receipt. Success допускает normal consumers с witness; failure сохраняет sourced Prone, чьё снятие этим срезом не реализовано. Daily/roll/combat/spatial/magic histories сохраняются. [ADR-0061](../decisions/ADR-0061-native-battered-leg-continuation.md) подключает native runner/journal при отдельном Scenario profile opt-in; None сохраняет stop, новые последствия вне scope60 сохраняются и ограничивают продолжение. [ADR-0062](../decisions/ADR-0062-battered-leg-generation-and-magic-json-v6.md) передаёт существующее разрешение/profile через generation и JSON6 без изменения механики.


[ADR-0064](../decisions/ADR-0064-battered-leg-prone-removal.md) реализует free self-stand Wizard после failed Endurance: удаляются только Prone и его canonical effect, расходуется free move; Wound/completion/другие histories сохраняются. Полный bound stand входит в receipt и native journal, поэтому current injury принимается после подтверждённого снятия Condition. Native выбор задаётся независимым `battered_leg_continuation.prone_policy`: null оставляет Endurance-only, `self_stand_when_safe` выбирает free stand при допустимой сцене/ресурсе. JSON6 и matching generation family сохраняют выбор; новая wire version не вводится. Standard self Recover дополнительно подключён явно выбранным `recover_self`: расходует action slot, снимает sourced Prone, уменьшает Pool и применяет обязательный skipped-Casting переход к уже уменьшенному Pool при активном Casting. Free move/Wound сохраняются; `prone_recover` хранит action proof, взаимоисключённый с `prone_stand`. Enemy Close не запрещает Recover. Allied removal и mixed injuries остаются вне этой реализации. [Recover owner tests](../../tests/unit/test_m8_battered_leg_recover.py), [Recover native tests](../../tests/integration/test_m8_battered_leg_recover.py). [Owner tests](../../tests/unit/test_m8_battered_leg_prone_stand.py), [native tests](../../tests/integration/test_m8_battered_leg_prone.py).

## RULE-HEALTH-006 — типы NPC

- Minion побеждён после одного Wound.
- Brute имеет профильное число Wounds и собственные последствия, не используя общую таблицу.
- Champion получает Wounds как персонаж игрока и использует таблицу.
- Monstrosity имеет профильное число Wounds и профильные реакции на них.

Источники: BOOK-PLAYER-GUIDE 1.4, Wounds Table, страница 191; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, Brutes, Champions, Monstrosities, страницы 91–92. Подробные правила NPC нормализованы в [npcs.md](npcs.md).

## RULE-HEALTH-007 — Treatment и Healing

Treatment помечает Wound treated: она больше не добавляет `+1d` к будущей Wounds Table, а её эффекты `until treated` прекращаются. В бою Recover лечит одну Wound персонажа или союзника Close через Recall; Anatomy Lore даёт auto-success, а специальный Lore может сделать то же для конкретной Wound. Нужны подходящие trappings; поиск импровизированных supplies может потребовать Survival/Awareness. После боя при безопасной передышке все Wounds автоматически treated.

Healing удаляет все непостоянные эффекты Wound после указанной длительности: Catch Your Breath, A Night’s Respite либо Rest and Recovery; surgery-required Wound не начинает recovery до операции. При существенном deadline GM может разрешить Endurance для досрочного healing.

K1 хранит treated и healed раздельно. `EndEncounterHealingOpportunity` открывает Catch Your Breath после окончания непосредственной опасности, а `NightsRespiteHealingOpportunity` — после спокойного периода, завершённой ранней ночи и наступления утра. Оба reducers требуют treated/resolved Wounds, сверяют их категорию с Wounds Table, снимают все non-permanent effects и сохраняют permanent/другие источники. Точное число часов и optional досрочная Endurance-проверка не входят в обычную Night’s Respite boundary.

Ускоренное восстановление (Accelerated Recovery) позволяет на той же передышке (Catch Your Breath) дополнительно исцелить одну готовую рану Ночного отдыха (A Night’s Respite). Реальный выбор раны расходует применение. Только вновь объявленный период между приключениями (Downtime) восстанавливает его. Обычная передышка лечит все готовые лёгкие раны и обрабатывает необработанные при подтверждённых припасах. Используется обычный переход раны с сохранением постоянных и независимых источников. Player’s Guide 1.4, гл. III, с. 73, гл. V, с. 121, гл. VI, с. 131. [Ввод сценария](../examples/dynamic/README.md#передышка-и-воздействие-хаоса).

`RestAndRecoveryEndeavourRequest` привязывает Endurance Test к конкретному downtime, target и точному injury snapshot. Только успешный результат может быть источником `RestAndRecoveryHealingRequest`; он исцеляет одну выбранную ready Wound, а не полный набор. Строки `16–19` не принимают лишний surgery proof, а `SURGERY_AND_RECOVERY` (`20–23`) требуют либо успешный `DowntimeSurgeryResult` для той же Wound/цели/state/downtime, либо completed `CombatSurgeonBattleSurgeryProof` для той же цели и стабильной identity Wound. Battle snapshot может отличаться от актуального Endeavour state несвязанными ранами и Conditions; подмена sequence, table entry, roll history или origin запрещена. Application погашает proof перед Endeavour ID и сохраняет permanent consequences. Успех Endeavour также создаёт отдельный `FesteringWoundsRecoveryRequest`; его application consumer погашает именно follow-up ID и удаляет все Festering Wounds цели независимо от ordinary-Wound healing consumer.

Источник: страницы 118, 121–123.

## RULE-HEALTH-008 — общая семантика Conditions

Одновременно бывает не более одного экземпляра каждого Condition. Если effect предлагает выбор нескольких Conditions, уже имеющееся выбрать нельзя. Повторное получение обычно ничего не добавляет, кроме прямо описанных исключений: Staggered запускает выбор последствий, Distracted заменяет прежний объект отвлечения новым.

Condition от ongoing cause нельзя снять, пока не устранена причина. Test на снятие выполняется как Recover; за один Recover можно Test снять только одно Condition либо Treat одну Wound.

| Condition | Effect | Removal |
|---|---|---|
| Горение (Ablaze) | Выносливость (Endurance) в конце хода против наибольшего активного рейтинга огня. Обычный рейтинг 2, Самовозгорание (Spontaneous Combustion) использует Потенциал (Potency). | Атлетика (Athletics), чтобы упасть и перекатиться, или вода. Снятие состояния сбрасывает рейтинг. |
| Blinded | visual Tests Grim; полностью sight-only Tests auto-fail | Awareness либо удалить blindfold/source Wound |
| Сломленный дух (Broken) | Боец движется к безопасной зоне с максимальной доступной скоростью. Доблесть веков (Valour of Ages) допускает собственное Восстановление (Recover) среди врагов при союзнике в той же зоне. | Своя Сила воли (Willpower) в безопасной зоне или Лидерство (Leadership) слышимого союзника на Близкой дистанции (Close). |
| Burdened | Manoeuvre запрещён | Brawn либо убрать груз/причину |
| Critically Injured | end turn Endurance; провал даёт Defenceless, повтор при Defenceless убивает | Treat source Wound через Recall |
| Deafened | не слышит, Help запрещён, hearing-only Tests auto-fail, hearing abilities не действуют | Awareness либо убрать источник/подождать |
| Defenceless | нет movement/actions/opposition; только prompted Tests; successful attack всегда Wound | зависит от источника |
| Distracted | `-1d` ко всему, не сфокусированному на объекте отвлечения | Willpower в бою либо исчезновение/поражение объекта; повтор заменяет объект |
| Drained | нельзя получать bonus dice; Glorious только от Fate; penalties/Grim сохраняются | Endurance для краткого либо отдых/устранение причины |
| Prone | Melee по цели `+1d`, Shooting `-1d`, dismount, нельзя покинуть Zone | Recover либо free move без enemy Close |
| Staggered | повтор запускает Give Ground/Prone/Wound | Recover либо получение Wound |

Источник: страницы 122–123. `ConditionState` хранит все 11 значений, но generic application не исполняет turn/action ограничения из таблицы.

В общем бою проверка возвращения храбрости расходует одно Восстановление (Recover) у того, кто бросает кубики. Приём Лидерства (Leadership) возможен и в занятой врагом зоне. Длительная причина раны, недуга или эффекта сохраняет состояние. Из двух доступных вариантов симулятор на собственном ходу сломленного бойца использует Силу воли (Willpower), а на ходу союзника с Лидерством выбирает первого доступного получателя по очереди активации. Источники — Player’s Guide 1.4, гл. III, с. 72, 78 и 81, гл. V, с. 118 и 122. [Согласованный порядок](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#возвращение-храбрости-broken).

Восстановление (Recover) через Бдительность (Awareness) снимает краткое Ослепление (Blinded) или Оглушение (Deafened). Выносливость (Endurance) снимает краткое Истощение (Drained). Можно выбрать себя или одного союзника на Близкой дистанции (Close). Бросок Бдительности для возвращения ориентации не требует зрения или слуха. Длиннобородый (Longbeard) даёт `+1d` тому, кто выполняет проверку. Если бросающий Истощён (Drained), к его пулу применяются ограничения состояния до снятия. Само действие расходуется и при провале.

Исполняются подтверждённые разовые последствия воздействия, включая объявленные Опасности (Hazards), мгновенный эффект Малого заклинания (Petty Spell) и Истощение (Drained) от Ножа скарабея (Scarab Knife). Активная причина от раны, недуга, молитвы, длительного заклинания или профильного последствия ранения сохраняет состояние. Успех снимает фактический устранимый источник без лечения раны. Последующее попадание или воздействие может наложить состояние снова. Источники — Player’s Guide 1.4, гл. III, с. 78, гл. V, с. 118 и 122–123 и приложение, с. 190, Gamemaster’s Guide 1.1, гл. VI, с. 84. [Подтверждённое решение](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#восстановление-после-краткого-воздействия-recover).

`DrainedTestPreparationRequest → Result` является отдельной чистой pre-Test фазой. Она принимает канонический `ConditionState`, готовый `TestRequest` после накопления modifiers и optional проверенный `CombatSurgeonEffectiveEffectsResult`. При effective `Drained` reducer удаляет все положительные `DiceModifier`, включая cap-bypassing, и все обычные источники Glorious, но сохраняет penalties, Grim, fixed-success modifiers, reroll locks и Glorious от Fate. Исключение Fate требует `FateGloriousProof`, привязанный к session/actor/Test/spend и выпускаемый `FateGloriousSpendResult`; строковый Rule ID без proof его не подделывает. Если Combat Surgeon подавил единственный источник `Drained`, Test остаётся неизменным; известный другой wound-effect или explicit внешний источник сохраняет ограничения. Исходные Conditions, injury state и Test не мутируются. Интерактивный момент траты после первоначального броска пока не моделируется.

## RULE-HEALTH-009 — Infection и Festering Wounds

В конце дня, когда персонаж получил хотя бы одну Wound (даже уже treated/healed), он делает Endurance Test. Если successes меньше числа Wounds, полученных в этот день, добавляется Festering Wound. Она считается untreated для `+1d`, не может быть treated и лечится только Rest and Recovery.

Перед этой Test персонаж с Anatomy Lore может сделать Recall; каждый success позволяет ему выбрать себя или союзника для автоматического успеха против Infection.

K1 хранит их в отдельном target-bound `FesteringWoundState`, не смешивая с историческими `WoundRecord`. Каждая активная запись предоставляет один дополнительный untreated die через агрегированный `WoundDiceModifier`; пустое состояние не создаёт нулевой modifier. Успешный Rest and Recovery применяет typed follow-up один раз, очищает весь Festering state и не меняет обычную injury history.

`DailyWoundState` регистрирует только фактически принятые `CharacterWoundResult`/`FixedCharacterWoundResult` с day/target/stable Wound identity; Near Miss не считается. End-of-day request требует непустой незакрытый журнал, актуальную историческую injury state и Endurance Test. Он сравнивает successes с полным дневным количеством независимо от позднейших treatment/healing, добавляет не более одной Festering Wound и закрывает день ровно один раз. Обычный Basic `succeeded=True` не заменяет этот порог.

Профилактика представлена тремя явными фазами. `AnatomyInfectionRecallRequest` требует подтверждённую Anatomy Lore и выполняет Recall через общий RNG; число successes становится capacity, а не результатом Endurance. `AnatomyInfectionAllocationRequest` один раз расходует этот source и по упорядоченному выбору разных self/allied day-targets создаёт по одному target-bound proof. `AutomaticInfectionSuccessApplicationRequest` один раз применяет выбранный proof к точно тому же открытому `DailyWoundState`, закрывает дневную проверку без Endurance RNG и оставляет `FesteringWoundState` неизменным. Неиспользованные successes допустимы; перерасход, повтор цели, неверное отношение self/ally, чужой день, изменённая Wound history и повторное применение отклоняются.

Источник: страницы 122 и 136.

## RULE-HEALTH-010 — Surgery

В бою хирург проводит объявленную попытку операции (Surgery) независимо от Помощи (Help). Предшествующее действие помощника даёт кубики одной проверке Ловкости рук (Dexterity) по указанной ране в том же раунде. Бросок хирурга по-прежнему даёт вклад в Протяжённую проверку (Exacting Test) из восьми успехов. Нулевой вклад разрешает риск по политике ведущего. Завершение операции открывает последующее восстановление. Источник — Player’s Guide 1.4, гл. III, с. 74, гл. V, с. 108, 110, 117 и 122. [JSON1](../examples/dynamic/README.md#операция-surgery-и-помощь-help).

Surgery для отмеченных Wounds требует Anatomy Lore, подходящие facilities/tools/time и Dexterity Test; провал рискует disfigurement/death, а даже успех оставляет указанное Wound permanent consequence. Обычная процедура происходит во время Rest and Recovery; Talent Combat Surgeon отдельно задаёт battle Exacting Dexterity (8), одна Test за action.

K1 `DowntimeSurgeryRequest → DowntimeSurgeryResult` проверяет treated/resolved Wound категории `SURGERY_AND_RECOVERY`, qualified surgeon, theatre, specialist tools, time и recovery supports до RNG. Success является immutable proof и сам не мутирует injury state. Failure возвращает GM-owned `SurgeryFailureRiskRequest` с возможными рисками permanent disfigurement/death, но не выбирает и не применяет outcome (`AMBIGUITY-009`). Combat Surgeon treatment branch создаёт source-aware suppression после treatment; battle aggregate регистрирует её один раз и возвращает non-mutating effective effects/Conditions. Battle surgery branch накапливает 8 Exacting Dexterity successes по одной action/Test и возвращает proof без немедленного healing. Completed battle proof применяется последующим Rest and Recovery по стабильной identity той же Wound; paid NPC/campaign cost и supernatural replacements остаются отдельными adapters.

Источник: страницы 74, 110 и 122. Ordinary downtime surgery, обе Combat Surgeon boundaries, suppression aggregate/view и healing consumer battle proof implemented; surgery-failure outcome остаётся partial/draft.

## Реализация Staggered в K1

- состояние и запросы: `src/towr/domain/condition_models.py`;
- чистый reducer: `src/towr/rules/stagger_resolution.py`;
- детерминированные проверки: `tests/unit/test_k1_stagger_resolution.py`.

Первое получение добавляет Staggered без решения. Повторное вычисляет только допустимые варианты с учётом Prone, возможности покинуть Zone и уже использованного Give Ground. При нескольких вариантах требуется явный `StaggerDecisionProvider`; если допустим только Wound, запрос раны создаётся автоматически. Чистый `resolve_stagger` только выбирает исход состояния, а общий `resolve_stagger_impact` передаёт Wound соответствующей injury policy и применяется как основной kernel, так и executor вторичных целей.

## Реализация Wounds Table в K1

- модели состояния, записи раны и решений: `src/towr/domain/injury_models.py`;
- нормативная карта результатов `1–27+`: `src/towr/rules/wound_table.py`;
- Player/Champion и профильные NPC policies: `src/towr/rules/injury_resolution.py`;
- сквозные проверки: `tests/unit/test_k1_injury_resolution.py` и `tests/unit/test_k1_kernel.py`.

Player и Champion используют одну policy. Для обычной Wound число кубов равно `1 + untreated Wounds + modifiers`, минимум один. Hazard передаёт вместо базовой единицы свой положительный shortfall; остальные слагаемые и минимум не меняются. Принятая Wound записывает исходные d10 и сумму, удаляет прежний Staggered и отмечает смертельные результаты `24+`. Near Miss выбирается после броска: burn producer возвращает `ConsumeWoundNegationRequest`, а отдельный application consumer до Wound effect восстанавливает точное pre-Wound состояние, включая Staggered, не откатывая permanent расход Fate. Отменённая запись не участвует в последующих Wounds Table rolls и не должна регистрироваться в daily Wound state.

Для character-Wound пути этот порядок исполняет двухфазный lifecycle. `roll_character_wound_lifecycle` возвращает pending `CharacterWoundResult` до effects. `complete_character_wound_lifecycle` требует актуальные injury/day snapshots и явный выбор: при Near Miss сам выполняет bound burn/application и не создаёт receipt/effect; без него сначала вызывает `register_daily_wound` на pre-effect записи, затем `resolve_wound_effect`. Уже отменённая другим правилом Wound закрывается без обеих фаз. Lifecycle не выбирает Fate за игрока и ведёт отдельные ordered consumed snapshots для roll и Near Miss effect.

Kernel Attack, общий Stagger impact и Hazard используют lifecycle для Player/Champion и возвращают `pending_character_wound`; `wound_effect` и его follow-ups до completion отсутствуют. Wound-dependent Conditions атаки сохраняются как deferred и применяются только после `ACCEPTED`. Hazard failure-Conditions откладываются до того же application-вызова, но применяются и после Near Miss, потому что отмена Wound не отменяет сам провал Hazard. Это также сохраняет книжный порядок Wound effect → repeated Hazard Condition. Profile Minion/Brute/Monstrosity продолжают немедленный профильный путь.

Каждая принятая рана создаёт `WoundEffectRequest` с конкретным `WoundEntryId`. Специализированный reducer исполняет его ровно один раз внутри kernel и записывает `effect_resolved` в рану.

Условия и ограничения хранятся как типизированные `WoundConditionEffect` и `WoundRestrictionEffect` со ссылкой на номер раны и одним из сроков действия: до конца следующего хода, до явного снятия, до лечения, до полного заживления, до следующей проверки либо постоянно. Recover удаляет только `UNTIL_TREATED` effects нужного источника, а реализованные healing tiers — все его non-permanent effects; одинаковая Condition от другой раны или способности сохраняется по explicit source snapshot.

Строки `4`, `5`, `7`, `11`, `12` и `19` создают `WoundEnduranceTestRequest`. Профиль Endurance берётся orchestration-слоем из определения персонажа; `resolve_wound_endurance_test` принимает обычный `TestResult` и либо сохраняет состояние, либо применяет Condition/создаёт конкретный внешний consequence. Случайные предметы, зубы, пальцы, глаза и конечности представлены `WoundConsequenceRequest`, поскольку injury state намеренно не содержит анатомию и инвентарь.

Для `Spilling guts` возвращается явный `WoundChoiceRequest`: персонаж либо роняет предмет и зажимает рану, либо становится Defenceless. Скрытого default нет. Фактическое изменение инвентаря, случайный выбор стороны тела, прочие timed effects, применение surgery-failure follow-up, подключение Combat Surgeon effective view к конкретным modifiers и особая Endurance-защита после заживления `Ruptured organs` требуют будущего battle/campaign application orchestration.

## RULE-HEALTH-008: Minion Attack при Broken/Defenceless

Статус: implemented, verified в узкой M2 boundary. Broken не допускает обычную Attack: ход расходуется на движение в Zone без врага, там разрешён Recover. Defenceless запрещает действия, в том числе Attack. Источник: BOOK-PLAYER-GUIDE 1.4, Rules / Conditions / Broken, стр. 122; Defenceless, стр. 123; Giving Ground, стр. 119.

M2 selection возвращает ACTOR_BROKEN/ACTOR_DEFENCELESS по текущему roster до подготовки; прямой Minion Attack request/executor также отклоняет эти состояния до RNG. При сочетании диагностируется Defenceless без отмены Broken. Target Conditions не являются запретом для атакующего. Coordinator сохраняет неисполненный slot и останавливается, без автоматического движения, Recover или снятия Conditions. Generic Condition application и остальные action boundaries не получают универсального запрета автоматически. Проверки: test_m2_npc_attack_conditions.py, test_m2_npc_give_ground_cycle.py, test_m2_npc_give_ground_execution_cycle.py.

### Интеграция M8: Champion attack

[ADR-0036](../decisions/ADR-0036-magic-encounter-integration.md) связывает existing K1 Attack → Wounds Table → lifecycle completion с roster и DailyWoundState. BOOK-PLAYER-GUIDE 1.4, Rules / Attack Tests, стр. 118–119; Wounds & Conditions, стр. 121; Wounds Table, стр. 190–191; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Champions, стр. 92. Untreated Wounds добавляют dice; treated не добавляют. Champion не выбывает автоматически от первой Wound. Pending effect requests не исчезают при обновлении injury; обязательные Tests/движение остаются до отдельного consumer. Книжные правила/Rule IDs не изменены.

M8 Casting admission 2026-10-02: Wound records и active WoundConditionEffect сохраняются при Casting; отдельные Wound restrictions не удаляются ради normal roll, а отклоняют неподдержанный вход. Stomach blow → Drained (PG1.4 Wounds Table, стр. 190) совместим с normal Test без bonuses/Glorious (Rules / Conditions, стр. 123). Эффект до конца следующего хода не истекает в action consumer; end-turn остаётся отдельной фазой. Broken у caster блокирует Casting, у цели Curse сохраняется и при повторной проверке (Rules / Conditions, стр. 122; Battle Magic / Curse, стр. 162).

M8 первый Broken Recover (ADR-0036): в Zone без living enemies можно сделать normal Willpower для self Broken, после optional free move. Альтернативный REMOVE_CONDITION заменяет все standard Recover benefits: Staggered сохраняется, Miscast Pool не уменьшается, Wound не лечится. Resolved Wounds и их поддержанные Staggered/Drained effects сохраняются; action consumer не истекает end-turn duration. Ongoing Wound-sourced Broken и другие ограничения отвергаются до отдельного consumer. Источники: BOOK-PLAYER-GUIDE 1.4, Rules / Recover, стр. 118; Conditions / Broken и underlying causes, стр. 122. [Контракт](../decisions/ADR-0036-magic-encounter-integration.md#первый-broken-recover-и-casting-interruption).

M8 Broken Run, 2026-10-26: достижение безопасной Zone после spent Run не снимает Broken и не открывает бесплатный Recover в том же standard slot. Roster/injury/активные Wound effects не меняются, attached Champion daily/roll history сохраняется. End-turn/expiry остаётся отдельной фазой. Источники: BOOK-PLAYER-GUIDE 1.4, Rules / Combat Actions и Manoeuvre, стр. 116–117; Recover, стр. 118; Conditions / Broken, стр. 122. [Контракт](../decisions/ADR-0036-magic-encounter-integration.md#broken-run-в-безопасную-zone).

### Первый M8 end-turn: Stomach Blow

2026-10-26. BOOK-PLAYER-GUIDE 1.4, Rules / Wounds & Conditions, стр. 121–123; Wounds Table, стр. 190–191, проверены напрямую. Строка 6: Drained до конца следующего хода цели (стр. 190). Истечение effect не лечит Wound и не снимает untreated penalty (стр. 121); другой ongoing source сохраняет Condition (стр. 122).

[ADR-0036](../decisions/ADR-0036-magic-encounter-integration.md#первый-end-turn-wound-lifecycle): bound attack сохраняет полный Stomach Blow source и clock следующего target turn; end-turn переносит due effect/Condition transition и full owner/history атомарно. Exact source snapshots обязательны; известный remaining Wound source нельзя отрицать. Чужой actor, untracked timer или произвольный round не служат сроком. Любой pending блокирует завершение; Ablaze/Critically Injured и другие неподдержанные последствия требуют отдельного consumer. Drained остаётся действующим во время самого действия, истечение происходит только при завершении соответствующего хода.

M8 [scenario contract ADR-0037](../decisions/ADR-0037-magic-scenario-runner.md), 2026-10-26: существующие Wound/Condition rules не расширены. Pending Wound/Endurance и неподдержанный end-turn обязаны сохранять весь post-roll source до остановки, даже при достигнутом objective/лимите. Closed scene исключает внешние причины только на входе; полученные restrictions не исчезают ради normal dispatch. Finite probe проверяет accepted Stomach Blow и отдельно pending Nicked Arm через public API.

M8 pure admission ADR-0037, 2026-10-26: constructors требуют исходно пустые injury/Conditions/Wound/expiry/daily histories. Future scene key хранит отдельно живых actors и полный placements archive; dead/defeated записи не становятся опасными врагами safe Zone или доступными route actors. Это проверка входа/контекста, не новый Condition reducer; pending/expiry правила не меняются. [Tests](../../tests/unit/test_m8_npc_magic_scenario.py).


## M8: исключение оставшегося хода погибшего Champion

2026-10-28: первый срез [ADR-0044](../decisions/ADR-0044-dead-champion-turn-exclusion.md#реализованный-первый-срез) реализован как [typed full-source request/result](../../src/towr/domain/npc_roster_dead_champion_models.py) и [pure consumer/apply](../../src/towr/rules/npc_roster_dead_champion_resolution.py). При уже завершённой lethal Attack и awaiting Wizard меняется только excluded текущего раунда и согласованный Champion round. Accepted lethal Wound должна быть полностью resolved; её injury допускает только эффект разрешения новой Wound, без новых Conditions/ран или удаления прежних. Все injuries/archives/histories сохраняются, Wound/RNG повторно не исполняются. Completed/excluded цель и pending отклоняются. Journal/runner подключены по двустороннему full-Attack predecessor guard; completed цель пропускается, missing frame останавливает следующее действие уже после exclusion. Основание: BOOK-PLAYER-GUIDE 1.4, гл. V Rules / Combat, стр. 112; Wounds Table, стр. 190–191; BOOK-GM-GUIDE 1.1, гл. VII Allies and Antagonists / Champions, стр. 92. Нового игрового Rule ID/house rule нет.


[Итоговый аудит этой M8 composition ADR-0044](../audits/m8-dead-champion-readiness.md) завершён: 45implementation tests +public probe, actual default-RNG death witness, installed seq/process JSON/CLI. Verified относится к завершённой ordinary lethal Attack и awaiting Wizard exclusion, не к остальным Wound/Miscast/death consumers. Книжные основания и ограничения выше сохраняются.


[ADR-0046](../decisions/ADR-0046-opt-in-miscast-runner-and-prone.md) реализует opt-in Miscast runner/ограниченные Prone adapters и закрыт [аудитом](../audits/m8-opt-in-miscast-readiness.md). Источники напрямую перечитаны: PG1.4, гл.V Range114/Free Actions116/Recover118/Attack Modifiers119/Dropping Prone120/Conditions и Broken122/Prone123; гл.VIII Casting156/Miscasts157–159; GM1.1, гл.VII Minions91/Champions92. Self-stand расходует free move только без enemyClose; собственные Tests не получают общего Prone penalty, Shooting по Prone−1d, Give Ground запрещён. Standard Recover и alternative Condition Test не суммируются; ongoing cause guards сохраняются. Unsafe Broken+Prone требует отдельного escape contract и пока остаётся stop. Новых normative Rule IDs/house rules нет; RULE-COMBAT-009/014 переиспользуются.
