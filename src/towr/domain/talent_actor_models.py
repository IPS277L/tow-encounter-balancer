"""Bind common acquisition facts to the real initial PC/NPC source.

The derived prerequisite view never reads temporary battle Conditions. Optional
facts may supply additional characteristics, but cannot overwrite a printed
base characteristic already present in the actor definition.
"""
from dataclasses import replace
from towr.domain.test_models import Skill

from towr.domain.talent_catalog import TalentId, TalentOrigin
from towr.domain.talent_models import (
    AcquiredTalent, TalentLoreFact, TalentOwnerFacts, has_talent, talent_purchases, validate_acquired_talents,
)


# These sets describe connected owners, not a catalog of permitted statblocks.
# Expand only with real execution, source and once-only consumers.
PC_EXECUTABLE_TALENTS = frozenset((TalentId.LUCKY, TalentId.WIZARD,TalentId.MAGIC_RESISTANCE,TalentId.FAITH,TalentId.FAMILIAR,
    TalentId.FEIGNED_FLIGHT,TalentId.FIGHT_AS_ONE,TalentId.FRIGHTENING,
    TalentId.GOLDEN_VOICE,TalentId.QUESTING_VOW,TalentId.GRAIL_VOW,
    TalentId.HATRED,TalentId.HOLD_THE_LINE,TalentId.INTENSE_SCRUTINY,TalentId.SNAKE_CHARMER,TalentId.TAUNTER,
    TalentId.INTERCEPTOR,TalentId.IRON_GUT,TalentId.KEEN_EYED,
    TalentId.RESOLUTE,TalentId.UNBREAKABLE,TalentId.VALOUR_OF_AGES,TalentId.LONGBEARD,TalentId.VOUCH_FOR_THEM,
    TalentId.SECRET_BLOODLINE,TalentId.QUICK_CHANGE,TalentId.POLYMATH,TalentId.THIRST_FOR_KNOWLEDGE,
    TalentId.ACCELERATED_RECOVERY,TalentId.RESISTANCE_TO_CORRUPTION,
    TalentId.SPITESEER,TalentId.TOUCHED_BY_THE_WINDS,
    TalentId.QUICK_THROW,TalentId.RIPOSTE,TalentId.STAND_AND_SHOOT,TalentId.LIGHTNING_REFLEXES,TalentId.SHORT_SIZE,TalentId.NIGHT_DWELLER,TalentId.VANGUARD,TalentId.STEER_CLEAR,
    TalentId.DEFENSIVE_STANCE, TalentId.WILD_ATTACK,TalentId.MIGHTY_BLOW,TalentId.HARDY,
    TalentId.RAPID_RELOAD,TalentId.ARMOUR_BANE,TalentId.ALLIES_IN_ARMS,TalentId.BASH_ATTACK,TalentId.ACROBATIC,
    TalentId.BACK_IN_THE_SADDLE,TalentId.BATTLEFIELD_MUSICIAN,
    TalentId.HONOUR_BOUND,TalentId.BLESSINGS_OF_THE_LADY,TalentId.CAREFUL_AIM,TalentId.CLEAVING_BLOW,TalentId.COMBAT_SURGEON,TalentId.DEEP_FORMATION,TalentId.DISPELLER,TalentId.EXCEPTIONAL_HEARING))
