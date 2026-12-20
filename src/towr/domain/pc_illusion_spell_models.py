"""The first two formal Illusion effects, PG1.4 VIII169–170."""
from dataclasses import replace

from towr.domain.condition_models import (
    Condition, ConditionApplicationRequest, EffectApplicationRequest, EffectClassification,
)
from towr.domain.pc_magic_source_models import PcSpellId, pc_spell_definition
from towr.domain.test_models import Skill, TestResult


ROBE_RULE_ID = pc_spell_definition(PcSpellId.GLITTERING_ROBE).rule_id
RAZOR_RULE_ID = pc_spell_definition(PcSpellId.MIND_RAZOR).rule_id


def glittering_robe_effects(state, actor):
    from towr.domain.pc_formal_buff_models import active_formal_effects
    return active_formal_effects(state,PcSpellId.GLITTERING_ROBE,actor)


def illusion_skill_test(state,actor,skill,test):
    if skill is Skill.STEALTH and glittering_robe_effects(state,actor):
        return replace(test,automatic_failure_rule_id=ROBE_RULE_ID)
    return test


def _mind_razor_immunities(state,target):
    from towr.domain.pc_undead_minion_models import pc_undead_psychological_immunities
    return pc_undead_psychological_immunities(state,target)


def mind_razor_blocked(state,target):
    from towr.rules.effect_resolution import resolve_effect_application
    return resolve_effect_application(EffectApplicationRequest('mind-razor:'+target,RAZOR_RULE_ID,
        EffectClassification.PSYCHOLOGICAL,_mind_razor_immunities(state,target))).blocked


def mind_razor_tasks(state,effects):
    from towr.domain.pc_bilocation_combat import bilocation_body_owners
    from towr.domain.pc_magic_miscast_plan import PcMagicTask, PcMagicTaskKind
    from towr.domain.pc_magic_source_models import pc_spell_damage
    owners = bilocation_body_owners(state)
    return tuple(task for effect in effects if not mind_razor_blocked(state,owners.get(effect.target_id,effect.target_id))
        for task in (
            PcMagicTask(effect.resolution_id,PcMagicTaskKind.DAMAGE,effect.target_id,
                pc_spell_damage(PcSpellId.MIND_RAZOR,effect.potency,False),ignores_armour=True),
            PcMagicTask(effect.resolution_id+':resist',PcMagicTaskKind.MIND_RAZOR_RESISTANCE,effect.target_id),
        ))


def mind_razor_test(state,task):
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import injury_is_defeated
    from towr.domain.pc_prayer_rally_models import _confirmed_dead
    from towr.domain.pc_scrutiny_models import _social_test
    actor = task.target_id
    injury = pc_actor_injury(state,actor)
    alive_under_morr = any(row.target_id==actor and not row.dead for row in state.morr_protections)
    if _confirmed_dead(state,actor,injury) or injury_is_defeated(injury) and not alive_under_morr:
        return None
    return _social_test(state,actor,task.id+':willpower',Skill.WILLPOWER,state.magic_pending.caster_id,
        sight_required=False,honour=False)


def project_mind_razor_test(state,proof):
    from towr.domain._pc_projection_common import _same
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_distraction_models import project_distract_test
    from towr.domain.pc_drowned_prayer_models import _put_injury
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    from towr.rules.condition_effect_resolution import resolve_condition_application

    test = mind_razor_test(state,proof.task)
    if test is None:
        _same(proof,PcMagicEffectProof(proof.task),'a defeated target cannot resist Mind Razor')
        return {}
    if (type(proof.result) is not TestResult or proof.result.honour_bound is not None
            or proof.previous_injury is not None or proof.decision is not None or proof.gm_disposition is not None):
        raise ValueError('Mind Razor needs its actual Willpower result')
    actor = proof.task.target_id
    changes = {}
    project_distract_test(state,changes,actor,Skill.WILLPOWER,test,proof.result,proof.fate_decline,
        proof.glorious,allow_honour=False)
    if not proof.result.succeeded:
        injury = pc_actor_injury(MorrPhysicalView(state,changes),actor)
        effect = resolve_condition_application(ConditionApplicationRequest(proof.task.id,injury.conditions,
            Condition.BROKEN,RAZOR_RULE_ID,EffectClassification.PSYCHOLOGICAL,_mind_razor_immunities(state,actor)))
        _put_injury(state,changes,actor,replace(injury,conditions=effect.state))
    return changes
