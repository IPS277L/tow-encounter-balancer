from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import Enum
from typing import TYPE_CHECKING

from towr.domain.attack_models import AttackRequest
from towr.domain.distraction_models import DISTRACT_SKILLS, SNAKE_CHARMER_RULE_ID, SnakeCharmerProtection
from towr.domain.test_models import Skill, TestRequest

if TYPE_CHECKING:
    from towr.domain.npc_roster_models import NpcDefinition
    from towr.domain.pc_npc_potion_models import PcNpcPotionRecoverProof
    from towr.domain.potion_models import ConsumableItem


PROTECTION_PREPARATION_RULE_ID = "RULE-NPC-008:protection-preparation"
PROTECTION_ELIGIBILITY_RULE_ID = "RULE-COMBAT-005:protection-eligibility"
CLOSE_RANGED_MELEE_RULE_ID = "RULE-EQUIPMENT-004:close-ranged-melee-opposition"
ATTACK_SKILLS = (Skill.MELEE, Skill.BRAWN, Skill.SHOOTING, Skill.THROWING)
PROTECTION_SKILLS = (Skill.ATHLETICS, Skill.DEFENCE, Skill.MELEE, Skill.STEALTH, Skill.ENDURANCE)
NOW_YOU_SEE_ME_RULE_ID = 'RULE-PROFILE-PEOPLES-002:now-you-see-me'


@dataclass(frozen=True, slots=True)
class HalflingStealthProtectionPermission:
    """The complete book source granting one defender Stealth opposition."""

    defender_id: str
    definition: NpcDefinition
    enhancement: PcNpcPotionRecoverProof | None = field(default=None,kw_only=True)
    enhancement_stock: tuple[ConsumableItem,...] = field(default=(),kw_only=True)

    def __post_init__(self) -> None:
        from towr.domain.npc_roster_models import NpcDefinition
        from towr.domain.pc_npc_catalog import validate_pc_book_npc_definition
        if type(self.defender_id) is not str or not self.defender_id.strip():
            raise TypeError('Stealth permission requires an exact defender ID')
        if type(self.definition) is not NpcDefinition:
            raise TypeError('Stealth permission requires a complete NPC definition')
        validate_pc_book_npc_definition(self.definition)
        from towr.domain.npc_support_models import npc_support_source
        if (not getattr(npc_support_source(self.definition),'now_you_see_me',False)
                or not any(row.skill is Skill.STEALTH for row in self.definition.protection)):
            raise ValueError('Now You See Me requires the confirmed Halfling Thief ability')

        if self.enhancement is not None:
            from towr.domain.pc_npc_potion_models import PcNpcPotionRecoverProof
            from towr.domain.potion_models import ConsumableKind,ConsumableItem
            proof=self.enhancement
            if type(proof) is not PcNpcPotionRecoverProof or proof.actor_id!=self.defender_id:
                raise ValueError('Stealth enhancement requires actual owner potion Recover')
            if (type(self.enhancement_stock) is not tuple or any(type(row) is not ConsumableItem for row in self.enhancement_stock)
                    or self.definition.generated_components is not None and self.enhancement_stock!=self.definition.generated_components.consumables):
                raise ValueError('Stealth enhancement changed the confirmed potion supply')
            for row in self.enhancement_stock:replace(row)
            item=proof.item
            source=next((row for row in self.enhancement_stock if row.id==item.id),None)
            if (source is None or item.kind is not ConsumableKind.ENHANCEMENT or item.characteristic!='agility'
                    or source.kind is not item.kind or source.characteristic!=item.characteristic or item.quantity>source.quantity
                    or proof.selection.item_id!=item.id or proof.selection.wound_sequence is not None
                    or proof.result.source_request!=proof.request):
                raise ValueError('Stealth enhancement requires actual supplied Agility potion')
            replace(proof.request);replace(proof.result)
        elif self.enhancement_stock:
            raise ValueError('Stealth enhancement stock requires the actual paid receipt')

    @property
    def profile(self):
        base=next(row.test_profile for row in self.definition.protection if row.skill is Skill.STEALTH)
        if self.enhancement is None:return base
        return replace(base,dice=base.dice+1,pool_cap=None if base.pool_cap is None else base.pool_cap+2)


