# M2 и Приспешники (Minions)

[Указатель трассировки](rule-traceability.md) · [Матрицы покрытия](implementation-coverage.md)

## Состав NPC M2

| Правила | Источник | Статус | Контракт | Проверка | Граница |
|---|---|---|---|---|---|
| RULE-NPC-001..004,006..008,010; RULE-COMBAT-002 | BOOK-GM-GUIDE 1.1, Allies and Antagonists / Types of NPC, стр. 91–92; Understanding NPC Profiles, стр. 93; Brigands & Footpads, стр. 97; BOOK-PLAYER-GUIDE 1.4, Rules / Combat, стр. 112; The Battlefield, стр. 114; Attack Tests, стр. 118. | implemented data boundary | domain/npc_roster_models.py; ADR-0008 | test_m2_npc_roster.py — 10 unit; test_m2_npc_roster_preparation.py — 3 integration | Numeric Minion/Brute/Champion definitions и actor states; Attack/Protection/turn projections. Текущие modifiers/equipment/awareness и action eligibility внешние; нет нового игрового правила или scheduler |

## Одно исполнение Minion Attack M2

| Правила | Источник | Реализация | Проверка | Граница |
|---|---|---|---|---|
| RULE-COMBAT-002,004..009; RULE-NPC-002,006..008 | BOOK-PLAYER-GUIDE 1.4, Rules / Combat, стр. 112; Combat Actions, стр. 116; Attack Tests, стр. 118; Failed/Successful Attacks и Giving Ground, стр. 119; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91; Understanding NPC Profiles, стр. 93; Brigands & Footpads, стр. 97. | npc_roster_attack_models.py; npc_roster_attack_execution.py; existing attack_action_execution.py/kernel.py | test_m2_npc_roster_attack_execution.py — 13 unit (48 основных сочетаний); test_m2_npc_roster_attack_turns.py — 2 integration | Source/slot guards до RNG, один receipt; target injury + Close miss Staggered; exact snapshot/history consumer; pending Give Ground/ProfileStateChange сохранены. Только обычная Minion Attack без дополнительных эффектов |

## Выбор NPC Attack и цели M2

| Ограничения / решение | Источники | Реализация | Проверка | Граница |
|---|---|---|---|---|
| RULE-NPC-006..008; RULE-COMBAT-002,005..009; ADR-0009 (controller policy) | BOOK-GM-GUIDE 1.1, Allies and Antagonists / Understanding NPC Profiles, стр. 93; BOOK-PLAYER-GUIDE 1.4, Equipment / Ranged Weapons, стр. 94; Rules / Combat, стр. 112; Range, стр. 114; Attack Tests/Failed/Successful Attacks, стр. 118–119. | npc_attack_selection_models.py; engine/npc_attack_controller.py; existing preparation/executor | test_m2_npc_attack_controller.py — 13 unit; test_m2_npc_attack_controller_execution.py — 3 integration | First viable candidate в supplied порядке, typed rejections, exact snapshot handoff и сохранение pending; не RNG/AI scoring/новое игровое правило; только существующая Minion execution boundary |

## Один Minion-раунд M2

| Правила / решение | Источник | Контракт | Проверка | Граница |
|---|---|---|---|---|
| RULE-COMBAT-001..002,004..009; RULE-NPC-002,006..008; ADR-0010 | BOOK-PLAYER-GUIDE 1.4, Rules / Combat и Ambush, стр. 112; Combat Actions, стр. 116; Attack Tests, стр. 118; Failed/Successful Attacks и Giving Ground, стр. 119; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91; Understanding NPC Profiles, стр. 93. | domain/npc_round_models.py; engine/npc_round_coordinator.py; existing turn/selection/Attack reducers | test_m2_npc_round_coordinator.py — 10 unit; test_m2_npc_round_cycle.py — 3 integration | Один Minion-раунд, fresh candidates и source-bound typed journal, явные остановки; нет следующего раунда, автоматического acknowledgement или определения победителя; явное исключение defeated см. ниже |