NPC_EXECUTABLE_TALENTS = frozenset((TalentId.LUCKY,TalentId.WIZARD,TalentId.MAGIC_RESISTANCE,TalentId.FAITH,TalentId.FAMILIAR,
    TalentId.FEIGNED_FLIGHT,TalentId.FIGHT_AS_ONE,TalentId.FRIGHTENING,
    TalentId.GOLDEN_VOICE,TalentId.QUESTING_VOW,TalentId.GRAIL_VOW,
    TalentId.HATRED,TalentId.HOLD_THE_LINE,TalentId.INTENSE_SCRUTINY,TalentId.SNAKE_CHARMER,TalentId.TAUNTER,
    TalentId.INTERCEPTOR,TalentId.IRON_GUT,TalentId.KEEN_EYED,
    TalentId.RESOLUTE,TalentId.UNBREAKABLE,TalentId.VALOUR_OF_AGES,TalentId.LONGBEARD,TalentId.VOUCH_FOR_THEM,
    TalentId.SECRET_BLOODLINE,TalentId.QUICK_CHANGE,TalentId.POLYMATH,TalentId.THIRST_FOR_KNOWLEDGE,
    TalentId.ACCELERATED_RECOVERY,TalentId.RESISTANCE_TO_CORRUPTION,
    TalentId.SPITESEER,TalentId.TOUCHED_BY_THE_WINDS,
    TalentId.QUICK_THROW,TalentId.RIPOSTE,TalentId.STAND_AND_SHOOT,TalentId.LIGHTNING_REFLEXES,TalentId.SHORT_SIZE,TalentId.NIGHT_DWELLER,TalentId.VANGUARD,TalentId.STEER_CLEAR,
    TalentId.DEFENSIVE_STANCE, TalentId.WILD_ATTACK,TalentId.MIGHTY_BLOW,TalentId.HARDY,TalentId.RAPID_RELOAD,TalentId.ARMOUR_BANE,TalentId.ALLIES_IN_ARMS,TalentId.BASH_ATTACK,TalentId.ACROBATIC,
    TalentId.BACK_IN_THE_SADDLE,TalentId.BATTLEFIELD_MUSICIAN,
    TalentId.HONOUR_BOUND,TalentId.BLESSINGS_OF_THE_LADY,TalentId.CAREFUL_AIM,TalentId.CLEAVING_BLOW,TalentId.COMBAT_SURGEON,TalentId.DEEP_FORMATION,TalentId.DISPELLER,TalentId.EXCEPTIONAL_HEARING))
GENERATED_TALENT_POOL = tuple(talent for talent in (
    TalentId.MAGIC_RESISTANCE,TalentId.DEFENSIVE_STANCE,TalentId.WILD_ATTACK,
    TalentId.MIGHTY_BLOW,TalentId.HARDY,TalentId.RAPID_RELOAD,TalentId.ARMOUR_BANE,TalentId.ALLIES_IN_ARMS,TalentId.BASH_ATTACK,TalentId.ACROBATIC,
    TalentId.INTERCEPTOR,TalentId.IRON_GUT,TalentId.KEEN_EYED,TalentId.HOLD_THE_LINE,TalentId.BACK_IN_THE_SADDLE,TalentId.BATTLEFIELD_MUSICIAN,TalentId.CAREFUL_AIM,TalentId.CLEAVING_BLOW,TalentId.COMBAT_SURGEON,TalentId.DEEP_FORMATION,TalentId.DISPELLER,TalentId.EXCEPTIONAL_HEARING,
    TalentId.FEIGNED_FLIGHT,TalentId.FIGHT_AS_ONE,TalentId.FRIGHTENING,
    TalentId.RESOLUTE,TalentId.UNBREAKABLE,TalentId.VALOUR_OF_AGES,
    TalentId.QUICK_THROW,TalentId.RIPOSTE,TalentId.STAND_AND_SHOOT,
    TalentId.LIGHTNING_REFLEXES,TalentId.SHORT_SIZE,TalentId.NIGHT_DWELLER) if talent in NPC_EXECUTABLE_TALENTS)


def talent_facts_for_actor(facts: TalentOwnerFacts | None, *, weapon_skill: int,
        strength: int, toughness: int, agility: int, ballistic_skill: int | None = None,
        initiative: int | None = None, reason: int | None = None,
        fellowship: int | None = None, medical=None) -> TalentOwnerFacts:
    if facts is None:
        facts = TalentOwnerFacts()
    if type(facts) is not TalentOwnerFacts:
        raise TypeError('Talent acquisition requires its exact initial actor facts')
    replace(facts)
    updates = {}
    if medical is not None:
        from towr.domain.medical_preparation_models import MedicalPreparationFacts
        if type(medical) is not MedicalPreparationFacts:
            raise TypeError('medical knowledge requires its actual initial preparation source')
        replace(medical)
        anatomy=next((lore for lore in facts.lores if lore.id=='anatomy'),None)
        if anatomy is not None and (anatomy.magic or not medical.anatomy_lore):
            raise ValueError('actual medical knowledge contradicts the initial Anatomy Lore facts')
        if medical.anatomy_lore and anatomy is None:
            updates['lores']=(*facts.lores,TalentLoreFact('anatomy'))
    for name, actual in (('weapon_skill', weapon_skill), ('strength', strength),
            ('toughness', toughness), ('agility', agility), ('ballistic_skill', ballistic_skill),
            ('initiative', initiative), ('reason', reason), ('fellowship', fellowship)):
        if actual is None:
            continue
        supplied = getattr(facts, name)
        if supplied is not None and supplied != actual:
            raise ValueError('Talent prerequisite facts differ from the initial ' + name)
        updates[name] = actual
    return replace(facts, **updates)


