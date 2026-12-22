# Заклинания (Spells)

[Указатель трассировки](rule-traceability.md) · [Матрицы покрытия](implementation-coverage.md)

## Боевая магия (Battle Magic)

### Мгновенные боевые заклинания (Formal Spells)

RULE-SPELL-002 и RULE-SPELL-003, Player’s Guide 1.4, гл. VIII, с. 162 и 166. Огненный шар (Fireball), Самовозгорание (Spontaneous Combustion) и Порыв ветра (Wind Blast) используют [общий выбор и исполнение заклинаний](../src/towr/domain/pc_magic_models.py), [факты зон и объектов](../src/towr/domain/pc_formal_spell_scene_models.py) и [проверки текущего контракта](../tests/integration/test_instant_formal_spells.py). Горение (Ablaze), гл. V, с. 122, использует [проверку конца хода](../src/towr/domain/pc_weapon_area_models.py) и [тушение](../src/towr/domain/pc_extinguish_models.py).

### Длительные боевые заклинания (Battle Magic)

RULE-SPELL-002 и RULE-TALENT-002:dispeller, Player’s Guide 1.4, гл. III, с. 74 и 78, гл. V, с. 118 и 122, гл. VIII, с. 162–163 и приложение, с. 191. [Получатели и собственный бросок Сплочения (Rally)](../src/towr/domain/pc_formal_buff_models.py), [применение скорости](../src/towr/domain/pc_battlefield_manoeuvre_models.py), [сроки отдельных эффектов](../src/towr/domain/pc_ongoing_lifetime_models.py), [броня и рассеивание](../src/towr/domain/pc_ongoing_spell_models.py), [адресные тесты](../tests/integration/test_formal_buffs.py).

### Проклятие и лечение (Battle Magic)

RULE-MAGIC-001:curse-of-cowardly-flight и RULE-SPELL-002:staunch, Player’s Guide 1.4, гл. V, с. 119 и 121–123, гл. VIII, с. 162–163, приложение, с. 190–191, Gamemaster’s Guide 1.1, гл. VII, с. 91–93. [Цели и сопротивление](../src/towr/domain/pc_cowardly_flight_models.py), [маршрут отступления](../src/towr/domain/pc_portal_give_ground_models.py), [лечение](../src/towr/domain/pc_staunch_models.py), [проверки](../tests/integration/test_curse_and_staunch.py).

### Боеприпасы и предметы (Battle Magic)

RULE-SPELL-002:ignite-missiles и RULE-SPELL-002:smash, Player’s Guide 1.4, гл. IV, с. 94–95, гл. V, с. 108–110, 119 и 122, гл. VIII, с. 155–157 и 163. [Запас и выстрел](../src/towr/domain/pc_ignite_missiles_models.py), [предмет и встречная проверка](../src/towr/domain/pc_smash_models.py), [окно Колдовства (Casting)](../src/towr/domain/pc_countercasting_models.py), [проверки](../tests/integration/test_battle_object_spells.py).

### Яма отчаяния (Pit of Despair)

RULE-SPELL-002:pit-of-despair, Player’s Guide 1.4, гл. V, с. 108–110, 117–119 и гл. VIII, с. 163. [Погребение, раскопка и срок](../src/towr/domain/pc_pit_of_despair_models.py), [общая очередь заклинаний](../src/towr/domain/pc_magic_models.py), [проверки](../tests/integration/test_pit_of_despair.py).

Начальное погребение RULE-SPELL-002:pit-of-despair. Player’s Guide 1.4, гл. V, с. 124, гл. VIII, с. 163. [Источник и срок](../src/towr/domain/pc_pit_of_despair_models.py), [генерация](../src/towr/application/dynamic_encounter.py), [проверки](../tests/integration/test_initial_pit_of_despair.py).

RULE-SPELL-004:bilocation, RULE-SPELL-002:pit-of-despair, RULE-SPELL-005:curse-of-years и RULE-SPELL-003:spontaneous-combustion. Player’s Guide 1.4, гл. V, с. 122, гл. VIII, с. 163, 166, 168 и 172. [Физические тела](../src/towr/domain/pc_bilocation_combat.py), [погребение](../src/towr/domain/pc_pit_of_despair_models.py), [старение](../src/towr/domain/pc_curse_of_years_models.py), [начальное горение](../src/towr/domain/pc_initial_material_models.py), [проверки Ямы](../tests/integration/test_bilocation_pit.py), [старения](../tests/integration/test_bilocation_body_ageing.py) и [огня](../tests/integration/test_bilocation_body_fire.py).

