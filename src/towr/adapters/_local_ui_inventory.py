"""UI metadata derived from the authoritative domain talent catalog."""
from towr.domain.talent_catalog import TALENT_DEFINITIONS


_TALENT_TRANSLATIONS = dict(zip(
    (entry.id.value for entry in TALENT_DEFINITIONS),
    ('Ускоренное восстановление', 'Акробат', 'Братья по оружию', 'Пробой брони',
     'Таранный удар', 'Снова в седле', 'Боевой музыкант', 'Благословения Леди',
     'Тщательное прицеливание', 'Рассекающий удар', 'Боевой хирург', 'Глубокое построение',
     'Оборонительная стойка', 'Рассеиватель', 'Исключительный слух', 'Вера', 'Фамильяр',
     'Притворное бегство', 'Сражаться как один', 'Устрашающий', 'Золотой голос',
     'Обет Грааля', 'Крепкий', 'Ненависть', 'Держать строй', 'Связанный честью',
     'Пристальное изучение', 'Перехватчик', 'Железный желудок', 'Зоркий',
     'Молниеносные рефлексы', 'Длиннобородый', 'Удачливый', 'Сопротивление магии',
     'Могучий удар', 'Обитатель ночи', 'Эрудит', 'Обет поиска', 'Быстрое переодевание',
     'Быстрый бросок', 'Быстрая перезарядка', 'Сопротивление порче', 'Стойкий',
     'Ответный выпад', 'Тайная родословная', 'Малый рост', 'Заклинатель змей',
     'Видящий духов', 'Стоять и стрелять', 'Держаться в стороне', 'Провокатор',
     'Жажда знаний', 'Прикосновение Ветров', 'Несокрушимый', 'Доблесть веков',
     'Авангард', 'Поручиться за них', 'Дикая атака', 'Маг'), strict=True))


def _talent_metadata():
    from towr.domain.talent_actor_models import PC_EXECUTABLE_TALENTS,NPC_EXECUTABLE_TALENTS,GENERATED_TALENT_POOL
    result = {}
    for entry in TALENT_DEFINITIONS:
        requirements = entry.requirements
        result[entry.id.value] = dict(name=entry.name,
            label=_TALENT_TRANSLATIONS[entry.id.value] + ' (' + entry.name + ')',
            page=entry.page, xp=entry.xp_cost, maximum=entry.maximum_purchases,
            progression=entry.progression.value,
            selection=entry.selection.value if entry.selection is not None else None,
            creation_only=entry.creation_only,
            pc_executable=entry.id in PC_EXECUTABLE_TALENTS,
            generated_executable=entry.id in NPC_EXECUTABLE_TALENTS,
            generated_order=(GENERATED_TALENT_POOL.index(entry.id)
                if entry.id in GENERATED_TALENT_POOL else None),
            characteristics={name: getattr(requirements, name) for name in
                ('weapon_skill', 'ballistic_skill', 'strength', 'toughness',
                 'initiative', 'agility', 'reason', 'fellowship') if getattr(requirements, name)},
            origins=[value.value for value in requirements.origins],
            excluded_origins=[value.value for value in requirements.excluded_origins],
            lores=[value.value for value in requirements.lores],
            talents=[value.value for value in requirements.talents],
            equipment=[value.value for value in requirements.equipment],
            status=requirements.minimum_status.value if requirements.minimum_status is not None else None)
    return result