## Исключение defeated из очереди M2

| Основание | Источник | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-NPC-002; RULE-COMBAT-001..002; ADR-0004/0010 | BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91; BOOK-PLAYER-GUIDE 1.4, Rules / Combat, стр. 112; Combat Actions, стр. 116. | turn_models.py; turn_resolution.py; npc_round_models.py; npc_round_exclusion_models.py; npc_round_exclusion.py; retreat_models.py (guard) | test_m2_npc_round_exclusion.py — 12 unit; test_m2_npc_round_exclusion_cycle.py — 3 integration | Exact source/history, pending gate, replay, interrupted turn; completed/excluded раздельно, обе очередности, продолжение 2×2 без повторной Attack. Нет победителя/автоматического acknowledgement; Retreat с exclusions пока отклоняется |

## Подтверждение формы поражения Minion M2

| Правило | Источник | Реализация | Проверка | Граница |
| --- | --- | --- | --- | --- |
| RULE-NPC-002; ADR-0008/0010 | BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91. | minion_defeat_models.py; minion_defeat_resolution.py; npc_roster_attack_models.py (история) | test_m2_minion_defeat.py — 11 unit; test_m2_minion_defeat_cycle.py — 2 integration | Три явных исхода, actor/target/GM approval, exact post-Attack source, одно погашение pending, перенос истории. Без повторного kernel/receipt, автоматического выбора и inventory/spatial последствий |

## Применение завершённого Give Ground к M2

| Правило | Источник | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-COMBAT-015; RULE-HEALTH-003; ADR-0008/0010 | BOOK-PLAYER-GUIDE 1.4, Rules / Attack Tests, Failed Attacks и Giving Ground, стр. 119. | npc_give_ground_models.py; npc_give_ground_resolution.py; npc_roster_attack_models.py; resolution_models.py/spatial_resolution.py (source request) | test_m2_npc_give_ground.py — 10 unit; test_m2_npc_give_ground_cycle.py — 2 integration; updated hidden negative test | Exact Attack/movement/current binding, target Conditions и usage без повторного исполнения, одно погашение pending и history. Zone/path facts и общая eligibility внешние; atomic movement adapter реализован ниже |

## Атомарный Give Ground M2

| Правило | Источник | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-COMBAT-015; RULE-HEALTH-003; ADR-0010 | BOOK-PLAYER-GUIDE 1.4, Rules / Giving Ground, стр. 119. | npc_give_ground_models.py — shared preflight/ExecutionRequest; npc_give_ground_resolution.py — execute_npc_give_ground | test_m2_npc_give_ground_execution.py — 8 unit; test_m2_npc_give_ground_execution_cycle.py — 1 integration / 2 ветви | Guards до movement, один resolver/consumer, exact executed source; без второго kernel/receipt и автоматического выбора Zone |

## Смешанный Minion-раунд M2

| Правила | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-COMBAT-001,015; RULE-HEALTH-003; RULE-NPC-002; ADR-0010 | BOOK-PLAYER-GUIDE 1.4, Rules / Combat, стр. 112; Giving Ground, стр. 119; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91. | Существующие coordinator, atomic Give Ground, defeat acknowledgement и exclusion | test_m2_mixed_round_cycle.py — 1 integration / 6 сочетаний | Оба side_order × три dispositions; три Attack, одно движение, свежий spatial context, обе pending остановки, все histories и replay. Без новых production API, нового раунда или автоматического выбора победителя |

## Согласованный переход раунда M2