def wizard_talent_facts(supplied: TalentOwnerFacts | None, wizard) -> TalentOwnerFacts | None:
    if wizard is not None:
        supplied = TalentOwnerFacts() if supplied is None else supplied
        if type(supplied) is not TalentOwnerFacts:
            raise TypeError('Wizard acquisition needs its actual typed owner facts')
        origin = TalentOrigin(wizard.origin)
        allowed = ((TalentOrigin.HUMAN,TalentOrigin.EMPIRE_HUMAN,TalentOrigin.BRETONNIAN_HUMAN)
            if origin is TalentOrigin.HUMAN else (origin,))
        if supplied.origin is not None and supplied.origin not in allowed:
            raise ValueError('Wizard and Talent acquisition disagree on actual Origin')
        lores = list(supplied.lores)
        for lore_id in wizard.lores:
            known = next((lore for lore in lores if lore.id == lore_id),None)
            if known is not None and not known.magic:
                raise ValueError('Wizard Magic Lore cannot be classified as ordinary knowledge')
            if known is None:
                lores.append(TalentLoreFact(lore_id,True))
        supplied = replace(supplied,origin=origin if supplied.origin is None else supplied.origin,
            lores=tuple(lores))
    return supplied


def _grooming_kit_facts(facts, tools):
    from towr.domain.tool_inventory_models import ToolKind
    from towr.domain.talent_catalog import TalentEquipmentRequirement
    if not any(tool.kind is ToolKind.GROOMING_KIT for tool in tools):
        return facts
    actual = facts or TalentOwnerFacts()
    kit = TalentEquipmentRequirement.GROOMING_KIT
    return replace(actual,equipment=(*actual.equipment,kit)) if kit not in actual.equipment else actual


def pc_talent_owner_facts(member) -> TalentOwnerFacts:
    """Resolve acquisition facts from the actual character, without backfilling it."""
    ranged = member.pc.ranged
    wizard = member.wizard
    supplied = _grooming_kit_facts(wizard_talent_facts(member.talent_facts, wizard),member.pc.tools)
    return talent_facts_for_actor(supplied,
        weapon_skill=member.pc.weapon_skill, strength=member.pc.strength,
        toughness=member.pc.toughness, agility=member.pc.agility,
        ballistic_skill=member.pc.ballistic_skill if ranged is None else ranged.ballistic_skill,
        initiative=member.pc.initiative,
        reason=member.pc.reason, fellowship=member.pc.fellowship,medical=member.pc.medical)


