# Магия

Основной источник — Player’s Guide 1.4, гл. III, с. 78 и гл. VIII, с. 152–174. Общий бой использует реальные проверки Колдовства (Casting), Потенциал (Potency) по каждой цели и обязательные Осечки (Miscasts). Текущий состав формальных заклинаний и оставшиеся механики перечислены в [матрице](../implementation-coverage.md#magic-and-faith).

## Исполнимый PC-путь в динамических боях

По [ADR-0120](../decisions/ADR-0120-pc-elemental-magic-in-dynamic-encounters.md) подключены Wizard1–4/Elementalism, запомненные Lightning Blast и Fire Breath (PG1.4 III81/87, VI135, VIII155–159/165). Casting использует настоящие действия, Exacting Willpower, Rule of Nine, Fate, last-roll Potency и Miscast preparation/roll/cleanup. Armour/Shield дают Grim, Arcane Paraphernalia не даёт отдельного бонусного куба. Одна пригодная рука без отдельного освобождения — подтверждённая пользователем scenario policy, не напечатанное требование книги.

В all-Close дневной сцене против numeric/generated Minions исполняются строки Miscast1–4/7–16/19–22/25–32/35–36/39+; не влияющие на текущий бой проявления сохраняются как typed notes. Arcane Spill использует малое проявление Elementalism без дополнительного урона; Give Ground route отсутствует явно. Строки5–6/17–18/23–24/33–34/37–38 сохраняют фактические dice/entry и останавливаются перед неподдержанным продолжением. Общие spatial/GM эффекты не объявляются no-op. [Вход и ограничения](../examples/dynamic/README.md#магия-персонажей), [исполнение/projection](../../src/towr/domain/pc_magic_models.py), [детерминированные проверки](../../tests/unit/test_pc_magic_execution.py).

Стандартный Recover сначала уменьшает настоящий Miscast Pool, затем при активном Casting применяется одно skipped contribution. Победный spell не отменяет обязательный Miscast. Магические причины Conditions независимы от ран и сохраняются при лечении/истечении чужой причины.

По [ADR-0122](../decisions/ADR-0122-generated-npc-combat-talents.md) generated NPC могут иметь Magic Resistance. Общий target-scoped Potency modifier действует и при Drained. Lightning Blast Damage выводится из уменьшенной Potency, Fire Breath сохраняет исходный предел числа целей и фиксированный Damage при положительной target Potency; при нуле эффект цели отсутствует. Actual pre-Miscast spell использует тот же путь, а сам Miscast не является cast spell. [Native/выбор spell](../../src/towr/domain/pc_magic_models.py), [проверки](../../tests/unit/test_generated_npc_magic_resistance.py).

Сопротивление магии (Magic Resistance) применяется по подтверждённому приобретению у PC и NPC, включая явно описанный профиль. Собственный бросок Осечки (Miscast) использует иной источник. Пространственные последствия Осечки проверяют реально присутствующие тела. Неестественный ветер (Unnatural Wind) исключает Чудовищ (Monstrosities) по Player’s Guide 1.4, гл. VIII, с. 159. При Чародейском зрении (Arcane Sight) проверка Бдительности (Awareness) для распознавания колдовства Блистательна (Glorious) с учётом Истощения (Drained). Источники — Player’s Guide 1.4, гл. III, с. 78 и 81, гл. V, с. 123, гл. VIII, с. 159. [Проверки](../../tests/integration/test_winds_talents_native.py).

## RULE-MAGIC-006 — публичная магия и Magical Panic

Публичное применение магии привлекает внимание и, как правило, пугает обычных свидетелей. Если GM нужна быстрая преувеличенная реакция толпы, он может бросить `d10`:

| d10 | Реакция |
|---:|---|
| 1–2 | один свидетель падает в обморок |
| 3–4 | крики; часть убегает, часть молится |
| 5–6 | большинство убегает, немногие бросают в мага подручные предметы |
| 7–9 | толпа убегает, затем возвращается с факелами и вилами |
| 10 | большинство убегает, один свидетель просит обучить его магии |

Таблица является опциональным GM random event, а не автоматическим последствием каждого spell. Она не задаёт боевые профили толпы, дальность или время возвращения.

Источник: Gamemaster’s Guide 1.1, страница 60.

## RULE-MAGIC-005 — Wizard и схема spell

В главе слово Wizard обозначает любое существо, способное cast spell, независимо от традиционного названия. Wizard Talent и известные Magic Lores определяют доступ к созданным/изученным spells и пределы effects.

Каждый spell задаёт:

- `CV` — необходимое число casting successes; любой Wizard Level с нужной Lore может выучить formal spell любого CV;
- `Target` — обязательный валидный subject (`Self`, `Creature`, `Zone`, `Object` либо иной явно указанный тип);
- `Range` — target за пределами недопустим;
- `Duration` — момент окончания; `Battle` означает несколько минут/текущую ситуацию.

Источник: Player’s Guide 1.4, страница 155. Страницы 152–154 классифицированы как `LORE/SETTING`: преследование Wizards, Hexenguilde, Dhar и восемь Winds сами по себе не создают Test modifiers или corruption без отдельного правила.

K1 представляет этот контракт как неизменяемый `FormalSpellDefinition` с типизированными `SpellTargetKind`, `SpellRange` и `SpellDuration`. Первый экземпляр — `Curse of Cowardly Flight`: `CV 3`, Battle Magic, `Zone`, `Long`, `Instant`. `SpellTargetPreflightRequest` сверяет Rule ID/Lore/CV уже созданного `SpellCastRequest` с определением и возвращает `INVALID_TARGET_KIND` либо `OUT_OF_RANGE` без target execution. Фактический spatial layer сообщает готовый факт `target_within_range` и выбранный subject ID; reducer не вычисляет расстояния самостоятельно.

## RULE-MAGIC-001 — Curse of Cowardly Flight

Источник: Player’s Guide, страница 162.

Заклинание мгновенно воздействует на всех врагов в выбранной Zone через их разум и страх. Каждая цель:

1. немедленно выполняет Give Ground, если может;
2. затем проходит Willpower Test;
3. при числе успехов меньше Potency получает Broken.

В общем бою заклинание доступно по идентификатору `curse_of_cowardly_flight`. Оно повторно проверяет фактических врагов выбранной зоны к моменту сотворения. Общий владелец маршрута завершает отступления до проверок сопротивления. [Текущий ввод и решение](../decisions/ADR-0147-cowardly-flight-and-staunch.md).

Описания «reach into the minds» и «tapping into their fears» классифицируют весь источник как `PSYCHOLOGICAL`. Совпавший `EffectImmunity` отменяет для конкретной цели всё заклинание до движения и Test, а не только итоговый Broken. `Willpower` сам по себе такой классификации не создаёт — она следует из источника.

K1 принимает одну уже выбранную цель как `CowardlyFlightRequest`. Spatial orchestration отвечает за врагов в Zone, их стабильный порядок, актуальную возможность Give Ground, Willpower-профиль и injury state. Resolver выполняет source-level preflight и при отсутствии блокировки создаёт упорядоченные follow-up:

- `GiveGroundRequest`, только если движение возможно;
- `CowardlyFlightWillpowerRequest` всегда, даже если Give Ground невозможен.

Индивидуальный Willpower resolver вызывается только после исполнения movement follow-up. Успехи, равные Potency, достаточны для сопротивления; при недостатке успехов общий Condition reducer добавляет Broken и сохраняет Rule ID заклинания. Проверка casting value, выбор Zone, расход действия, Miscast и исполнение пространственного перемещения не входят в этот срез.

Общий casting pipeline сначала проверяет выбранную Zone через spell-schema preflight, затем подключается к эффекту через `CowardlyFlightSpellEffectRequest`. Узкий адаптер принимает только `SpellEffectApplicationRequest` с Rule ID этого заклинания, переносит его target-local effective Potency и уже подготовленный контекст цели в существующий `CowardlyFlightRequest`. Другой spell Rule ID или несовпадающий source Rule ID отклоняется; автоматической диспетчеризации произвольных заклинаний нет.

`CowardlyFlightZoneBatchRequest` принимает завершённый `SpellCastExecutionResult` и по одному контексту для каждой цели, у которой effective Potency положительна. Контексты можно передать в любом порядке, но batch сопоставляет их по target ID и возвращает результаты в исходном порядке affected targets. Пропущенный, лишний, повторный или ссылающийся на иной effect context отклоняется; цели с effective Potency 0 контекста не требуют. Пустая Zone создаёт пустой корректный batch. Результат отдельно группирует target-tagged `CowardlyFlightMovementFollowUp` и уже адресованные `willpower_follow_ups`, чтобы battle orchestration завершал все требуемые перемещения до следующей Test-фазы без разбора строковых resolution IDs.

Общий spatial reducer фактически меняет Zone цели и возвращает `GiveGroundResolutionResult` с состоянием до/после. Узкий адаптер создаёт `CowardlyFlightMovementCompletion` только для совпавшего movement follow-up/target и успешного результата. Willpower batch восстанавливает affected-target order, требует одну непрерывную цепочку transitions из выбранной заклинанием Zone до переданного final spatial state и отклоняет независимые копии состояния. Подтверждения можно передать в любом порядке, но их набор должен точно соответствовать исходной movement-очереди: missing, extra, duplicate и структурно подменённые данные отклоняются до RNG. После gate все Willpower Tests исполняются одним переданным RNG. Цель, которая не могла Give Ground, всё равно проходит Test без movement confirmation, а пустая Zone завершается без RNG.

## RULE-MAGIC-002 — target-scoped изменение Potency

Potency уже успешно сотворённого заклинания равна числу успехов последнего Casting Test. Magic Resistance (Player’s Guide, страницы 78 и 157) уменьшает Potency любого заклинания, затрагивающего обладателя, на 1; при результате 0 заклинание не оказывает эффекта.

`SpellPotencyRequest` получает исходную неотрицательную Potency, конкретный `target_id` и уникальные source-aware `SpellPotencyModifier`. Чистый reducer суммирует изменения, ограничивает итог снизу нулём и возвращает исходное значение, delta, effective Potency, `has_effect` и применённые Rule IDs. Он вызывается после успешного Casting Test, но до любого эффекта заклинания для этой цели. Если последний бросок дал 0 successes, накопленная сумма всё ещё может позволить сотворить заклинание, но его base Potency равна 0 и без повышающего модификатора `has_effect=False`.

`SpellCastExecutionRequest` принимает уже выбранный снимок уникальных `IdentifiedSpellTarget` в стабильном порядке. Для каждой затронутой цели executor независимо строит и разрешает `SpellPotencyRequest`, сохраняя `SpellCastTargetResult` даже при нулевой effective Potency. Только цель с `has_effect=True` получает общий `SpellEffectApplicationRequest`; цели с нулём остаются в результате для трассировки, но не создают effect follow-up. Этот follow-up является типизированным конвертом для следующего конкретного reducer, а не универсальным интерпретатором заклинаний.

Выбранный subject заклинания и затронутые им существа — разные понятия. Для Zone spell валидной целью является сама Zone, поэтому её уже проверенный affected-target snapshot может быть пустым. Spell-schema preflight проверяет subject type и внешний Range-факт до этой границы; executor не обращается к spatial state. Его результат сохраняет selected subject, caster, spell Rule ID и Lore, включая пустой batch, чтобы следующий конкретный reducer мог проверить provenance.

K1 временно трактует Potency как эффективное значение отдельно для защищённой цели: присутствие Stone Troll среди нескольких целей не ослабляет то же заклинание для остальных. Неоднозначность формулировки зафиксирована как `AMBIGUITY-002`.

## RULE-MAGIC-003 — Rule of Nine при магическом противодействии

Любая девятка на Casting Test немедленно добавляет куб в Miscast Pool мага и не может быть переброшена даже на Glorious Test. Willpower Tests для противодействия сотворению, рассеивания или поддержания заклинаний создают Miscast dice тем же способом. Источник: Player’s Guide, страницы 74 и 157.

В текущем K1 общий `NpcWizardCastingOppositionRequest` принимает уже завершённый `OpposedTestResult`, где Casting Test расположен со стороны initiator, а Willpower реагирующего NPC Wizard — со стороны opponent. Resolver проверяет Test IDs, считает финальные девятки только в броске реагирующего мага и создаёт `MiscastPoolIncreaseRequest` для его собственного пула независимо от победителя проверки. Девятка, появившаяся как результат допустимого переброса другого значения, тоже учитывается; trace с переброшенной исходной девяткой отклоняется как нарушающий книгу.

Дальность Long Range и round-scoped использование передаются явными снимками. Недоступная ветвь не принимает уже выполненную проверку. Сам факт вызова доступного resolver означает, что добровольное противодействие уже объявлено; выбор применять Ability, построение общей Opposed-проверки и накопление Casting successes остаются orchestration.

`RerollLock(RULE-MAGIC-003, 9)` подключает запрет до принятия решения о перебросах: девятка исключается и из доступных Glorious failures, и из автоматических Grim successes при необычно высоком пороге. Decision provider не может вернуть заблокированный индекс. Проверка завершённого trace в NPC Wizard resolver остаётся защитой границы на случай, если внешний casting pipeline не передал lock.

## RULE-MAGIC-004 — Casting state и порог Miscast Pool

Прикосновение Ветров (Touched by the Winds) использует тот же ход колдовства, включая накопление успехов, прерывание и разрешение эффекта до обязательной Осечки (Miscast). Без уровней Мага (Wizard) принята ёмкость пула `0`. Источник — Player’s Guide 1.4, гл. III, с. 81, гл. VIII, с. 156–157 и 161. [Решение](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#видящий-духов-spiteseer-и-прикосновение-ветров-touched-by-the-winds).

Miscast срабатывает, только когда после магической проверки число кубов в Miscast Pool строго превышает Wizard Level. Равенство уровню означает лишь `Portent of Doom`, но не бросок таблицы. При срабатывании маг бросает весь пул и складывает результаты; пул очищается после разрешения эффекта Miscast. Источник: Player’s Guide, страницы 157–159.

Каждый отдельный бросок Casting Test является обычным Test Willpower внутри Exacting Test и требует действия. Перед первым броском маг объявляет Lore, но не обязан выбирать конкретное заклинание. Успехи последовательных бросков накапливаются; объявленный Lore нельзя менять до завершения текущей попытки. Potency будущего заклинания равна successes последнего броска, а не накопленной сумме. Источник: Player’s Guide 1.4, страницы 156–157.

`CastingTestRequest` принимает общий `TestRequest`, объявленный Lore и текущий `WizardMagicState`. Resolver сам добавляет `RerollLock` Rule of Nine до броска, проводит Test через общий RNG/decision pipeline, прибавляет successes к накопленному значению и сохраняет successes последнего броска отдельно. Даже бросок с нулём successes открывает активную Casting-попытку выбранного Lore.

В боевом orchestration один такой бросок исполняется специализированным spell `Improvise`. `CastingAttemptExecutionRequest` связывает active actor, зарезервированный action slot и готовый `CastingTestRequest`; `ImproviseKind.SPELL` и stable approach ID того же Lore обязательны. Executor выполняет ровно один Casting Test и после его успешного завершения добавляет action receipt. Он не применяет Miscast follow-up, не выбирает `CAST`/`WAIT`, spell или target и не исполняет эффект. Источник action cost: Player’s Guide 1.4, страницы 116–117 и 156.

`CastingActionPostTestRequest` принимает завершённый action result, Wizard Level и только для normal-ветви готовый внешний `CastingDecisionRequest`. Resolver проверяет число финальных девяток и provenance агрегированного follow-up, применяет `MiscastPoolResolutionRequest`, а затем допускает decision только при `pool <= level`. Decision обязан принадлежать тому же actor, Wizard Level и точному post-pool `WizardMagicState`. При `pool > level` normal `CAST`/`WAIT` запрещён: result сохраняет активный Casting snapshot и базовый `MiscastRollRequest`.

`CastingActionMiscastPreparationRequest` принимает только такой triggered post-Test result и готовый внешний `MiscastPreparationRequest`. Source roll, caster и полный post-threshold state обязаны совпадать. Узкий adapter вызывает существующий `prepare_miscast`: без spell теряются накопленные successes и выдаётся один roll исходного пула; выбранный доступный spell создаёт `SpellCastRequest` с Potency последнего Casting roll перед `MiscastRollRequest` и добавляет последнему ровно `+1d`. Сам spell, его targets/effect, Miscast roll и table effect остаются отдельными упорядоченными фазами.

Общий interrupted-Casting reducer следует нормативному правилу, а не только книжному примеру с Pistol. `SkippedCastingTestAfterActionRequest` требует активный Casting snapshot, того же caster и завершённый non-Casting `ActionExecutionReceipt`; spell `Improvise` исключается по сохранённой typed declaration. Он создаёт `MiscastPoolIncreaseRequest` с `source_kind=ACTION`, ссылкой на execution ID и amount `1`, затем применяет общий threshold. Существующие Rule of Nine и NPC Wizard increases используют `source_kind=TEST`, поэтому действие не маскируется фиктивным Test ID. При накоплении или срабатывании Miscast Lore/successes сохраняются. Результат добавляет execution ID в явный ordered snapshot уже потреблённых действий; повторный ID отклоняется, а future battle aggregate должен хранить и передавать этот snapshot на протяжении активной Casting-попытки. Источник: Player’s Guide 1.4, страница 156.

Добровольное преждевременное завершение — отдельное магическое решение, а не action slot. `CastingAbandonmentRequest` требует активный Casting snapshot и пул, который ещё не превысил Wizard Level. При непустом пуле `abandon_casting` создаёт обычную `MiscastPreparationResult` на всех текущих dice: накопленные successes/Lore/latest roll очищаются, а доступный optional spell остаётся перед обязательным roll и добавляет `+1d`. При пустом пуле попытка и её successes всё равно завершаются, но `MiscastRollRequest` не создаётся, поскольку книга прямо говорит, что без dice маг не может suffer a Miscast. Уже сработавший `pool > level` обрабатывается существующей triggered preparation-фазой и не может повторно войти через abandonment. Источник: Player’s Guide 1.4, страницы 156–157.

Финальные девятки, включая полученные допустимым перебросом другого значения, создают один source-aware `MiscastPoolIncreaseRequest`; исходная девятка не может быть выбрана ни Grim-, ни Glorious-перебросом. Casting reducer не меняет Miscast Pool напрямую: threshold-фаза применяет follow-up отдельно, поэтому сработавший Miscast можно упорядочить перед обычным решением cast/wait.

После несработавшей threshold-фазы `CastingDecisionRequest` принимает явный `CastingChoice.CAST` либо `WAIT`. `WAIT` не выбирает заклинание и сохраняет весь активный Casting snapshot. `CAST` требует `CastingSpellSelection` того же Lore с `CV <= accumulated successes`, создаёт `SpellCastRequest` с base Potency последнего броска и очищает только Lore/successes/latest-roll state, не меняя Miscast Pool. При `state.miscast_dice > wizard_level` normal decision запрещён до разрешения обязательного Miscast; равенство уровню остаётся допустимым.

`SpellCastRequest` намеренно не содержит целей или конкретного spell effect. Внешняя orchestration-фаза выбирает subject и affected-target snapshot, `SpellTargetPreflightRequest` проверяет schema/Range, а успешный результат создаёт `SpellCastExecutionRequest`. Target executor применяет отдельные Potency modifiers в стабильном порядке и создаёт `SpellEffectApplicationRequest` только для целей с `has_effect=True`; исполнение конкретного эффекта остаётся следующей фазой.

`WizardMagicState` хранит изменяемые Miscast dice, объявленный Lore, накопленные successes текущего Exacting Casting Test и successes последнего броска для будущей base Potency; неизменяемый Wizard Level остаётся входом resolver, а не частью боевого состояния. `MiscastPoolResolutionRequest` применяет source-aware `MiscastPoolIncreaseRequest`. При `pool <= level` он возвращает `ACCUMULATED`; при `pool > level` — `MISCAST_TRIGGERED` и базовый `MiscastRollRequest` на всё новое значение пула.

Сработавший пул намеренно остаётся в состоянии и блокирует новые увеличения. Это не cooldown: кубы нужны для будущего броска, а книга требует обнулить их только после разрешения табличного эффекта.

Перед броском вызывается явная preparation-фаза. Она завершает активную Casting-попытку, очищая накопленные successes, Lore и значение последнего броска. Без выбранного заклинания preparation передаёт исходный пул дальше. Если `CastingSpellSelection` указывает заклинание того же Lore с Casting Value не выше накопленных successes, результат сначала создаёт общий `SpellCastRequest` с сохранённой base Potency, затем `MiscastRollRequest` с одним bonus die. Порядок follow-up не позволяет бросить таблицу до разрешения немедленного заклинания. Выбор его целей и применение spell effect остаются обязанностью casting orchestration.

Roll-фаза использует внедряемый RNG, бросает `pool_dice_count + bonus_dice`, сохраняет исходные значения и сумму и выбирает ровно одну из 21 непересекающейся строки актуальной таблицы. В частности, total `22` означает `UNNATURAL_WIND`, а `23` — `SPELL_RECAST`; `39+` остаётся открытым верхним диапазоном. Результат создаёт source-aware `MiscastTableEffectRequest`, но сохраняет Miscast Pool до отдельного исполнения эффекта. Конкретные табличные эффекты подключаются следующими явными reducers, поскольку включают Conditions, Wounds, Zones, случайные цели, долгосрочные состояния и решения GM.

Каждая строка таблицы исполняется отдельным effect reducer:

- `1–2 Sense of Loss` принимает стабильный снимок разных существ, выбранных spatial orchestration в Medium Range, и создаёт мгновенный `MiscastSenseOfLossApplicationRequest`. Цели ощущают внезапную потерю, но не могут определить, что именно якобы потеряли; reducer не удаляет предметы и допускает пустой snapshot;
- `3–4 Nauseating Wave` принимает стабильный снимок разных существ, выбранных spatial orchestration в Short Range, и создаёт один мгновенный `MiscastNauseatingWaveApplicationRequest`. Цели ощущают внезапную тошноту, но книга прямо исключает любой другой эффект, поэтому reducer не создаёт Condition, Test, modifier или persistent state; пустой snapshot допустим;
- `5–6 Objects Transfigured` бросает отдельный `1d10` через внедряемый RNG и создаёт `MiscastObjectsTransfigurationApplicationRequest` с точным запрошенным числом объектов в Short Range. Конкретные малые объекты выбираются случайно из внешнего stable snapshot; coins, half-burned candle и old key являются неисчерпывающими примерами. Вид различных малых существ выбирает GM, а направления их движения остаются случайными; reducer не мутирует inventory/spatial state;
- `7–8 Shadow Chittering` создаёт caster-scoped `MiscastShadowChitteringUntilMannsliebFullRequest`. Контракт сохраняет nearby shadow как источник звука, frequent and entirely unpredictable recurrence и срок до следующего полнолуния Mannslieb. Calendar/narrative scheduler определяет моменты повторения; reducer не расходует RNG и не добавляет отсутствующую в книге Condition либо Test modifier;
- `9–10 Food Spoiled` создаёт привязанный к магу `MiscastFoodSpoilageApplicationRequest` для всей еды в Long Range. Внешний spatial/inventory слой портит всю еду со статусом `FRESH`, а `PRESERVED` оставляет пригодной; dried, salted и pickled сохранены как неисчерпывающие примеры способов консервации. Reducer не перечисляет предметы и не добавляет отсутствующие в книге проверки или числовые последствия;
- `11–12 Arcane Spill` проводит самого мага через общий `StaggerImpactRequest`, включая обычный выбор при повторном Staggered и возможную Wound policy, и создаёт отдельный `MiscastMinorLoreEffectRequest` для описываемого GM малого эффекта известного Lore в Short Range;
- `13–14 Hideous Stench` принимает стабильный снимок разных существ, находившихся в Short Range в момент Miscast. Цель, способная Give Ground, явно выбирает между движением и `MiscastNextTestPenaltyRequest` с `–1d`; при невозможном движении штраф назначается без фиктивного выбора. Независимый `MiscastFellowshipGrimUntilBatheRequest` делает все Tests характеристики Fellowship мага Grim до купания даже при пустом списке ближайших существ;
- `15–16 Unnatural Weather` создаёт GM-owned `MiscastUnnaturalWeatherApplicationRequest`, локально привязанный к магу. Книжные malefic storm из ясного неба и frigid snow в Sommerzeit сохраняются как неисчерпывающие примеры, а не случайная таблица. Точная площадь, длительность и механические последствия книгой не заданы, поэтому reducer не создаёт Hazard, Conditions или modifiers;
- `17–18 Random Transport` принимает текущую Zone и стабильный непустой снимок уникальных допустимых Zone на Medium Range. Поскольку Medium Range означает одну Zone между точками, текущая Zone не может входить в snapshot. Reducer выбирает индекс через внедряемый RNG, сохраняет выбранную Zone и создаёт `MiscastRandomTransportRelocationRequest`, но не меняет spatial state самостоятельно;
- `19–20 Sunlight Blindness` создаёт caster-scoped `MiscastSunlightBlindnessUntilDowntimeRequest`. Закрытый `MiscastIlluminationKind` разделяет непригодные sunlight/other natural light и пригодные torchlight/other artificial/arcane illumination; без пригодного источника маг видит сцену как глубокой ночью. Reducer не выводит освещение из текста сцены, не превращает эффект в общую Blinded Condition и не назначает отсутствующий в книге Test modifier;
- `21–22 Unnatural Wind` принимает уже выбранный стабильный список разных существ в Short Range, обязательно начиная с мага, и напрямую применяет Prone через общий Condition reducer; Monstrosity сохраняется в результате как явно исключённая цель без изменения состояния;
- `23–24 Spell Recast` случайно выбирает через внедряемый RNG один элемент непустого стабильного `MiscastRecentSpellOption` snapshot и создаёт `MiscastSpellRecastApplicationRequest` с Potency 1. Запрос не содержит выбранной цели: владельцем следующего решения является GM. Понятие «recently» и состав/веса option snapshot определяет casting orchestration;
- `25–26 Truthbound` создаёт caster-scoped `MiscastTruthboundUntilDowntimeRequest`: до следующего downtime маг может произносить только то, что считает правдой. Reducer не получает текст реплики, не определяет объективную истинность и не подменяет человеческую интерпретацию NLP-классификатором;
- `27–28 Arcane Sight` создаёт caster-scoped state до следующего полнолуния Morrslieb. Отдельный helper принимает уже классифицированный контекст: затронутая обычная Awareness Test получает Grim, а Test обнаружения магического явления — Glorious. Reducer не считает любую Awareness автоматически затронутой и не выводит контекст из текста действия;
- `29–30 Feared Foe Illusion` принимает подготовленную narrative reference самого страшного врага мага. В активном бою effect-state строго действует до конца боя; вне боя GM/orchestration обязан передать положительную длительность в минутах для книжного «few minutes». Reducer не выводит страх из профиля персонажа и не смешивает две duration-ветви;
- `31–32 Internal Damage` наносит магу обычную Wound: для Player/Champion первая фаза бросает Wounds Table с существующими Wounds, modifiers и доступной non-Fate negation, но оставляет результат pending без дневной регистрации и эффекта. Отдельная completion-фаза закрывает actor-owned окно Near Miss, затем либо отменяет Wound, либо регистрирует её и исполняет эффект; профильный NPC по-прежнему немедленно получает одну профильную Wound без броска таблицы;
- `33–34 Zone Hazard` создаёт `ZoneHazardRequest`, привязанный к текущей Zone мага и действующий до конца боя. Rating равен числу всех фактически брошенных кубов таблицы (`pool_dice_count + bonus_dice`), поэтому `+1d` за немедленное заклинание тоже увеличивает rating. Каждый участник явно выбирает Endurance либо Athletics до общего Zone Hazard executor; reducer не выбирает Zone, цели или Skill и не выполняет их Tests;
- `35–36 Ears ringing` принимает уже выбранный стабильный список разных целей, обязательно начиная с мага. Player/Champion сначала получает pending fixed Wound `EARS_RINGING` без вымышленного d10; target-bound completion регистрирует её в дневном журнале и только затем исполняет обычный эффект. Поскольку Near Miss применяется «after rolling on the Wounds Table» (страница 112), эта фиксированная строка не создаёт опцию Near Miss. Minion/Brute/Monstrosity немедленно применяет собственную профильную Wound policy и не начинает использовать Wounds Table;
- `37 Daemon Rift` создаёт `MiscastDaemonManifestationRequest`, привязанный к магу как источнику разрыва. Природу Daemon, его stat block, точное размещение и начальный курс выбирает GM; reducer неизменно фиксирует полную враждебность к магу и его союзникам, допустимые цели beguile/corrupt/destroy, возможность немедленно действовать либо скрыться и условие возврата в Realm of Chaos при уничтожении Daemon или мага. Kernel не создаёт NPC и не планирует его ход;
- `38 Fascinating Rift` принимает выбранную GM Zone в пределах Long Range и стабильный снимок свидетелей. Для каждой цели психологическая иммунность проверяется до RNG; незаблокированный свидетель проходит общий Willpower Test с добавленным reducer-ом `−1d`. Один или больше successes сопротивляются эффекту, а провал создаёт `MiscastFascinatingRiftCompulsionRequest` с обязательным стремлением войти. Удержание препятствует входу, не снимая compulsion автоматически; портал содержит только два книжных close trigger: кто-то вошёл либо что-то вышло;
- `39+ Catastrophic Death` без Wound roll убивает мага, уничтожает тело и явно запрещает reanimation; профильный NPC дополнительно переводится в defeated-состояние.

Каждый request проверяет соответствие строки исходному `MiscastTableEffectRequest` и сохранённому размеру пула. После преобразования всей строки в непосредственные изменения и типизированные follow-up Miscast Pool обнуляется. Общий fallback не используется: каждая запись имеет собственный явный contract.

Источник этой последовательности и диапазонов: Player’s Guide редакции `Last Edited: 29th January 2026`, страницы 157–159; определение Medium Range — страница 114.

## Standalone Prone в M8 Casting/Curse

2026-10-31, ADR-0046: normal bound Casting допускает standalone Prone caster без изменения Casting Test. Prone Minion target проходит обычный Willpower, но не может Give Ground: helper выводит supplied availability AND NOT actual Prone; direct DTO отвергает Prone+True. Authored scene/context не изменяются. Mixed batch завершает движения только eligible targets, затем делает все Willpower Tests в исходном порядке. Prone сохраняется во всех WAIT/SPELL/MISCAST projections; Wound-effect whitelist остаётся Staggered/Drained, ongoing Prone causes/restrictions не допускаются. Full-owner clock/source/pending guards сохранены. Источники: BOOK-PLAYER-GUIDE1.4, гл.V Rules / Prone123; гл.VIII Casting156, Battle Magic / Curse of Cowardly Flight162. Opted runner/journal подключены в этапе 3 ADR-0046; None legacy сохранён.

## Граница других психологических эффектов

Импровизированные Illusion Control spells страниц 170–171 могут менять восприятие и память, но их конкретный эффект и допустимый Test определяет GM. `Shackles of Truth` страницы 147 действует вне текущего боевого kernel. Для них пока не вводится универсальная модель принуждения или управления разумом. Necromancy Control над mindless undead страницы 174 относится к управлению оживляющей магией и не классифицируется как психологический эффект только из-за слова «control».

M8: [ADR-0035](../decisions/ADR-0035-cowardly-flight-casting-boundary.md) и [probe](../examples/m8/README.md) описывают первый planned boundary одного Casting-действия с Curse of Cowardly Flight. Input/preflight реализован: [typed модели](../../src/towr/domain/cowardly_flight_casting_models.py) и [23 tests](../../tests/unit/test_m8_cowardly_flight_casting_models.py) проверяют explicit facts, slot/Lore/Miscast threshold и полный target snapshot до RNG. Правила K1 сохранены; [M8 executor](../../src/towr/engine/cowardly_flight_casting.py) теперь связывает один Casting action с WAIT/CAST/pending Miscast и конкретным Curse effect. Result проверяет полные фазовые связи; 26 новых tests. Canonical definition перенесён в domain с прежним rules реэкспортом. Full magic encounter ещё не реализован.

Граница M8 одного Casting-действия закрыта [аудитом ADR-0035](../audits/m8-casting-readiness.md): production-пример, 50 tests M8 и installed wheel проверены. Книжные правила и production-код в аудите не менялись. Полный magic encounter требует дальнейшей интеграции по ADR-0036.

Интеграция [ADR-0036](../decisions/ADR-0036-magic-encounter-integration.md): actor-bound Casting → roster consumer реализован без изменения Casting/Miscast rules. Точный результат переносит WizardMagicState и Conditions целей, расходует execution ID один раз; полный MISCAST_REQUIRED остаётся pending до отдельной preparation/effect. BOOK-PLAYER-GUIDE 1.4, Magic in the Old World / Miscasts and the Rule of Nine, стр. 157: pool не очищается при таком переносе. Полного magic encounter всё ещё нет.

Расширение ADR-0036 от 2026-10-02: normal Casting допускает Staggered/Drained caster и resolved Wounds с соответствующими condition effects; остальные эффекты/Conditions требуют отдельного допуска. Drained не даёт bonus dice/Glorious, которых этот normal boundary не использует (PG1.4 Rules / Conditions, стр. 123). Targets Curse могут уже иметь Staggered/Drained/Broken; successful resistance не снимает старый Broken, failed resistance сохраняет was_already_present (Conditions, стр. 122; Battle Magic / Curse, стр. 162). Full pending обоих owners блокирует соответствующий bound dispatch; incoming attack не сбрасывает накопленную магию (Magic in the Old World / Interrupted Casting, стр. 156).


M8 Give Ground (2026-10-02, ADR-0036): standalone Casting теперь возвращает MOVEMENT_REQUIRED после одного Casting/Zone effect и до всех Willpower Tests. Полная source-bound цепочка existing Give Ground завершается ordered Willpower исходных целей, включая ушедших. Broken от enemy destination сохраняется при успешном сопротивлении Curse и учитывается как already present при неудаче. Источники: BOOK-PLAYER-GUIDE 1.4, Rules / Giving Ground, стр. 119; Conditions / Broken, стр. 122; Battle Magic / Curse of Cowardly Flight, стр. 162. [Completion contract](../decisions/ADR-0036-magic-encounter-integration.md#двухфазное-casting-с-give-ground) и tests реализованы; с 2026-10-25 [roster completion](../decisions/ADR-0036-magic-encounter-integration.md#give-ground-completion-в-rosterchampion-owner) сохраняет MOVEMENT_REQUIRED, блокирует bound Casting/атаки и переносит Conditions/live spatial в полный owner с архивными entries. Casting ID расходуется один раз до движения; completion сохраняет receipt/magic/daily/attack histories. Полного encounter/автоматических маршрутов нет.

M8 [Broken/Casting interruption](../decisions/ADR-0036-magic-encounter-integration.md#первый-broken-recover-и-casting-interruption), 2026-10-25: один completed non-Casting Recover активного Wizard передаётся existing skipped-Test reducer и добавляет ровно один action-sourced Miscast die. Free move и действия других бойцов этого эффекта не создают. Recover/Willpower против Broken не является Casting/opposition Test и не добавляет dice за свои девятки. Current successes/Lore/latest roll сохраняются до отдельной Miscast preparation, а triggered pending блокирует dispatch; pool не очищается по готовому receipt. Источники: BOOK-PLAYER-GUIDE 1.4, Rules / Recover, стр. 118; Conditions / Broken, стр. 122; Magic in the Old World / Interrupted Casting, стр. 156; Miscasts and the Rule of Nine, стр. 157.

M8 Broken Run использует тот же existing skipped-Casting reducer, что Broken Recover: ровно один action-sourced die от исполненного Run receipt активного Wizard. Free move/Minion turn не добавляют die; full successes/Lore/latest roll и triggered pending_interruption сохраняются до отдельного Miscast continuation. Общий exact validator вынесен в domain/npc_action_interruption.py; алгоритм Recover/Casting не менялся. Источники: BOOK-PLAYER-GUIDE 1.4, Magic in the Old World / Interrupted Casting и Miscasts, стр. 156–157; Rules / Manoeuvre / Run, стр. 117. [Контракт](../decisions/ADR-0036-magic-encounter-integration.md#broken-run-в-безопасную-zone).

## Интеграция одиночного сценария M8

2026-10-26: [ADR-0037 single-run executor](../decisions/ADR-0037-magic-scenario-runner.md#single-run-executor) использует RULE-MAGIC-001/004 и existing Combat/NPC consumers. Один RNG, полноценные source-bound действия и pending до следующего хода; ordered Curse movement → Willpower применяется один раз. Missing intermediate frame сохраняет исходный pending и checked staged prefix, без Willpower заранее. Miscast останавливается до preparation/table и не очищает pool. Broken использует supplied Recover/Run plan, без бесплатных standard Recover benefits.

Источники прямо проверены: BOOK-PLAYER-GUIDE 1.4, Rules / Combat/Recover/Giving Ground/Broken, стр. 112/118–119/122; Magic in the Old World / Interrupted Casting и Miscasts, стр. 156–157; Battle Magic / Curse of Cowardly Flight, стр. 162. Для Attack используется отдельный ordinary departure fact, не выдуманный путь по Zone graph. Игровые правила и другие magic consumers не расширены. [19 unit](../../tests/unit/test_m8_npc_magic_scenario_runner.py), [21 integration tests](../../tests/integration/test_m8_npc_magic_scenario_runner.py).


## Контракт первого source-bound Miscast consumer

2026-10-28: [ADR-0045](../decisions/ADR-0045-source-bound-unnatural-wind.md) задаёт low-level Unnatural Wind21–22; production preparation, one-roll и Wind application с prepared/rolled pending и exact-source apply реализованы. Required policy явно DECLINE_CAST_BEFORE_MISCAST; prepared/rolled full-source owner удерживает actual magic/Pool/roll до actual effect. Только21–22 применяет Prone всем scoped live Short targets, включая caster и allies, затем очищает Pool. Другая строка остаётся pending без повторного броска. Scope требует complete roster/no external Short creatures, unmounted/noimmunity и no cross-Zone Close.

Основание: BOOK-PLAYER-GUIDE1.4, гл.VIII Magic in the Old World156–159; гл.V Range114/Recover118/Prone123; BOOK-GM-GUIDE1.1, гл.VII Minions/Champions91–92. [57-d10 proof](../examples/m8/unnatural_wind_contract_probe.py) показывает существующую композицию K1 и ручную финальную root projection с прежним Prone END_TURN stop. Новый prepared prefix сохраняет full raw proof и Pool; exact guards/diagnosis MISCAST_ROLL и25детерминированных tests проверяют первый срез. Rolled prefix реализован с actual recorded dice/effect trace и retained Pool, без reroll/cleanup; total21/22 допускает только canonical Wind entry, diagnosis MISCAST_EFFECT. Wind application реализована: caster/all live same-Zone в roster order, strict full source/injury/Condition trace и Pool0/prefixNone лишь после всех targets. Outside/defeated archives, unrelated Conditions/Wounds/owners/histories сохранены; fresh runner/journal/Prone policy и JSON не расширяются этим контрактом. Новых Rule IDs/house rules нет.


2026-10-28: [итоговый аудит ADR-0045](../audits/m8-unnatural-wind-readiness.md) закрыл только low-level preparation/one-roll/Wind consumer:75implementation tests, public standalone example и444files source/wheel/installed parity. Прямо перечитаны BOOK-PLAYER-GUIDE1.4, гл.VIII Casting/Interrupted Casting156 / Miscasts157–158 / Table159 и гл.V Range114 / Recover118 / Prone123; BOOK-GM-GUIDE1.1, гл.VII Minions91 / Champions92. Полный effect до cleanup, explicit decline/facts и existing Prone/runner stops сохранены. Новых Rule IDs/house rules/противоречий нет; production правила при аудите не менялись. Fresh Casting, authored already-Prone bound input и отдельные bound Recover/Run origins не являются одним reachability proof.


[ADR-0046](../decisions/ADR-0046-opt-in-miscast-runner-and-prone.md) задаёт opt-in Miscast runner/ограниченные Prone adapters. Admission, stand/end, Casting/Curse и Shooting/Protection реализованы; safe Recover и opt-in journal/runner также реализованы; следующий этап — propagation и общий аудит. Источники напрямую перечитаны: PG1.4, гл.V Range114/Free Actions116/Recover118/Attack Modifiers119/Dropping Prone120/Conditions и Broken122/Prone123; гл.VIII Casting156/Miscasts157–159; GM1.1, гл.VII Minions91/Champions92. Self-stand расходует free move только без enemyClose; собственные Tests не получают общего Prone penalty, Shooting по Prone−1d, Give Ground запрещён. Standard Recover и alternative Condition Test не суммируются; ongoing cause guards сохраняются. Unsafe Broken+Prone требует отдельного escape contract и пока остаётся stop. Новых normative Rule IDs/house rules нет; RULE-COMBAT-009/014 переиспользуются.

## Общее магическое состояние PC/NPC и Рассеиватель (Dispeller), C26

Источник: Player’s Guide1.4 III73–74/81, V109–110, VIII155–159; Gamemaster’s Guide1.1 VII91–92/128. Связи: RULE-TALENT-002, RULE-MAGIC-003/004/005. [Решения C26/C27](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#c26-рассеиватель-dispeller-общий-wizard-действующие-заклинания-и-арифметика--принято).

Воля (Willpower) использует настоящий общий Разум (Reason), а не prerequisite facts или рейтинг внутри Wizard. Знания/происхождение/приобретения/подготовка Wizard отделены от числовых характеристик и состояния боя. NPC не получают Судьбу (Fate). Генератор может выбирать допустимые `allowed_magic_sources`, независимо варьируя Re/Willpower; это компоненты знаний, а не готовые статблоки. Сейчас в общем бою исполняются Lightning Blast и Fire Breath; знание другой Lore без исполнимого spell не создаёт новое заклинание.

Магические проверки противодействия (countercasting), рассеивания (dispelling) и поддержания (maintaining) запирают реальные девятки до перебросов, добавляют их в собственный Miscast Pool и проверяют строгое превышение числа приобретений Wizard. Законный бесплатный Dispeller без Wizard имеет ноль таких приобретений; это не выдаёт ему Casting. Эти результаты сохраняют настоящий Test и не очищают Pool без исполнения Miscasts.

По принятому C26 реакторы последовательно уменьшают оставшийся новый вклад Casting к CV. Строгое превышение даёт caster один дополнительный Miscast die; положительное равенство использует книжный tie-break,0v0 остаётся двумя провалами. Ранее накопленные успехи и исходная Potency последнего Casting Test сохраняются. Число единиц не является критерием равенства. Реактор может противодействовать раз за раунд; поддержание действующего spell этим пределом не ограничено. Каждый участник владеет собственными девятками/Miscasts.

Рассеивание действующего заклинания использует настоящий Improvise/Ability и Exacting progress до исходного CV, с фактическим Willpower противодействием первоначального caster при доступности. Связанный предмет не исчезает от одного завершения проверки: требуется настоящее разрушение физического предмета. Подготовленные K1 receipts сами по себе не заменяют native исполнение. Очередь и снятие Oaken Shield подключены ниже; полный destruction owner и остальные зависимости остаются необходимыми для допуска Dispeller в генератор.

Для Duration `Potency turns` пользователь принял C27: срок до конца N-го будущего собственного хода первоначального caster, ход сотворения не считается. N выводится из действительной Potency каждого target effect, включая его modifiers, а не из остатка CV; разные цели могут иметь разные сроки. Смерть/уход не останавливает отсчёт: используется прежнее место в порядке раунда без фиктивных ходов. Специальное правило spell имеет приоритет; Battle/Permanent не получают выдуманного числового срока.

### C28: фазы противодействия и осечек (Countercasting, Miscasts)

PG1.4 III74 и VIII157–158 не задают все взаимные фазы; пользователь принял [C28](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#c28-порядок-магического-противодействия-и-обязательных-miscasts--принято): первая встречная проверка завершается до dispatch Miscast, инициатор текущей пары первым при двух осечках, итог dispel progress/допустимое окончание spell до осечек. C26 arithmetic и C27 Duration не меняются.

Исходные девятки и дополнительный actual countercasting die текущей пары не создают две отдельные осечки caster: исполняется его окончательный Pool. При необходимости прежнее Casting разрешает доступное spell по net CV перед таблицей; +1d относится только к такой desperate spell preparation. Countercasting/Dispelling/Maintaining сами этого бонуса не дают. Native owner обязан закончить обе уже возникшие осечки, даже после смерти/terminal outcome, перед следующими реакциями; K1 выдаёт источники/requests, а не поддельное подтверждение исполнения.

Нативное противодействие подключено через `PcCountercastingProof` и журнал настоящих roll/effects/cleanup: текущие источник таланта, enemy/Long/conditions/once-round проверяются заново перед каждым реактором. Арифметическая проекция сохраняет исходные overflowing receipts, а факт исполнения подтверждает native owner. Поддержанные действующие формальные заклинания используют объявленный ведущим доступ к Рассеиванию (Dispelling).

### Связанный предмет (Bound Object): два необходимых факта

PG1.4 III74 требует также разрушить предмет; метод/доступность/цена конкретизированы GM по принятому C26. Поддержанный K1 метод уничтожает собственный реально переносимый trapping за фактическое обычное действие, без проверки либо через Brawn/Exacting с явной целью. Удаляется только полный совпадающий физический объект; остальные вещи сохраняются. Это ограничение реализованного owner, не правило, запрещающее другие GM-методы или чужие предметы.

Завершённые Exacting dispel и physical destruction независимы по порядку. Ни одно из них отдельно не выпускает bound cleanup. Общий completion сверяет full instance, текущий lifetime, точную object reference/реальный inventory transition и разные оплаченные действия; сохраняет обязательные Miscasts и только source effect IDs. Он не отменяет полученные Wounds и не очищает Pool. Подключение к native bank и existing weapon/armour/tool inventory ещё необходимо.

### Длительные формальные заклинания (Formal Spells)

Сотворённый в бою Дубовый щит (Oaken Shield) применяет описанную ниже защиту C29 до конца боя или успешного Рассеивания (Dispelling). Быстроногость (Fleetfoot) поднимает Скорость (Speed) до Быстрой (Fast), сохраняя Медленную (Slow) при действующем ограничении от раны. Сплочение (Rally) даёт немедленную собственную проверку Силы воли (Willpower) и разрешает собственное Восстановление (Recover) через неё среди врагов. Оба зональных эффекта используют срок C27 по итоговому Потенциалу (Potency) каждого получателя.

Доступ к Рассеиванию (Dispelling) сотворённых в бою экземпляров Дубового щита (Oaken Shield), Молотобоя (Hammerhand), Быстроногости (Fleetfoot) и Сплочения (Rally) ведущий объявляет для конкретной пары колдующего и заклинания. Список проверяется при выборе действующего экземпляра. Дальняя дистанция (Long) применяется к встречному Поддержанию (Maintaining) первоначальным колдующим и к Противодействию колдовству (Countercasting). Источники — Player’s Guide 1.4, гл. III, с. 74 и гл. VIII, с. 162–163. [Решение](../decisions/ADR-0146-formal-battle-buffs.md).

### Начальные действующие заклинания: native PC JSON1

Источники: Player’s Guide1.4, III74, V109–110, VIII155–159/163. [C29 ADR-0141](../decisions/ADR-0141-all-talents-and-shared-acquisition.md#c29-наложение-дубовых-щитов-oaken-shield--принято) — явная пользовательская трактовка наложения, не общее правило книги.

Дубовый щит (Oaken Shield), Battle Magic: CV3, Target SELF, Range SHORT, Duration BATTLE. Защищает caster и до Potency разных союзников, находившихся в Short при сотворении. Дальнейший выход из Short сам по себе не снимает эффект. Даёт +2 Стойкости к урону (Resilience) без другой носимой брони (Armour), +1 с ней. Щит (Shield) в руке или бонус маунта не означает носимую броню. Магическая защита делает цель armoured для применимых воздействий, но не даёт физический предмет/Defence bonus и не делает Casting Grim. Несколько экземпляров сохраняются отдельно, применяется максимальный бонус (C29).

Текущий native PC JSON1 допускает необязательный массив `scenario.ongoing_spells`. Пример строки (ID должны соответствовать реальному сценарию):

```json
{
  "instance_id": "ward:1",
  "spell": "oaken_shield",
  "caster_id": "pc:1",
  "potency": 2,
  "recipient_ids": ["pc:1", "pc:2"],
  "gm_confirmation_id": "gm:precast:1",
  "accessible_actor_ids": ["enemy:1"]
}
```

Это подтверждение GM ранее законного сотворения, не выдуманный прошлый Casting Test. Проверяются действительные знания Wizard/Battle Magic, отдельные полные источники целей/их Magic Resistance и текущая физическая броня. Доступность Dispelling подтверждается `accessible_actor_ids` без придуманной универсальной дальности. При отсутствии поля начальных эффектов нет. Сейчас поддержан только Oaken Shield для PC/generated NPC roster; bound object, отдельные маунты и legacy NPC без источника носимой брони не допускаются. Dynamic JSON1 передаёт эти seeds по C30 для постоянного roster партии/npc_allies; UI сохраняет их при правках и переключении JSON. Начальные spells случайных NPC отдельно ещё не подключены; это не расширение полного каталога combat Casting.

Нативный `PcOngoingDispelWindow` фиксирует выбранный instance до настоящего Willpower Test; затем возможен настоящий Maintaining первоначального живого caster в Long. Поддержание не получает countercasting-лимит раз за раунд. Commit оплачивает один Improvise/Ability slot, применяет net Exacting progress до исходного CV и допустимое снятие effect IDs, затем завершает собственные осечки (Miscasts), инициатор первым. Исходная Potency не пересчитывается. Собственные Fate/Honour/одноразовые источники учитываются один раз; прерывание Casting и девятки действия дают один итоговый Miscast Pool с обоими источниками, без desperate-cast бонуса. Источники оставшихся щитов, предметы и потери Armour Bane сохраняются.

Помощь (Help) добавляет кубики к одной оплаченной проверке Рассеивания (Dispelling) для фактического экземпляра. Поддержание (Maintaining) сохраняет независимый бросок. Добавленные кубики проходят правило девяти при расчёте Осечек (Miscasts). Player’s Guide 1.4, гл. III, с. 74, гл. V, с. 108 и 117, гл. VIII, с. 156–157. [Объявление помощи](../examples/dynamic/README.md#помощь-при-музыке-рассеивании-и-восстановлении).

Срок «Бой» (Battle) заканчивается при подтверждённой победе (выполнении цели) или поражении партии. Побеждённый Мечом правосудия (Sword of Justice) противник может физически остаться на поле, сохраняя свои раны и жизнь. Достижение лимита раундов само по себе сохраняет заклинания. Player’s Guide 1.4, гл. VII, с. 147 и гл. VIII, с. 155. [Адресные проверки](../project-status.md#проверка-талантов-talents).

### Молотобой (Hammerhand) и нативная длительность Potency turns

Источник: Player’s Guide1.4 VIII163; Gamemaster’s Guide1.1 VII128, описание того же заклинания в гримуаре Court Astronomer. `RULE-SPELL:hammerhand`: Battle Magic, CV1, Self/Self, Potency turns. Безоружные атаки (Unarmed Attacks) наносят Сила (Strength) + фактическая Potency урона (Damage) вместо Пошатывания (Staggered); источник урона магический. Brawn, предел пула и обычный множитель успехов сохраняются. GM128 прямо описывает Unarmed Attacks как magical; новое требование к конечности/числу рук для атаки не вводится. Прежняя согласованная пригодная рука для Casting сохраняется. Физический предмет «кулаки» в инвентарь не добавляется. Отдельно выбранные Brawn displacement эффекты не заменяются ударом.

PC, generated NPC и союзники используют общий источник эффекта в `PcAttackWeaponIntent.hammerhand_effect`; scalar Potency без действующего источника не принимается. По истечении эффект перестаёт применяться, обычный Unarmed impact восстанавливается. Casting сохраняет реальный Lore/CV: Battle Magic/CV1 не подменяется Elementalism/CV2. Lore объявляется до Test и удерживается зарезервированным действием; прогноз исходов не выбирает другую школу по будущему броску. UI и оба актуальных JSON1 принимают `memorised_spells: ["hammerhand"]` при настоящем знании Battle Magic. Для фактического Unarmed нужен явный Brawn; для NPC пустой инвентарь создаётся существующим `weapon_count: [0]`.

C27: native часы выводятся из завершённого Casting source и аутентифицированного журнала. Ход сотворения не входит в срок; при Potency1 эффект действует до конца следующего собственного хода caster. Считается фактическая Potency каждого target effect, а не CV, число приобретений Wizard или намерение до броска. Обычный и actionless Defenceless own End являются реальными границами. После смерти/ухода caster используется его прежнее место, без нового TurnStart, action slot или броска. Exclusion bridge наблюдается до следующего фактического TurnStart; последний исключённый слот сохраняется в полном исходном closing clock перехода раунда. Новые реальные маунты занимают уже согласованное место после всадника (C11). Пространственный журнал признаёт тот же переход раунда.

Автоматика сравнивает ограниченный выигрыш будущих Unarmed атак с текущими действиями и прежним риском Miscast; она не пересотворяет Hammerhand, пока собственный эффект активен. Это тактика, не общий запрет книги на несколько экземпляров. Общий stacking Hammerhand этим не определён. Начальный GM seed Hammerhand не принимается: оставшийся срок ранее сотворённого spell пока не описан; прошлый Casting не выдумывается.

Сотворённый в бою Молотобой (Hammerhand) доступен для оплаченного Рассеивания (Dispelling) по объявлению ведущего. [Пример динамического ввода](../examples/dynamic/hammerhand.request.json), native tests `test_hammerhand_lifetime_native`/`test_hammerhand_npc_native`, source/clock tests `test_hammerhand_sources`/`test_pc_ongoing_lifetime_clock`.