| Правила | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-COMBAT-001,015; RULE-NPC-002; ADR-0004/0010 | BOOK-PLAYER-GUIDE 1.4, Rules / Combat, стр. 112; Giving Ground, стр. 119; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91. | npc_round_advance_models.py; npc_round_advance.py; existing turn/spatial reducers | test_m2_npc_round_advance.py — 8 unit; новый test_next_two_by_one_round_resets_usage_and_keeps_all_histories в test_m2_mixed_round_cycle.py — 6 сочетаний | Exact current/source, один переход каждого состояния, новый supplied состав двух сторон без defeated; все histories/placements/Conditions сохраняются, usage сбрасывается. Нет выбора победителя или battle loop |

## Actor Conditions при Minion Attack M2

| Правила | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-HEALTH-008; RULE-COMBAT-015; ADR-0009 | BOOK-PLAYER-GUIDE 1.4, Rules / Conditions / Broken, стр. 122; Defenceless, стр. 123; Giving Ground, стр. 119. | npc_attack_blocking_condition; validate_npc_roster_attack; select_npc_attack | test_m2_npc_attack_conditions.py — 6 новых unit; 3 прежних integration в test_m2_npc_give_ground_cycle.py/test_m2_npc_give_ground_execution_cycle.py обновлены | Broken/Defenceless и сочетание, обе стороны, pending priority, direct guards до RNG/receipt, unexecuted slot, exact snapshot handoff, enemy-Zone Give Ground → Broken → typed отказ без фильтра provider; без автоматического Run/Recover |

## Ограниченный многораундовый прогон M2

| Правила | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-COMBAT-001,015; RULE-NPC-002; ADR-0011 | BOOK-PLAYER-GUIDE 1.4, Rules / Combat, стр. 112; Giving Ground, стр. 119; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91. | npc_rounds_models.py; npc_rounds_runner.py; прежние round/advance adapters | test_m2_npc_rounds_runner.py — 10 unit; test_m2_npc_rounds_cycle.py — 4 integration | Два раунда, обе стороны, exact source chain, лимит включая current, explicit следующий состав/порядок, свежий spatial, сохранение histories/Conditions, pending/blocked/defeated и resume без повторных RNG/receipt; без автоматического выбора последствий или победителя |

## Возобновление многораундового M2 после внешних последствий

| Правила | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-COMBAT-001,015; RULE-NPC-002; ADR-0011 | BOOK-PLAYER-GUIDE 1.4, Rules / Combat, стр. 112; Giving Ground, стр. 119; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91. | Existing run_npc_rounds, atomic Give Ground, defeat acknowledgement/exclusion, round advance | test_m2_npc_rounds_follow_up_cycle.py — 1 integration / 6 сочетаний | Обе стороны × три dispositions; 6 kernel/receipts, 36 RNG, одно движение/acknowledgement/advance; три реальные histories, обе pending остановки без callbacks/RNG, свежий spatial после resume/advance, replay после второго раунда. Без ручной очистки pending или новых production API |

## Аудит готовности M2

