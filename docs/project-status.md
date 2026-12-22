# Текущее состояние проекта

**Веха — типы NPC и способности (Abilities).** Готовы оружие и броня, 59 талантов (Talents), Магия (Magic) и магические предметы (Magic Items) с расходниками в согласованных боевых границах. [Матрица NPC](coverage-npc.md) · [Решения ADR-0185](decisions/ADR-0185-generated-brutes-and-npc-types.md) · [Очередь](roadmap.md) · [Открытые вопросы](open-questions.md).

## Следующий шаг

Проверить последний опубликованный SHA через `towr-ci`, затем подключить автоматическую Помощь (Help) в исходном облике при смене облика (Changeling). Начать с Силы в числе (Strength in Numbers) ополченца (Free Company Militia), Gamemaster’s Guide 1.1, гл. VII, с. 113, 186. Сверить выбор помощника и получателя, дистанцию, однократное применение бонуса после смены облика и сочетание с Отрядом (Detachment).

- Вход в код — [источник облика](../src/towr/domain/pc_changeling_models.py), [профиль поддержки](../src/towr/domain/npc_support_models.py), [автоматическая помощь](../src/towr/domain/pc_npc_help_models.py).
- Сценарии — [поддержка](../tests/integration/test_automatic_support_native.py) и [смена облика](../tests/integration/test_changeling_detachment.py). Покрыть обе стороны, фактическое прибытие при применимости, генерацию, обе JSON1, повтор и подготовленное исполнение.
- После этого проверить остальные специальные разрешения и сочетания NPC, провести общую приёмку NPC и контрольную регрессию. Суда и броды остаются отдельной задачей.

## Последний игровой блок

