"""Use the actual Goblin crowd and unopposed Melee (GM1.1 VII157)."""
from dataclasses import dataclass, replace

from towr.domain.npc_support_models import NpcSupportSource, npc_support_source
from towr.domain.test_models import Skill

SKULKING_MENACE_RULE_ID='RULE-PROFILE-GREENSKIN-002:skulking-menace'
BACKSTABBA_RULE_ID='RULE-PROFILE-GREENSKIN-002:backstabba'


@dataclass(frozen=True, slots=True)
class SkulkingMenacePermission:
    actor_id: str
    source: NpcSupportSource
    zone_id: str
    goblin_ids: tuple[str, ...]
    observer_ids: tuple[str, ...]

    def __post_init__(self):
        if type(self.source) is not NpcSupportSource or not self.source.skulking_menace:
            raise ValueError('Skulking Menace requires its actual confirmed ability')
        if any(type(value) is not str or not value.strip() for value in (self.actor_id,self.zone_id)):
            raise ValueError('Skulking Menace requires its actual actor and Zone')
        for values in (self.goblin_ids,self.observer_ids):
            if (type(values) is not tuple or len(set(values))!=len(values) or self.actor_id in values
                    or any(type(value) is not str or not value.strip() for value in values)):
                raise ValueError('Skulking Menace requires distinct actual Goblins and observers')
        if len(self.goblin_ids)<5 or not self.observer_ids:
            raise ValueError('Skulking Menace requires five other Goblins and an enemy observer')

    @property
    def position_id(self):
        return 'skulking:'+self.zone_id


def _skulker_source(definition):
    support=definition.support
    if support is None and definition.id!='pc-book-npc:nasty_skulker':return None
    support=npc_support_source(definition)
    return support if support is not None and support.skulking_menace else None


def potential_skulking(state):
    def declared(definition):
        support=definition.support
        return support.skulking_menace if support is not None else definition.id=='pc-book-npc:nasty_skulker'
    return (any(declared(row.definition) for row in state.source.npc_sources)
        or any(declared(row.source.initial_snapshot.definition) for row in state.reinforcements))


def skulking_source(state,actor):
    if not potential_skulking(state) or actor in state.source.pc_activation_order:return None
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    return _skulker_source(pc_actor_npc_snapshot(state,actor).definition)


def actor_is_goblin(state,actor):
    from towr.domain.pc_npc_psychology_models import actor_npc_support
    from towr.domain.pc_mount_models import actor_rider_kind,RiderKind
    if actor_rider_kind(state,actor) is RiderKind.GOBLIN:return True
    support=actor_npc_support(state,actor)
    from towr.domain.npc_spellcasting_models import NpcSpellcastingKind
    return support is not None and (support.goblin or support.cunning_plan
        or support.spellcasting is NpcSpellcastingKind.ODDGIT)


def available_skulking(state,actor,source):
    from towr.domain.pc_actor_models import pc_combatant_actor_ids,pc_opponent_ids,pc_actor_injury
    from towr.domain.pc_aim_source_models import actor_awareness_profile
    from towr.domain.pc_scene_feature_models import scene_sight_clear
    from towr.domain.pc_short_size_hiding import hidden_from_short_size
    from towr.domain.condition_models import Condition
    spatial=state.battlefield.spatial
    zone=spatial.placement_for(actor).zone_id
    goblins=tuple(other for other in pc_combatant_actor_ids(state)
        if other!=actor and spatial.placement_for(other).zone_id==zone
        and actor_is_goblin(state,other))
    if len(goblins)<5:return None
    from towr.domain.pc_trained_pet_models import hunting_bird_available
    observers=tuple(enemy for enemy in pc_opponent_ids(state,actor)
        if not pc_actor_injury(state,enemy).conditions.has(Condition.DEFENCELESS)
        and (scene_sight_clear(state,enemy,actor) or hunting_bird_available(state,enemy,actor)))
    if (not observers or any(actor_awareness_profile(state,enemy) is None and not hunting_bird_available(state,enemy,actor) for enemy in observers)
            or any(hidden_from_short_size(state,actor,enemy) for enemy in observers)):
        return None
    return SkulkingMenacePermission(actor,source,zone,goblins,observers)


def backstabba_impact(state, actor, skill, opposed, impact):
    from towr.domain.attack_models import DamageImpactSpec
    if opposed or skill is not Skill.MELEE or type(impact) is not DamageImpactSpec:
        return impact
    from towr.domain.pc_npc_psychology_models import actor_npc_support
    support=actor_npc_support(state,actor)
    if support is None or not support.backstabba:return impact
    return replace(impact,damage=replace(impact.damage,success_multiplier=impact.damage.success_multiplier+1))
