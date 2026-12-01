"""Actual incidental Zone movement inside the bounded native Faith journal.

PG1.4 V116 permits free movement alongside a paid action. These receipts keep
the full preceding frame and the existing K1 move; they do not open ordinary
combat admission, pay another action, or defer an unimplemented terrain Test.
"""
from __future__ import annotations
from dataclasses import dataclass,replace
from typing import TYPE_CHECKING

from towr.domain.movement_models import FreeMovementRequest,FreeMovementResult
from towr.domain.pc_battlefield_models import PcBattlefieldState,with_actor_placement
from towr.rules.free_movement_resolution import resolve_free_movement

if TYPE_CHECKING:
    from towr.domain.pc_melee_result_models import PcMeleeState


@dataclass(frozen=True,slots=True)
class PcFaithFreeMoveRequest:
    id:str
    source:PcMeleeState
    actor_id:str
    traversed_zone_ids:tuple[str,...]

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import PcMeleeState,pc_melee_action_id
        if type(self.source) is not PcMeleeState:
            raise TypeError('Faith movement retains its actual complete preceding native frame')
        if any(type(value) is not str or not value.strip() for value in (self.id,self.actor_id)):
            raise TypeError('Faith movement requires exact nonempty source identifiers')
        if (type(self.traversed_zone_ids) is not tuple or not self.traversed_zone_ids
                or any(type(zone) is not str or not zone.strip() for zone in self.traversed_zone_ids)):
            raise TypeError('Faith movement requires its exact nonempty Zone route')
        turn=self.source.round_state.active_turn
        if turn is None or turn.actor_id!=self.actor_id:
            raise ValueError('Faith movement requires the actual active actor turn')
        if self.id!=pc_melee_action_id(self.source,self.actor_id)+':faith:free-move':
            raise ValueError('Faith movement changed its actual native movement identity')
        from towr.domain.pc_prayer_effect_models import pc_active_prayer_sources
        spec=self.source.source.battlefield
        context=None if spec is None else spec.faith_context
        physical_portal=(bool(self.source.faith_actors) and context is not None and context.portal_scene is not None)
        if not self.source.morr_protections and not pc_active_prayer_sources(self.source) and not physical_portal:
            raise ValueError('this bounded Faith movement requires an actual paid Prayer prefix')


def prepare_pc_faith_free_move_geometry(request):
    """Canonical current route; enclosing effect owners pay body consequences.

    This preparation does not admit a movement receipt or waive a mortality
    price. The ordinary bare result below retains its original price guard.
    """
    from towr.domain.pc_melee_result_models import validate_pc_melee_state_source
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.pc_battlefield_manoeuvre_models import pc_battlefield_actor_speed
    from towr.domain.pc_battlefield_movement_models import battlefield_path_available
    from towr.domain.pc_acrobatic_models import actor_acrobatic_source
    from towr.domain.pc_movement_block_models import pc_enemy_path_blockers
    from towr.domain.pc_faith_models import actor_faith
    if type(request) is not PcFaithFreeMoveRequest:
        raise TypeError('Faith movement requires its exact complete request')
    replace(request)
    state=request.source;actor=request.actor_id;path=request.traversed_zone_ids
    from towr.domain.pc_justice_models import pc_justice_defeated_actor_ids
    if actor in pc_justice_defeated_actor_ids(state):
        raise ValueError('Sword of Justice battle defeat prohibits voluntary Faith movement')
    validate_pc_melee_state_source(state)
    if state.battlefield is None:
        raise ValueError('Faith movement requires the actual explicit battlefield')
    if (state.pending or state.pending_wound is not None or state.magic_pending is not None
            or state.casting_window is not None or state.ongoing_dispel_window is not None):
        raise ValueError('mandatory native work must finish before Faith movement')
    owner=actor_faith(state,actor)
    if owner is None or owner.current_consciousness is None or not owner.current_consciousness.conscious:
        raise ValueError('voluntary Faith movement requires explicit current consciousness')
    if not battlefield_path_available(state,actor,path):
        raise ValueError('Faith movement cannot cross actual path, airspace or binding restrictions')
    injury=pc_actor_injury(state,actor)
    movement=FreeMovementRequest(request.id,state.round_state,state.battlefield.spatial,
        actor,pc_battlefield_actor_speed(state,actor),injury.conditions,path,
        path_entity_ids=pc_enemy_path_blockers(state,actor,path),
        acrobatic=actor_acrobatic_source(state,actor))
    result=resolve_free_movement(movement)
    battlefield=replace(with_actor_placement(state.battlefield,actor,path[-1]),spatial=result.state)
    return movement,result,battlefield


def _values(request):
    values=prepare_pc_faith_free_move_geometry(request)
    from towr.domain.pc_hand_use_models import pc_injury_after_hand_use
    from towr.domain.pc_actor_models import pc_actor_injury
    if pc_injury_after_hand_use(request.source,request.actor_id,None,())!=pc_actor_injury(request.source,request.actor_id):
        raise ValueError('Faith movement injury price needs its actual mortality continuation')
    return values


@dataclass(frozen=True,slots=True)
class PcFaithFreeMoveResult:
    request:PcFaithFreeMoveRequest
    movement_request:FreeMovementRequest
    movement_result:FreeMovementResult
    battlefield:PcBattlefieldState

    def __post_init__(self):
        from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
        expected=_values(self.request)
        actual=self.movement_request,self.movement_result,self.battlefield
        if actual!=expected:
            raise ValueError('Faith movement changed its actual source, route, usage or placement')
        validate_pc_melee_source_types(actual,expected)

    @property
    def id(self):return self.request.id

    @property
    def after_step_count(self):return len(self.request.source.history)


def execute_pc_faith_free_move(request:PcFaithFreeMoveRequest)->PcFaithFreeMoveResult:
    return PcFaithFreeMoveResult(request,*_values(request))


def build_pc_faith_free_move(state:PcMeleeState,actor_id:str,path:tuple[str,...])->PcFaithFreeMoveRequest:
    from towr.domain.pc_melee_result_models import pc_melee_action_id
    return PcFaithFreeMoveRequest(pc_melee_action_id(state,actor_id)+':faith:free-move',state,actor_id,path)
