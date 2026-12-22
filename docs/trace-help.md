# Помощь (Help) и Восстановление (Recover)

[Указатель трассировки](rule-traceability.md) · [Матрицы покрытия](implementation-coverage.md)

## Снятие состояний (Conditions)

`RULE-HEALTH-008`, `RULE-COMBAT-004`, `RULE-TALENT-002:longbeard-recovery` и `RULE-MAGIC-ITEM-003:scarab-hit-drained` — Восстановление (Recover) при Ослеплении (Blinded), Оглушении (Deafened) и кратком Истощении (Drained). Player’s Guide 1.4, гл. III, с. 78, гл. V, с. 118 и 122–123 и приложение, с. 190, Gamemaster’s Guide 1.1, гл. VI, с. 84. [Допуск и источники](../src/towr/domain/pc_condition_recover_models.py), [интеграционные тесты](../tests/integration/test_pc_transient_recover_native.py).

`RULE-HEALTH-008` и `RULE-COMBAT-004` — снятие Сломленного духа (Broken) своим Восстановлением (Recover) через Силу воли (Willpower) или через Лидерство (Leadership) союзника. Player’s Guide 1.4, гл. III, с. 72, 78 и 81, гл. V, с. 118 и 122. [Исполнение](../src/towr/domain/pc_broken_battlefield_models.py), [интеграционные тесты](../tests/integration/test_pc_broken_battlefield_native.py).

`RULE-TALENT-002:longbeard-recovery` — `+1d` к назначенной проверке снятия, обычные пулы Прицеливания (Aim), управления и Защиты (Defence), сохранение независимого Пошатывания (Staggered). Player’s Guide 1.4, гл. III, с. 74, 76, 78 и 80, гл. V, с. 122–123, гл. VII, с. 144. [Модификатор](../src/towr/domain/pc_longbeard_models.py), [допуск снятия](../src/towr/domain/pc_generated_talents.py), [Прицеливание](../tests/integration/test_careful_aim_native.py), [управление](../tests/integration/test_steer_clear_native.py), [Защита](../tests/unit/test_pc_combat_talent_execution.py), [действующая молитва](../tests/integration/test_pc_drowned_prayer.py).

## Помощь к проверкам и другие действия

`RULE-TEST-005`, `RULE-COMBAT-004`, Боевой музыкант (Battlefield Musician), Рассеиватель (Dispeller) и Восстановление (Recover) — Помощь (Help) на одной оплаченной проверке, включая Бдительность (Awareness), Выносливость (Endurance) и Лидерство (Leadership) при Восстановлении (Recover). Player’s Guide 1.4, гл. III, с. 73–74, 78 и 81, гл. V, с. 108, 117–118 и 122–123, гл. VIII, с. 156–157. [Модель](../src/towr/domain/pc_action_help_models.py), [интеграционные тесты](../tests/integration/test_action_help_native.py).

`RULE-TEST-005`, `RULE-COMBAT-004`, `RULE-COMBAT-014`, `RULE-MOUNT-001`, `RULE-VEHICLE-001` — Помощь (Help) при фактической проверке управления в Манёвре (Manoeuvre). Player’s Guide 1.4, гл. III, с. 73 и 80, гл. V, с. 108, 115–117 и 123–126. [Модель](../src/towr/domain/pc_control_help_models.py), [интеграционные тесты](../tests/integration/test_control_help_native.py).

`RULE-TEST-005`, `RULE-COMBAT-004`, `RULE-COMBAT-014` — Помощь (Help) при действии «Двигаться тихо» (Move Quietly) по путям Малого роста (Short Size) и Авангарда (Vanguard). Player’s Guide 1.4, гл. III, с. 73 и 80–81, гл. V, с. 108–109, 116–117 и 123. [Модель](../src/towr/domain/pc_move_quietly_help_models.py), [интеграционные тесты](../tests/integration/test_move_quietly_help_native.py).

`RULE-TEST-005`, `RULE-COMBAT-004`, Видящий духов (Spiteseer) и Прикосновение Ветров (Touched by the Winds) — Помощь (Help) к объявленной проверке Бдительности (Awareness) на собственном ходу. Player’s Guide 1.4, гл. III, с. 70, 73 и 80–81, гл. V, с. 108, 116–117 и 123. [Модель](../src/towr/domain/pc_arcane_observation_help_models.py), [интеграционные тесты](../tests/integration/test_arcane_observation_help_native.py).

`RULE-TEST-005`, `RULE-COMBAT-004`, `RULE-TALENT-002:hold-the-line` — Помощь (Help) к Лидерству (Leadership) в команде Держать строй (Hold the Line). Player’s Guide 1.4, гл. III, с. 73 и 76, гл. V, с. 108, 117–118 и 123. [Модель](../src/towr/domain/pc_hold_line_help_models.py), [интеграционные тесты](../tests/integration/test_hold_line_help_native.py).

`RULE-TEST-005`, `RULE-COMBAT-004`, `RULE-SOCIAL-003` — Помощь (Help) к объявленному Убеждению (Persuade) духа (Spite), отдельное сопротивление и подтверждение оплаты. Player’s Guide 1.4, гл. III, с. 73 и 80, гл. V, с. 108–109, 117, 123 и 129. [Модель](../src/towr/domain/pc_spite_bargain_help_models.py), [интеграционные тесты](../tests/integration/test_spite_bargain_help_native.py).

