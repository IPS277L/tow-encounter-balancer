# NPC и профили противников

Основной источник: `BOOK-GM-GUIDE`, версия 1.1, страницы 91–93. Дополнительный источник: `BOOK-PLAYER-GUIDE`, версия 1.4, страница 191. Статус: базовые injury policies `implemented`; каталог профильных Special Abilities `partially implemented`.

## RULE-NPC-001 — типы NPC

NPC относятся к одному из четырёх типов: Minion, Brute, Champion или Monstrosity. Тип главным образом определяет поведение в бою и модель Wounds.

## RULE-NPC-002 — Minion

Minion побеждён сразу после получения одного Wound. Атакующий с учётом решения GM определяет один из трёх исходов: NPC убит, оглушён либо обезоружен и принуждён сдаться. Источник: BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91.

## RULE-NPC-003 — Brute

Brute выдерживает профильное количество Wounds и может менять свойства при их накоплении. Он не бросает по Wounds Table. Если эффект добавил бы дополнительный куб к броску Wounds Table, Brute вместо этого получает дополнительный Wound.

M11 подключает static numeric Brutes к общему PC melee бою: заданный `wound_limit`, nonterminal Wound без исключения, обязательное source-bound подтверждение каждого profile change и defeat disposition только при достижении лимита. Профили с on-Wound behaviour/дополнительными Abilities пока не допускаются. Это интеграция существующего правила GM1.1, Allies and Antagonists92, без изменения Wounds Table PC; [контракт](../decisions/ADR-0067-pc-melee-profile-brutes.md).

Текущий динамический контракт расширен на составных Брутов (Brutes). Полный источник содержит `injury_policy=brute` и явный `wound_limit>=2`. Генератор и фиксированные союзники используют общий профильный lifecycle. Дополнительные кубики таблицы ран от оружия или заклинания применяются как дополнительные профильные раны с предельным счётчиком. См. [ADR-0185](../decisions/ADR-0185-generated-brutes-and-npc-types.md).

