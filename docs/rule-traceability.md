# Трассировка правил

Сначала найдите код правила или название способности. Новую связь с реализацией и тестами запишите в тематическом файле. Текущие границы поддержки указаны в [матрицах покрытия](implementation-coverage.md).

```sh
rg -n 'RULE-PROFILE-TALABEC-009|Detachment' docs/trace-*.md
```

## Темы

| Область | Что искать |
|---|---|
| [NPC и способности (Abilities)](trace-npc.md) | `RULE-NPC`, `RULE-PROFILE`, [поддержка и смена облика (Changeling)](trace-npc.md#поддержка-и-смена-облика-changeling), спутники, транспорт, кража |
| [Общая таблица](trace-core.md) | Проверки (Tests), бой, раны (Wounds), магия (Magic), в том числе `RULE-SPELL-005` |
| [Подготовка атаки](trace-visibility.md) | Скрытность (Stealth), прицеливание (Aim), связка с травмами |
| [Помощь (Help) и Восстановление (Recover)](trace-help.md) | `RULE-TEST-005`, `RULE-COMBAT-004`, снятие состояний (Conditions) |
| [Снаряжение (Equipment)](trace-equipment.md) | `RULE-EQUIPMENT`, оружие (Weapons), броня (Armour), `RULE-MAGIC-ITEM` |
| [Таланты (Talents)](trace-talents.md) | `RULE-TALENT`, получение, применение и взаимодействия |
| [Вера (Faith)](trace-faith.md) | `RULE-FAITH`, молитвы (Prayers), чудеса (Miracles), защита Морра |
| [Колдовство (Casting)](trace-magic.md) | `RULE-MAGIC`, `RULE-MISCAST-TABLE`, `RULE-SPELL-001`, Рассеивание (Dispelling) |
| [Заклинания (Spells)](trace-spells.md) | `RULE-SPELL-002..005`, боевые и начальные эффекты |

## История по этапам

Эти записи сохраняют прежние решения и результаты проверок. Действующие контракты см. в [документации проекта](README.md).

- [M2, Приспешники (Minions)](trace-minions.md)
- [M3–M7, симуляция и подбор противников](trace-simulation.md)
- [M8, магические сценарии](trace-magic-scenarios.md) и [раны (Wounds) с Осечками (Miscasts)](trace-magic-injuries.md)
- [M9–M20, группа персонажей](trace-party.md)
- [M21–M51, книжные профили NPC](trace-profiles.md)
- [M52–M70, атаки и смена оружия](trace-ranged.md)

## Смешанный Minion-раунд M2

[Контракт и проверки раунда M2](trace-minions.md#смешанный-minion-раунд-m2)
