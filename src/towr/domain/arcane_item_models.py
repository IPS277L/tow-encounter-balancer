"""Wizard-owned Arcane Items and finite declared uses (GM1.1 VI87–88)."""
from dataclasses import dataclass, replace

from towr.domain.pc_bilocation_models import BilocationBody


def _identifier(value):
    if type(value) is not str or not value.strip() or value != value.strip():
        raise ValueError('Arcane Item requires an exact nonempty source or Test ID')


@dataclass(frozen=True, slots=True)
class WyrdstoneUse:
    test_id: str
    successes: int = 2

    def __post_init__(self):
        _identifier(self.test_id)
        if type(self.successes) is not int or self.successes < 1:
            raise ValueError('Wyrdstone portion requires positive declared free successes')


@dataclass(frozen=True, slots=True)
class CrystalBallStudy:
    round_number: int
    attack_id: str
    body: BilocationBody | None = None

    def __post_init__(self):
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Crystal Ball study requires a positive actual round')
        _identifier(self.attack_id)
        if self.body is not None and type(self.body) is not BilocationBody:
            raise TypeError('Crystal Ball study requires its exact physical body')


@dataclass(frozen=True, slots=True)
class ArcaneItems:
    book_of_ashur: str | None = None
    book_literacy_confirmed: bool = False
    crystal_ball: bool = False
    crystal_ball_studies: tuple[CrystalBallStudy, ...] = ()
    dispel_scrolls: tuple[str, ...] = ()
    staff_of_power: str | None = None
    wyrdstone: tuple[WyrdstoneUse, ...] = ()

    def __post_init__(self):
        for value in (self.book_of_ashur, self.staff_of_power):
            if value is not None:
                _identifier(value)
        if type(self.book_literacy_confirmed) is not bool or type(self.crystal_ball) is not bool:
            raise TypeError('Arcane Item access and Literacy require exact bool facts')
        if self.book_of_ashur is None and self.book_literacy_confirmed:
            raise ValueError('Book of Ashur Literacy requires the actual book')
        if self.book_of_ashur is not None and self.book_of_ashur == self.staff_of_power:
            raise ValueError('Book of Ashur and Staff of Power require distinct physical items')
        if type(self.crystal_ball_studies) is not tuple or any(type(row) is not CrystalBallStudy for row in self.crystal_ball_studies):
            raise TypeError('Crystal Ball studies retain their immutable typed declarations')
        if self.crystal_ball_studies and not self.crystal_ball:
            raise ValueError('Crystal Ball study requires confirmed possession and access')
        if len({row.round_number for row in self.crystal_ball_studies}) != len(self.crystal_ball_studies):
            raise ValueError('Crystal Ball allows only one declared study per identity per round')
        for row in self.crystal_ball_studies:
            replace(row)
        if type(self.dispel_scrolls) is not tuple:
            raise TypeError('Dispel Scrolls require an immutable supply of exact Test IDs')
        for identifier in self.dispel_scrolls:
            _identifier(identifier)
        if len(set(self.dispel_scrolls)) != len(self.dispel_scrolls):
            raise ValueError('one actual Test cannot use multiple Dispel Scrolls')
        if type(self.wyrdstone) is not tuple or any(type(row) is not WyrdstoneUse for row in self.wyrdstone):
            raise TypeError('Wyrdstone requires immutable declared portions')
        for row in self.wyrdstone:
            replace(row)
        if len({row.test_id for row in self.wyrdstone}) != len(self.wyrdstone):
            raise ValueError('one actual Casting Test cannot repeat a Wyrdstone portion')

    @property
    def test_ids(self):
        return (*self.dispel_scrolls, *(row.test_id for row in self.wyrdstone),
            *(row.attack_id for row in self.crystal_ball_studies))


def validate_arcane_inventory(wizard, tools, weapons):
    """Bind named arcane implements to real source units, not virtual equipment."""
    if wizard is None:
        return
    source = wizard.arcane_items
    if source.book_of_ashur is not None:
        from towr.domain.tool_inventory_models import ToolKind
        book = next((row for row in tools if row.id == source.book_of_ashur), None)
        if book is None or book.kind is not ToolKind.GRIMOIRE:
            raise ValueError('Book of Ashur requires its actual one-handed Grimoire tool')
        if wizard.grimoire is not None and wizard.grimoire.tool_source_id == book.id:
            raise ValueError('Book of Ashur must have an identity distinct from an ordinary grimoire')
    if source.staff_of_power is not None:
        from towr.domain.weapon_catalog import WeaponKind
        staff = next((row for row in weapons if getattr(row,'source_item_id',row.id) == source.staff_of_power), None)
        if (staff is None or staff.kind is not WeaponKind.STAFF
                or getattr(getattr(staff,'source',staff),'quantity',1) != 1):
            raise ValueError('Staff of Power requires its actual Staff weapon source')


def validate_arcane_scenario(scenario):
    """The study declaration must name a real turn and its actual body source."""
    owners = tuple((member.actor_id, member.wizard) for member in scenario.party)
    owners += tuple((row.state.actor_id,getattr(row.definition.generated_components,'wizard',None))
        for row in scenario.npc_sources)
    if scenario.battlefield is not None:
        owners += tuple((None,getattr(row.npc,'wizard',None)) for row in scenario.battlefield.daemon_rifts)
        context = scenario.battlefield.faith_context
        if context is not None:
            owners += tuple((None,getattr(row.npc,'wizard',None))
                for offer in context.miracle_offers for row in offer.reinforcements)
    bodies = frozenset(row.caster_id for row in scenario.battlefield.bilocations) if scenario.battlefield is not None else frozenset()
    for actor, wizard in owners:
        if wizard is None:
            continue
        for row in wizard.arcane_items.crystal_ball_studies:
            if row.round_number > scenario.max_rounds or row.body is not None and actor not in bodies:
                raise ValueError('Crystal Ball study requires its actual round and declared Bilocation body')