def validate_pc_talent_source(member) -> None:
    """Validate descriptive acquisitions/current facts, independently of effects."""
    wizard=member.wizard
    facts=pc_talent_owner_facts(member)
    from towr.domain.golden_voice_models import validate_golden_voice_source
    validate_golden_voice_source(member.talents,facts,member.voice)
    from towr.domain.scrutiny_models import validate_scrutiny_source
    validate_scrutiny_source(member.talents,facts,member.scrutiny)
    if member.perception is not None:
        from towr.domain.perception_models import validate_perception_source
        validate_perception_source(member.talents,facts,member.perception)
        if any(row.test_required for row in member.perception.opportunities):member.pc.awareness_profile
    if member.scrutiny is not None:
        for opportunity in member.scrutiny.opportunities:
            member.pc.awareness_profile if opportunity.skill is Skill.AWARENESS else member.pc.charm_profile
    if has_talent(member.talents,TalentId.HOLD_THE_LINE):member.pc.leadership_profile
    from towr.domain.familiar_battle_source_models import validate_familiar_battle_source
    validate_familiar_battle_source(member.talents,facts,member.familiar)
    from towr.domain.pc_familiar_models import validate_initial_familiar_tools
    validate_initial_familiar_tools(member.familiar,member.pc.tools)
    if wizard is not None and wizard.arcane_items.crystal_ball:
        member.pc.awareness_profile
    if wizard is not None and (wizard.arcane_items.book_of_ashur is not None or wizard.arcane_items.staff_of_power is not None):
        from towr.domain.arcane_item_models import validate_arcane_inventory
        from towr.domain.pc_weapon_inventory import initial_pc_weapon_inventory
        validate_arcane_inventory(wizard,member.pc.tools,initial_pc_weapon_inventory(member).items)
    if wizard is not None and wizard.grimoire is not None:
        from towr.domain.grimoire_models import validate_grimoire_tool
        validate_grimoire_tool(wizard.grimoire,member.pc.tools)
    if member.faith is not None or any(type(entry) is AcquiredTalent and entry.id is TalentId.FAITH
            for entry in member.talents):
        from towr.domain.faith_battle_source_models import validate_faith_battle_source
        validate_faith_battle_source(member.talents,member.faith,owner_facts=facts,
            caster_capable=wizard is not None)
    else:
        validate_acquired_talents(member.talents, facts)
    if has_talent(member.talents,TalentId.DISPELLER):
        member.pc.willpower_profile
    if member.fate.has_lucky != has_talent(member.talents, TalentId.LUCKY):
        raise ValueError('Lucky funding must match the actual acquired Talent')
    if (wizard is not None) != has_talent(member.talents, TalentId.WIZARD):
        raise ValueError('Wizard Casting source must match the actual acquired Talent')
    if wizard is not None and wizard.wizard_level != talent_purchases(member.talents, TalentId.WIZARD):
        raise ValueError('Wizard Level must equal the number of actual Talent acquisitions')


def generated_talent_owner_facts(npc) -> TalentOwnerFacts:
    """Resolve the same source facts for generated actors of either battle side."""
    ranged = npc.ranged
    return talent_facts_for_actor(_grooming_kit_facts(wizard_talent_facts(npc.talent_facts,npc.wizard),npc.tools),
        weapon_skill=npc.weapon_skill, strength=npc.strength, toughness=npc.toughness,
        agility=npc.agility, ballistic_skill=npc.ballistic_skill if ranged is None else ranged.ballistic_skill,
        initiative=npc.initiative, reason=npc.reason, fellowship=npc.fellowship,medical=npc.medical)


def validate_generated_talent_source(npc) -> None:
    """Validate a generated description; this does not admit its battle effects."""
    facts=generated_talent_owner_facts(npc)
    from towr.domain.golden_voice_models import validate_golden_voice_source
    validate_golden_voice_source(npc.talents,facts,npc.voice)
    from towr.domain.scrutiny_models import validate_scrutiny_source
    validate_scrutiny_source(npc.talents,facts,npc.scrutiny)
    if npc.perception is not None:
        from towr.domain.perception_models import validate_perception_source
        validate_perception_source(npc.talents,facts,npc.perception)
        if any(row.test_required for row in npc.perception.opportunities):npc.awareness_profile
    if npc.scrutiny is not None:
        for opportunity in npc.scrutiny.opportunities:
            npc.awareness_profile if opportunity.skill is Skill.AWARENESS else npc.charm_profile
    if has_talent(npc.talents,TalentId.HOLD_THE_LINE):npc.leadership_profile
    from towr.domain.familiar_battle_source_models import validate_familiar_battle_source
    validate_familiar_battle_source(npc.talents,facts,npc.familiar)
    from towr.domain.pc_familiar_models import validate_initial_familiar_tools
    validate_initial_familiar_tools(npc.familiar,npc.tools)
    if npc.wizard is not None:
        from towr.domain.arcane_item_models import validate_arcane_inventory
        validate_arcane_inventory(npc.wizard,npc.tools,npc.weapons)
        if npc.wizard.arcane_items.crystal_ball:
            npc.awareness_profile
    if npc.wizard is not None and npc.wizard.grimoire is not None:
        from towr.domain.grimoire_models import validate_grimoire_tool
        validate_grimoire_tool(npc.wizard.grimoire,npc.tools)
    if npc.faith is not None or any(type(entry) is AcquiredTalent and entry.id is TalentId.FAITH
            for entry in npc.talents):
        from towr.domain.faith_battle_source_models import validate_faith_battle_source
        validate_faith_battle_source(npc.talents,npc.faith,owner_facts=facts,
            caster_capable=npc.wizard is not None)
    else:
        validate_acquired_talents(npc.talents, facts)
    if (npc.wizard is not None) != has_talent(npc.talents, TalentId.WIZARD):
        raise ValueError('NPC Wizard source must match actual acquired Talent')
    if npc.wizard is not None and npc.wizard.wizard_level != talent_purchases(npc.talents,TalentId.WIZARD):
        raise ValueError('NPC Wizard Level must equal actual Talent acquisitions')
    if has_talent(npc.talents,TalentId.DISPELLER):
        npc.willpower_profile


