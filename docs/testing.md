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

## Регрессия в GitHub Actions

Каждый push ветки запускает [regression.yml](../.github/workflows/regression.yml) независимо от [quality.yml](../.github/workflows/quality.yml). Новый push той же ветки отменяет её устаревший прогон. Все восемь заданий допускают параллельное исполнение, фактическое число одновременных запусков зависит от доступных исполнителей GitHub. Лимит одного задания составляет 180 минут. Сбой одной группы позволяет остальным закончить работу.

[Запуск групп](../tools/run_regression.py) использует тот же `unittest discover -s tests`, что и полная локальная проверка. Модули в порядке обнаружения распределяются по очереди между двумя группами unit и шестью integration. Тесты JSON и replay входят в свои модули. Ошибка импорта или неизвестное семейство прерывает запуск. Проверки браузера используют существующее определение доступного браузера. Пропуски видны в логе unittest.

Из корня проекта на macOS или Linux можно вывести размеры групп без исполнения тестов и проверить последний push текущей ветки.

```sh
PYTHONPATH=src:. .venv/bin/python -m tools.run_regression list
.venv/bin/python tools/towr_ci.py
```

Для воспроизведения одной группы замени `list` её именем, например `integration-2`. На Windows используй `.venv/Scripts/python.exe` и `$env:PYTHONPATH = 'src;.'`. При изменении числа групп обновляй матрицу workflow и `SHARDS` вместе.

### Чтение результатов в Codex

В начале каждой задачи разработки Codex проверяет CI по инструкции из [AGENTS.md](../AGENTS.md#перед-началом-задачи). Для отдельного запроса в CLI достаточно написать `$towr-ci проверь текущую ветку`. Запуски на push выполняет GitHub, навык читает результаты во время работы Codex.

[Навык towr-ci](../.agents/skills/towr-ci/SKILL.md) вызывает [клиент GitHub API](../tools/towr_ci.py). Для конкретного коммита доступен `--sha` с полным 40-значным SHA. В состоянии detached HEAD по умолчанию выбран локальный HEAD. Клиент сопоставляет два workflow с одним SHA и веткой среди последних 100 запусков push. Код выхода 0 означает успех обоих, 1 — обнаруженную ошибку, 2 — неполный результат, отмену или недоступность данных. Локальный diff проверяется отдельно.

Для этого публичного репозитория доступны статусы, шаги и аннотации без авторизации. При сбое в аннотацию попадают имя теста и фрагмент traceback либо сообщение проверки архитектуры. При отсутствии подробной аннотации клиент может прочитать лог конкретного задания. Доступ ограничен GET к GitHub API и загрузкой по выданному GitHub HTTPS-адресу. Заголовок авторизации передаётся только исходному запросу Actions.

Для чтения полных логов создай [fine-grained token](https://github.com/settings/personal-access-tokens/new) с доступом только к `IPS277L/tow-encounter-balancer` и разрешением `Actions: Read-only`. Если токен нужен в локальной сессии, в zsh перед запуском Codex введи его через скрытый запрос.

```zsh
read -rs 'TOWR_ACTIONS_TOKEN?GitHub Actions token: '
export TOWR_ACTIONS_TOKEN
```

Храни секрет вне репозитория и чата. Передача токена через переменную окружения зависит от настроек запуска Codex. Для удаления из текущей оболочки выполни `unset TOWR_ACTIONS_TOKEN`. Справка GitHub по [запускам](https://docs.github.com/en/rest/actions/workflow-runs) и [заданиям](https://docs.github.com/en/rest/actions/workflow-jobs).

## Контрольная точка проекта

Подготовленный Monte Carlo runtime сравнивается с диагностическим путём по каждому frame/proof/RNG и всем полям trial record. Основные адресные модули: `test_pc_prepared_execution`, `test_pc_prepared_equipment`, `test_pc_runtime_features`, `test_pc_trial_observer`; общий helper — `tests/support/pc_prepared_assertions.py`. Проверять также публичные cold guards и реальные sequential/process/HTTP consumers по риску. Сравнение по одному seed подтверждает воспроизводимость конкретного сценария, а не статистическую точность Monte Carlo. Замеры запускать отдельно от тяжёлых тестов; public diagnostic cost и массовый подготовленный trial обозначать раздельно.

`test_pc_runtime_queries` проверяет границы переиспользования чистых запросов: exact issued frame и типы аргументов, отдельные forecast/следующий кадр, отказ foreign/stale/copy, отсутствие cache исключений и очистку после close. `test_dynamic_planning` сохраняет числовые assertions прежнего автоплана и проверяет measured ETA в узком настоящем JS browser harness: elapsed/parallel throughput, пропущенные polls, stale/cancel/storage и неизменность request/precision. Его успешный результат не заменяет полную browser matrix.

Полный набор, только при основании из политики:

```powershell
$env:PYTHONPATH = 'src'
.venv/Scripts/python.exe -m unittest discover -s tests -v
```

Import-only discovery проверяет доступность модулей и helpers, но не считается исполнением тестов. Исторические результаты и known errors остаются в соответствующих ADR/аудитах.
