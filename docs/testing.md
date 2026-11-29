# Тестирование

Объём выбирается по [AGENTS.md](../AGENTS.md#политика-проверок). Проверяем изменённое поведение и зависимые границы. Статус сообщает фактический результат; [подробная историческая инвентаризация](testing-history.md) читается только при поиске конкретного случая.

## Выбор проверок

| Изменение | Нужная проверка |
|---|---|
| Правило/модель | Детерминированные исходы, source/type guards и однократное применение |
| Связь компонентов | Сквозной путь через затронутые слои, результат и обязательные follow-ups |
| JSON/CLI | Строгое чтение, current schemas, полный source echo и ошибки; репрезентативные маршруты запуска |
| Process execution | Seed/source/aggregate parity и реальный spawn при изменении этого механизма |
| Документация | Согласованность и локальные ссылки; исполнение примера только при изменении его кода/контракта |
| Общая контрольная точка | Полная регрессия по основаниям; installed wheel при проверке доставки |

После исправления повторяются упавший и релевантные зависимые тесты. Не повторять успешную тяжёлую матрицу ради нового названия этапа. Не выдавать составной результат за единый зелёный полный прогон.

```powershell
$env:PYTHONPATH = 'src'
.venv/Scripts/python.exe -m unittest tests.unit.test_k1_opposed_test -v
```

## Общая подготовка тестов

Повторяющиеся builders находятся в [tests/support](../tests/support/). Например, [Magic JSON fixtures](../tests/support/magic_json_fixtures.py) дают свежий документ и явные варианты Miscast для simulation/balance. Каждый вызов независим; matching assertions balance не разделяют mutable policy object. Helper не исправляет неизвестные поля, version или malformed source.

Использовать небольшой helper при реальном повторении, сохраняя явные условия конкретного теста. Не создавать универсальный DSL и не переносить весь test suite ради единообразия. Ожидаемый игровой результат задаётся независимо от production-алгоритма. Источники Оглушающего удара (Bash Attack), используемые unit/integration потребителями, находятся в [pc_bash_scenarios.py](../tests/support/pc_bash_scenarios.py), без импорта другого test module.

Public example добавляется для значимой пользовательской возможности; внутренний переход обычно проверяется в unit/integration. Собственный copied probe, audit document и wheel для каждого правила не обязательны. Monte Carlo не проверяет точное значение вероятности.

Файловые/browser проверки используют [workspace_temp_directory](../tests/support/workspace_temp.py): свежая папка в `.cache` с обычными правами рабочего каталога, без изменения ACL. Перед очисткой проверяется её фактический путь. Это устраняет зависимость от особых прав Windows на системные временные папки.

## Быстрые автоматические проверки

[tools/check_quality.py](../tools/check_quality.py) компилирует Python из `src`, `tests` и `tools` без исполнения и записи bytecode, затем проверяет синтаксические импорты между слоями. Домен и правила не зависят от engine/controllers/simulation/balance/application/adapters/CLI; engine не зависит от simulation/balance/application/adapters/CLI. Абсолютные, относительные и `TYPE_CHECKING` imports проверяются одинаково. Динамические импорты и игровая корректность этим анализом не доказываются.

```powershell
.venv/Scripts/python.exe tools/check_quality.py
# Дополнительно проверить синтаксис JS assets; требуется Node.js в PATH:
.venv/Scripts/python.exe tools/check_quality.py --javascript
```

Корень определяется по расположению скрипта; текущая рабочая папка не влияет на набор файлов. JavaScript проверяется через `node --check`, без исполнения UI. Это быстрые проверки синтаксиса/границ, не форматтер, полная типизация или замена адресным тестам.

[GitHub Actions](../.github/workflows/quality.yml) выполняет эти проверки и небольшой явный набор детерминированных boundary tests на push/PR. Зависимости читаются из `pyproject.toml`; сборка пакета, полный regression и browser matrix в этот быстрый job не включены. UI resources и установленный wheel проверяются при изменении доставки по общей политике.

## Контрольная точка проекта

Подготовленный Monte Carlo runtime сравнивается с диагностическим путём по каждому frame/proof/RNG и всем полям trial record. Основные адресные модули: `test_pc_prepared_execution`, `test_pc_prepared_equipment`, `test_pc_runtime_features`, `test_pc_trial_observer`; общий helper — `tests/support/pc_prepared_assertions.py`. Проверять также публичные cold guards и реальные sequential/process/HTTP consumers по риску. Сравнение по одному seed подтверждает воспроизводимость конкретного сценария, а не статистическую точность Monte Carlo. Замеры запускать отдельно от тяжёлых тестов; public diagnostic cost и массовый подготовленный trial обозначать раздельно.

`test_pc_runtime_queries` проверяет границы переиспользования чистых запросов: exact issued frame и типы аргументов, отдельные forecast/следующий кадр, отказ foreign/stale/copy, отсутствие cache исключений и очистку после close. `test_dynamic_planning` сохраняет числовые assertions прежнего автоплана и проверяет measured ETA в узком настоящем JS browser harness: elapsed/parallel throughput, пропущенные polls, stale/cancel/storage и неизменность request/precision. Его успешный результат не заменяет полную browser matrix.

Полный набор, только при основании из политики:

```powershell
$env:PYTHONPATH = 'src'
.venv/Scripts/python.exe -m unittest discover -s tests -v
```

Import-only discovery проверяет доступность модулей и helpers, но не считается исполнением тестов. Исторические результаты и known errors остаются в соответствующих ADR/аудитах.
