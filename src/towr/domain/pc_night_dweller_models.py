"""Night Dweller uses actual directed sight and a normal Attack consequence (PG79)."""
from dataclasses import replace

from towr.domain.attack_models import ConditionOnGiveGroundOrWoundSpec
from towr.domain.condition_models import Condition, ConditionState, EffectClassification
from towr.domain.talent_catalog import TalentId
from towr.domain.test_models import DiceModifier, QualityModifier, Skill, TestQuality, TestRequest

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
    if scene is None or not scene.darkness:
        return test
    from towr.domain.pc_scene_feature_models import scene_attack_visibility
    visible = scene_attack_visibility(state,actor,target,skill).visible
    if not visible and skill in (Skill.SHOOTING,Skill.THROWING):
        grim = QualityModifier('RULE-HEALTH-008:blinded',TestQuality.GRIM)
        if grim not in test.quality_modifiers:
            test = replace(test,quality_modifiers=(*test.quality_modifiers,grim))
    return night_dweller_attack_test(test,night_dweller_attack_effect(state,actor,target,visible=visible),conditions)