def _execution_scope(talents,allowed,owner):
    if type(talents) is not tuple or any(type(talent) is not AcquiredTalent for talent in talents):
        raise TypeError('Talent execution scope requires the exact acquisition tuple')
    unsupported={talent.id for talent in talents}-allowed
    if unsupported:
        raise ValueError(owner+' Talent execution is not connected: '+', '.join(sorted(t.value for t in unsupported)))


def validate_pc_talent_execution(member) -> None:
    """Check effect coverage after the boundary has readmitted the full source."""
    _execution_scope(member.talents,PC_EXECUTABLE_TALENTS,'PC')


def validate_generated_talent_execution(npc) -> None:
    """Check effect coverage; constructors separately prove legal acquisitions."""
    _execution_scope(npc.talents,NPC_EXECUTABLE_TALENTS,'NPC')


def npc_definition_acquired_talents(definition) -> tuple[AcquiredTalent, ...]:
    """Read the common complete source, including authored Champion profiles."""
    from towr.domain.npc_roster_models import NpcDefinition
    if type(definition) is not NpcDefinition:
        raise TypeError('NPC Talent query requires its exact complete definition')
    from towr.domain.pc_actor_models import _readmit_actor_definition
    _readmit_actor_definition(definition)
    return definition.talents


def validate_npc_definition_talent_scope(definition, allowed: frozenset[TalentId]) -> None:
    if (definition.generated_components is None and any(talent.id in (
            TalentId.HONOUR_BOUND, TalentId.BLESSINGS_OF_THE_LADY,TalentId.FAMILIAR,
            TalentId.GOLDEN_VOICE,TalentId.QUESTING_VOW,TalentId.GRAIL_VOW)
            for talent in npc_definition_acquired_talents(definition))):
        raise ValueError('NPC contextual Talents require their complete generated source and explicit GM context')
    """Admit a concrete execution owner's effects, not descriptive ownership."""
    if type(allowed) is not frozenset or any(type(value) is not TalentId for value in allowed):
        raise TypeError('NPC Talent execution scope requires an exact frozenset of typed IDs')
    talents = npc_definition_acquired_talents(definition)
    unsupported = {value.id for value in talents} - allowed
    if unsupported:
        raise ValueError('NPC Talent execution is not connected in this owner: '
            + ', '.join(sorted(value.value for value in unsupported)))


def actor_acquired_talents(state, actor_id: str) -> tuple[AcquiredTalent, ...]:
    if actor_id in state.source.pc_activation_order:
        return state.source.participant(actor_id).talents
    if actor_id in state.source.npc_activation_order:
        from towr.domain._pc_runtime_frame import owned_pc_runtime_frame
        if owned_pc_runtime_frame(state) is not None:
            return state.enemy(actor_id).definition.talents
        return npc_definition_acquired_talents(state.enemy(actor_id).definition)
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    return npc_definition_acquired_talents(pc_actor_npc_snapshot(state, actor_id).definition)


def actor_has_talent(state, actor_id: str, talent: TalentId) -> bool:
    return has_talent(actor_acquired_talents(state, actor_id), talent)