RULE-SPELL-004:bilocation и длительные формальные эффекты восьми заклинаний (Дубовый щит (Oaken Shield), Молотобой (Hammerhand), Сверкающая мантия (Glittering Robe), Быстроногость (Fleetfoot), Сплочение (Rally), Огненная эгида (Fiery Aegis), Лик смерти (Face of Death), Танец Ванхеля (Vanhel’s Danse Macabre)). Player’s Guide 1.4, гл. III, с. 74 и 78, гл. VIII, с. 162–165, 168–169, 172–173. [Привязка тела](../src/towr/domain/pc_bilocation_combat.py), [источники эффектов](../src/towr/domain/pc_formal_buff_models.py), [начальный контракт](../src/towr/domain/pc_initial_spell_models.py), [Рассеивание (Dispelling)](../src/towr/domain/pc_ongoing_spell_models.py), [боевые проверки](../tests/integration/test_bilocation_formal_buffs.py), [JSON1 и генерация](../tests/integration/test_initial_bilocation_buffs.py).

## Стихийная магия (Elementalism)

RULE-SPELL-003 (PG1.4 VIII165), RULE-MAGIC-004/005 (VIII155–159), Wizard/Magic Lores (III81/87), tools (IV98–99), memorisation (VI135): [факты и определения](../src/towr/domain/pc_magic_source_models.py), [закрытый план Miscast](../src/towr/domain/pc_magic_miscast_plan.py), [native Casting/effect/projection](../src/towr/domain/pc_magic_models.py), [общий runner](../src/towr/engine/pc_melee_runner.py), [выбор действий](../src/towr/domain/pc_tactical_models.py). [Source/preconditions](../tests/unit/test_pc_magic_sources.py), [native/все границы таблицы](../tests/unit/test_pc_magic_execution.py), [руки/Recover/раны/независимые Conditions](../tests/unit/test_pc_magic_interactions.py), [locked9 probabilities](../tests/unit/test_pc_magic_probability.py), [агрегаты](../tests/unit/test_pc_magic_statistics.py), [current JSON](../tests/integration/test_pc_magic_source_json.py), [generator/replay/process](../tests/integration/test_dynamic_pc_magic.py). Первый PC Elementalism путь не расширяет весь каталог заклинаний; [ADR-0120](decisions/ADR-0120-pc-elemental-magic-in-dynamic-encounters.md) фиксирует выбранные hand-use/daylight/minor-effect premises и точные unsupported строки.

### Защита и зачарование огнём (Elementalism)

