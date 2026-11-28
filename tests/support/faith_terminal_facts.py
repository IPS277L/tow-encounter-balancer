"""Explicit GM choices for Morr tests; these are not production defaults."""
from towr.domain.faith_terminal_wound_models import MorrLimb,MorrTorsoOutcome,MorrTerminalWoundFacts
from towr.domain.injury_models import WoundEntryId
from towr.domain.weapon_inventory_models import WeaponGrip


def terminal_facts(target_id):
    return (
        MorrTerminalWoundFacts('scene:appalling','gm:terminal',target_id,WoundEntryId.APPALLING_STRIKE,
            (MorrLimb.LEFT_ARM,),(MorrLimb.RIGHT_LEG,),MorrTorsoOutcome.NONE,
            True,(WeaponGrip.RIGHT,),True,False,False),
        MorrTerminalWoundFacts('scene:bisection','gm:terminal',target_id,WoundEntryId.BISECTION,
            (),(),MorrTorsoOutcome.BISECTED,True,(),False,False,False),
        MorrTerminalWoundFacts('scene:heart','gm:terminal',target_id,WoundEntryId.PIERCED_HEART,
            (),(),MorrTorsoOutcome.CHEST_RUINED,True,(),False,False,False),
        MorrTerminalWoundFacts('scene:head','gm:terminal',target_id,WoundEntryId.DECAPITATION,
            (),(),MorrTorsoOutcome.NONE,True,(),False,False,False),
    )