def halfling_stealth_permission(state,actor,definition):
    """Bind the actual own paid potion, or ordinary printed/confirmed profile."""
    from towr.domain.pc_npc_potion_models import npc_potion_bonus,PcNpcPotionRecoverProof
    from towr.domain.pc_npc_source_registry import pc_npc_creature_source
    from towr.domain.pc_elemental_weather_models import moon_boundary_reached,EnvironmentMoment
    from towr.domain.potion_models import ConsumableKind
    if not npc_potion_bonus(state,actor,'agility'):
        return HalflingStealthProtectionPermission(actor,definition)
    proof=next(row for row in reversed(state.history) if type(row) is PcNpcPotionRecoverProof and row.actor_id==actor
        and row.item.kind is ConsumableKind.ENHANCEMENT and row.item.characteristic=='agility'
        and not moon_boundary_reached(state,row.request.round_state.round_number,EnvironmentMoment.SUNSET))
    source=pc_npc_creature_source(state,actor)
    return HalflingStealthProtectionPermission(actor,definition,enhancement=proof,enhancement_stock=source.consumables)


class UnopposedReason(str, Enum):
    UNAWARE = "unaware"
    DEFENCELESS = "defenceless"
    BURIED = "buried"
    HAIL_ARROW = "hail_arrow"
    SWARM_EXTERMINATION = 'swarm_extermination'
    GULLET = 'gullet'


@dataclass(frozen=True, slots=True)
class ProtectionTestOption:
    """An explicitly supplied, already modified Test for one defender and Skill."""

    defender_id: str
    skill: Skill
    test: TestRequest

    def __post_init__(self) -> None:
        _non_empty(self.defender_id, "defender_id")
        if not isinstance(self.skill, Skill):
            raise TypeError("protection skill must be a Skill")
        if self.skill not in (*PROTECTION_SKILLS, *DISTRACT_SKILLS):
            raise ValueError("unsupported Protection Skill")
        if not isinstance(self.test, TestRequest):
            raise TypeError("protection test must be a TestRequest")


@dataclass(frozen=True, slots=True)
class ProtectionPreparationRequest:
    id: str
    defender_id: str
    attack: AttackRequest
    attack_skill: Skill
    defender_is_aware: bool
    defender_is_defenceless: bool
    defender_wields_weapon: bool
    defender_holds_shield: bool
    selected_skill: Skill | None
    options: tuple[ProtectionTestOption, ...]
    rule_id: str = PROTECTION_PREPARATION_RULE_ID
    halfling_stealth_permission: HalflingStealthProtectionPermission | None = field(default=None, kw_only=True)
    snake_charmer: SnakeCharmerProtection | None = field(default=None, kw_only=True)
    buried: bool = field(default=False, kw_only=True)
    unopposed_rule_id: str | None = field(default=None, kw_only=True)
    vehicle_ram: str | None = field(default=None,kw_only=True)

    def __post_init__(self) -> None:
        _non_empty(self.id, "protection preparation id")
        _non_empty(self.defender_id, "defender_id")
        if not isinstance(self.attack, AttackRequest):
            raise TypeError("attack must be an AttackRequest")
        if not isinstance(self.attack_skill, Skill):
            raise TypeError("attack_skill must be a Skill")
        if self.vehicle_ram is not None and (type(self.vehicle_ram) is not str or not self.vehicle_ram.strip() or self.attack_skill is not Skill.DEXTERITY):
            raise ValueError('Ram protection requires actual vehicle Dexterity Attack')
        if self.attack_skill not in ATTACK_SKILLS and not (self.attack_skill is Skill.DEXTERITY and self.vehicle_ram is not None):
            raise ValueError("unsupported incoming attack skill")
        for value in (self.defender_is_aware, self.defender_is_defenceless,
                      self.defender_wields_weapon, self.defender_holds_shield,self.buried):
            if not isinstance(value, bool):
                raise TypeError("protection facts must be explicit booleans")
        if self.selected_skill is not None and not isinstance(self.selected_skill, Skill):
            raise TypeError("selected_skill must be a Skill or None")
        options = tuple(self.options)
        if not all(isinstance(option, ProtectionTestOption) for option in options):
            raise TypeError("options must contain ProtectionTestOption values")
        if any(option.defender_id != self.defender_id for option in options):
            raise ValueError("protection option belongs to another defender")
        if len({option.skill for option in options}) != len(options):
            raise ValueError("protection options must have unique skills")
        if len({option.test.id for option in options}) != len(options):
            raise ValueError("protection options must have unique Test IDs")
        if any(option.test.id == self.attack.attacker_test.id for option in options):
            raise ValueError("protection Test ID must differ from attacker Test ID")
        if self.rule_id != PROTECTION_PREPARATION_RULE_ID:
            raise ValueError("unknown protection preparation rule")
        special = self.snake_charmer
        if special is not None:
            if type(special) is not SnakeCharmerProtection:
                raise TypeError('Snake Charmer Protection retains its exact permission')
            replace(special)
            if (special.opportunity.actor_id != self.defender_id
                    or special.opportunity.skill is not self.selected_skill):
                raise ValueError('Snake Charmer Protection changed its actual actor or Skill')
        if any(option.skill not in PROTECTION_SKILLS
                and (special is None or option.skill is not special.opportunity.skill) for option in options):
            raise ValueError('additional Protection Skill requires the actual Snake Charmer source')
        object.__setattr__(self, "options", options)
        _expected_protection(self)