[Матрица пяти пунктов roadmap](audits/m2-readiness.md#матрица-пяти-пунктов-roadmap) сопоставляет source/implementation/tests без изменения статуса K1 правил. RULE-COMBAT-001,015 и RULE-NPC-002 проверены в Minion orchestration; RULE-NPC-003..005 и RULE-EFFECT-006 имеют K1 реализации, но не общий M2 execution path. RULE-HEALTH-008 подключён частично. Источники непосредственно перечитаны: BOOK-PLAYER-GUIDE 1.4, Equipment / Ranged Weapons, стр. 95; Rules / Combat, 112; Giving Ground, 119; Retreat, 120; Conditions, 122–123; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Types of NPC и Understanding NPC Profiles, стр. 91–93; Brigands & Footpads, 97. Полный набор 1625 tests OK. Полный M2 не объявлен завершённым; следующий summary — техническая отчётность одного вызова, без нового игрового Rule ID.

## Сводка одного прогона M2

| Семантика | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-COMBAT-001, RULE-NPC-002; технические счётчики ADR-0011 | BOOK-PLAYER-GUIDE 1.4, Rules / Combat, стр. 112; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91. | npc_rounds_summary_models.py; npc_rounds_reporting.py | test_m2_npc_rounds_summary.py — 7 unit; расширенные partial-resume и mixed-cycle integration | Source-bound read-only проекция, complete input/старые IDs не считаются новыми, 1/1/4 Attack реального mixed cycle, final participants по посещённым составам; без RNG, новых Rule IDs, winner/survived/disposition |

## Read-only отчёт цепочки M2

| Семантика | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-COMBAT-001, RULE-NPC-002, Giving Ground; техническая непрерывность ADR-0011 | BOOK-PLAYER-GUIDE 1.4, Rules / Combat, стр. 112; Giving Ground, стр. 119; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91 | npc_rounds_chain_summary_models.py; npc_rounds_reporting.py | test_m2_npc_rounds_chain_summary.py — 7 unit; расширенный mixed follow-up integration | Exact current/spatial, реальные 1/1/4 Attack, explicit dispositions с sources; без исполнения, RNG, winner/survived или нового игрового правила |

## Явная оценка цели M2

| Семантика | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-NPC-002; explicit objective policy ADR-0011 | BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91 | npc_objective_models.py; npc_objective_evaluation.py | test_m2_npc_objective_evaluation.py — 5 unit; mixed follow-up integration | Defeated конечного roster для заданных участников; achieved независимо от stop/pending/disposition; без исполнения, RNG или автоматического winner |

## Сквозное достижение обеих целей M2

| Семантика | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-COMBAT-001, RULE-NPC-002; explicit objective ADR-0011 | BOOK-PLAYER-GUIDE 1.4, Rules / Combat, стр. 112; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91 | Existing runner, acknowledgement/exclusion, chain report и objective assessment; production API без изменений | test_m2_npc_objective_cycle.py — 1 integration / 18 сочетаний | 1/1/0 Attack, два receipts, 12 RNG, pending → achieved → final completed/excluded; без advance одной живой стороны и автоматического winner |

## Вторичные Staggered-цели Blunderbuss в roster M2

| Правила | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-EFFECT-006; Staggered; RULE-NPC-002 | BOOK-PLAYER-GUIDE 1.4, Equipment / Ranged Weapons / Blunderbuss, стр. 95; Rules / Giving Ground, стр. 119; Conditions / Staggered, стр. 123; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91 | npc_nearby_stagger_models.py; npc_nearby_stagger_resolution.py; source_request K1 result; consumed_nearby_stagger_sources | test_m2_npc_nearby_stagger.py — 9 unit; test_m2_blunderbuss_secondary_roster.py — 1 integration | Exact supplied secondary request/roster, один resolver/transfer, target-scoped pending; primary M2 guards сохранены, полного runner/AoE нет |

## Подтверждение secondary Minion defeat

| Правила | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-NPC-002; RULE-EFFECT-006 | BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91; BOOK-PLAYER-GUIDE 1.4, Equipment / Ranged Weapons / Blunderbuss, стр. 95 | npc_nearby_defeat_models.py; npc_nearby_defeat_resolution.py; primary binding и acknowledged_nearby_defeats | test_m2_npc_nearby_defeat.py — 8 unit; расширенный Blunderbuss integration | Две независимые target-scoped defeat, source/GM/history/replay guards; без injury/RNG/движения и полного M2 primary execution |

| Правила | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-COMBAT-015; RULE-EFFECT-006 | BOOK-PLAYER-GUIDE 1.4, Rules / Giving Ground, стр. 119; Equipment / Ranged Weapons / Blunderbuss, стр. 95 | npc_nearby_give_ground_models.py; npc_nearby_give_ground_resolution.py; consumed_nearby_give_ground | test_m2_npc_nearby_give_ground.py — 10 unit; Blunderbuss integration — три dispositions × safe/enemy | Один movement, exact source/target/history/spatial, Broken/usage, replay; чередование через continuation chain; primary M2 guards сохранены |

| Правила | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-COMBAT-015; RULE-NPC-002 | BOOK-PLAYER-GUIDE 1.4, Rules / Giving Ground, стр. 119; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91 | npc_nearby_consequence_models.py; npc_nearby_consequence_resolution.py; continuation в defeat/Give Ground | test_m2_npc_nearby_consequences.py — 9 unit; Blunderbuss integration — 12 новых сочетаний | Полные решения, exact prefix/roster/spatial, pending без повторного исполнения; primary M2 guards сохранены |

| Правила | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-EFFECT-006; RULE-COMBAT-015; RULE-NPC-002 | BOOK-PLAYER-GUIDE 1.4, Equipment / Ranged Weapons / Blunderbuss, стр. 95; Rules / Giving Ground, стр. 119; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91 | npc_nearby_completion_models.py; npc_nearby_completion_resolution.py; completed_nearby_stagger_sources | test_m2_npc_nearby_completion.py — 8 unit; Blunderbuss integration — 12 смешанных сочетаний и отдельный resume | Один trigger после полной chain, primary pending сохранены, replay/partial/stale guards; primary M2 execution пока внешний |

| Правила | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-EQUIPMENT-004; RULE-EFFECT-006; RULE-NPC-007/008/010 | BOOK-PLAYER-GUIDE 1.4, Equipment / Ranged Weapons, стр. 94–95; Rules / Attack Tests, стр. 118–119; BOOK-GM-GUIDE 1.1, Minions, стр. 91; Understanding NPC Profiles, стр. 93 | npc_blunderbuss_models.py; npc_blunderbuss_resolution.py | test_m2_npc_blunderbuss.py — 8 unit; Blunderbuss integration — empty/fresh/mixed | Один prepared execution/receipt/reload, explicit profile/Protection/weapon/history, no double range; ordinary controller/journal и primary consequences ещё не подключены |

| Правила | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-NPC-002 | BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91; BOOK-PLAYER-GUIDE 1.4, Equipment / Ranged Weapons / Blunderbuss, стр. 95 | npc_blunderbuss_defeat_models.py; npc_blunderbuss_defeat_resolution.py | test_m2_npc_blunderbuss_defeat.py — 8 unit; Blunderbuss integration — 36 сочетаний, exclusion/resume | Полные primary/completion sources, один primary pending и acknowledgement ID; GM approval, secondary decisions сохранены, Wound/RNG не повторяются; primary Give Ground/controller/journal ещё внешние |

| Правила | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-COMBAT-015; RULE-EFFECT-006 | BOOK-PLAYER-GUIDE 1.4, Rules / Giving Ground, стр. 119; Equipment / Ranged Weapons / Blunderbuss, стр. 95 | npc_blunderbuss_give_ground_models.py; npc_blunderbuss_give_ground_resolution.py | test_m2_npc_blunderbuss_give_ground.py — 10 unit; test_m2_blunderbuss_primary_give_ground.py — 1 integration / 12 сочетаний | Полные primary/completion sources, одно movement, shared usage, post-secondary Broken, replay/source guards; ordinary controller/journal ещё не расширены |

| Правила | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-COMBAT-001; RULE-EQUIPMENT-004; RULE-EFFECT-006; RULE-NPC-007/008/010 | BOOK-PLAYER-GUIDE 1.4, Equipment / Ranged Weapons / Blunderbuss, стр. 95; Rules / Combat, стр. 112; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Understanding NPC Profiles, стр. 93 | npc_round_request_models.py; npc_round_weapon_models.py; npc_blunderbuss_selection_models.py; npc_attack_controller.py; npc_round_coordinator.py; round journal/continuation/summary | test_m2_npc_blunderbuss_round.py — 7 unit; test_m2_blunderbuss_round_cycle.py — 1 integration / 24 сочетания | Один existing prepared executor и оружейный переход, typed candidate/full source, stop/resume; ordinary secondary guard сохранён, внешний Blunderbuss journal в chain summary ещё не подключён |

| Правила | Источники | Реализация | Проверки | Граница |
| --- | --- | --- | --- | --- |
| RULE-EFFECT-006; RULE-COMBAT-001/015; RULE-NPC-002; техническая непрерывность ADR-0011/0012 | BOOK-PLAYER-GUIDE 1.4, Equipment / Ranged Weapons / Blunderbuss, стр. 95; Rules / Combat, стр. 112; Giving Ground, стр. 119; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91 | npc_rounds_chain_summary_models.py; summarize_npc_rounds_chain | test_m2_blunderbuss_chain_summary.py — 8 unit; test_m2_blunderbuss_reporting_cycle.py — 1 integration / 72 сочетания | Full primary и consequence prefix, exact snapshots/weapons, ordered GM decisions, partial observations, extra affected targets; no replay/reexecution/double count, без winner или нового игрового правила |

## Повторный аудит M2: admission и terminal boundary

2026-09-28: BOOK-PLAYER-GUIDE 1.4, Rules / Combat, стр. 112; Attack Tests, стр. 118–119; Conditions, стр. 122–123; Equipment / Ranged Weapons / Blunderbuss, стр. 95; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91; Understanding NPC Profiles, стр. 93; Brigands & Footpads, стр. 97. Existing test_m2_npc_objective_cycle.py проверяет 18 успешных сочетаний, test_m2_blunderbuss_reporting_cycle.py — 72 сочетания multi-target/report. Это доказательство отдельных paths, не универсальная scenario validation. Read-only Ablaze probe в npc_round_coordinator завершил четыре Attack/24 RNG без end-turn Hazard: scenario admission отсутствует. Следующий контракт должен отклонять unsupported Conditions/типы/эффекты до RNG; затем нужна отдельная terminal orchestration с общим бюджетом. Новые игровые Rule IDs не вводятся: граница и policy технические. [Матрица и целевой сценарий](audits/m2-readiness.md#повторный-аудит-пяти-конечных-критериев).

## Вход ranged Minion-сценария

| Правила / граница | Источники | Реализация | Проверки | Ограничение |
| --- | --- | --- | --- | --- |
| RULE-NPC-002/006/007; Staggered; technical admission ADR-0013 | BOOK-PLAYER-GUIDE 1.4, Rules / Combat, стр. 112; Range, стр. 114; Attack Tests, стр. 118; Conditions, стр. 122–123; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91; Understanding NPC Profiles, стр. 93; Brigands & Footpads, стр. 97 | npc_ranged_scenario_models.py: NpcRangedScenario/Facts/ActorPolicy | test_m2_npc_ranged_scenario.py — 12 unit; test_m2_npc_ranged_scenario_preflight.py — 3 integration / 8 execution paths | Fresh immutable input, numeric Shooting/Protection, exact composition/spatial/decisions, no unsupported Conditions/effects до RNG; общий бюджет сохранён, terminal orchestration ещё не реализована |

## Замкнутый ranged Minion-сценарий

| Правила / граница | Источники | Реализация | Проверки | Ограничение |
| --- | --- | --- | --- | --- |
| RULE-NPC-002/006/007; RULE-COMBAT-001; Staggered; technical scenario outcome | BOOK-PLAYER-GUIDE 1.4, Rules / Combat, стр. 112; Attack Tests, стр. 118–119; Staggered, стр. 123; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91; Understanding NPC Profiles, стр. 93 | npc_ranged_scenario_runner.py; npc_ranged_scenario_result_models.py | test_m2_npc_ranged_scenario_runner.py — 10 unit; test_m2_npc_ranged_scenario_cycle.py — 8 integration | Однократные Attack/ack/exclusion, supplied policies, terminal suffix, общий бюджет; без recovery, общего aggregate или новых правил |
