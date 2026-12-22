"""Noble Service on an actual rolled Help Test (GM1.1 VII109)."""
from towr.domain.npc_support_models import npc_support_source
from towr.domain.test_models import DiceModifier


NOBLE_SERVICE_RULE_ID = 'BOOK-GM-GUIDE:1.1:p109:bretonnian-squire:noble-service'


def noble_service_modifiers(state,actor,recipient):
    if recipient is None or state.source.battlefield is None:
        return ()
    if not any(row.helper_id == actor and row.knight_id == recipient
            for row in state.source.battlefield.noble_service_links):
        return ()
    from towr.domain.pc_npc_source_registry import pc_npc_source
    support=npc_support_source(pc_npc_source(state,actor).definition)
    if support is None or not support.noble_service:
        raise ValueError('Noble Service requires its actual confirmed squire source')
    from towr.domain.pc_actor_models import pc_actor_side
    if pc_actor_side(state,actor) is not pc_actor_side(state,recipient):
        raise ValueError('Noble Service requires its actual allied knight')
    return (DiceModifier(NOBLE_SERVICE_RULE_ID,2),)