`RULE-TEST-005`, `RULE-COMBAT-004`, `RULE-TALENT-002:keen-eyed:perception` — Помощь (Help) к оплаченной проверке Бдительности (Awareness) по фактической цели. Player’s Guide 1.4, гл. III, с. 70, 73 и 78, гл. V, с. 108–109, 116–117 и 123. [Модель](../src/towr/domain/pc_perception_help_models.py), [интеграционные тесты](../tests/integration/test_perception_help_native.py).

`RULE-TEST-005`, `RULE-COMBAT-004`, `RULE-INVESTIGATION-001` — Помощь (Help) к одной проверке Сведений (Insight) и отдельный обмен кубиков Знаний (Lores). Player’s Guide 1.4, гл. III, с. 73, 79 и 81, гл. V, с. 108, 117, 123 и 128. [Модель](../src/towr/domain/pc_insight_help_models.py), [интеграционные тесты](../tests/integration/test_insight_help_native.py).

`RULE-TEST-005`, `RULE-COMBAT-004`, `RULE-SOCIAL-002` — Помощь (Help) к проверке инициатора Изучения собеседника (Scrutinise), отдельное сопротивление и число вопросов по C65. Player’s Guide 1.4, гл. III, с. 73 и 77, гл. V, с. 108–109, 117 и 129. [Модель](../src/towr/domain/pc_scrutiny_help_models.py), [интеграционные тесты](../tests/integration/test_scrutiny_help_native.py).

`RULE-TEST-005`, `RULE-COMBAT-004`, `RULE-SOCIAL-001` — Помощь (Help) к проверке инициатора одиночного или группового Отвлечения (Distract). Player’s Guide 1.4, гл. III, с. 73 и 80, гл. V, с. 108, 117 и 129. [Модель](../src/towr/domain/pc_distract_help_models.py), [интеграционные тесты](../tests/integration/test_distract_help_native.py).

`RULE-TEST-005`, `RULE-COMBAT-004:aim-action-execution` и `RULE-TALENT-002:careful-aim` — Помощь (Help) при Прицеливании (Aim), проверка оружия и цели, применение Тщательного прицеливания (Careful Aim) и расход бонуса дальней атакой. Player’s Guide 1.4, гл. III, с. 73–74, гл. V, с. 108 и 116–117. [Модель](../src/towr/domain/pc_aim_help_models.py), [интеграционные тесты](../tests/integration/test_aim_help_native.py).

`RULE-TEST-005`, `RULE-COMBAT-004` и `RULE-TALENT-002:rapid-reload` — Помощь (Help) для одной попытки по фактическому циклу оружия. Player’s Guide 1.4, гл. III, с. 73 и 79, гл. IV, с. 94–95, гл. V, с. 108, 110 и 117. [Модель](../src/towr/domain/pc_reload_help_models.py), [интеграционные тесты](../tests/integration/test_reload_help_native.py).

`RULE-TEST-005`, `RULE-HEALTH-010` и `RULE-TALENT-002:combat-surgeon-battle-surgery` — отдельное объявление операции (Surgery) и Помощи (Help) для одной её попытки. Player’s Guide 1.4, гл. III, с. 73–74, гл. V, с. 108, 110, 117 и 122. [Выбор операции](../src/towr/domain/pc_medical_tactics.py), [бонус](../src/towr/domain/pc_medical_help_models.py), [сквозная проверка](../tests/integration/test_medical_help_native.py).

`RULE-TEST-005`, `RULE-COMBAT-004`, `RULE-HEALTH-007` и `RULE-TALENT-002:combat-surgeon` — Помощь (Help) при обработке раны (Treatment) и подавлении последствий Боевым хирургом (Combat Surgeon). Player’s Guide 1.4, гл. III, с. 73–74, гл. V, с. 108, 117, 121 и 123. [Объявление и точная проверка](../src/towr/domain/pc_medical_help_models.py), [медицинское исполнение](../src/towr/domain/pc_medical_models.py), [интеграционные тесты](../tests/integration/test_medical_help_native.py).

`RULE-SOCIAL-001`, `RULE-TALENT-002:snake-charmer`, `RULE-TALENT-002:taunter` — Player’s Guide 1.4, гл. III, с. 80, гл. V, с. 117, 123 и 129. [Один бросок группы и отдельные эффекты](../src/towr/domain/pc_group_distraction_models.py), [общие таланты](../src/towr/domain/pc_distraction_talent_models.py), [исполнение и повтор](../tests/integration/test_group_distract_native.py).

`RULE-TEST-005`, `RULE-COMBAT-004`, Братья по оружию (Allies in Arms) — Player’s Guide 1.4, гл. III, с. 73, гл. V, с. 108, 117 и 123, гл. VIII, с. 156. [Объявление и связанная проверка Колдовства (Casting)](../src/towr/domain/pc_casting_help_models.py), [обычное действие Помощи (Help)](../src/towr/domain/_pc_help_projection.py), [проверки](../tests/integration/test_casting_help_native.py).
