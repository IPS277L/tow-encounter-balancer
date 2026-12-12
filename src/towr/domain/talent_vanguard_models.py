"""One additional Zone in an actual Move Quietly or Move Carefully Manoeuvre."""
from dataclasses import dataclass, replace

from towr.domain.talent_catalog import TalentId
from towr.domain.talent_models import AcquiredTalent
from towr.domain.turn_models import CombatActionKind, ManoeuvreKind

VANGUARD_RULE_ID = 'RULE-TALENT-002:vanguard'


@dataclass(frozen=True, slots=True)
class VanguardMovement:
    actor_id: str
    talent: AcquiredTalent
    manoeuvre: ManoeuvreKind

    def __post_init__(self):
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise TypeError('Vanguard requires the actual actor')
        if type(self.talent) is not AcquiredTalent or self.talent.id is not TalentId.VANGUARD:
            raise ValueError('extra movement requires the actual Vanguard acquisition')
        replace(self.talent)
        if type(self.manoeuvre) is not ManoeuvreKind or self.manoeuvre not in (
                ManoeuvreKind.MOVE_CAREFULLY, ManoeuvreKind.MOVE_QUIETLY):
            raise ValueError('Vanguard applies only to Move Carefully or Move Quietly')


def actor_vanguard_movement(state, actor, manoeuvre):
    from towr.domain.talent_actor_models import actor_acquired_talents
    talent = next((row for row in actor_acquired_talents(state, actor) if row.id is TalentId.VANGUARD), None)
    return None if talent is None else VanguardMovement(actor, talent, manoeuvre)


def vanguard_extra_zone(permission, actor, clock):
    if permission is None:
        return 0
    if type(permission) is not VanguardMovement:
        raise TypeError('Vanguard requires its exact movement source')
    replace(permission)
    turn = clock.active_turn
    if (permission.actor_id != actor or turn is None or turn.actor_id != actor or not turn.action_slots
            or turn.action_slots[-1].closed):
        raise ValueError('Vanguard requires its actual unused manoeuvre')
    declaration = turn.action_slots[-1].declaration
    if declaration.kind is not CombatActionKind.MANOEUVRE or declaration.manoeuvre is not permission.manoeuvre:
        raise ValueError('Vanguard changed the action owning the additional Zone')
    return 1


def vanguard_rule_ids(permission):
    return () if permission is None else (VANGUARD_RULE_ID,)
