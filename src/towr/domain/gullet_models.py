"""Specific non-damaging opposed Swallow Whole/Devour impact (GM VII153,184)."""
from dataclasses import dataclass

SWALLOW_WHOLE_RULE_ID='BOOK-GM-GUIDE:1.1:p153:ghorgon:swallow-whole'
GIANT_DEVOUR_RULE_ID='BOOK-GM-GUIDE:1.1:p184:giant:devour'
GULLET_INTERNAL_RULE_ID='RULE-NPC-GULLET:internal-attack'
GULLET_HAZARD_RULE_ID='RULE-NPC-GULLET:digestion'
GULLET_CAPTURE_RULE_IDS=(SWALLOW_WHOLE_RULE_ID,GIANT_DEVOUR_RULE_ID)


@dataclass(frozen=True,slots=True)
class GulletImpactSpec:
    actor_id: str
    rule_id: str=SWALLOW_WHOLE_RULE_ID

    def __post_init__(self):
        if type(self.actor_id) is not str or not self.actor_id.strip():
            raise ValueError('Swallow Whole retains the actual captor')
        if self.rule_id not in GULLET_CAPTURE_RULE_IDS:
            raise ValueError('Swallow Whole requires an actual printed swallowing attack')
