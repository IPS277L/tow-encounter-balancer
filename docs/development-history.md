# История разработки

Текущая [точка продолжения](project-status.md) имеет приоритет над прежними планами и отметками «следующий шаг». Архив сохраняет исходные результаты, включая неудачные попытки. Ищите конкретную тему через `rg -n 'идентификатор' docs/history-*.md docs/decisions-*.md`.

## Результаты по областям

- [NPC, способности (Abilities), интеграция CI и разбор ошибок](history-npc.md)
- [Магические предметы (Magic Items)](history-items.md) и [Магия (Magic)](history-magic.md)
- [Приёмка талантов (Talents), вера (Faith) и фамильяр (Familiar)](history-talents.md), [первые этапы талантов](history-talents-early.md)
- [Оружие, броня и инвентарь](history-equipment.md)
- [Производительность и архитектура исполнения](history-runtime.md)
- [Генератор, балансировка и интерфейс](history-generator.md)
- [Этапы M8–M70](history-roadmap-m70.md), [предшествующий план](roadmap-history.md), [ранний статус](project-status-history.md) и [архив](archive/README.md)

## Решения и допущения

В таблице приведены основные ADR и приложения с ранее согласованными деталями. Новые решения дополняют соответствующее правило или ADR. Исторический индекс не заменяет проверку по книге и действующему контракту.

| Тема | Решения | Прежний индекс |
|---|---|---|
| Типы NPC и способности (Abilities) | [ADR-0185](decisions/ADR-0185-generated-brutes-and-npc-types.md) | [NPC](decisions-npc.md) |
| Магические предметы (Magic Items) | [ADR-0180](decisions/ADR-0180-talismans.md) — [ADR-0184](decisions/ADR-0184-final-enchanted-items.md) | [Предметы](decisions-items.md) |
| Магия (Magic) | [ADR-0145](decisions/ADR-0145-instant-formal-spells.md) и следующие решения по заклинаниям | [Магия](decisions-magic.md) |
| Таланты (Talents), вера (Faith) и зависимости | [ADR-0141](decisions/ADR-0141-all-talents-and-shared-acquisition.md), поиск по номеру C | [Таланты](decisions-talents.md) |
| Снаряжение и генерация | [ADR-0113](decisions/ADR-0113-dynamic-npc-generation-and-adaptive-search.md), [ADR-0140](decisions/ADR-0140-all-weapons-and-shared-inventory.md) | [Генерация](decisions-generator.md) |
| Боевые решения и допущения | [Подробности](open-questions-details.md) | [M12–M70](decisions-combat.md), [ранние вопросы](open-questions-history.md) |
