"""Semantic GM initial spell facts, independent of a particular candidate battle."""
from dataclasses import dataclass, field, replace

from towr.domain.pc_bound_object_source import PcBoundWeaponSeed

from towr.domain.pc_ongoing_spell_models import (
    OAKEN_SHIELD, PcInitialOngoingSpell, oaken_potency_modifiers,
)


@dataclass(frozen=True, slots=True)
class PcInitialSpellSeed:
    instance_id: str
    spell: str
    caster_id: str
    potency: int
    recipient_ids: tuple[str, ...]
    gm_confirmation_id: str
    accessible_actor_ids: tuple[str, ...]
    bound_object: PcBoundWeaponSeed | None = field(default=None,kw_only=True)

    def __post_init__(self):
        for identifier in (self.instance_id, self.caster_id, self.gm_confirmation_id):
            if type(identifier) is not str or not identifier.strip():
                raise TypeError('initial spell facts require actual nonempty identifiers')
        if type(self.spell) is not str or self.spell != 'oaken_shield':
            raise ValueError('this native effect bank currently executes Oaken Shield only')
        if type(self.potency) is not int or self.potency < 1:
            raise ValueError('initial spell Potency must be a positive integer')
        for identifiers in (self.recipient_ids, self.accessible_actor_ids):
            if (type(identifiers) is not tuple
                    or any(type(value) is not str or not value.strip() for value in identifiers)
                    or len(set(identifiers)) != len(identifiers)):
                raise TypeError('initial spell actor facts require distinct ordered identifiers')
        if self.caster_id not in self.recipient_ids or len(self.recipient_ids) > self.potency + 1:
            raise ValueError('Oaken Shield affects its caster and at most Potency allies')
        if self.bound_object is not None:
            if type(self.bound_object) is not PcBoundWeaponSeed:
                raise TypeError('initial bound spell requires its exact GM physical weapon seed')
            replace(self.bound_object)

    def bind(self, scenario) -> PcInitialOngoingSpell:
        """Rebuild canonical cast/preflight/effects for this actual roster and battle.

        The scenario owner authenticates knowledge, sides and the GM access list
        when admitting the resulting row. No past Casting Test is fabricated.
        """
        replace(self)
        from towr.domain.magic_models import (
            SpellCastRequest, SpellTargetPreflightRequest, SpellTargetKind, IdentifiedSpellTarget,
        )
        from towr.domain.ongoing_spell_models import OngoingSpellInstance
        from towr.rules.spell_target_preflight import resolve_spell_target_preflight
        from towr.rules.spell_cast_execution import resolve_spell_cast_targets

        source = SpellCastRequest(self.instance_id + ':cast', self.caster_id,
            OAKEN_SHIELD.rule_id, OAKEN_SHIELD.lore_id, OAKEN_SHIELD.casting_value,
            self.potency, 'RULE-MAGIC-004:cast-or-wait')
        preflight = SpellTargetPreflightRequest(self.instance_id + ':preflight', source,
            OAKEN_SHIELD, self.caster_id, SpellTargetKind.SELF, True,
            tuple(IdentifiedSpellTarget(actor, oaken_potency_modifiers(scenario, actor))
                for actor in self.recipient_ids))
        execution = resolve_spell_cast_targets(resolve_spell_target_preflight(preflight).execution_request)
        permission=None if self.bound_object is None else self.bound_object.bind(scenario,self.instance_id)
        return PcInitialOngoingSpell(
            OngoingSpellInstance(self.instance_id, scenario.id, preflight, execution,
                bound_object=None if permission is None else permission.object_source.reference),
            self.gm_confirmation_id, self.accessible_actor_ids,bound_object=self.bound_object)

    @classmethod
    def from_initial(cls, row: PcInitialOngoingSpell):
        if type(row) is not PcInitialOngoingSpell:
            raise TypeError('initial spell seed requires its complete canonical source')
        replace(row)
        return cls(row.instance.id, 'oaken_shield', row.instance.caster_id,
            row.instance.preflight.source.base_potency,
            tuple(target.target_id for target in row.instance.preflight.affected_targets),
            row.gm_confirmation_id, row.accessible_actor_ids,bound_object=row.bound_object)
