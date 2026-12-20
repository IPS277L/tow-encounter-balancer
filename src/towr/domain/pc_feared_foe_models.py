"""Observed appearance from Feared Foe Illusion, PG1.4 VIII159."""
from dataclasses import dataclass, replace

from towr.domain.miscast_effect_models import MiscastFearedFoeIllusionRequest, MiscastFearedFoeIllusionResult


@dataclass(frozen=True, slots=True)
class PcFearedFoe:
    caster_id: str
    feared_foe_reference_id: str
    gm_confirmation_id: str
    informed_observer_ids: tuple[str, ...] = ()

    def __post_init__(self):
        if type(self.informed_observer_ids) is not tuple:
            raise TypeError('Feared Foe Illusion requires immutable informed observer IDs')
        if any(type(value) is not str or not value.strip() for value in
                (self.caster_id,self.feared_foe_reference_id,self.gm_confirmation_id,*self.informed_observer_ids)):
            raise ValueError('Feared Foe Illusion requires identified caster, appearance and GM facts')
        if len(set(self.informed_observer_ids)) != len(self.informed_observer_ids):
            raise ValueError('Feared Foe Illusion cannot repeat an informed observer')


@dataclass(frozen=True, slots=True)
class PcFearedFoeAppearance:
    declaration: PcFearedFoe
    result: MiscastFearedFoeIllusionResult


def validate_feared_foe_sources(rows: tuple[PcFearedFoe, ...]) -> None:
    if type(rows) is not tuple or any(type(row) is not PcFearedFoe for row in rows):
        raise TypeError('Feared Foe Illusion requires immutable typed declarations')
    for row in rows:
        replace(row)
    if len({row.caster_id for row in rows}) != len(rows):
        raise ValueError('declare at most one Feared Foe appearance per caster')


def validate_feared_foe_actors(scene, actor_ids) -> None:
    if scene is None or not scene.feared_foes:
        return
    known = set(actor_ids)
    if any(not {row.caster_id,*row.informed_observer_ids} <= known for row in scene.feared_foes):
        raise ValueError('Feared Foe Illusion requires caster and observers present in every admitted scene')


def resolve_pc_feared_foe(state, task) -> PcFearedFoeAppearance | None:
    scene = state.source.battlefield
    declaration = next((row for row in scene.feared_foes if row.caster_id == task.target_id),None) if scene else None
    if declaration is None:
        return None
    from towr.rules.miscast_effect_resolution import resolve_feared_foe_illusion

    roll = state.magic_pending.miscast_roll
    result = resolve_feared_foe_illusion(MiscastFearedFoeIllusionRequest(
        task.id,roll.effect_request,roll.state,declaration.feared_foe_reference_id,battle_active=True))
    return PcFearedFoeAppearance(declaration,result)


def pc_feared_foe(state, actor: str) -> PcFearedFoeAppearance | None:
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_personal_miscast_models import personal_miscast_results

    return next(personal_miscast_results(state,actor,PcMagicTaskKind.FEARED_FOE_ILLUSION,PcFearedFoeAppearance),None)


def observed_feared_foe(state, observer: str, actor: str) -> str | None:
    """Return the apparent foe only when this observer can see the affected body."""
    appearance = pc_feared_foe(state,actor)
    if appearance is None:
        return None
    from towr.domain.pc_bilocation_combat import bilocation_targets_by_placement
    from towr.domain.pc_hatred_models import _descriptions, _physically_present
    from towr.domain.pc_social_illusion_models import _can_see_subject

    body = bilocation_targets_by_placement(state).get(observer)
    owner = observer if body is None else body.effect.caster_id
    fact = appearance.declaration
    if owner in (fact.caster_id,*fact.informed_observer_ids):
        return None
    if body is None and not any(other == observer for other,_ in _descriptions(state)):
        return None
    if (_physically_present(state,observer) and _physically_present(state,actor)
            and _can_see_subject(state,observer,actor)):
        return appearance.result.illusion.feared_foe_reference_id
    return None