Поддержка (Supporting Action) и Отряд (Detachment) проверяют оба фактических облика при сближении. Возврат облика не восстанавливает право на прошлую реакцию. Подобранное с пустыми руками оружие сразу доступно при отсутствии выбора. Пройдены четыре игровых сценария и 56 смежных проверок. [Источники и результаты](history-npc.md#npc--поддержка-supporting-action-и-отряд-detachment-при-смене-облика-changeling).

## Инженерный блок — ускорение разработки

Завершён. [История](development-history.md) и подробные решения вынесены из рабочего входа. [Матрица](implementation-coverage.md) и [трассировка](rule-traceability.md) ведут к разделам по темам. [Навык разработки](../.agents/skills/towr-development/SKILL.md) подключён из AGENTS, `towr-ci` читает сводку и по запросу подробности одного задания. [Регрессия](testing.md) использует общий план восьми групп с учётом времени модулей, при отсутствии пригодных замеров сохраняется исходное распределение.

Подготовленный бой повторно использует проверенный реестр NPC в пределах одного кадра, тестовый сценарий воспроизводит журнал один раз. [Замеры и ограничения](decisions/ADR-0144-owned-runtime-queries-and-measured-ui-time.md#контрольные-замеры) — поиск на 12 симуляций занял 6,90 с вместо 26,19 с при совпадении полного JSON. Сброшена версия измерений для прогноза UI. Форматы и правила сохранены.

## Последняя проверка

- `PYTHONPATH=src:. .venv/bin/python -m unittest -v --durations 5` по модулям ниже. С учётом повторов отдельных проверок CI прошли 193 уникальных теста. Один браузерный тест из `test_dynamic_planning` пропущен из-за отсутствия Edge/Chromium. Его сценарий JavaScript выполнен в Node с имитацией окружения.
- `GITHUB_ACTIONS=true .venv/bin/python tools/check_quality.py --javascript`, actionlint и проверка обоих навыков прошли. `python -m tools.run_regression list` с сохранением и чтением плана при другом `PYTHONHASHSEED` — 12 583 теста, 1568 модулей. Полный прогон и wheel локально не запускались.
- [Разбор опубликованного 7d3dfe2](history-npc.md#проверки-опубликованного-7d3dfe2) относится к версии до локальных исправлений. В [integration-3](https://github.com/IPS277L/tow-encounter-balancer/actions/runs/51123431633/job/157874849103) дополнительно обнаружены ошибки Помощи (Help). На локальной базе до ускорения и после него одинаково воспроизвелись шесть ошибок. В тесте усилен защищающийся и оставлено место под бонус в пуле рыцаря. Все шесть тестов модуля прошли с реальным контроллером.
- После публикации проверить Linux, Chrome и время HTTP-сценариев. На двух последовательных запусках проверить сбор и повторное использование замеров GitHub Actions. Ускорение всего CI пока не измерено.

<details>
<summary>Проверенные модули для воспроизведения</summary>

```sh
export PYTHONPATH=src:.
.venv/bin/python -m unittest -v --durations 5 tests.unit.test_pc_runtime_queries tests.unit.test_pc_actor_query_admission tests.unit.test_pc_runtime_features tests.unit.test_m9_pc_melee_execution tests.unit.test_pc_reinforcement_registry tests.unit.test_pc_prepared_execution tests.unit.test_pc_prepared_equipment tests.integration.test_cooler_heads_native tests.integration.test_dynamic_process_json tests.integration.test_changeling_detachment tests.unit.test_pc_faith_prepared tests.unit.test_towr_ci tests.unit.test_regression_timings
.venv/bin/python -m unittest -v --durations 5 tests.unit.test_quality_checks tests.unit.test_pc_bash_scenarios tests.unit.test_pc_result_audit_boundary tests.unit.test_pc_projection_phases tests.unit.test_pc_trial_observer tests.unit.test_pc_process_session tests.integration.test_dynamic_process_execution
.venv/bin/python -m unittest -v --durations 5 tests.unit.test_towr_ci tests.unit.test_regression_timings tests.unit.test_dynamic_planning.DynamicPlanningTests.test_workload_precision_manual_override_and_seed_in_actual_javascript
.venv/bin/python -m unittest -v --durations 5 tests.integration.test_automatic_support_native
```

</details>

## Где искать прежние результаты

[Указатель истории](development-history.md) содержит прежние команды, ограничения и результаты. Для продолжения читать только нужную тему.

<!-- Исторические ссылки -->

<a id="npc--рои-великан-местность-и-врождённая-магия-ночной-режим"></a>

[NPC — Рои, Великан, местность и врождённая магия (ночной режим)](history-npc.md#npc--рои-великан-местность-и-врождённая-магия-ночной-режим)

<a id="магия-magic-билокация-bilocation"></a>

[Магия (Magic). Билокация (Bilocation)](history-magic.md#магия-magic-билокация-bilocation)

<a id="магия-magic-общая-приёмка-завершена"></a>

[Магия (Magic). Общая приёмка завершена](history-magic.md#магия-magic-общая-приёмка-завершена)

<a id="в-работе-видящий-духов-spiteseer-и-прикосновение-ветров-touched-by-the-winds"></a>

[В работе Видящий духов (Spiteseer) и Прикосновение Ветров (Touched by the Winds)](history-talents.md#в-работе-видящий-духов-spiteseer-и-прикосновение-ветров-touched-by-the-winds)

<a id="завершённый-блок-вера-faith"></a>

[Завершённый блок: Вера (Faith)](history-talents.md#завершённый-блок-вера-faith)

<a id="завершённый-блок-голос-обеты-грааля-и-раны-чемпиона"></a>

[Завершённый блок: голос, обеты Грааля и раны Чемпиона](history-talents.md#завершённый-блок-голос-обеты-грааля-и-раны-чемпиона)

<a id="завершённый-блок-отступление-и-верховые-атаки"></a>

[Завершённый блок: отступление и верховые атаки](history-talents.md#завершённый-блок-отступление-и-верховые-атаки)

<a id="завершённый-блок-перехватчик-железный-желудок-и-зоркий"></a>

[Завершённый блок: Перехватчик, Железный желудок и Зоркий](history-talents.md#завершённый-блок-перехватчик-железный-желудок-и-зоркий)

<a id="проверка-талантов-talents"></a>

[Проверка талантов (Talents)](history-talents.md#проверка-талантов-talents)

<a id="подготовленное-массовое-исполнение-adr-0143"></a>

[Подготовленное массовое исполнение: ADR-0143](history-runtime.md#подготовленное-массовое-исполнение-adr-0143)

<a id="производительность-стандартного-пресета-adr-0144-завершён"></a>

[Производительность стандартного пресета: ADR-0144 завершён](history-runtime.md#производительность-стандартного-пресета-adr-0144-завершён)

<a id="текущий-срез-боевые-таланты-персонажей-игроков"></a>

[боевые таланты персонажей игроков](history-generator.md#текущий-срез-боевые-таланты-персонажей-игроков)

<a id="текущий-срез-книжные-таланты-динамических-npc"></a>

[книжные таланты динамических npc](history-generator.md#текущий-срез-книжные-таланты-динамических-npc)

<a id="текущий-срез-магия-персонажей-в-генераторе"></a>

[магия персонажей в генераторе](history-generator.md#текущий-срез-магия-персонажей-в-генераторе)

<a id="текущий-срез-снаряжение-динамических-npc"></a>

[снаряжение динамических npc](history-generator.md#текущий-срез-снаряжение-динамических-npc)

<a id="текущий-срез-стрельба-динамических-npc"></a>

[стрельба динамических npc](history-generator.md#текущий-срез-стрельба-динамических-npc)
