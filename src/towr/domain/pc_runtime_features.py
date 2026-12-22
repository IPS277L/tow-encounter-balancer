"""Conservative mechanisms of one completely admitted encounter.

These internal facts select applicable calculations, never grant a rule or
override source admission. The public/reference path always checks everything.
"""
from dataclasses import dataclass
from enum import Enum

from towr.domain.armour_models import ShieldKind
from towr.domain.condition_models import Condition
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import Skill
from towr.domain.weapon_catalog import WeaponKind, weapon_profile


class PcMechanism(str, Enum):
    MAGIC = 'magic'
    MUSIC = 'music'
    MEDICAL = 'medical'
    OATHS = 'oaths'
    MOUNTS = 'mounts'
    NETS = 'nets'
    BRIARROOT = 'briarroot'
    AREA = 'area'
    AIM = 'aim'
    MAGIC_WEAPONS = 'magic_weapons'


@dataclass(frozen=True, slots=True)
class PcRuntimeFeatures:
    enabled: frozenset[PcMechanism]

    def __post_init__(self):
        if type(self.enabled) is not frozenset or any(type(row) is not PcMechanism for row in self.enabled):
            raise TypeError('runtime mechanisms require exact compiled identities')

    @classmethod
    def from_initial(cls, template):
        """Compile after full admission, including allies and carried items."""
        from towr.domain.pc_melee_result_models import PcMeleeState
        if type(template) is not PcMeleeState:
            raise TypeError('runtime features require the exact admitted initial state')
        if (template.history or template.pending or template.pending_wound is not None
                or template.round_state.round_number != 1 or template.round_state.active_turn is not None
                or template.round_state.completed_turn_entity_ids or template.round_state.excluded_turn_entity_ids):
            raise ValueError('runtime features belong to a fresh initial encounter')
        source = template.source
        context=None if source.battlefield is None else source.battlefield.faith_context
        if (source.battlefield is not None and (source.battlefield.daemon_rifts or source.battlefield.whistleblower_calls)
                or context is not None and any(offer.reinforcements for offer in context.miracle_offers)):
            # A later paid arrival can bring its own independent mechanisms.
            # Retain conservative checks; this does not add future actors or
            # admit their sources, prices, abilities or actions in advance.
            return cls(frozenset(PcMechanism))
        enabled = set()
        bodies = (*template.party, *(row.state for row in template.enemies),
            *(row.snapshot.state for row in template.companions))
        kinds = tuple(item.kind for body in bodies if body.weapon_inventory is not None
            for item in body.weapon_inventory.items)
        descriptions = (*source.party,
            *(row.definition.generated_components for row in source.npc_sources
                if row.definition.generated_components is not None))
        talents = (*tuple(talent for member in source.party for talent in member.talents),
            *tuple(talent for npc in source.npc_sources for talent in npc.definition.talents))

        if (any(member.magic is not None for member in template.party)
                or template.npc_magic or source.ongoing_spells
                or any(getattr(row.definition.support,"spellcasting",None) is not None for row in source.npc_sources)
                or any(row.enchanted_items.hail_arrows for row in descriptions)
                or source.battlefield is not None and (source.battlefield.fire_zones
                    or source.battlefield.weather_hazards or source.battlefield.water_needs
                    or source.battlefield.initial_burning_actors
                    or any(row.initially_burning for row in source.battlefield.combustible_objects)
                    or source.battlefield.miscast_hazard)):
            enabled.add(PcMechanism.MAGIC)
        if any(talent.id is TalentId.BATTLEFIELD_MUSICIAN for talent in talents):
            enabled.add(PcMechanism.MUSIC)
        if (any(member.pc.medical is not None for member in source.party)
                or any(getattr(description, 'medical', None) is not None for description in descriptions)):
            enabled.add(PcMechanism.MEDICAL)
        if template.oaths:
            enabled.add(PcMechanism.OATHS)
        if template.mounts or template.companions:
            enabled.add(PcMechanism.MOUNTS)
        if template.weighted_nets:
            enabled.add(PcMechanism.NETS)
        if any(getattr(description, 'armour', None) is not None
                and description.armour.shield is ShieldKind.BRIARROOT for description in descriptions):
            enabled.add(PcMechanism.BRIARROOT)
        if (any(weapon_profile(kind).skill in (Skill.SHOOTING, Skill.THROWING) for kind in kinds)
                or any(profile.skill in (Skill.SHOOTING, Skill.THROWING)
                    for row in source.npc_sources for profile in row.definition.attacks)):
            enabled.add(PcMechanism.AIM)
        if any(weapon_profile(kind).magical for kind in kinds):
            enabled.add(PcMechanism.MAGIC_WEAPONS)
        # Miscasts can start a fire independently of Oil/Blast/Dragon Bow.
        # Initial/printed effects and all carried sources remain in the union.
        from towr.domain.monstrosity_models import MonstrosityReactionKind
        from towr.domain.pc_my_will_be_done_models import actor_is_tomb_king
        king = any(actor_is_tomb_king(template,actor) for actor in (*source.pc_activation_order,*source.npc_activation_order))
        if (king or source.battlefield is not None and (source.battlefield.vampire_sunlight or source.battlefield.vampire_weaknesses)
                or any(attack.gullet_impact or attack.giant_throw_impact for row in source.npc_sources for attack in row.definition.attacks)
                or PcMechanism.MAGIC in enabled
                or source.battlefield is not None and (source.battlefield.monster_breaths or source.battlefield.combat_vehicles)
                or any(row.definition.brute_wounds is not None and row.definition.brute_wounds.vomit
                    for row in source.npc_sources)
                or any(row.definition.monstrosity is not None
                    and row.definition.monstrosity.reaction is MonstrosityReactionKind.UNSTEADY
                    for row in source.npc_sources)
                or any(kind in (WeaponKind.OIL_FLASK, WeaponKind.BLASTING_CHARGE, WeaponKind.DRAGON_BOW)
                    for kind in kinds)
                or any(body.injury.conditions.has(Condition.ABLAZE) for body in bodies)
                or any(profile.hazard_impact is not None
                    or getattr(profile.condition_impact, 'condition', None) is Condition.ABLAZE
                    or any(getattr(effect, 'condition', None) is Condition.ABLAZE
                        for effect in profile.secondary_effects)
                    for row in source.npc_sources for profile in row.definition.attacks)):
            enabled.add(PcMechanism.AREA)
        return cls(frozenset(enabled))

    def active(self, mechanism: PcMechanism) -> bool:
        if type(mechanism) is not PcMechanism:
            raise TypeError('runtime mechanism queries require an exact identity')
        return mechanism in self.enabled


def pc_mechanism_active(state, mechanism: PcMechanism) -> bool:
    """Only an exact owner-issued runtime frame may prune a mechanism.

    Ordinary preparation/forecast wrappers conservatively retain all checks.
    An attribute with the same name is never proof of runtime ownership.
    """
    if type(mechanism) is not PcMechanism:
        raise TypeError('runtime mechanism queries require an exact identity')
    # Reference queries do not import or initialise the separate runtime owner.
    if type(state).__module__ != 'towr.domain._pc_runtime_frame':
        return True
    from towr.domain._pc_runtime_frame import _PcRuntimeFrame
    if type(state) is not _PcRuntimeFrame:
        return True
    state._owner.require_frame(state)
    features = state._runtime_features
    if type(features) is not PcRuntimeFeatures:
        raise TypeError('runtime frame lost its exact compiled mechanisms')
    return features.active(mechanism)