@dataclass(frozen=True, slots=True)
class ProtectionPreparationResult:
    request_id: str
    rule_id: str
    source_request: ProtectionPreparationRequest
    defender_id: str
    attack: AttackRequest
    eligible_skills: tuple[Skill, ...]
    unopposed_reasons: tuple[UnopposedReason, ...]
    applied_rule_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.source_request, ProtectionPreparationRequest):
            raise TypeError("source_request must be a ProtectionPreparationRequest")
        if not isinstance(self.attack, AttackRequest):
            raise TypeError("prepared attack must be an AttackRequest")
        source = self.source_request
        expected = _expected_protection(source)
        if (self.request_id != source.id or self.rule_id != source.rule_id
                or self.defender_id != source.defender_id
                or (self.attack, tuple(self.eligible_skills), tuple(self.unopposed_reasons),
                    tuple(self.applied_rule_ids)) != expected):
            raise ValueError("protection result has stale source, selection or trace")
        object.__setattr__(self, "eligible_skills", expected[1])
        object.__setattr__(self, "unopposed_reasons", expected[2])
        object.__setattr__(self, "applied_rule_ids", expected[3])


def _expected_protection(request: ProtectionPreparationRequest) -> tuple[
    AttackRequest, tuple[Skill, ...], tuple[UnopposedReason, ...], tuple[str, ...],
]:
    if request.unopposed_rule_id is not None:
        from towr.domain.gullet_models import GULLET_INTERNAL_RULE_ID
        if request.unopposed_rule_id==GULLET_INTERNAL_RULE_ID:
            if (request.attack.defender_test is not None or request.selected_skill is not None
                    or request.options or request.snake_charmer is not None or request.halfling_stealth_permission is not None):
                raise ValueError('Gullet internal attack requires its exact unopposed Test')
            return request.attack,(),(UnopposedReason.GULLET,),(
                request.rule_id,PROTECTION_ELIGIBILITY_RULE_ID,GULLET_INTERNAL_RULE_ID)
        from towr.domain.swarm_models import SWARM_EXTERMINATION_RULE_ID, SwarmExterminationImpactSpec
        if request.unopposed_rule_id == SWARM_EXTERMINATION_RULE_ID:
            if (type(request.attack.impact_spec) is not SwarmExterminationImpactSpec
                    or request.attack.impact_spec.target_id != request.defender_id
                    or request.attack.defender_test is not None or request.selected_skill is not None
                    or request.options or request.snake_charmer is not None or request.halfling_stealth_permission is not None):
                raise ValueError('Swarm Extermination requires the exact unopposed Test')
            return request.attack,(),(UnopposedReason.SWARM_EXTERMINATION,),(
                request.rule_id,PROTECTION_ELIGIBILITY_RULE_ID,SWARM_EXTERMINATION_RULE_ID)
        from towr.domain.pc_hail_arrow_models import HAIL_ARROW_RULE_ID, is_hail_impact
        if (request.unopposed_rule_id != HAIL_ARROW_RULE_ID or request.attack_skill is not Skill.SHOOTING
                or not is_hail_impact(request.attack.impact_spec) or request.attack.defender_test is not None
                or request.selected_skill is not None or request.options or request.snake_charmer is not None
                or request.halfling_stealth_permission is not None):
            raise ValueError('Hail of Doom requires its exact unopposed Shooting source')
        return request.attack, (), (UnopposedReason.HAIL_ARROW,), (
            request.rule_id, PROTECTION_ELIGIBILITY_RULE_ID, HAIL_ARROW_RULE_ID)
    permission = request.halfling_stealth_permission
    if permission is not None:
        if type(permission) is not HalflingStealthProtectionPermission:
            raise TypeError('Stealth permission must retain its exact source type')
        replace(permission)
        if permission.defender_id != request.defender_id:
            raise ValueError('Stealth permission belongs to another defender')
    reasons = (
        *((UnopposedReason.UNAWARE,) if not request.defender_is_aware else ()),
        *((UnopposedReason.DEFENCELESS,) if request.defender_is_defenceless else ()),
        *((UnopposedReason.BURIED,) if request.buried else ()),
    )
    rules = (request.rule_id, PROTECTION_ELIGIBILITY_RULE_ID)
    if reasons:
        if request.selected_skill is not None:
            raise ValueError("an unopposed target cannot select opposition")
        return replace(request.attack, defender_test=None), (), reasons, rules

    # Close combat describes the incoming Skill, not a restriction to Close Range:
    # e.g. a spear can make a Melee attack at Short Range.
    ranged = request.attack_skill in (Skill.SHOOTING, Skill.THROWING)
    eligible = [Skill.ATHLETICS]
    if request.attack_skill is Skill.BRAWN:
        eligible.append(Skill.ENDURANCE)
    elif request.defender_holds_shield or (not ranged and request.defender_wields_weapon):
        eligible.append(Skill.DEFENCE)
    if ranged and request.attack.is_close_range:
        eligible.append(Skill.MELEE)
    if permission is not None:
        eligible.append(Skill.STEALTH)
    if request.snake_charmer is not None:
        special_skill = request.snake_charmer.opportunity.skill
        if special_skill not in eligible:
            eligible.append(special_skill)
        rules = (*rules, SNAKE_CHARMER_RULE_ID)
    if request.selected_skill not in eligible:
        raise ValueError("selected protection skill is not eligible in this context")
    option = next((item for item in request.options if item.skill is request.selected_skill), None)
    if option is None:
        raise ValueError("selected protection skill requires a supplied Test")
    if request.selected_skill is Skill.MELEE:
        rules = (*rules, CLOSE_RANGED_MELEE_RULE_ID)
    if request.selected_skill is Skill.STEALTH:
        from towr.domain.test_models import InlineProfile
        profile = option.test.profile
        if type(profile) is not InlineProfile:
            raise TypeError('Halfling Stealth requires its printed InlineProfile')
        replace(profile)
        if profile != permission.profile:
            raise ValueError('Stealth Test changed its canonical numeric source')
        rules = (*rules, NOW_YOU_SEE_ME_RULE_ID)
    return replace(request.attack, defender_test=option.test), tuple(eligible), (), rules


def _non_empty(value: str, name: str) -> None:
    if not isinstance(value, str):
        raise TypeError(f"{name} must be a string")
    if not value.strip():
        raise ValueError(f"{name} must not be empty")