RULE-SPELL-003:fiery-aegis, RULE-SPELL-003:flaming-sword и RULE-ENV-001:mundane-fire. Источники — Player’s Guide 1.4, гл. V, с. 115, 119 и 122, гл. VIII, с. 155–157 и 165. [Защита и выбор оружия](../src/towr/domain/pc_fire_spell_models.py), [сроки и рассеивание](../src/towr/domain/pc_ongoing_spell_models.py), [зональная опасность](../src/towr/domain/pc_petty_hazard_models.py), [ввод JSON1](examples/dynamic/README.md#защита-и-зачарование-огнём-elementalism), [исполняемые проверки](../tests/integration/test_elemental_fire_spells.py).

Начальные RULE-SPELL-002:ignite-missiles и RULE-SPELL-003:flaming-sword. Player’s Guide 1.4, гл. III, с. 74, гл. IV, с. 94–95 и гл. VIII, с. 155, 163 и 165. [Источник экземпляра](../src/towr/domain/pc_initial_spell_models.py), [допуск и сроки](../src/towr/domain/pc_ongoing_spell_models.py), [генерация снаряжения](../src/towr/application/generated_initial_spell_equipment.py), [проверки](../tests/integration/test_initial_item_spells.py).

### Чума ржавчины (Plague of Rust)

RULE-SPELL-003:plague-of-rust, Player’s Guide 1.4, гл. IV, с. 92 и 97–98, гл. V, с. 125, гл. VIII, с. 155–157 и 166. [Предметы и повреждение](../src/towr/domain/pc_rust_models.py), [общая очередь заклинаний](../src/towr/domain/pc_magic_models.py), [Стойкость (Resilience) NPC](../src/towr/domain/pc_npc_resilience_models.py), [решение](decisions/ADR-0151-plague-of-rust.md), [проверки](../tests/integration/test_plague_of_rust.py).

### Погода и вода (Elementalism)

RULE-SPELL-003:comfort, RULE-SPELL-003:create-spring, RULE-SPELL-003:eye-of-the-storm и RULE-COMBAT-013:weather-hazard. Player’s Guide 1.4, гл. III, с. 74, гл. V, с. 115, гл. VIII, с. 155–157 и 165. [Сцена и календарь](../src/towr/domain/pc_elemental_weather_models.py), [сроки](../src/towr/domain/pc_ongoing_lifetime_models.py), [атакующая видимость](../src/towr/domain/pc_scene_feature_models.py), [очередь Опасностей (Hazards)](../src/towr/domain/pc_petty_hazard_models.py), [решение](decisions/ADR-0152-elemental-weather.md), [проверки](../tests/integration/test_elemental_weather_spells.py).

Начальные RULE-SPELL-003:comfort, RULE-SPELL-003:create-spring и RULE-SPELL-003:eye-of-the-storm. Player’s Guide 1.4, гл. III, с. 74, гл. V, с. 115 и гл. VIII, с. 155 и 165. [Допуск зон](../src/towr/domain/pc_ongoing_spell_models.py), [погода, вода и сроки](../src/towr/domain/pc_elemental_weather_models.py), [проверки](../tests/integration/test_initial_environment_spells.py).

RULE-SPELL-003:summon-earth-spirit. Player’s Guide 1.4, гл. III, с. 74 и 78, гл. V, с. 115–116, гл. VIII, с. 155–157 и 166. [Допуск и журнал духа](../src/towr/domain/pc_earth_spirit_models.py), [действие Лидерства (Leadership)](../src/towr/engine/pc_earth_spirit_execution.py), [зональные свойства](../src/towr/domain/pc_scene_feature_models.py), [оплачиваемые и бесплатные команды](decisions/ADR-0153-earth-spirit.md), [исполняемые проверки](../tests/integration/test_earth_spirit_spell.py).

Начальные RULE-SPELL-003:plague-of-rust, RULE-SPELL-002:smash и RULE-SPELL-003:spontaneous-combustion. Player’s Guide 1.4, гл. V, с. 122, гл. VIII, с. 163 и 166. [Начальный журнал](../src/towr/domain/pc_initial_material_models.py), [инвентарь и ржавчина](../src/towr/domain/pc_rust_models.py), [предметы](../src/towr/domain/pc_smash_models.py), [опасности](../src/towr/domain/pc_petty_hazard_models.py), [генерация](../src/towr/application/generated_initial_spell_equipment.py), [проверки](../tests/integration/test_initial_material_spells.py).

## Иллюзии (Illusion)

RULE-SPELL-004:glittering-robe и RULE-SPELL-004:mind-razor. Player’s Guide 1.4, гл. V, с. 109 и 119 и гл. VIII, с. 169–170. Gamemaster’s Guide 1.1, гл. VII, с. 130 и 168. [Эффекты Иллюзий (Illusion)](../src/towr/domain/pc_illusion_spell_models.py), [автоматический провал проверки](../src/towr/rules/test_resolution.py), [решение](decisions/ADR-0154-robe-and-mind-razor.md), [исполняемые проверки](../tests/integration/test_illusion_formal_spells.py).

RULE-SPELL-004:column-of-crystal и RULE-SPELL-004:shimmering-beast. Player’s Guide 1.4, гл. III, с. 81, гл. V, с. 108–110 и 116–119 и гл. VIII, с. 168 и 170. [Источники сцены и журнал](../src/towr/domain/pc_spatial_illusion_models.py), [видимость дальних атак](../src/towr/domain/pc_scene_feature_models.py), [решение](decisions/ADR-0155-spatial-illusions.md), [исполняемые проверки](../tests/integration/test_spatial_illusion_spells.py).

Начальные RULE-SPELL-004:column-of-crystal и RULE-SPELL-005:the-dwellers-below. Player’s Guide 1.4, гл. III, с. 74, гл. V, с. 115 и 123, гл. VIII, с. 155, 159, 168 и 172. [Источник и срок](../src/towr/domain/pc_ongoing_spell_models.py), [погребение и подъём](../src/towr/domain/pc_necromancy_battlefield_models.py), [проверки](../tests/integration/test_initial_spatial_spells.py), [решение](decisions/ADR-0179-initial-spatial-spells.md).

Начальные RULE-SPELL-003:summon-earth-spirit и RULE-SPELL-004:shimmering-beast. Player’s Guide 1.4, гл. III, с. 74 и 81, гл. VIII, с. 155, 166 и 170. [Допуск и срок](../src/towr/domain/pc_ongoing_spell_models.py), [привязка цели](../src/towr/domain/pc_initial_spell_models.py), [проверки](../tests/integration/test_initial_manifestation_spells.py).

RULE-SPELL-004:friendly-face, RULE-SPELL-004:fools-gold и RULE-SPELL-004:glamour. Player’s Guide 1.4, гл. III, с. 74 и 81, гл. V, с. 108–110 и 129–130, гл. VIII, с. 168–169. [Допуск и эффекты](../src/towr/domain/pc_social_illusion_models.py), [оценка общественного положения (Status)](../src/towr/domain/pc_social_expectation_models.py), [решения](decisions/ADR-0156-social-illusions.md), [исполняемые проверки](../tests/integration/test_social_illusion_spells.py).

Начальные RULE-SPELL-004:glamour и RULE-SPELL-005:face-of-death. Player’s Guide 1.4, гл. III, с. 74 и 78, гл. V, с. 119 и 130 и гл. VIII, с. 155, 169 и 172. [Допуск и снятие](../src/towr/domain/pc_ongoing_spell_models.py), [Отход (Give Ground)](../src/towr/domain/pc_necromancy_battlefield_models.py), [социальные эффекты](../src/towr/domain/pc_social_illusion_models.py), [проверки](../tests/integration/test_initial_face_and_glamour.py).

Начальные RULE-SPELL-004:friendly-face и RULE-SPELL-004:fools-gold. Player’s Guide 1.4, гл. III, с. 74, 78 и 81, гл. VIII, с. 155 и 168–169. Gamemaster’s Guide 1.1, гл. VII, с. 168. [Привязка к факту сцены](../src/towr/domain/pc_initial_spell_models.py), [допуск и срок](../src/towr/domain/pc_ongoing_spell_models.py), [проверки](../tests/integration/test_initial_social_illusions.py).

RULE-SPELL-004:throw-voice и RULE-SPELL-004:morrs-apparition. Player’s Guide 1.4, гл. III, с. 74 и 81, гл. V, с. 116–117 и 122, гл. VIII, с. 170, приложение, с. 190–191. [Доставка реплики](../src/towr/domain/pc_throw_voice_models.py), [мнимая рана и проверки](../src/towr/domain/pc_apparition_models.py), [решения](decisions/ADR-0157-voice-and-apparition.md), [исполняемые проверки](../tests/integration/test_voice_and_apparition_spells.py).

Начальное RULE-SPELL-004:morrs-apparition. Player’s Guide 1.4, гл. III, с. 74, гл. VIII, с. 170, приложение, с. 190–191, Gamemaster’s Guide 1.1, гл. VII, с. 168. [Приёмка мнимой раны и реакции](../src/towr/domain/pc_apparition_models.py), [срок](../src/towr/domain/pc_ongoing_lifetime_models.py), [допуск](../src/towr/domain/pc_ongoing_spell_models.py), [проверки](../tests/integration/test_initial_apparition.py).

RULE-SPELL-004:bilocation. Player’s Guide 1.4, гл. III, с. 74 и 79, гл. IV, с. 94–95, гл. V, с. 114–123, гл. VII, с. 145 и гл. VIII, с. 155–162, 165–166 и 168. [Два тела и боевой журнал](../src/towr/domain/pc_bilocation_combat.py), [раскрытие при воздействии](../src/towr/domain/bilocation_impact_models.py), [Рассеивание (Dispelling)](../src/towr/domain/pc_ongoing_spell_models.py), [план Осечки (Miscast)](../src/towr/domain/pc_magic_miscast_plan.py), [зональные опасности (Hazards)](../src/towr/domain/pc_petty_hazard_models.py), [маршрут через Порог портала (Portal’s Threshold) и Воду (Water)](../src/towr/domain/pc_portal_prayer_models.py), [оплаченный Манёвр (Manoeuvre) и Восстановление (Recover)](../src/towr/engine/pc_action_execution.py), [Скрытность (Stealth) каждого тела](../src/towr/domain/pc_short_size_hiding.py), [обработка своей раны (Treat a Wound)](../src/towr/domain/pc_medical_tactics.py), [Прицеливание (Aim)](../src/towr/domain/pc_aim_models.py), [общая Перезарядка (Reload)](../src/towr/domain/pc_ranged_models.py), [решения](decisions/ADR-0158-bilocation.md), [боевые проверки](../tests/integration/test_pc_bilocation_combat.py).

RULE-SPELL-004:bilocation, RULE-SPELL-004:mind-razor, RULE-MAGIC-001:curse-of-cowardly-flight и RULE-SPELL-004:morrs-apparition. Player’s Guide 1.4, гл. V, с. 119 и 122, гл. VIII, с. 162, 168 и 170, Gamemaster’s Guide 1.1, гл. VII, с. 130 и 168. [Фиксация целей](../src/towr/domain/pc_magic_models.py), [сопротивление](../src/towr/domain/pc_cowardly_flight_models.py), [мнимая рана](../src/towr/domain/pc_apparition_models.py), [боевые проверки](../tests/integration/test_bilocation_mental_spells.py), [распознавание и помощь](../tests/integration/test_bilocation_apparition.py).

Начальная RULE-SPELL-004:bilocation. Player’s Guide 1.4, гл. III, с. 74, гл. VII, с. 145, гл. VIII, с. 155 и 168. [Появление и снятие](../src/towr/domain/pc_bilocation_combat.py), [бюджет действий](../src/towr/simulation/pc_bilocation_statistics.py), [проверки](../tests/integration/test_initial_bilocation.py).

## Некромантия (Necromancy)

Выпуски перечислены в [общей таблице](trace-core.md) под `RULE-SPELL-005`. Ниже указаны начальные эффекты.

Начальные RULE-SPELL-005:invigorating-vitae и RULE-SPELL-005:screaming-skull. Player’s Guide 1.4, гл. III, с. 74, гл. VIII, с. 155 и 172–173. Gamemaster’s Guide 1.1, гл. V, с. 71–72. [Физические предметы](../src/towr/domain/pc_necromancy_item_models.py), [срок](../src/towr/domain/pc_ongoing_lifetime_models.py), [проверки](../tests/integration/test_initial_necromancy_items.py).


Начальное RULE-SPELL-005:raise-the-dead. Player’s Guide 1.4, гл. III, с. 74, гл. VIII, с. 155 и 172–173. Gamemaster’s Guide 1.1, гл. V, с. 71–72, гл. VII, с. 168. [Появление и срок](../src/towr/domain/pc_raise_dead_models.py), [допуск](../src/towr/domain/pc_ongoing_spell_models.py), [генерация](../src/towr/application/dynamic_encounter.py), [проверки](../tests/integration/test_initial_raise_dead.py).


Начальное RULE-SPELL-005:spectral-steed. Player’s Guide 1.4, гл. III, с. 74, гл. V, с. 123–124, гл. VIII, с. 173. Gamemaster’s Guide 1.1, гл. VII, с. 135 и 175–176. [Источники и посадка](../src/towr/domain/pc_spectral_steed_models.py), [срок](../src/towr/domain/pc_ongoing_lifetime_models.py), [генерация](../src/towr/application/dynamic_encounter.py), [проверки](../tests/integration/test_initial_spectral_steed.py).
