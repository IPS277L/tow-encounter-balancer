"""Sundering Blow: a successful physical Melee attack reduces Resilience.

GM1.1 VII169. Damage and the injury comparison use the pre-attack profile.
The already admitted Attack journal supplies the persistent reduction for the
actual physical recipient. Equipment and other protection keep their sources.
"""
from dataclasses import dataclass, replace

from towr.domain.attack_models import AttackOutcome, DamageImpactSpec, ResilienceProfile
from towr.domain.brute_wound_models import BruteWoundSource, brute_wound_source
from towr.domain.test_models import Skill


SUNDERING_BLOW_RULE_ID = 'RULE-PROFILE-UNDEAD-002:sundering-blow'


@dataclass(frozen=True, slots=True)
class SunderingBlowApplication:
    attack_id: str
    actor_id: str
    target_id: str
    source: BruteWoundSource
    before: ResilienceProfile
    armour_bane_reduction: int = 0

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (
                self.attack_id, self.actor_id, self.target_id)):
            raise TypeError('Sundering Blow requires its actual Attack and actor IDs')
        if self.actor_id == self.target_id:
            raise ValueError('Sundering Blow requires a distinct recipient')
        if type(self.source) is not BruteWoundSource or not self.source.sundering_blow:
            raise ValueError('Sundering Blow requires its actual ability source')
        if type(self.before) is not ResilienceProfile:
            raise TypeError('Sundering Blow requires its actual pre-attack Resilience')
        replace(self.source)
        replace(self.before)
        if type(self.armour_bane_reduction) is not int or self.armour_bane_reduction not in (0, 1):
            raise ValueError('simultaneous Armour Bane can contribute at most one reduction')

    @property
    def reduction(self) -> int:
        return int(self.before.total - self.armour_bane_reduction > 1)


def _potential_source(definition):
    return (definition.brute_wounds is not None and definition.brute_wounds.sundering_blow
        or definition.id.startswith('pc-book-npc:wight_guard'))


def _ability_sources(state):
    # The common no-ability path should not re-admit every combat profile
    # or scan the growing battle history on each ordinary Resilience query.
    candidates = (*state.source.npc_sources,
        *(row.snapshot for row in getattr(state, 'reinforcements', ())))
    if not any(_potential_source(row.definition) for row in candidates):
        return {}
    from towr.domain.pc_npc_source_registry import pc_npc_source_snapshots
    found = {}
    for row in pc_npc_source_snapshots(state):
        if _potential_source(row.definition):
            source = brute_wound_source(row.definition)
            if source is not None and source.sundering_blow:
                found[row.state.actor_id] = source
    return found


def _application(proof, sources):
    from towr.domain.pc_melee_result_models import PcAttackProof
    from towr.domain.pc_immediate_attack_models import PcImmediateStrikeProof
    from towr.domain.pc_demigryph_models import pc_kernel_resolution
    if type(proof) not in (PcAttackProof, PcImmediateStrikeProof):
        return None  # The paired mount's own strike has no Wight weapon.
    request = proof.request
    source = sources.get(request.actor_id)
    if (source is None or proof.weapon_intent.attack_skill is not Skill.MELEE
            or proof.weapon_intent.mount_attack):
        return None
    kernel = request.kernel_request
    result = pc_kernel_resolution(proof)
    attack = result.attack
    if type(kernel.attack.impact_spec) is not DamageImpactSpec or attack.outcome is not AttackOutcome.HIT:
        return None
    if (result.request_id != kernel.id or attack.request_id != kernel.attack.id
            or attack.impact_spec != kernel.attack.impact_spec or kernel.target_id != request.target_id
            or type(attack.damage) is not int or attack.damage < 0):
        raise ValueError('Sundering Blow lost its actual successful Damage receipt')
    reduction = 0 if proof.armour_bane is None else proof.armour_bane.reduction
    return SunderingBlowApplication(request.id, request.actor_id, request.target_id,
        source, kernel.attack.impact_spec.resilience, reduction)


def sundering_applications(state, actor_id: str, *, history=None) -> tuple[SunderingBlowApplication, ...]:
    """Use the surviving body's history, including effects before duplication."""
    sources = _ability_sources(state)
    if not sources:
        return ()
    if history is not None:
        from towr.domain.pc_morr_body_models import MorrPhysicalView
        state = MorrPhysicalView(state, {'history': history})
    from towr.domain.pc_bilocation_combat import bilocation_body_history
    applications = []
    identifiers = set()
    for _, proof in bilocation_body_history(state, actor_id):
        application = _application(proof, sources)
        if application is None or application.target_id != actor_id:
            continue
        if application.attack_id in identifiers:
            raise ValueError('Sundering Blow cannot apply the same Attack twice')
        identifiers.add(application.attack_id)
        applications.append(application)
    return tuple(applications)


def sundering_loss(state, actor_id: str, *, history=None) -> int:
    return sum(application.reduction for application in sundering_applications(state, actor_id, history=history))


def sundering_resilience(state, actor_id: str, base: ResilienceProfile) -> ResilienceProfile:
    """Recompose loss after equipment, wards, temporary protection and Armour Bane."""
    loss = sundering_loss(state, actor_id)
    return base if base.sundering_loss == loss else replace(base, sundering_loss=loss)


def sundering_attack_updates(state, proof, updates: dict) -> dict:
    """Refresh only the affected stored NPC body after actual damage settles.

    PC Resilience is a query on the committed history. An NPC caches current
    Resilience in its physical snapshot, so update it before the new frame.
    """
    application = _application(proof, _ability_sources(state))
    if application is None or application.target_id in state.source.pc_activation_order:
        return updates
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot, pc_actor_npc_update
    from towr.domain.pc_morr_body_models import MorrPhysicalView
    actor = application.target_id
    view = MorrPhysicalView(state, updates)
    snapshot = pc_actor_npc_snapshot(view, actor)
    resilience = sundering_resilience(MorrPhysicalView(view, {'history': (*state.history, proof)}),
        actor, snapshot.state.current_resilience)
    after = replace(snapshot, state=replace(snapshot.state, current_resilience=resilience))
    return dict(updates, **pc_actor_npc_update(view, actor, snapshot=after))
