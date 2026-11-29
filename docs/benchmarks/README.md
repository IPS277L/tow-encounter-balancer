# Измерения производительности

## Динамический генератор

[Измеренное ускорение подготовленного исполнения2026-11-29](../decisions/ADR-0144-owned-runtime-queries-and-measured-ui-time.md): свежий профиль, статические источники маунтов (Mounts), чистые запросы внутри точного принадлежащего кадра и measured UI ETA. [Сопоставимые замеры, полная parity кадров/proofs/RNG и границы проверки](../project-status.md#производительность-стандартного-пресета-adr-0144-завершён). Полный пользовательский поиск повторно не замерялся; числовой автоплан сохранён.

[Реальный контроль совместных целей2026-11-18](joint-target-control-2026-11-18.md):336боёв на трёх fullauto партиях, совместных point-matches не найдено. Сохранены partitions и полные screening→validation пары, интервалы, один ROUND_LIMIT и фактическая стоимость231.113s. Причина не изолирована; дальнейшая настройка и намеченный полный UI-план позднее отложены до [расширения боевой модели](../implementation-coverage.md).16адресных harness checks и проверка24native sources без повторных боёв пройдены.

[Планирование независимой final confirmation2026-11-18](confirmation-planning-2026-11-18.md):fixed-n KL bounds, m/n/error budget до открытия final tapes, явная достижимая precision при ограниченном ресурсе.31unit checks,72legacy parity rows,12288искусственных поисков за10.050s.106сертификатов при лучшей точности не компенсировали потерю ресурса search; reserve policy не внедрена. Все12сравнений/ограничения и следующий продуктовый выбор — в отчёте.

[Математический стенд allocation2026-11-18](search-allocation-2026-11-18.md):9216искусственных поисков за11.830s с известными вероятностями/длительностями, отдельные coverage/selection metrics, sequential confidence bounds с informative unknown. Сравнены ширина/точность и uniform/racing; общего выигрыша index нет, production не менялся. Дешёвое воспроизведение,18unit checks, все9сводных сравнений и следующий отдельный протокол final confirmation — в отчёте.

[Поиск по сохранённым пробам2026-11-18](../decisions/ADR-0136-observation-guided-composition-calibration.md#полная-серия-и-решение):672боя, оба прежних плато100%пройдены, средний error25.521→20.833п.п. Но две сильные регрессии и1unknown нарушили заранее заданные gates; solver отклонён и прежний runtime восстановлен. Все пары/интервалы/799.029sстоимости и59OKпосле возврата — в ADR;505/fullUI202не запускались.

[Управляемая выборка состава2026-11-17](../decisions/ADR-0135-controlled-numeric-composition-sampling.md): новый Python sampler сохраняет снаряжение (Equipment)/таланты (Talents) и меняет числовые параметры всех NPC. Контроль192боёв подтвердил изменение сложности, API сохранён. Автоматический feedback проверен на672боях и отклонён по заранее заданным gates; штатный поиск восстановлен. Таблицы, интервалы и проверка после возврата — в ADR.

[Расписание и наблюдаемость2026-11-17](../decisions/ADR-0134-proposal-schedule-and-observability.md): добавлена developer telemetry requested/applied/fallback/duplicates с доказанной parity. Цикл операций прошёл дешёвую проверку, но не улучшил672-trial подбор и снят; прежняя стратегия и новая наблюдаемость сохранены.

[Направленная числовая мутация2026-11-17](../decisions/ADR-0133-directed-numeric-component-mutation.md#результаты-всех-шести-поисков):672trials не изменили первые рекомендации, candidate не принят. Дешёвый decision replay без новых боёв показал9component-вызовов и только2эффективных изменения выбора; весь протокол/ограничения сохранены в ADR.

[Мутация двух NPC2026-11-17](../decisions/ADR-0132-two-member-component-mutation.md#все-пары-и-решение): шесть равнобюджетных сравнений,672trials. Гипотеза отклонена: один локальный выигрыш не компенсировал регрессии, исходный код восстановлен. Таблица, заранее заданные gates и фактическая проверка сохранены в одном ADR.

[Ускоренный count-step2026-11-17](dynamic-plateau-escape-2026-11-17.md): однофакторное равнобюджетное сравнение шести inputs. Гипотеза отклонена по заранее заданным per-cell gates; исходный алгоритм восстановлен. Две фиксированные10NPC-композиции дополнительно проверены на свежем404/64боя каждая: сохранены парные исходы, интервалы и все неподдержанные остановки.

[Устойчивость после ADR-0130](dynamic-stability-2026-11-17.md): шесть контрольных поисков на двух seed и один полный UI-контроль; найдена неудача рабочего автоплана с100%побед игроков. Сохранены фиксированный протокол, интервалы, стоимость и границы следующего однофакторного эксперимента proposals.

[Процессное исполнение2026-11-17](dynamic-process-execution-2026-11-17.md): полные планы с теми же seed/trials, проверка равенства отчётов, измеренный throughput и общий process-автоплан/ETA. Один pool на поиск, кооперативная отмена и новое CPU-aware UI default.

[Полные автоматические планы UI2026-11-17](dynamic-full-auto-plan-2026-11-17.md): два последовательных прогона без уменьшения выборок, реальные время/точность и перестановка финалистов после validation. Harness принимает точные экспорты через `--requests`, сохраняет seed/план и diagnostic replay при ошибке исполнения боя.

[Пакет тактики и автоплана2026-11-17](dynamic-planning-2026-11-17.md): локальное переиспользование оценок, сопоставление4×8и8×4screening при равном64-trial бюджете, три партии/дополнительный seed, новая общая модель стоимости UI. В developer harness доступны `--candidates`, `--exploration`, `--finalists`, `--validation`, `--minimum-npcs` и `--maximum-npcs`; точные команды и ограничения — в отчёте.

[Baseline после ADR-0125](dynamic-search-2026-11-16.md) сравнивает три демонстрационные партии на двух seed: melee, стрелок с союзником и та же группа с магом. Это реальные последовательные поиски с независимой проверкой финалистов; малый план48боёв не подтверждает качество стандартного большого поиска. Сохранены исходные запросы, результаты всех кандидатов и seed прогонов, затраты кандидатов и ограниченные повторы actual unsupported для диагностики.

```powershell
$env:PYTHONPATH = 'src'
.venv/Scripts/python.exe tools/benchmark_dynamic.py --output .cache/dynamic-baseline-2026-11-16.json
.venv/Scripts/python.exe tools/profile_dynamic.py .cache/dynamic-baseline-2026-11-16.json --output .cache/dynamic-profile.txt
```

Первый harness фиксирует точные входы и source SHA-256, время поиска и сериализации отдельно. Диагностические unsupported replays не входят в время/число trials поиска. Второй выбирает медленный наблюдавшийся состав, выполняет первый его trial обычно и под cProfile, сравнивает полные native-журналы; profile time не заменяет обычное wall time. Сырые JSON/`.pstats` пишутся в локальную `.cache`, краткие результаты и ограничения сохранены в отчёте. Команды не меняют игру или seed пользователя и не являются публичным API приложения.

Developer measurement также сохраняет `proposal_metrics`: число попыток/принятых составов/дубликатов, requested/applied count/component/restart и fallbacks. Запрошенный count может фактически стать component при недоступном resize; duplicate расходует попытку, но не trials. Компактные events сверяются с фактическим proposal accounting. Наблюдение возвращает тот же proposal и не расходует RNG; это часть developer artifact, не текущего public JSON результата или UI. [Границы и проверка](../decisions/ADR-0134-proposal-schedule-and-observability.md).

`joint_target_metrics` добавляет непересекающиеся partitions по двум целям и связывает screening/validation по полному упорядоченному GeneratedNpc source. Это postprocess point estimates, не confidence certificate. `--unsupported-samples 0` отключает дополнительные диагностические бои; по умолчанию остаётся до3replays. Все observed unknown indices/seeds/started-completed prefixes сохраняются отдельно в `unsupported_observations` даже при нуле replay. Их причины без исполнения не подставляются. [Протокол и область выводов](joint-target-control-2026-11-18.md).

## Историческое профилирование M3 и M6

`tools/profile_m3.py` — developer harness последовательного M3; это не CLI приложения. В исходном baseline domain, engine и simulation не менялись; результат первого performance-среза приведён ниже. [Baseline 2026-09-28](m3-baseline-2026-09-28.md) сохранён вместе с командой, runtime, revision исходного `src`, seed scheme, агрегатами, digest всех trial records и cProfile.

```powershell
$env:PYTHONPATH = "src"
py -3.14 tools/profile_m3.py --trials 100 --master-seed 20260928 --round-budget 5 --repeats 3 --top 12 --output docs/benchmarks/m3-baseline-2026-09-28.md
```

Команда заново записывает указанный отчёт. Для будущего сравнения сохранять новый отчёт под другим именем, чтобы исходный baseline оставался доступен. Параметры можно менять, но сравнивать разные версии движка нужно на одинаковых входах.

## Набор и методика

Фиксированы составы 1×1, 2×2, 3×2, обычный порядок сторон и actor/target priorities. Fixture строится непосредственно из public contracts без импорта тестов: numeric Warbow Shooting 3d/3, Damage 3, Medium–Long/2H; Athletics 3d/2; Resilience 3+1. Источник непосредственно проверен: BOOK-GM-GUIDE 1.1, Allies and Antagonists / Brigands & Footpads / Brigand, стр. 97. Это ranged excerpt, не полный Brigand. Facts — неподвижность, видимые осведомлённые противники в соседней Zone, достаточные боеприпасы, отсутствие дополнительных эффектов. Повторный Staggered → Wound; все GM-approved defeat dispositions — knocked out. Ограничения [ADR-0013](../decisions/ADR-0013-ranged-minion-scenario-input.md) сохраняются.

- Импорты и построение input вне измерений; каждый case прогревается на min(3, trials).
- Три wall-clock повтора через perf_counter без cProfile/tracemalloc. Перед каждой измеряемой фазой выполняется gc.collect вне таймера; GC остаётся в исходном режиме.
- Отдельный запуск tracemalloc измеряет максимум выделений Python во время пакета. Импорты, исходный fixture и уже существующий reference result не входят. Это **не RSS процесса** и не оценка всей памяти интерпретатора.
- Ещё один отдельный запуск cProfile даёт top cumulative/self time и callers dataclasses.replace. Cumulative строки перекрываются, их нельзя суммировать. Эти времена не заменяют обычный wall-clock.
- Все timed/memory/profile результаты сравниваются целиком с reference NpcRangedSimulationResult, включая каждый trial. Изменение records вызывает отказ даже при совпадении агрегатов. Digest в отчёте — SHA-256 от seed scheme и ordered строк `index|seed|outcome|attacks|visited_rounds`, разделённых LF, без завершающего LF.
- Профайлер/трассировщик, уже активный до measure, отклоняется. Ошибки не скрываются, tracemalloc выключается также при ошибке измеряемого запуска.

Замеры зависят от нагрузки, частоты CPU, runtime и прогрева. В частности, 3×2 на этих seeds заканчивается раньше и выполняет меньше Attack, чем 2×2: время не обязано расти только с числом участников. Этот небольшой набор не подтверждает масштабирование на большие составы или миллионы trials.

## Полученный baseline

CPython 3.14.5, Windows 11; source revision и CPU указаны в сыром отчёте. Во время финального baseline тесты/другие измерения параллельно не запускались. Во всех трёх обычных повторах, memory run и profile run records совпали.

| Состав | Медиана wall, с / 100 trials | Peak Python, КиБ | Attack | Посещённых раундов |
| --- | --- | --- | --- | --- |
| 1×1 | 0,306063 | 96,7 | 368 | 212 |
| 2×2 | 0,703143 | 145,1 | 810 | 307 |
| 3×2 | 0,647570 | 149,3 | 735 | 232 |

В 2×2 cProfile показывает 28487 вызовов dataclasses.replace с cumulative 0,746 с из 1,867 с корневого вызова профилируемого пакета. Существенная часть работы — конструкторы и проверки CombatRoundState, NpcRoundRequest и roster state. Это не основание отключать guards: они обеспечивают source continuity.

Callers позволяют выделить небольшой безопасный кандидат: getter [NpcRosterAttackExecutionResult.state](../../src/towr/domain/npc_roster_attack_models.py) заново создаёт roster/state при каждом чтении. На пакете 2×2 из него вызван replace 4334 раза, cumulative 0,088 с; на 3×2 — 3972 раза, 0,085 с. Эти числа относятся к вызовам replace из getter, **не к числу обращений к property**. Это один из источников затрат, а не вся стоимость validation и не обещанный процент ускорения.

## Выбранный по baseline срез (выполнен)

В NpcRosterAttackExecutionResult вычислять и сохранять immutable derived state один раз после исходной source validation. Сохранить все проверки, replay guards, Wounds/Conditions/history и исходные snapshots; не менять другие projections и не добавлять общий cache или mutable battle aggregate.

Проверить неизменность результатов ordinary Melee/Shooting, повторные чтения без повторного построения state, source/receipt отказов и полный набор тестов. Затем повторить эту же команду в отдельный отчёт: сравнить все trial digests/агрегаты, число replace calls из getter, median wall и peak Python. Прирост скорости оценивать по измерениям; увеличение памяти от сохранённого snapshot также указать. Параллелизм пока не добавлять.

Harness проверяется четырьмя детерминированными тестами в [test_m3_profiling.py](../../tests/unit/test_m3_profiling.py); точное время, проценты исходов и размер памяти не фиксируются как пороги тестов.

## Однократное построение Attack state

[Отчёт после изменения](m3-cached-attack-state-2026-09-28.md) использует те же fixtures, seeds, 100 trials, round budget 5 и три повтора. Source revision тот же, но с незакоммиченным изменением `src/towr/domain/npc_roster_attack_models.py`: private derived `_state` строится в конце `__post_init__`, getter только возвращает его. Все исходные проверки и алгоритм проекции сохранены. Новый отчёт записан отдельно; baseline не перезаписан. Финальный замер выполнен после полного набора тестов, без одновременной тяжёлой проверки.

| Состав | Median wall baseline → после, с | Изменение | Peak Python baseline → после, КиБ |
| --- | --- | --- | --- |
| 1×1 | 0,306063 → 0,273343 | −10,7% | 96,7 → 96,6 |
| 2×2 | 0,703143 → 0,584341 | −16,9% | 145,1 → 144,7 |
| 3×2 | 0,647570 → 0,643556 | −0,6% | 149,3 → 149,0 |

Все три trial-record SHA-256 и агрегаты совпали с baseline. Callers `replace` из прежнего getter и нового `_build_state`: 2×2 — 4334 → 1798 на тех же 810 Attack; 3×2 — 3972 → 1635 на 735 Attack. Getter больше не строит state. Сохранённый snapshot живёт вместе с result; общего cache нет. Локальный peak Python не вырос, но это не RSS, и измерения не доказывают улучшения всей памяти процесса или устойчивого процента ускорения. Для 3×2 разница wall мала относительно разброса повторов; cProfile times также нельзя использовать как обычный тайминг.

Три новых unit tests в test_m2_npc_roster_attack_execution.py подтверждают eager construction/repeated reads без replace/RNG, immutable inputs, все histories, пересборку при dataclasses.replace и прежние отказы до проекции. Полный набор 1787 tests OK.

## Сравнение последовательного режима и spawn

Опциональный process runner реализован ([ADR-0015](../decisions/ADR-0015-process-ranged-simulations.md)). Отдельный developer harness tools/benchmark_m3_parallel.py переиспользует те же numeric fixtures, seed 20260928, budget 5; batch_size 32, workers 1/2, три повтора на 100 и 1000 trials. [Отчёт 100](m3-spawn-100-2026-09-28.md), [отчёт 1000](m3-spawn-1000-2026-09-28.md).

```powershell
$env:PYTHONPATH = "src"
py -3.14 -m tools.benchmark_m3_parallel --trials 1000 --master-seed 20260928 --round-budget 5 --workers 1 2 --batch-size 32 --repeats 3 --output docs/benchmarks/m3-spawn-1000-2026-09-28.md
```

Для 100 trials команда та же с --trials 100 и отдельным output. Каждый process timer включает свежий pool, pickle request/factory, spawn/imports, исполнение, сбор compact records, validation и shutdown. Режимы чередуются по порядку; parent warm-up min(3, trials), fixture/imports родителя и gc.collect вне таймера. Замеры выполнены после полного набора тестов, без одновременного тяжёлого тестирования. Это обычный wall-clock без tracemalloc/cProfile; память дочерних процессов и общий RSS не измерялись.

| Trials | Состав | Sequential median, с | Spawn 1 worker, с | Spawn 2 workers, с | Sequential / 2 workers |
| --- | --- | --- | --- | --- | --- |
| 100 | 1x1 | 0.249827 | 1.181107 | 1.195772 | 0.209 |
| 100 | 2x2 | 0.663755 | 1.551590 | 1.445490 | 0.459 |
| 100 | 3x2 | 0.636179 | 1.487279 | 1.421033 | 0.448 |
| 1000 | 1x1 | 2.835034 | 3.951510 | 2.827635 | 1.003 |
| 1000 | 2x2 | 6.609370 | 7.296600 | 4.884708 | 1.353 |
| 1000 | 3x2 | 6.297143 | 7.233059 | 5.173094 | 1.217 |

Все compact records во всех режимах/повторах совпали, для 100 trials совпали также три SHA-256 исходного baseline и его агрегаты. Ratio больше 1 означает ускорение относительно последовательного запуска в этом замере. На 100 trials создание процессов не окупается. Результаты 1000 trials также относятся только к текущим runtime/host, worker count и этим сценариям; универсального порога выгодности или автоматического выбора режима из них не следует. Sequential остаётся самостоятельным API; пользователь выбирает process режим явно. Постоянный pool, больше workers и миллионы trials не проверялись.

На 1000 trials два workers дали median ratio 1,353 для 2×2 и 1,217 для 3×2. Для 1×1 ratio 1,003 практически не отличается от единицы. Один worker здесь медленнее sequential во всех составах. Разброс повторов (особенно 3×2) сохранён в сыром отчёте; эти числа не являются гарантией ускорения на другом host.

## Точный следующий шаг

M4 Schema, pure adapters, application service и CLI simulate выполнены; актуальный [статус](../project-status.md) сохраняет прежнюю границу правил.

[Аудит M4](../audits/m4-readiness.md) завершён; bounded evaluation списка с бюджетом и top_k по [ADR-0017](../decisions/ADR-0017-ranged-candidate-assessment.md) реализован. [ADR-0018](../decisions/ADR-0018-staged-ranged-evaluation.md) реализован с полным учётом повторных пакетов без prefix reuse. Генератор численности по [ADR-0019](../decisions/ADR-0019-ranged-composition-generation.md) реализован: явный резерв участников, неизменные профили/решения, предел составов и полный staged budget. Первый M5 закрыт [аудитом](../audits/m5-readiness.md) в текущем scope; [typed пример](../examples/m5/README.md) проверен в sequential/process. Контракт [JSON balance v1 / CLI balance](../decisions/ADR-0020-ranged-balance-json-v1.md) реализован полностью в текущем scope: Schema/adapters, application service, кодирование ошибок и CLI balance. Внешняя граница M5 закрыта [аудитом](../audits/m5-external-readiness.md); следующий этап M6 — ограниченный контракт ближнего боя Minions, выбранный пользователем. Backend/workers задаются явно, кандидаты исполняются по очереди; прежний simulation runner не менялся, новый benchmark в этом срезе не запускался.

## Melee baseline M6

[tools/profile_m6.py](../../tools/profile_m6.py) измеряет отдельный последовательный pipeline ADR-0022: simulation → aggregate summary. [Сырой baseline](m6-baseline-2026-09-28.md) содержит runtime/CPU, revision с отметкой незакоммиченного src, хеш фактических исходников/harness, seeds, каждый wall repeat, peak Python memory, trial digests и cProfile. Существующие M3 отчёты не перезаписаны; сравнение времени M3/M6 не является сравнением скорости одного сценария, поскольку профили/правила/seed schemes различаются.

```powershell
$env:PYTHONPATH = "src"
.venv/Scripts/python.exe tools/profile_m6.py --trials 100 --master-seed 20260928 --round-budget 5 --repeats 3 --top 20 --output docs/benchmarks/m6-baseline-2026-09-28.md
```

Команда перезаписывает указанный отчёт; будущий замер сохранять под другим именем. Fixture построен из public constructors без imports tests: здоровые Footpad 1×1/2×2/3×2, Dagger Close 3d/3 Dam2 1H, Athletics 3d/3, RES3, полные GM-approved knocked_out decisions. Непосредственно сверены BOOK-GM-GUIDE 1.1, Allies and Antagonists / Brigands & Footpads / Footpad, стр. 97 и BOOK-PLAYER-GUIDE 1.4, Rules / Attack Tests / Attack Modifiers, стр. 118–119. Lurker вне боя не применяется. Явные Close всех вражеских пар, awareness/LOS, stationary, полный состав одной Zone, отсутствие mounts/высоты/других правил и modifiers; обычный outnumbering одобрен всем actors. Выход в соседнюю Zone доступен, тактика повторного Staggered — SUFFER_WOUND. Исходный и целевой порядки заданы roster order.

Методика повторяет M3: warm-up min(3,trials), три отдельных perf_counter повтора, затем отдельные tracemalloc и cProfile, gc.collect вне таймеров. Импорты/fixture вне таймера, summary projection внутри. Полные compact result и aggregate summary сравниваются после каждой фазы; отличие records отклоняется даже при равных aggregates. SHA-256 records использует прежнее текстовое encoding `scheme + LF + index|seed|outcome|attacks|visited_rounds`, без завершающего LF. Source/harness hash: сортированные по relative POSIX path все src/**/*.py и tools/profile_m6.py, для каждого path в UTF-8 + NUL + raw SHA-256 bytes файла, затем общий SHA-256. Включены untracked sources, исключены bytecode и документация. Hash до/после замера обязан совпасть; он связывает отчёт с bytes, но не хранит их копию и не является доказательством происхождения среды.

CPython 3.14.5 / Windows 11. Во время baseline полный набор тестов и другие наши тяжёлые проверки не выполнялись. Успешно совпали результаты всех трёх обычных повторов, memory/profile runs. Внешняя нагрузка ОС не контролировалась. Peak — дополнительные Python allocations пакета, не RSS: заранее созданные input/reference result, импортированные модули не включены. Cumulative rows перекрываются, их нельзя суммировать или трактовать как обычный wall time.

| Состав | Медиана wall, с / 100 trials | Peak Python, КиБ | Цель / поражение / лимит / unsupported | Attack | Посещённых раундов |
| --- | --- | --- | --- | --- | --- |
| 1×1 | 0,396322 | 87,8 | 52 / 48 / 0 / 0 | 312 | 182 |
| 2×2 | 0,770624 | 125,1 | 58 / 42 / 0 / 0 | 606 | 227 |
| 3×2 | 0,703346 | 148,4 | 96 / 4 / 0 / 0 | 616 | 209 |

Это наблюдения фиксированных seeds, не статистическая гарантия баланса/скорости. Отсутствие round_limit/unsupported в этих 300 trials не отменяет такие исходы; они проверены отдельными тестами simulation. Время не обязано расти с численностью: число ходов/раундов, поражений и resume различается. CPU affinity, RSS, другие ОС/Python 3.12 и большие пакеты не проверялись.

### Выбранный следующий performance-срез

В 2×2 cProfile показывает 21483 вызова dataclasses.replace (cumulative 0,733 с). Это главным образом построение typed snapshots и validation; отключать guards нельзя. Узкий повторяемый источник затрат — [MinionDefeatAcknowledgementResult.continuation](../../src/towr/domain/minion_defeat_models.py): getter каждый раз строит одинаковые roster history и NpcRoundRequest. Из getter вызван replace 1304 раза / 0,065 с для 1×1; 1832 / 0,082 с для 2×2; 1908 / 0,092 с для 3×2. Это количество replace calls, а не количество defeat или чтений property; getter делает два replace. Числа не являются обещанием процента ускорения.

Выбранный срез (теперь выполнен ниже): однократно построить immutable continuation в MinionDefeatAcknowledgementResult после проверки source, с private derived field `init=False, repr=False, compare=False`. Getter возвращает тот же snapshot. Сохранить все source/GM/receipt/replay guards, удаление только подтверждённого pending, остальные pending и histories; dataclasses.replace(result, source_request=...) должен пересобирать derived value. Не вводить общий cache и не оптимизировать остальные getters одновременно.

Проверить repeated reads без replace/RNG, frozen sources и сохранность чужих pending, typed/foreign/stale/replay отказы и полную регрессию ranged/Melee. Затем повторить baseline в новый отчёт с теми же seeds/параметрами, сравнить три trial digests и агрегаты, wall/peak и replace callers. Сохранённый snapshot продлевает время жизни объекта; возможную цену по памяти оценить вместе со скоростью. Результат оптимизации приведён ниже; Melee process backend/балансировщик не добавлены.

Harness покрыт [5 детерминированными тестами](../../tests/unit/test_m6_profiling.py): fixtures, реальная композиция измерений/summary/report, расхождение records в каждой фазе, invalid settings/active profiler и cleanup tracing при ошибке, hash untracked sources/harness. Точные времена, проценты и байты не являются test expectations.

## Однократная Minion defeat continuation

[Отчёт после изменения](m6-cached-defeat-continuation-2026-09-28.md) получен тем же неизменённым tools/profile_m6.py: 100 trials, seed 20260928, budget 5, три повтора, top 20. Production-изменение только в MinionDefeatAcknowledgementResult: private derived continuation строится в конце source validation, getter возвращает её. [Контракт ADR-0010](../decisions/ADR-0010-single-minion-round.md#однократная-проекция-minion-defeat-continuation). Исходный baseline сохранён. Новый benchmark выполнен после полного набора тестов, отдельно от тяжёлых проверок.

| Состав | Median wall baseline → после, с | Наблюдаемое изменение | Peak Python baseline → после, КиБ | Replace calls из getter → builder |
| --- | --- | --- | --- | --- |
| 1×1 | 0,396322 → 0,272819 | −31,2% | 87,8 → 87,6 | 1304 → 200 |
| 2×2 | 0,770624 → 0,602216 | −21,9% | 125,1 → 125,0 | 1832 → 458 |
| 3×2 | 0,703346 → 0,622719 | −11,5% | 148,4 → 148,4 | 1908 → 458 |

Все три trial-record SHA-256, seeds/бюджеты, четыре outcome counts, суммы Attack/visited rounds совпали с baseline. Между повторами, tracemalloc и cProfile также совпали полные result/summary. Replace из прежнего getter исчез; builder выполняет по два replace на acknowledgement. Cumulative replace time из него изменилось 0,065→0,007 с, 0,082→0,023 с, 0,092→0,032 с соответственно. Это профилируемые вложенные времена, не обычный wall-clock.

Сохранённый snapshot удерживается вместе с result: добавлена ссылка и продлено время жизни проекции. В измеренном incremental peak Python роста не видно, но это не доказательство уменьшения памяти каждого result или всего процесса; RSS не измерялся. Наблюдаемая разница wall time включает шум среды: повтор 2×2 лежит между 0,532522 и 0,760313 с, CPU affinity/частота и нагрузка ОС не контролировались, запуски baseline/после не чередовались. Поэтому весь процент разницы нельзя приписать только этому изменению или обещать его на другом host. Надёжный структурный результат — отсутствие повторного построения getter и меньше replace при идентичных игровых результатах.

Три новых unit tests проверяют eager construction, repeated reads/apply без построения, сохранность source/очереди/histories, rebuild через dataclasses.replace, immutable value/identity contract и отказ invalid source до builder. Полный набор **2055 tests OK (126,598 с)**, Python 3.14.5, включая ranged/Melee и реальные spawn workers. Следующий шаг — отдельный контракт опционального Melee process runner; дальнейшая оптимизация других getters в этот срез не включалась.

## Melee sequential и spawn

[Harness](../../tools/benchmark_m6_parallel.py) сравнивает прежние Footpad fixtures 1×1/2×2/3×2 из tools/profile_m6.py через публичные sequential/process APIs ADR-0022/0023. Seed 20260928, round budget 5, workers 1/2, batch_size 32, три повтора; отчёты: [100 trials](m6-parallel-100-2026-09-28.md) и [1000 trials](m6-parallel-1000-2026-09-28.md).

```powershell
$env:PYTHONPATH = "src"
.venv/Scripts/python.exe -m tools.benchmark_m6_parallel --trials 100 --master-seed 20260928 --round-budget 5 --workers 1 2 --batch-size 32 --repeats 3 --output docs/benchmarks/m6-parallel-100-2026-09-28.md
.venv/Scripts/python.exe -m tools.benchmark_m6_parallel --trials 1000 --master-seed 20260928 --round-budget 5 --workers 1 2 --batch-size 32 --repeats 3 --output docs/benchmarks/m6-parallel-1000-2026-09-28.md
```

Импорты/создание fixture и gc.collect вне таймера; warm-up min(3,trials) только в родителе. Каждый process run создаёт и закрывает отдельный spawn pool: сериализация, импорты детей, исполнение, сбор/валидация результата, shutdown и проекция summary входят в wall time. Порядок режимов чередуется между повторами, сравнение результатов выполняется после таймера. Проверяются все compact records и summary, включая exact parent request; изменение отдельных trial при равных агрегатах всё равно отклоняется. Активные cProfile/tracemalloc запрещены. Во время измерений наши тесты/прочие тяжёлые проверки не запускались.

Source/harness SHA-256 охватывает все src/**/*.py (включая untracked), tools/profile_m6.py и tools/benchmark_m6_parallel.py: сортировка по relative POSIX path, UTF-8 path + NUL + raw SHA-256 bytes каждого файла, затем общий SHA-256. Перед/после hash должен совпасть; изменение source отклоняется до записи отчёта. Bytecode/docs исключены. Этот состав hash отличается от sequential baseline добавленным benchmark-файлом; для сопоставления результатов используются отдельные trial digests.

[6 детерминированных tests](../../tests/unit/test_m6_parallel_benchmark.py) проверяют preflight, чередование/число вызовов, полные records при равных агрегатах, изменённую summary/чужой source, охват source hash и сохранение существующего отчёта при смене sources. Скорость/процент/точные времена не являются test expectations. Память процессов/RSS, CPU affinity, другие ОС/Python 3.12, другие batch_size/числа workers и точная граница окупаемости не измеряются.

Оба отчёта получены на CPython 3.14.5 / Windows 11, source/harness hash `68242ce2d97df7380616cb3f4d3067f5839a32b5a8ff8e00b9d884206b3d7c6e`. Production sources и прежний profile_m6.py в этом шаге не менялись; существовавшие 16 dirty/untracked файлов сохранены. Это локальные измерения; нагрузка ОС/частота CPU не контролировались.

| Trials | Состав | Sequential median, с | Spawn 1 worker, с | Spawn 2 workers, с | Sequential / 2 workers |
| --- | --- | --- | --- | --- | --- |
| 100 | 1×1 | 0,239749 | 1,214179 | 1,244014 | 0,193 |
| 100 | 2×2 | 0,667988 | 1,665821 | 1,631946 | 0,409 |
| 100 | 3×2 | 0,564308 | 1,523539 | 1,446229 | 0,390 |
| 1000 | 1×1 | 2,533090 | 3,384226 | 2,423846 | 1,045 |
| 1000 | 2×2 | 5,379529 | 6,382962 | 4,085481 | 1,317 |
| 1000 | 3×2 | 5,747761 | 6,755413 | 4,267088 | 1,347 |

На 100 trials spawn медленнее во всех составах; один worker медленнее также на 1000. Для 1000 trials два workers дали локальное преимущество 2×2/3×2. Разница 1×1 мала, диапазоны повторов перекрываются; гарантии выигрыша или точного порога из неё не следует. Автоматический backend/CPU count, persistent pool, подбор batch_size и дополнительная оптимизация не добавлены.

Все 54 полных timed batches (два объёма × три состава × три режима × три повтора) имеют равные records/summary внутри соответствующего входа. Три 100-trial digests и агрегаты совпали с прежним sequential baseline/continuation report. На 1000 trials сохраняются отдельные ROUND_LIMIT (1/2/3 соответственно составам); unsupported в этих seeds не встретился, но проверен deterministic tests. Исходы не фильтруются, denominator/метрика не меняются. [Аудит массовой Melee-симуляции](../audits/m6-simulation-readiness.md) завершён; hash sources/harness совпадает с отчётами. [Контракт оценки Melee-кандидатов ADR-0024](../decisions/ADR-0024-melee-candidate-assessment.md) подготовлен; pure assessment реализован, list models с бюджетом также реализованы, следующий шаг — application service; автоматический выбор backend по этим измерениям не добавлен.

## M7: исходное профилирование mixed simulation

[Harness](../../tools/profile_m7.py), [сырой отчёт](m7-baseline-2026-09-29.md), [7 deterministic tests](../../tests/unit/test_m7_profiling.py). Production src в этом срезе не менялся. Три admitted numeric fixtures используют public constructors: 2×1 (один лучник + Footpad против Footpad), 3×2 (один лучник + два Footpad против двух Footpad), 2×2 (по лучнику и Footpad на стороне). Позиции, все Close/Medium pairs, target/actor order и GM policies перечислены в отчёте. Эти сценарии не моделируют полный NPC catalog.

Каждый пакет: 100 trials, master_seed=20260929, round_budget=5; warm-up 3 trials, затем три обычных wall repeats, отдельные tracemalloc и cProfile. Все пять полных результатов и summaries каждого состава совпадают; всего исполнено 1509 trials с прогревом. Summary projection входит в замер, создание fixtures/imports/gc.collect — нет. Unsupported не фильтруется. В отчёте сохранены canonical digests index|seed|outcome|attacks|visited (ASCII, строки через LF, перед ними seed scheme + LF; SHA-256), а также counts/Attack/visited totals. Mean получается из соответствующего total / 100.

| Состав | Median, с | Peak Python, KiB | achieved / defeated / limit / unsupported | Attack / visited |
| --- | --- | --- | --- | --- |
| 2×1 | 0,262295 | 86,6 | 84 / 0 / 0 / 16 | 298 / 158 |
| 3×2 | 0,590020 | 152,7 | 86 / 0 / 0 / 14 | 643 / 212 |
| 2×2, два лучника | 0,396317 | 120,9 | 3 / 8 / 0 / 89 | 420 / 190 |

Все три состава дали реальные unsupported, включая 2×1/3×2: фиксированная роль оставляет живого Melee actor без Close target. Эти остановки не являются поражением/ничьёй, нулевой round_limit в данной выборке не убирает этот исход из контракта. Проценты наблюдения не становятся test oracle или оценкой баланса.

CPython 3.14.5 / Windows 11; source/harness SHA-256 `529d908bbfa1885419038f94845dfcf3718db6d663e807d8252e669ed6f5ff43` совпал до/после измерений. Hash включает все src/**/*.py, в том числе untracked, и tools/profile_m7.py: отсортированные relative POSIX paths, UTF-8 path + NUL + raw SHA-256 содержимого, затем общий SHA-256. Docs/tests/bytecode исключены. Проверяется фактическое рабочее дерево; HEAD сам по себе не описывает незакоммиченные mixed modules. Смена hash отклоняется до записи отчёта.

Профиль показывает 10 218 / 21 415 / 15 303 dataclasses.replace calls соответственно составам. Большая часть относится к необходимой валидации; cumulative строки пересекаются и не складываются. Узкий кандидат: NpcRoundResult.continuation делает replace заново при каждом чтении. На 182 / 360 / 304 построенных round results приходится 860 / 1568 / 1494 таких replace (около 4,4–4,9 на result), с profiled cumulative 0,029 / 0,070 / 0,062 с. Это свидетельство повторной работы, а не обещание соответствующего wall-time ускорения. Уже существующие caches Attack.state и MinionDefeatAcknowledgementResult.continuation не менялись.

Проверить узкую оптимизацию NpcRoundResult.continuation: один раз строить validated immutable NpcRoundRequest после полной проверки steps и хранить его в init=False/repr=False/compare=False поле. Сохранить public value semantics, source/replay guards, pending, weapons и histories; dataclasses.replace должен пересчитывать проекцию, pickle/deepcopy — сохранять её значение. Покрыть все четыре NpcRoundOutcome и Blunderbuss/weapon continuation, отсутствие RNG/повторного исполнения. Затем повторить тот же mixed benchmark (100 trials, seed=20260929, budget=5) и сравнить три trial digests, полные records/summary, wall time и peak allocation. При отсутствии воспроизводимого выигрыша или неприемлемой цене памяти отказаться от изменения. Другие caches, ослабление validation, process, balance/CLI и игровые расширения в этот шаг не входят.

Память — incremental traced Python allocations одного пакета, не RSS; ранее созданные fixtures/reference results не входят. Профилировщик меняет время исполнения. CPU affinity/частота и фоновая нагрузка ОС не контролировались, времена локальные. Mixed spawn, большие пакеты, другие Python/ОС и installed wheel не измерялись. Результаты прежних M3/M6 не являются benchmark mixed backend. Семь tests проверяют fixtures, equality полных records даже при равных агрегатах, реальный unsupported, очистку tracer при исключении, параметры измерения, состав source hash и сохранение прежнего отчёта при изменении sources; порог скорости/случайный процент не фиксируют.

## Эксперимент с round continuation: отказ от кеширования

[Разбор и воспроизведение](m7-round-continuation-review.md) содержат свежие before/candidate отчёты и дополнительное чередующееся сравнение. Кандидат корректен на проверенных сценариях и устраняет повторные построения, но убедительный общий wall-time выигрыш не подтверждён; на 3×2 улучшения нет, выигрыш 2×2 не воспроизведён при чередовании. Диапазоны заметно перекрываются. Production и tests восстановлены, profile_m7.py не менялся. Сохранённый patch — исторический артефакт, не активная оптимизация. Следующий шаг — контракт опционального mixed process, без обещания ускорения или auto backend.

## Mixed sequential и spawn

[Harness](../../tools/benchmark_m7_parallel.py), [6 deterministic tests](../../tests/unit/test_m7_parallel_benchmark.py), отчёты [100 trials](m7-parallel-100-2026-09-29.md) и [1000 trials](m7-parallel-1000-2026-09-29.md). Используются прежние fixtures tools/profile_m7.py: 2×1/3×2 с одним лучником и 2×2 с двумя; master_seed=20260929, round_budget=5. Три повтора чередуют sequential / workers=1 / workers=2 и обратный порядок, batch_size=32. Каждый process вызов создаёт новый spawn pool: wall time включает serialization, startup/imports, исполнение, сбор/валидацию и shutdown; summary projection также внутри замера. Создание fixtures, parent warm-up по три trials, gc.collect и equality checks вне таймера. cProfile/tracemalloc не включены.

| Trials | Состав | Sequential median, с | Spawn 1 worker, с | Spawn 2 workers, с | Sequential / 2 workers |
| --- | --- | --- | --- | --- | --- |
| 100 | 2×1 | 0,259038 | 1,189841 | 1,228855 | 0,211 |
| 100 | 3×2 | 0,583309 | 1,482604 | 1,458259 | 0,400 |
| 100 | 2×2 | 0,406256 | 1,317309 | 1,320704 | 0,308 |
| 1000 | 2×1 | 2,575308 | 3,447408 | 2,548045 | 1,011 |
| 1000 | 3×2 | 5,640643 | 6,520649 | 4,345600 | 1,298 |
| 1000 | 2×2 | 3,950737 | 4,863299 | 3,302101 | 1,196 |

На 100 trials оба process режима медленнее sequential во всех составах; один worker медленнее также на 1000. Два workers на 1000 дали локальное преимущество 3×2/2×2. Для 2×1 диапазоны повторов перекрываются (sequential 2,562–2,836 с, process 2,546–2,617 с), разница медиан не обосновывает обещание выигрыша. Это измерения Windows 11 / CPython 3.14.5 на одном компьютере; CPU affinity/частота и внешняя нагрузка ОС не контролировались. Память процессов/RSS, другие Python/ОС, большие бюджеты, другие worker counts/batch sizes и installed wheel не измерялись. Auto backend, persistent pool и новые caches не добавлены.

Все 54 timed batches (два объёма × три состава × три режима × три повтора) имеют равные полные records/summary внутри соответствующего входа; всего 29 700 timed trials и 18 warm-up. Три 100-trial digests/counts/Attack/visited совпали с исходным mixed baseline. На 1000 trials achieved/defeated/limit/unsupported равны 875/0/0/125, 852/0/0/148 и 32/136/1/831 соответственно составам. Реальные unsupported остаются отдельным техническим исходом: их нельзя отфильтровать, считать поражениями или использовать оставшиеся trials как новый denominator. Эти проценты не являются оценкой баланса или test oracle.

Source/harness SHA-256 обоих отчётов: `a7598993f8153e00c0d5b25b230a86f11d33df559407ce9ca75944acbf34ce59`, проверен до/после каждого замера. Область hash: все src/**/*.py, включая untracked, tools/profile_m7.py и tools/benchmark_m7_parallel.py; алгоритм paths/content тот же, что у profiling. Область шире исторического baseline, поэтому общий hash между ними напрямую не сравнивается. Production src и profile_m7.py не менялись в этом срезе; все 24 существовавших dirty/untracked файла сохранены. [Общий аудит массовой mixed-симуляции](../audits/m7-mass-simulation-readiness.md) завершён: актуальный source/harness hash совпал с обоими отчётами, повторных замеров не потребовалось. Следующий шаг — контракт оценки mixed-кандидатов; реализация балансировщика и JSON/CLI остаются отдельными этапами.

После добавления pure mixed assessment (ADR-0031) общий source/harness hash изменился: его область включает весь src, в том числе balance. Сохранённые mixed benchmark отчёты относятся к дереву предыдущего среза. Simulation/engine/tools этим добавлением не менялись; новых замеров и новых performance-выводов для assessment нет.


## M8: исходное профилирование sequential magic simulation

[Контракт](m8-profiling-contract.md), [harness](../../tools/profile_m8.py), [authored fixtures](../../tools/m8_benchmark_fixtures.py), [сырой baseline](m8-baseline-2026-10-26.md) и [аудит/интерпретация](../audits/m8-profiling-readiness.md). Production src не менялся. Два трёхакторных боевых inputs с разными target priorities и шестью scene frames; отдельный missing-departure control останавливается до dice/action. 34 deterministic tests проверяют fixtures и методику, включая Python 3.12 cProfile monitoring guard.

N=100, seed=20261026, B=4, три wall repeats + отдельные trace/profile, всего 1509 trials с прогревом. Медианы боевых cases — 0,184446 и 0,215089 с; traced peaks 773,7/953,2 KiB, unsupported 20/11 учтены в общем N. Нулевая control остановка — 0,015296 с/100, отдельно от боя. Все records/summaries равны во всех пяти режимах измерения каждого case. CPython 3.12.15 / macOS 26.5.1 arm64, source/harness hash `2d2444c68b9152843ea92f1048c41881e0f76fcceb561012c372509591736bc4` совпал до/после.

Repeated validated state projections видны в profile, но cache/ослабление guards не добавлены. [Process transport/spawn ADR-0039](../decisions/ADR-0039-process-magic-simulations.md) и finite probe готовы; [production backend](../audits/m8-process-readiness.md) реализован и проверен отдельными correctness tests; следующий шаг — сравнение sequential/process. Baseline не доказывает выгодность процессов. Большие N, startup/serialization и другие runtime/ОС требуют отдельного измерения. Полный suite после baseline: 3114 tests, прежние 33 dataclasses errors Python 3.12, новых ошибок нет.


После добавления production magic process module ADR-0039 общий source/harness hash изменился: manifest включает весь src. Старый baseline выше относится к предыдущему дереву; existing sequential/engine/rules и оба harness файла не менялись. Нового performance-вывода по process из readiness tests или public example нет. Следующий benchmark должен сравнить оба backend на одном актуальном дереве и включить startup/serialization/normalization/shutdown; control остаётся отдельным от боевых workloads.

## M8 sequential и spawn

[Методика](m8-parallel-comparison-contract.md), [harness](../../tools/benchmark_m8_parallel.py), [17 deterministic tests](../../tests/unit/test_m8_parallel_benchmark.py), сырые отчёты [100](m8-parallel-100-2026-10-27.md) и [1000 trials](m8-parallel-1000-2026-10-27.md), [проверка готовности среза](../audits/m8-parallel-comparison-readiness.md). Прежние authored fixtures и seed=20261026/B=4 не менялись. Workers1/2, batch32, три чередующихся повтора, новый spawn pool на вызов. Все startup/imports/serialization/normalization/shutdown costs и summary включены в wall.

| N | Case | Sequential median, с | Spawn 1 worker, с | Spawn 2 workers, с | Sequential / 2 workers |
| --- | --- | --- | --- | --- | --- |
| 100 | curse-routes | 0,186316 | 0,442264 | 0,374865 | 0,497 |
| 100 | champion-pressure | 0,216594 | 0,469757 | 0,395578 | 0,548 |
| 100 | missing-departure (control) | 0,015486 | 0,262543 | 0,260722 | 0,059 |
| 1000 | curse-routes | 1,787840 | 2,088794 | 1,187143 | 1,506 |
| 1000 | champion-pressure | 1,995281 | 2,272136 | 1,289606 | 1,547 |
| 1000 | missing-departure (control) | 0,151947 | 0,405315 | 0,334191 | 0,455 |

На N100 процессы медленнее во всех cases. На N1000 два workers локально быстрее двух боевых inputs; наблюдённые диапазоны не пересекаются: curse sequential 1,784–1,822 с против process 1,185–1,188; pressure 1,994–2,005 против 1,277–1,290. Один worker медленнее везде. Zero-action/zero-draw control быстрее sequential на обоих N; его нельзя усреднять с боем. Это CPython3.12.15/macOS26.5.1 arm64, batch32; CPU affinity/частота и внешняя нагрузка ОС не контролировались. Другие workload/host/runtime, память/RSS, workers/batch search, persistent pool и installed-wheel performance не измерены. Auto backend/cache и production-оптимизаций нет.

Все 54 measured full results/summary равны внутри соответствующего входа, original parent request/scenario identity сохранена. Input/global RNG/active children неизменны. Исполнено 29 700 measured trials +18 warm-up. N100 digests/counts/actions/started/completed точно совпали с historical baseline. На N1000 counts achieved/defeated/limit/unsupported: 783/0/57/160 и 629/0/250/121 для боевых cases; control 0/0/0/1000. Totals actions/started/completed: 5193/2059/1899, 5720/2412/2291 и 0/1000/0. Unsupported включены в общий N; данные не являются метрикой сложности или test oracle.

Source/harness SHA-256 обоих отчётов: `f20131529ea476bfc61b3f37c29262b1dbe13f60cdca615b8f5c44e7dd55130d`, одинаков до/после и независимо пересчитан при ревью. Manifest — 396 files: весь src Python + profile_m8, fixtures и новый harness, алгоритм paths/content описан в методике. Он шире historical profiling manifest; старый hash напрямую не сравнивается. Production src, fixtures и прежние tools/tests не менялись. [Общий аудит массовой magic simulation](../audits/m8-mass-simulation-readiness.md) завершён: текущий source/harness hash совпал с обоими отчётами, повторные замеры не потребовались. Следующий шаг — отдельный assessment-контракт/probe.

После добавления magic assessment/list/service (ADR-0040), staged models/helper/service (ADR-0041) и generation models/construction/errors (ADR-0042) общий source/harness hash изменился: manifest охватывает весь src, включая balance/application. Сохранённые magic benchmark reports относятся к дереву перед этим добавлением; simulation/engine/fixtures/tools не менялись. Повторных замеров и новых performance-выводов для assessment нет.
