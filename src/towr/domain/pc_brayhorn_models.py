"""Beastmen Chieftain's announced paid horn choices (GM1.1 VII152)."""
from dataclasses import dataclass,replace
from enum import Enum

from towr.domain.pc_bilocation_models import BilocationBody
from towr.domain.turn_models import CombatActionDeclaration, CombatActionKind, ImproviseKind

BRAYHORN_RULE_ID='BOOK-GM-GUIDE:1.1:p152:brayhorn'
BRAYHORN_ACTION=CombatActionDeclaration(CombatActionKind.IMPROVISE,
    improvise_kind=ImproviseKind.ABILITY,improvise_approach_id=BRAYHORN_RULE_ID)


class BrayhornChoice(str,Enum):
    MOVE='move'
    GAIN_STAGGERED='gain_staggered'
    REMOVE_STAGGERED='remove_staggered'


@dataclass(frozen=True,slots=True)
class BrayhornRecipient:
    actor_id:str
    choice:BrayhornChoice
    zone_id:str|None=None
    body:BilocationBody|None=None

    def __post_init__(self):
        if type(self.actor_id) is not str or not self.actor_id.strip() or type(self.choice) is not BrayhornChoice:
            raise TypeError('Brayhorn response requires its actual creature and choice')
        if self.body is not None and type(self.body) is not BilocationBody:
            raise TypeError('Brayhorn response requires its exact physical body selector')
        if self.choice is BrayhornChoice.MOVE:
            if type(self.zone_id) is not str or not self.zone_id.strip():raise ValueError('Brayhorn move requires its actual adjacent Zone')
        elif self.zone_id is not None:raise ValueError('Brayhorn Condition choice has no movement source')


@dataclass(frozen=True,slots=True)
class BrayhornUse:
    id:str
    actor_id:str
    round_number:int
    recipients:tuple[BrayhornRecipient,...]

    def __post_init__(self):
        if any(type(value) is not str or not value.strip() for value in (self.id,self.actor_id)):
            raise ValueError('Brayhorn requires actual source and choice IDs')
        if type(self.round_number) is not int or self.round_number<1:
            raise ValueError('Brayhorn requires actual positive round')
        if (type(self.recipients) is not tuple or not self.recipients
                or any(type(row) is not BrayhornRecipient for row in self.recipients)
                or len({row.actor_id for row in self.recipients})!=len(self.recipients)):
            raise ValueError('Brayhorn requires distinct ordered Beastmen')
        for row in self.recipients:replace(row)


def actor_is_beastman(state,actor):
    from towr.domain.pc_npc_psychology_models import actor_npc_support
    support=actor_npc_support(state,actor)
    from towr.domain.npc_support_models import npc_support_flag
    return npc_support_flag(support,'beastman')

def validate_brayhorn_uses(scene,supports,player_ids,actor_ids,max_rounds,field,*,generated_ids=()):
    from towr.domain.npc_support_models import npc_support_flag
    rows=scene.brayhorn_uses
    if type(rows) is not tuple or any(type(row) is not BrayhornUse for row in rows):
        raise TypeError('Brayhorn needs its exact ordered scene declarations')
    if len({row.id for row in rows})!=len(rows) or len({(row.actor_id,row.round_number) for row in rows})!=len(rows):
        raise ValueError('Brayhorn declarations repeat an ID or actual source round')
    for row in rows:
        replace(row)
        if (row.actor_id not in actor_ids or row.round_number>max_rounds or
                row.actor_id not in generated_ids and not getattr(supports.get(row.actor_id),'brayhorn',False)):
            raise ValueError('Brayhorn needs an actual Chieftain and round')
        for recipient in row.recipients:
            if (recipient.actor_id not in actor_ids or (recipient.actor_id in player_ids)!=(row.actor_id in player_ids)
                    or recipient.actor_id not in generated_ids and not npc_support_flag(supports.get(recipient.actor_id),'beastman')
                    or recipient.zone_id is not None and recipient.zone_id not in field.spatial.graph.zone_ids):
                raise ValueError('Brayhorn needs its actual allied Beastman and declared Zone')
