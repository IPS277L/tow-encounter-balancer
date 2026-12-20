"""Night Dweller uses actual directed sight and a normal Attack consequence (PG79)."""
from dataclasses import replace

from towr.domain.attack_models import ConditionOnGiveGroundOrWoundSpec
from towr.domain.condition_models import Condition, ConditionState, EffectClassification
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import DiceModifier, Skill, TestRequest

NIGHT_DWELLER_RULE_ID = 'RULE-TALENT-002:night-dweller'


def night_dweller_attack_effect(state, actor: str, target: str, *,
        visible: bool) -> ConditionOnGiveGroundOrWoundSpec | None:
    scene = state.source.battlefield
    if scene is None or not scene.darkness or not visible:
        return None
    from towr.domain.pc_actor_models import pc_actor_injury, pc_actor_side
    from towr.domain.talent_actor_models import actor_has_talent
    if (not actor_has_talent(state, actor, TalentId.NIGHT_DWELLER)
            or pc_actor_side(state, actor) is pc_actor_side(state, target)
            or pc_actor_injury(state, actor).conditions.has(Condition.BLINDED)):
        return None
    from towr.domain.pc_sunlight_blindness_models import zone_illumination
    origin = state.battlefield.spatial.placement_for(actor).zone_id
    if zone_illumination(state,origin):
        return None
    from towr.domain.pc_scene_feature_models import scene_attack_visibility
    if scene_attack_visibility(state, target, actor, Skill.SHOOTING).visible:
        return None
    return ConditionOnGiveGroundOrWoundSpec(Condition.BROKEN, NIGHT_DWELLER_RULE_ID,
        EffectClassification.PSYCHOLOGICAL)


def night_dweller_attack_test(test: TestRequest, effect: ConditionOnGiveGroundOrWoundSpec | None,
        conditions: ConditionState) -> TestRequest:
    if effect is None or conditions.has(Condition.DRAINED):
        return test
    return replace(test, dice_modifiers=(*test.dice_modifiers, DiceModifier(effect.rule_id, 1)))


def night_dweller_forecast_test(state, actor: str, target: str, skill: Skill, test: TestRequest,
        conditions: ConditionState) -> TestRequest:
    scene = state.source.battlefield
    from towr.domain.pc_arcane_sight_models import pc_arcane_sight
    arcane_sight = skill in (Skill.SHOOTING,Skill.THROWING) and pc_arcane_sight(state,actor) is not None
    from towr.domain.pc_sunlight_blindness_models import pc_sunlight_blindness
    if not arcane_sight and (scene is None or not (
            scene.darkness or scene.crystal_columns or pc_sunlight_blindness(state,actor))):
        return test
    from towr.domain.pc_scene_feature_models import scene_attack_visibility, unseen_attack_quality
    visibility = scene_attack_visibility(state,actor,target,skill)
    from towr.domain.pc_sunlight_blindness_models import scene_dark_for
    if ((arcane_sight or visibility.known_column_shot or scene_dark_for(state,actor,visibility.target_zone_id))
            and not visibility.visible and skill in (Skill.SHOOTING,Skill.THROWING)):
        grim = unseen_attack_quality(visibility)
        if grim not in test.quality_modifiers:
            test = replace(test,quality_modifiers=(*test.quality_modifiers,grim))
    return night_dweller_attack_test(test,night_dweller_attack_effect(state,actor,target,visible=visibility.visible),conditions)