Общий компонент `brute_wounds` дополняет профильные пороги ран. См. [книжную матрицу и решения](npc-profile-catalog.md#профильные-пороги-ран-брутов-brutes).

## RULE-NPC-004 — Champion

Champion получает Wounds по модели персонажа игрока и бросает по Wounds Table.

## RULE-NPC-005 — Monstrosity

Monstrosity использует профильное количество Wounds и Reactions вместо Wounds Table. Дополнительный куб Wounds Table превращается в дополнительный Wound.

Особые правила:

- может проходить сквозь меньших существ и сопоставимые препятствия;
- при Attack action может использовать все атаки профиля;
- каждая Attack Test и каждая Opposed Test выполняются отдельно в выбранном Monstrosity порядке;
- обычно старается выбирать разные цели, но конкретные атаки и доступные цели определяются профилем и контекстом;
- не получает Staggered за неудачную Melee-атаку;
- Give Ground в Zone с противником создаёт Broken только при наличии в ней другого Чудовища (Monstrosity);
- при Damage, не превышающем Resilience, получает Staggered; если уже Staggered, выбирает Wound либо Reaction;
- при Damage выше Resilience атакующий выбирает Wound либо Reaction.

Нативная серия для подтверждённого источника Чудовища (Monstrosity) использует одну выбранную обычную атаку и упорядоченный набор естественных атак с отдельными проверками и полными последствиями. Если оружие отсутствует, первая доступная естественная атака оплачивает действие. Обычная атака не повторяется за каждый хват или запасной предмет. Следующая атака выбирает ещё не атакованного доступного врага, иначе может повторить цель. Особое Топтание (Stomp Attack) атакует только ещё не выбранных врагов, Зазубренные жвала (Serrated Maw) могут требовать Ничком (Prone). Действительные условия и специальные свойства хранятся в источнике, в том числе при генерации. Бонус Натиска (Charge) сохраняется для последующих законных атак Ближнего боя (Melee). [ADR-0185](../decisions/ADR-0185-generated-brutes-and-npc-types.md#серии-атак-чудовища-monstrosity), [исполнение](../../src/towr/domain/pc_monstrosity_attack_models.py).

Проход через препятствия (Obstacles), GM1.1, гл. VII, с. 92, 177, 179–180, PG1.4, гл. V, с. 114–119. Подтверждённое препятствие между соседними зонами пропускает наземное Чудовище (Monstrosity) с равной или большей категорией размера. Пролёт требует подтверждения ведущего и действительного воздушного маршрута. Ограничения прочих источников движения действуют отдельно. Сцена и препятствие сохраняются после прохода. [Решение](../decisions/ADR-0185-generated-brutes-and-npc-types.md#физические-препятствия-obstacles), [общий допуск](../../src/towr/domain/pc_movement_block_models.py).

Профильные пороги ран (Wounds), GM1.1, гл. VII, с. 153, 174, 177, 179–180, 183, 185. Костяной дракон (Bone Dragon) при 3 ранах из 5, Грифон (Griffon) при 2 из 4, Лесной дракон (Forest Dragon) при 3 из 6 и Виверна (Wyvern) при 3 из 4 теряют право полёта. Если они находятся в воздухе, на следующем собственном ходу тратят свободное перемещение на посадку. У Великана (Giant) с 3 ран из 6 отключается Топтание (Stomp Attack). Троллиха (Troll Hag) с нулём ран получает +1d Колдовства (Casting). Базовая скорость (Speed) и независимый Полёт (Fly) задаются источником. Порог проверяется по фактическому счётчику после всех принятых ран и каждого лечения. Пользователь согласовал восстановление права полёта и отмену ожидающей посадки при лечении ниже порога. [ADR-0185](../decisions/ADR-0185-generated-brutes-and-npc-types.md#профильные-пороги-ран-чудовищ-monstrosities), [исполнение посадки](../../src/towr/domain/pc_monster_landing_models.py).

## RULE-NPC-006 — обычное число атак

NPC может иметь несколько атак или вариантов оружия, но без специального правила использует только одну атаку при выполнении Attack action. Наличие атаки в профиле не гарантирует, что NPC несёт соответствующее оружие в каждом столкновении.

## RULE-NPC-007 — профиль атаки

Профиль атаки содержит Range, готовый dice/target профиль, Damage, требование к рукам и специальные свойства. Значения броска выводятся из Characteristic и Skill, но хранятся в профиле NPC для удобства GM.

## RULE-NPC-008 — Protection

Protection задаёт готовый профиль встречной защиты. Обычно он выводится из Athletics; вооружённый NPC может использовать лучший Defence против ближней атаки. Профиль также указывает наличие щита и возможность Defence против дальних атак.

ProtectionTestOption и ProtectionPreparationRequest/Result вместе с prepare_protection проверяют явную выбранную защиту перед resolve_attack. Готовые profiles и фактические equipment/awareness передаёт caller; сравнение «лучшего» профиля не автоматизировано. Статус этой preparation boundary: implemented, 13 тестов. [Контракт](combat.md#подготовка-protection-для-одной-атаки).

## RULE-NPC-009 — Default Skill

Default Skill применяется ко всем навыкам, для которых профиль не задаёт отдельного значения. Явные навыки переопределяют default.

Status, Assets и Lores обычно отсутствуют в NPC profile. Когда они становятся важны, GM назначает их по контексту; для проверки знания Lore он может вместо фиксации списка вызвать Recall Test. Typical Trappings описывают ожидаемую добычу, а не гарантированное содержимое каждого NPC.

## RULE-NPC-010 — свойства оружия

NPC не получает автоматически все свойства одноимённого оружия игрока. Применяются только эффекты, явно указанные в NPC-профиле или общем правиле.

Special Ability может передаваться rider только тогда, когда сама Ability так говорит; сам факт наличия свойства у mount недостаточен.

## Исполняемый каталог PC M21

Статус среза: `verified`. BOOK-GM-GUIDE1.1, гл.VII Allies and Antagonists: Minions91, Understanding NPC Profiles93, Citizens & Subjects96, Brigands & Footpads97. Применяются RULE-NPC-002/007/008/010. [ADR-0076](../decisions/ADR-0076-first-pc-book-npc-catalog.md), [factory/JSON/CLI](../examples/m21/README.md).

| Каталожный ID | NPC / страница | Attack | Protection | Toughness / Resilience |
|---|---|---|---|---|
| `footpad` | Footpad,97 | Dagger Close3d/3, Damage2,1H | Athletics3d/3 | 3 / 3, без брони |
| `empire_townsfolk` | Empire Townsfolk,96 | Dagger Close2d/2, Damage2,1H | Athletics2d/2 | 3 / 3, без брони |

Оба — Minions, defeat после первой Wound. Напечатанные Protection profiles сохраняются буквально: Townsfolk Athletics2d/2 не пересчитывается из Agility3. Traits PC Dagger не добавляются NPC по одному названию оружия.

Lurker Footpad делает Awareness для обнаружения скрывающегося Footpad Grim вне боя. Streetwise Townsfolk даёт +1d Awareness против попытки pickpocket. Имена, условия и величины effects сохраняются в metadata каталога. В нынешней сцене уже идёт бой, targets aware, ambush и pickpocket отсутствуют; эти эффекты не применимы. Fact `no_additional_abilities` фиксирует отсутствие неподдержанных применимых effects, а не стирает способности NPC. Сцену, в которой они нужны, нельзя выдавать за этот срез.

Это полный боевой подпрофиль для ограниченной сцены, не полная NPC-карточка. Неиспользуемые Characteristics/Skills/Trappings и лор не подменяются новыми механиками. `get_pc_book_npc_entry` хранит source/version/chapter/page; `create_pc_book_npc` каждый раз создаёт независимого здорового вооружённого opposition actor. Каталог не исполняет бой и не выбирает тактику.

Зарезервированные `pc-book-npc:` identities и известные root/attack/protection book source IDs принимаются только с точным canonical definition. Подмена чисел, Skill, брони, типов или только корневых IDs отклоняется до RNG. Сравнение использует независимый свежий образец, поэтому mutable-by-bypass input не меняет базу проверки. Авторские numeric NPC вне зарезервированных идентификаторов остаются допустимыми.

Текущий PC JSON1 требует `definition.protection.skill: athletics|defence`. Skill не выводится из source ID и не подставляется parser-ом. Все24старые пары M9–M20 дополнены `defence`, без изменения прежних игровых значений; wire version/метрики не меняются. Trials/count search сохраняют полный definition, Skill и party/Fate/policies, меняя только actor subsets/counts.

Реализация: [каталог](../../src/towr/domain/pc_npc_catalog.py), [admission](../../src/towr/domain/pc_melee_models.py), [actual Protection](../../src/towr/domain/pc_melee_result_models.py), [codec](../../src/towr/adapters/_pc_melee_scenario_json.py). Проверки: [данные/factories/provenance](../../tests/unit/test_m21_pc_npc_catalog.py), [native бой](../../tests/unit/test_m21_pc_book_encounters.py), [JSON/schema](../../tests/unit/test_m21_pc_npc_protection_json.py), [process/подбор](../../tests/integration/test_m21_pc_book_npcs.py).

## Расширение PC-каталога M22

[Brigand Axe / RULE-PROFILE-TALABEC-004](npc-profile-catalog.md#brigand-craven-m22) добавляет первый применимый боевой эффект: Craven Opportunist заменяет обычный outnumbering modifier. Это явный выбранный loadout, metadata хранит активную способность и невыбранный Warbow. Все три registered combat profiles сохраняют independent factory/provenance guards; неподдержанные Abilities не допускаются по одному совпадению numeric значений. [ADR-0077](../decisions/ADR-0077-pc-brigand-craven-opportunist.md).

## Расширение PC-каталога M23

[Empire Official Dagger / RULE-PROFILE-TALABEC-007](npc-profile-catalog.md#official-broken-m23) добавляет книжный Brute2 и Broken на первой ране. Metadata wound_bands сохраняет таблицу; effect применяется на exact profile ACK. До собственного хода Official возможны другие атаки/вторая рана; необходимость неисполняемого бегства даёт source-bound NPC unsupported перед TurnStart. Это отдельный native cause, без PC Wounds Table данных. [ADR-0078](../decisions/ADR-0078-pc-official-first-wound-broken-boundary.md).

## RULE-NPC-011 — area и multi-target эффекты

Универсального AoE-правила нет. Число атак, цели и вторичные эффекты определяются конкретным профилем атаки, оружия, Special Ability или Monstrosity. Старый прототипный алгоритм AoE отменён пользователем.

## RULE-NPC-012 — Monstrous Flight Reaction

Griffon, Dragon и Wyvern при срабатывании Monstrous Flight дают Ground, предпочитая вертикальное перемещение в midair Zone, если оно доступно. Если Monstrosity уже давала Ground в текущем ходу, вместо этого она получает Wound. Источник: GM Guide, страницы 177, 179–180. Пользователь подтвердил рану также при невозможности Give Ground.

В K1 kernel переносит конкретный `MonstrousFlightReactionSpec`, дополнительные профильные Wounds исходной атаки и условные эффекты в `MonstrosityReactionRequest`. После добавления актуального spatial-контекста `resolve_monstrosity_reaction` возвращает типизированный `GIVE_GROUND` либо `SUFFER_WOUND`. В первой ветви `GiveGroundRequest` сохраняет предпочтение `VERTICAL_MIDAIR_IF_ABLE`; во второй используется общая профильная injury policy. Terrifying применяется после подтверждённого исхода тем же правилом, что и для обычного impact.

Нативное исполнение использует полученное из журнала фактическое отступление в текущем ходу и сохраняет обычный лимит использования Give Ground за раунд. Вертикальная зона предпочитается при наличии законного маршрута, включая реактивный взлёт из Close. При добровольном движении на своём ходу запрещён переход в воздушную зону, если движение начинается в Close от наземного врага. При невозможной или сорванной попытке отступления применяется обычная профильная рана. Утрата полёта от профильных порогов ран Грифона, Дракона и Виверны остаётся зависимостью их полных профилей. Книжный источник GM1.1 VII177,179–180. [ADR-0185](../decisions/ADR-0185-generated-brutes-and-npc-types.md).

## RULE-NPC-013 — Unsteady Reaction

При срабатывании Unsteady Giant получает Prone. Когда Giant действительно падает Prone, остальные существа в его зоне (Zone) проверяют Атлетику (Athletics) против Опасности (Hazard) 3. Источник: Gamemaster’s Guide 1.1, гл. VII, с. 185; исключение самого Великана (Giant) подтверждено пользователем в [ADR-0185](../decisions/ADR-0185-generated-brutes-and-npc-types.md).

В K1 `UnsteadyReactionSpec` добавляет Prone к состоянию Giant и возвращает `ReactorZoneHazardRequest`. Этот запрос означает остальных существ в Zone реагирующего Giant. После внешнего spatial-выбора `ReactorZoneHazardResolutionRequest` исключает Giant, допускает пустую группу и исполняет общий Test/Hazard pipeline для каждой уникальной цели в переданном порядке. Если Giant уже Prone, Condition не накладывается повторно и Hazard не создаётся: результат явно получает исход `ALREADY_PRONE`. Staggered при падении не снимается. Условие Terrifying не срабатывает, поскольку Unsteady само по себе не создаёт Give Ground или Wound.

Нативный бой фиксирует новую Опасность (Hazard) при фактическом переходе в состояние Лежащий (Prone), включая падение от Порыва ветра (Wind Blast). Отдельно сохраняется список физических целей в той же зоне. При последующем исполнении исчезнувшее тело Билокации (Bilocation) исключается, оставшиеся цели используют собственную Атлетику (Athletics), включая обычную регистрацию ран (Wounds). После Восстановления (Recover) новое падение создаёт новую волну. Нативный владелец использует общий цикл Опасности (Hazard). [Исполнение](../../src/towr/domain/pc_unsteady_models.py), [проверки](../../tests/integration/test_native_monstrosity.py).

## RULE-NPC-014 — Monstrous Regeneration Reaction

Ghorgon и Troll Hag в конце своего хода могут выбрать восстановление одной Wound, получая Staggered, если этого Condition ещё нет. Wound от огня восстановить нельзя. Если их Reaction срабатывает, они не могут регенерировать на следующем ходу. Источник: GM Guide, страницы 153 и 183.

K1 разделяет две фазы. `MonstrousRegenerationReactionSpec` возвращает исход `REGENERATION_SUPPRESSED` и source-aware `SuppressRegenerationNextTurnRequest`, не меняя состояние немедленно. В конце следующего хода `MonstrousRegenerationEndTurnRequest` принимает этот сохранённый запрет, пропускает возможность регенерации и однократно возвращает его как `consumed_suppression`; decision provider при этом не вызывается. Запрет гасится в конце ближайшего следующего собственного хода даже при отсутствии Wounds, чтобы он не переносился на последующие ходы.

Без запрета ноль Wounds и отсутствие хотя бы одной неогненной Wound закрывают способность детерминированно. Иначе контроллер действующей Monstrosity (`DecisionOwner.ACTOR`) выбирает Regenerate/Skip. Regenerate лечит ровно 1 Wound и добавляет source-aware Staggered только при его отсутствии; уже Staggered Ghorgon или Troll Hag всё равно может лечиться без повторного Condition. Обе книги профилей используют одинаковую формулировку этой механики. Нативный владелец хранит фактические огненные и остальные раны по источникам, выбирает допустимую рану, погашает запрет в соответствующем следующем собственном ходу и исполняет общий reducer. Обычное лечение снимает сначала огненные раны, как подтверждено пользователем. [Решение](../decisions/ADR-0185-generated-brutes-and-npc-types.md#чудовищная-регенерация-monstrous-regeneration), [исполнение](../../src/towr/domain/pc_monster_regeneration_models.py).

## RULE-NPC-015 — Undead Monstrosity Reaction

Когда срабатывает Reaction немонтированного Bone Dragon, он получает Wound. Если на нём находится Liche или Tomb King, Bone Dragon может вместо Wound дать Ground или упасть Prone. Источник: GM Guide, страница 174.

В K1 `UndeadMonstrosityReactionSpec` без mounted-контекста детерминированно применяет общую профильную Wound policy. `UndeadMonstrosityReactionContext` явно называет допустимый тип всадника и сообщает актуальную доступность Give Ground. При наличии всадника resolver передаёт владельцу `MONSTROSITY` только доступные варианты: Wound доступна всегда, Give Ground исключается после уже выполненного в раунде Give Ground, при невозможном перемещении или Prone, а повторное падение Prone исключается. Give Ground создаёт обычный spatial follow-up, Prone меняет состояние непосредственно, Wound поддерживает дополнительные профильные Wounds. Terrifying реагирует только на фактические Give Ground или принятую Wound.

Указанная в той же Ability невосприимчивость Bone Dragon к психологическим эффектам и Conditions не является частью самой Reaction: входящий источник проходит общий source-level preflight в собственной фазе. Одна строка Condition для классификации по-прежнему недостаточна.

## RULE-NPC-016 — невосприимчивость к психологическим эффектам

Skeleton, Wight, Vampire, Liche, Tomb King и Bone Dragon невосприимчивы к психологическим эффектам и Conditions. Источник: GM Guide, страницы 168–174.

Психологическая природа принадлежит источнику эффекта, а не значению `Condition`: например, Broken может возникнуть от явно описанного воздействия на страх, но одно наличие Broken не доказывает психологический источник. В K1 источник маркируется `EffectClassification.PSYCHOLOGICAL`, а профиль передаёт `EffectImmunity` с Rule ID своей Ability. Неклассифицированный эффект не блокируется по догадке.

Общий `EffectApplicationRequest → EffectApplicationResult` сохраняет Rule ID заблокированного источника и сработавшей иммунности. На эту policy переведены replacement Condition, Condition-on-hit, Condition после принятой Wound и отложенный Condition после Give Ground. Путь Staggered проверяет иммунитет до repeated-Stagger policy. Fearsome/Terrifying должны создаваться с явной психологической классификацией; тогда undead-профиль не получает Broken, а исходные Damage, Wound или Give Ground сохраняются. Та же source-level policy блокирует явно психологический Hazard до Test и весь `Curse of Cowardly Flight` до forced Give Ground. Остальные non-Condition эффекты требуют отдельной явной интеграции.

## RULE-NPC-017 — Foul Stench

Когда Wyvern входит в Zone врага, этот враг должен освободить одну руку, чтобы закрыть нос, либо получить Distracted. Источник: GM Guide, страница 180. Способность также передаётся Orc Boss, находящемуся верхом на Wyvern.

Spatial orchestration определяет факт входа и создаёт отдельный `FoulStenchRequest` для каждого затронутого врага с актуальным снимком доступности рук. Если свободная рука уже есть, цель закрывает нос без решения и потери предмета. Если обе руки заняты и предмет можно отпустить, `DecisionOwner.TARGET` явно выбирает `DROP_HELD_HAND_ITEM` либо `SUFFER_DISTRACTED`. Если освободить руку невозможно, Distracted применяется автоматически.

Выбранный сброс создаёт `DropHeldHandItemRequest`: resolver не выбирает конкретную руку или предмет и не меняет ещё не существующее inventory state. Distracted проходит общий Condition reducer. Источник не классифицируется как психологический только из-за Condition; книга не задаёт отдельную продолжительность занятости руки после немедленного срабатывания, поэтому K1 не создаёт постоянное ограничение руки.

## RULE-NPC-018 — Soporific Breath

Forest Dragon без Staggered может действием выдохнуть облако в Zone на Medium Range. Все существа в этой Zone делают Endurance Test против Hazard (2), который при провале наносит обычную Wound по shortfall и накладывает Drained. Если при применении Drained уже присутствует, вместо повторного Drained цель получает Defenceless. Источник: GM Guide, страница 179. Находящийся верхом Wood Elf получает эту Ability через Dragon Rider.

`soporific_breath_hazard` нормализует точный книжный источник как общий `ZoneHazardRequest`. `SoporificBreathActionExecutionRequest` связывает его с Ability Improvise slot, актуальным `SpatialBattleState`, выбранной Zone на Medium Range и полным ordered `IdentifiedHazardTarget` snapshot. До RNG executor требует точную Ability/approach, активного не-Defenceless и не-Staggered действующего, explicit Endurance для каждой цели и точное совпадение target IDs со всеми placements Zone. Союзники и действующий включаются по фактическому нахождению в Zone; пустая Zone допустима. Общий Zone Hazard сохраняет порядок Wound → Drained и заменяет повторный Drained на Defenceless, а receipt появляется только после полного batch. Wood Elf-наездник использует тот же контракт, если Soporific Breath уже присутствует в его подтверждённом Ability snapshot; mount inheritance отдельно не вычисляется.

`RepeatedConditionReplacement` проверяется после Wound-фазы. Свежая цель получает Drained; уже Drained цель сохраняет Drained и получает Defenceless. Если Drained сначала появился из результата Wounds Table того же Hazard, последующее книжное наложение Drained тоже считается повторным и заменяется на Defenceless. Успешно сопротивляющаяся цель не получает ни Wound, ни Condition.

В нативном бою для книжных верховых и отделившихся драконов используется тот же общий Hazard с отдельными фактическими телами. Дыхание иссушения (Breath of Desiccation), GM1.1 VII174, требует Силу воли (Willpower) против Опасности (Hazard) 3. Оба дыхания расходуют действие, требуют объявленной зоны в пределах Medium и законного состояния дракона. Усыпляющее дыхание (Soporific Breath) использует отдельное происхождение краткого Истощения (Drained) и сохраняет эффекты после разрешения раны, включая Мученика (Martyr) и защиту Морра (Morr). Зловоние (Foul Stench), VII180, проходит фактический выбор рук и сброса предмета, с фокусом Отвлечения (Distracted) на теле Виверны. [Контракт](../decisions/ADR-0185-generated-brutes-and-npc-types.md#верховые-чудовища-mounted-monstrosities).

## RULE-NPC-019 — Troll Vomit

Обычный Troll может действием атаковать уже Staggered врага в Close Range потоком едкой рвоты. Цель делает Endurance Test против Hazard (3). Источник: GM Guide, страница 182.

`troll_vomit_hazard` создаёт одиночную `HazardExposureRequest` без дополнительного Condition. При недостатке успехов общий Hazard resolver наносит Wound по shortfall; при трёх и более успехах цель полностью избегает эффекта. `TrollVomitActionExecutionRequest` связывает эту экспозицию с зарезервированным Ability Improvise slot: требует Rule ID способности в actor snapshot и approach ID, активного не-Defenceless Troll, явный Endurance Test и вражескую Staggered-цель на Close Range. Executor проходит общие Test → Hazard → Wound reducers и добавляет receipt только после полного результата; Troll может использовать Vomit, даже если сам Staggered, поскольку книга запрещает это только Swamp Breath Troll Hag.

## RULE-NPC-020 — Troll Hag Swamp Breath

Troll Hag без Staggered может действием извергнуть едкий поток в Zone на Medium Range. Каждое существо в этой Zone делает Endurance Test против Hazard (3). Источник: GM Guide, страница 183.

`troll_hag_swamp_breath_hazard` создаёт общий `ZoneHazardRequest` без дополнительных Conditions. `SwampBreathActionExecutionRequest` связывает его с Ability Improvise slot, актуальным `SpatialBattleState`, выбранной Zone на Medium Range и полным ordered `IdentifiedHazardTarget` snapshot. До RNG executor требует наличие Ability/точный approach, активную не-Defenceless и не-Staggered Troll Hag, explicit Endurance для каждой цели и точное совпадение target IDs со всеми placements Zone. Союзники не фильтруются, а сама Troll Hag включается, если находится в выбранной Zone. Общий Zone Hazard независимо разрешает Test/Wound каждой цели на одном RNG; только после всего batch добавляется receipt. Пустая Zone допустима и завершает action без бросков.

## RULE-NPC-021 — Troll Stupidity

В начале боя Troll Distracted некой несущественной деталью окружения и получает –1d на все Tests. Если Distracted снято, оно не возвращается до окончания боя. Полученная Troll Wound снимает Condition автоматически; союзник также может снять его успешным Leadership Test. Общий способ снятия Distracted, например успешный Willpower Test, также подавляет возврат Stupidity. Источник: GM Guide, страница 182; общее Distracted — Player’s Guide, страница 123.

`TrollStupidityState` отдельно хранит source Rule ID и флаг `suppressed_until_battle_end`. `start_troll_stupidity` применяет начальный Distracted через общий Condition reducer, пока Ability не подавлена. `troll_stupidity_test_modifiers` возвращает ровно один `DiceModifier(-1)` для любого Test активного Troll; это специальная формулировка Stupidity, а не дополнительный второй штраф поверх неё.

Два автоматических пути получают строгие результаты предыдущей фазы: `ProfileWoundResult` должен содержать фактически нанесённую Wound, а `TrollStupidityLeadershipRequest` — уже выполненный Leadership Test. Успех снимает Distracted и подавляет Ability, провал не меняет состояние. `TrollStupidityConditionRemovedRequest` синхронизирует Ability после другого правила, которое уже сняло Condition, и сохраняет его Rule ID. Новый battle создаёт новое несдержанное состояние; текущий K1 не определяет границу боя самостоятельно.

## RULE-NPC-022 — Stone Troll

Stone Troll получает +1 Resilience относительно обычного Troll, то есть итоговый Resilience 6. Любое заклинание, затрагивающее Stone Troll, уменьшает свою Potency на 1; при effective Potency 0 оно не оказывает на эту цель никакого эффекта. Источник: GM Guide, страница 182. Та же механика Potency встречается у Talent Magic Resistance на странице 78 Player’s Guide.

`STONE_TROLL_RESILIENCE` фиксирует нормализованное профильное значение, а `stone_troll_spell_potency_modifier` создаёт `SpellPotencyModifier(-1)` с Rule ID Ability. Общий `resolve_spell_potency` применяется после вычисления книжной Potency Casting Test и до effect resolver конкретного заклинания. Полная загрузка NPC-профиля, Casting/Miscast и выбор целей остаются внешними слоями.

В multi-target случае K1 считает effective Potency отдельно против Stone Troll; другие цели сохраняют исходную Potency. Это локализованная временная трактовка `AMBIGUITY-002`, а не скрытое глобальное изменение результата Casting Test.

## RULE-NPC-023 — Troll Regeneration

В конце своего хода обычный Troll без Staggered может добровольно получить Staggered, чтобы вылечить 1 Wound. Wound, нанесённую огнём, регенерировать нельзя. Источник: GM Guide, страница 182.

`TrollRegenerationRequest` получает актуальное `ProfileInjuryState` и явный provenance-снимок `has_non_fire_wound`. При Staggered, нуле Wounds или отсутствии подходящей неогненной Wound resolver возвращает детерминированный unavailable-outcome и не обращается к decision provider. Если способность доступна, `DecisionOwner.ACTOR` — контроллер действующего Troll — явно выбирает `REGENERATE` либо `SKIP`; скрытого default нет.

При выборе Regenerate общий Condition reducer сначала фиксирует source-aware Staggered, затем профиль теряет ровно 1 Wound. Результат возвращает `ProfileStateChangeRequest`, чтобы внешний слой обновил диапазон характеристик Troll. Счётчик профильных Wounds пока не хранит источник каждой Wound, поэтому K1 не выбирает конкретную рану и доверяет orchestration только булев факт наличия допустимой неогненной Wound.

## RULE-NPC-024 — Mother Knows Best

Troll Hag является Level 2 Wizard. Пока у неё 0 Wounds, она получает +1d на Casting Tests. Раз за раунд она может Oppose Casting Test мага в Long Range с помощью Willpower; выпавшие на её проверке девятки добавляются в её собственный Miscast Pool. Источник: GM Guide, страница 183; общее правило магического противодействия и девяток — Player’s Guide, страницы 74 и 157.

`mother_knows_best_casting_modifier` возвращает обычный source-aware `DiceModifier(+1)`, только если актуальный `ProfileInjuryState` содержит 0 Wounds. Бонус подчиняется общему пределу пула и должен прикрепляться только к Casting Test. `TROLL_HAG_WIZARD_LEVEL` фиксирует книжный Level 2.

Противодействие использует общий NPC Wizard reducer из `RULE-MAGIC-003`. Request явно содержит актуальные дальность и факт использования в текущем раунде, а для объявленной доступной Reaction — завершённую Opposed-проверку с ожидаемыми Test IDs. Результат помечает round budget использованным даже при поражении или отсутствии девяток; Miscast follow-up создаётся только при ненулевом количестве девяток и затем применяется общим `RULE-MAGIC-004` reducer. Полный casting/round loop должен принять добровольное решение до броска и сохранить round budget вместе с новым `WizardMagicState`.

## Реализация injury policies в K1

- Minion получает один Wound и сразу становится defeated;
- Brute и Monstrosity считают Wounds до профильного лимита без Wounds Table;
- дополнительный куб Wounds Table преобразуется в `AdditionalProfileWound`;
- Champion использует ту же Wounds Table policy, что и персонаж игрока;
- изменение диапазона Wounds возвращается как `ProfileStateChangeRequest`, чтобы профильная Ability могла обновить характеристики без скрытой логики в общей policy;
- Monstrosity Wound/Reaction разрешается в `src/towr/rules/monstrosity_resolution.py` с правильным владельцем решения;
- прямое наложение Staggered без Damage, например вторичный эффект Blunderbuss, использует общую repeated-Staggered policy и не запускает Monstrosity Reaction;
- профильные атаки с обычным Damage и формулировкой `hits inflict Condition` используют `ConditionOnHitSpec`, не replacement impact;
- Terrifying у Dragon/Wyvern использует `ConditionOnGiveGroundOrWoundSpec`: Broken следует только после Give Ground или принятой Wound, но не после Near Miss;
- Monstrous Flight у Griffon/Dragon/Wyvern разрешается отдельным типизированным resolver и сохраняет различие между лимитом Reaction «в текущем ходу» и общим Give Ground «раз за раунд»;
- Unsteady у Giant применяет Prone и только при новом падении создаёт Hazard (3), который после внешнего spatial-выбора исполняется для остальных существ в Zone;
- Monstrous Regeneration у Ghorgon/Troll Hag создаёт source-aware запрет без немедленной мутации, а end-turn resolver однократно погашает его либо требует выбор Actor, лечит одну неогненную Wound и добавляет Staggered только при отсутствии;
- Undead Monstrosity у Bone Dragon различает обязательную Wound без всадника и внешний выбор Wound/Give Ground/Prone при Liche или Tomb King;
- психологическая иммунность undead-профилей блокирует явно классифицированные replacement/on-hit/outcome/after-Give-Ground Conditions, Hazards и оба последствия `Curse of Cowardly Flight`;
- Foul Stench после уже определённого входа в Zone сохраняет выбор цели между typed inventory follow-up и Distracted;
- Soporific Breath исполняется как Zone Ability Improvise composite, сохраняет Wound → Drained и явную замену повторного Drained на Defenceless;
- Troll Vomit и Troll Hag Swamp Breath исполняются разными single-target/Zone Ability Improvise composites поверх общего Hazard (3), без отдельной injury-логики;
- Troll Stupidity хранит battle-scoped suppression отдельно от Condition, выдаёт –1d на все Tests и принимает явные результаты Wound/Leadership/другого снятия;
- Stone Troll имеет нормализованный Resilience 6 и target-scoped –1 Potency preflight с полной блокировкой эффекта при нуле;
- обычная Troll Regeneration проверяет Staggered/наличие неогненной Wound, требует решения Actor и возвращает Staggered плюс профильное лечение;
- Mother Knows Best даёт Troll Hag обычный +1d к Casting при 0 Wounds и через общий NPC Wizard resolver учитывает Long Range, round budget и собственные Miscast dice от девяток Willpower opposition;
- правило отсутствия Staggered за неудачную Melee-атаку поддерживается явным исключением в `AttackRequest` и сохраняется в trace.

Проверки находятся в `tests/unit/test_k1_injury_resolution.py`, `tests/unit/test_k1_monstrosity_resolution.py`, `tests/unit/test_k1_monstrosity_reaction_resolution.py`, `tests/unit/test_k1_monstrous_regeneration_resolution.py`, `tests/unit/test_k1_mother_knows_best.py` и `tests/unit/test_k1_kernel.py`.

## Подготовка выбранной NPC-атаки

NpcAttackProfile хранит ID/source Rule ID, Skill, готовый InlineProfile, числовой DamageProfile, range_min/max, hands и только явно переданные ignores_armour/typed secondary_effects. Первый срез принимает обычные числовые Melee/Shooting profiles. Melee range_max — максимальная дальность (range_min=Close); Shooting range_min/max — Optimum. Полного NPC catalog и переноса свойств PC weapon по имени нет. Fixtures Brigand Axe/Warbow (3d/3, Damage 3) и Town Watch Polearm (3d/3, Damage 5, Max Short) сверены с GM стр. 97; Axe не получает PC armour bonus автоматически.

NpcAttackSelectionSnapshot связывает actor/id, tuple известных profiles и отдельный tuple фактически доступных сейчас attack IDs. Наличие профиля не означает доступность: выбранный ID должен присутствовать в обоих наборах. Caller отвечает за реальное оружие, готовность Reload и применимость situational Abilities; snapshot не выводит их из Typical Trappings. Наборы и IDs валидируются, автоматического fallback или выбора самого сильного оружия нет.

NpcAttackPreparationRequest задаёт snapshot/selected ID, attack/Test IDs, target ID/Range/Resilience, explicit any-enemy-Close/Staggered/GM-range facts и готовые situational DiceModifiers. prepare_npc_attack без RNG создаёт ровно один AttackRequest с точными profile dice/threshold/Damage/traits; defender_test=None здесь является входом для последующей Protection preparation, а не утверждением, что цель не может защищаться. Result хранит exact source, snapshot, target, selected_profile и trace; изменение source snapshot/target/profile с прежними IDs отклоняется.

Melee не достигает дальше своего Max. Shooting вне Optimum получает один -1d; внешний modifier с тем же NPC_OUTSIDE_OPTIMUM_RULE_ID запрещён, чтобы не применять его дважды. Любой враг в Close запрещает Shooting без Close в Optimum независимо от выбранной цели; фактически Close цель тоже проверяется. Для 2H за верхней границей Optimum требуется explicit GM approval, по той же ограниченной boundary, что у existing ranged preparation; оно не отменяет Close restriction. 1H имеет Max Long. Extreme/Aim, Throwing, Brawn/non-damage profiles и Monstrosity multi-attack в этом API отклоняются или не представлены; универсальной интерпретации их профилей не добавлено. Доступность/line of sight/equipment/modifiers внешние, расход slot/reload не выполняется при чистой подготовке.

prepare_npc_attack_protection принимает NPC preparation result и ProtectionPreparationRequest. До единственного вызова prepare_protection проверяет полное равенство incoming Attack, выбранного Skill и target ID. NpcProtectedAttackPreparationResult сохраняет оба результата и объединённую trace, attack является view готовой защиты. Подмена Damage/контекста при том же Attack ID не допускается. Caller передаёт result.attack существующему resolve_attack или kernel и хранит preparation рядом с execution trace; новой Attack execution обёртки нет.

Реализация: domain/npc_attack_preparation_models.py, rules/npc_attack_preparation.py. 13 тестов test_k1_npc_attack_preparation.py покрывают book fixtures, availability и выбор, Max/Optimum/Close/GM guards, явные traits/modifiers, immutable source/result/trace, pair guards до Protection и opposed/unopposed hit/miss одним resolve_attack с точным расходом RNG. Полный набор после среза: 1485 tests OK. Исходный пункт Attack/Protection реализован в указанной узкой границе; критерий сквозного kernel/Wound completion после обеих preparations подтверждён test_k1_npc_attack_kernel_cycle.py (3 теста / 44 сочетания).

Непосредственно сверены BOOK-GM-GUIDE 1.1, Allies and Antagonists / Understanding NPC Profiles, стр. 93; Brigands & Footpads (Brigand, Town Watch), стр. 97; BOOK-PLAYER-GUIDE 1.4, Equipment / Melee Weapons, стр. 92–93; Ranged Weapons, стр. 94; Throwing Weapons, стр. 96; Rules / Range, стр. 114; Attack Tests, стр. 118.

tests/integration/test_k1_npc_attack_kernel_cycle.py: 3 теста / 44 сочетания Brigand Axe/Warbow, opposed/unopposed hit/miss, Player/Champion pending Wound → exact completion, Minion defeat и Brute до/на wound limit, Player Near Miss после настоящего броска. Проверены один Attack и требуемые Test/Wound броски, returned target state, сохранение обеих preparation traces, эффект Drained только после принятия Wound, отсутствие эффекта/суточной регистрации при Near Miss и сохранение Staggered. Replay отклоняется с returned consumption history либо на уже завершённом kernel result; защита от отката caller-owned snapshots не заявлена. Production API и правила не менялись. Источники integration: BOOK-GM-GUIDE 1.1, Allies and Antagonists / Types of NPC, стр. 91–92; Understanding NPC Profiles, стр. 93; Brigands & Footpads, стр. 97; BOOK-PLAYER-GUIDE 1.4, Rules / Near Miss, стр. 112; Attack Tests, стр. 118; Failed/Successful Attacks, стр. 119; Wounds & Conditions, стр. 121; Wounds Table / Stomach blow (6), стр. 190.

## Состав участников M2

Реализован первый контракт состава M2: domain/npc_roster_models.py содержит NpcDefinition, NpcProtectionProfile, NpcParticipantState/Snapshot и NpcRoster. Frozen определения отделены от actor-scoped injury/availability/current Resilience/equipment state; переиспользуется CombatSide. Проверяются actor/definition IDs, одинаковые определения с одним ID, injury policy/лимит и доступные атаки. Проекции дают NpcAttackSelectionSnapshot, ProtectionTestOption и CombatTurnParticipant без RNG. 10 unit + 3 integration tests проверяют четыре экземпляра Brigand на двух сторонах, выбранную цель Axe/Warbow × opposed/unopposed, returned kernel injury, независимость соседей и отказ подмены Protection. Первый срез допускает Minion/Brute/Champion; Player/Monstrosity отклоняются. Полный каталог, автоматическая awareness/equipment/effective modifiers, action eligibility, result consumer и battle aggregate не добавлены. Источники: BOOK-GM-GUIDE 1.1, Allies and Antagonists / Types of NPC, стр. 91–92; Understanding NPC Profiles, стр. 93; Brigands & Footpads, стр. 97; BOOK-PLAYER-GUIDE 1.4, Rules / Combat, стр. 112; The Battlefield, стр. 114; Attack Tests, стр. 118. Структура roster — архитектурный контракт, не новое игровое правило. Базовая и текущая Resilience разделены, бонус щита/брони не выводится автоматически. Protection options содержат базовые Tests; выбор Skill и все актуальные модификаторы внешние. Полный source сохраняется в definition/snapshot. [ADR-0008](../decisions/ADR-0008-npc-roster-boundary.md).

## Исполнение одной Minion Attack в составе M2

Реализовано исполнение одной подготовленной Attack Minion по Minion через существующий execute_attack_action: npc_roster_attack_models.py и npc_roster_attack_execution.py. Source-bound request связывает roster/history, оба preparation results и полный AttackActionExecutionRequest. Preflight проверяет actor/side, доступность, Resilience, injury, Protection/equipment и отсутствие неподдержанных эффектов; turn/slot guards existing executor срабатывают до RNG. Единственный kernel/receipt возвращает новый roster: target injury перенесён, Close miss добавляет Staggered атакующему без эскалации. Result хранит полный executed_request, preparation/execution trace и разделяет handled AttackerStaggerRequest и pending follow-ups; Give Ground и ProfileStateChange остаются явными. Consumer требует exact предыдущий snapshot/history и дополняет consumed execution IDs; повтор с returned state отклоняется. 13 unit tests (включая 48 сочетаний Axe/Warbow × opposed/unopposed × miss/Staggered/Wound × исходный Staggered actor/target) и 2 integration tests последовательных ходов. Проверены единственный RNG/receipt, явные modifiers, повторный Staggered/Prone/Give Ground, stale inputs, replay при неизменном injury, чужой actor/slot/result, defeated участник и независимость соседей. Полный набор: 1516 tests OK. Источники: BOOK-PLAYER-GUIDE 1.4, Rules / Combat, стр. 112; Combat Actions, стр. 116; Attack Tests, стр. 118; Failed/Successful Attacks и Giving Ground, стр. 119; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91; Understanding NPC Profiles, стр. 93; Brigands & Footpads, стр. 97. Остальные NPC policies поддержаны низкоуровневым kernel, но исключены из этого roster executor. Исходы defeat не выбираются автоматически; pending ProfileStateChange сохраняется. [Контракт](../decisions/ADR-0008-npc-roster-boundary.md#уточнение-одно-исполнение-minion-attack).

## Контроллер выбора Attack и цели M2

Добавлен первый контроллер M2: domain/npc_attack_selection_models.py и engine/npc_attack_controller.py. Immutable кандидаты задают Attack/target/context и порядок предпочтения; select_npc_attack без RNG выбирает первый допустимый вариант через прежние preparations. Результат хранит source roster/round, типизированные причины отказа/пропуска, выбранный кандидат и готовый NpcRosterAttackExecutionRequest. Global guards проверяют pending queue, active actor, Minion/defeated, reserved/executed slot и consumed ID. Malformed provenance не маскируется под неподходящий вариант. require_current_npc_attack_selection требует exact текущие roster/history, round и pending queue перед передачей в прежний executor. Непустые follow-ups блокируют выбор и сохраняются; нового исполнения/receipt, RNG, AI scoring и battle loop нет. 13 unit + 3 integration tests, включая 8 сочетаний Axe/Warbow × opposed/unopposed × hit/miss с несколькими целями, один kernel/receipt, returned history и настоящий pending Give Ground. Полный набор: 1532 tests OK; прежние изменения рабочего дерева сохранены. Источники ограничений: BOOK-GM-GUIDE 1.1, Allies and Antagonists / Understanding NPC Profiles, стр. 93; BOOK-PLAYER-GUIDE 1.4, Equipment / Ranged Weapons, стр. 94; Rules / Combat, стр. 112; Range, стр. 114; Attack Tests/Failed/Successful Attacks, стр. 118–119. Порядок предпочтения и блокировка на pending queue — контракт контроллера, не новые игровые правила. Дальность и Protection по-прежнему проверяют существующие preparation contracts. [ADR-0009](../decisions/ADR-0009-npc-attack-selection-policy.md).

Координатор одного раунда проверяет Minion policy всех участников и останавливается перед действием defeated actor. Новый Wound возвращает pending ProfileStateChange с применённым injury, но незакрытым активным ходом: форма поражения остаётся внешним решением. Автоматического удаления NPC из roster/round и фиктивного хода нет. [ADR-0010](../decisions/ADR-0010-single-minion-round.md). Источник: BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91; BOOK-PLAYER-GUIDE 1.4, Rules / Combat, стр. 112.

Defeated Minion теперь можно явно исключить из оставшихся ходов текущего раунда через exclude_defeated_npc/apply_npc_round_exclusion. Он остаётся в roster, а completed turns не дополняются. Pending ProfileStateChange/Give Ground блокируют переход до внешней обработки; исключение не определяет форму поражения NPC. Источник: BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91; BOOK-PLAYER-GUIDE 1.4, Rules / Combat, стр. 112; Combat Actions, стр. 116. [ADR-0010](../decisions/ADR-0010-single-minion-round.md#исключение-defeated-minion-из-текущего-раунда).

Подтверждение формы поражения Minion реализовано отдельным typed consumer: полный Attack result связывает анонимный ProfileStateChange с actor/target и текущими roster/history/round. Решение атакующего с GM approval снимает только matching pending item и регистрирует execution ID однократно. Сам Wound и receipt уже применены. Выбор не выполняется автоматически, equipment/spatial последствия не моделируются. [ADR-0010](../decisions/ADR-0010-single-minion-round.md#подтверждение-формы-поражения-minion). Источник: BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91.

Уточнение реализации RULE-NPC-002, 2026-09-28: secondary Minion defeat из Blunderbuss batch получает отдельное source-bound подтверждение формы поражения по target ID и полному primary Attack source. Равные ProfileStateChange не смешиваются; GM approval и все три dispositions прежние. Источник: BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91. [ADR-0012](../decisions/ADR-0012-npc-nearby-stagger.md#подтверждение-secondary-minion-defeat).

Уточнение реализации RULE-NPC-007/008/010: отдельный Blunderbuss executor M2 проверяет Inline Shooting и Protection по roster; canonical weapon pipeline выбирается явно только для supplied Dam 4/Short/2H профиля с nearby trait. По имени weapon свойства не добавляются. Источник: BOOK-GM-GUIDE 1.1, Allies and Antagonists / Understanding NPC Profiles, стр. 93; BOOK-PLAYER-GUIDE 1.4, Equipment / Ranged Weapons, стр. 94–95. [ADR-0012](../decisions/ADR-0012-npc-nearby-stagger.md#профильная-primary-blunderbuss-attack-m2).

Primary Minion defeat после профильной Blunderbuss Attack теперь подтверждается после secondary completion по полным источникам и решению атакующего с GM approval (RULE-NPC-002). Wound уже применена; consumer только регистрирует disposition и погашает primary pending. Secondary решения и weapon/reload сохраняются, повтор запрещён по Attack ID. Порядок здесь — техническая граница, не правило книги. Источники: BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions, стр. 91; BOOK-PLAYER-GUIDE 1.4, Equipment / Ranged Weapons / Blunderbuss, стр. 95. [Контракт](../decisions/ADR-0012-npc-nearby-stagger.md#подтверждение-primary-defeat-после-secondary-completion).

Blunderbuss доступен M2 controller/round journal через явный typed candidate и actor/profile/weapon binding. Поддержанный NPC профиль проверяется до RNG; один existing weapon executor сохраняет receipt/reload, и разряженное оружие передаётся следующему выбору. Остановка на последствиях и выбор GM сохраняются. Ordinary secondary guard не снят. Источники: BOOK-PLAYER-GUIDE 1.4, Equipment / Ranged Weapons / Blunderbuss, стр. 95; Rules / Combat, стр. 112; BOOK-GM-GUIDE 1.1, Allies and Antagonists / Understanding NPC Profiles, стр. 93. [Контракт](../decisions/ADR-0012-npc-nearby-stagger.md#blunderbuss-в-выборе-и-журнале-раунда-m2).

## Реализованный Melee Minion-сценарий M6

[ADR-0021](../decisions/ADR-0021-melee-minion-scenario.md) задаёт реализованные отдельный вход и runner для неподвижного Close боя, с динамическим обычным outnumbering и SUFFER_WOUND. Прямо сверены BOOK-GM-GUIDE 1.1, Allies and Antagonists / Minions (91), Understanding NPC Profiles (93), Brigands & Footpads (97). Fixture Footpad (RULE-PROFILE-TALABEC-005): Dagger Close 3d/3 Dam2 1H, Athletics 3d/3, RES3; Lurker действует вне боя. Brigand Craven Opportunist не реализован этим контрактом и не может быть потерян при проекции numeric профиля. [Probe](../examples/m6/README.md) исполняет existing K1/M2; production-вход, provider/runner/result M6 реализованы; ограничения numeric профилей и facts сохранены.

M8 bound Minion defeat, 2026-10-26 ([ADR-0037](../decisions/ADR-0037-magic-scenario-runner.md#bound-minion-defeat-acknowledgementexclusion)): supplied attacker/GM decision подтверждает killed/knocked out/disarmed and surrendered и закрывает exact ProfileStateChange. Ещё ожидающий defeated исключается из ходов; уже завершивший ход не исключается/не завершается повторно. Оба owners, magic/daily/Wounds/spatial сохраняются, без нового действия/RNG. Disposition остаётся в result/source, не переписывает inventory/Character death. Источники: GM1.1 Allies and Antagonists / Minions, стр. 91; PG1.4 Rules / Combat, стр. 112.


### Нативные источники врождённых способностей

`brute_wounds` соединяет Stupidity, Stone Troll, River Troll/Foul Stench, Vomit, Fearsome (GM1.1 VII182), Quickening Storm / Raking Claws (VII148), Undead Warlord / Sundering Blow (VII169) с реальными боями. Независимый `support` соединяет четыре вида автоматической Help, Noble Service, Cooler Heads, защитные и психологические способности (VII96,98,104,107–109,113,121–122,156,158,168). Правила сохраняют их собственные источники и действительные цели. Решения по тактике, ограничениям и текущим контрактам описаны в [ADR-0185](../decisions/ADR-0185-generated-brutes-and-npc-types.md#врождённые-способности-брутов-и-поддержка-npc).


Поддержка вступления (Supporting Action/Detachment, GM1.1 VII100,113) и Сигнал стражника (Whistleblower, VII97) используют владельцев фактических реакций, Recover и очереди. [Контракт и решения](../decisions/ADR-0185-generated-brutes-and-npc-types.md#поддержка-вступления-подкрепления-и-команды). Полные источники Troll/Dragon Ogre/Wight Guard — `book_brute_sources.py`, проверяются тем же допуском прибывающих существ. Stone Troll при игнорировании Armour теряет надбавку каменной шкуры (GM1.1 VII93,182).
