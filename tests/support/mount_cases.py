"""Independent rider, Resilience and Barding cases. PG IV97–98, GM VII135–137,174–180."""
from towr.domain.pc_mount_models import CombatMount, RiderKind


RIDER_CASES = {
    CombatMount.HORSE: (None, 1),
    CombatMount.BRETONNIAN_WARHORSE: (None, 1),
    CombatMount.ELVEN_STEED: (None, 1),
    CombatMount.SKELETAL_STEED: (None, 1),
    CombatMount.DEMIGRYPH: (RiderKind.HUMAN, 2),
    CombatMount.PEGASUS: (RiderKind.ELF, 1),
    CombatMount.GREAT_STAG: (RiderKind.ELF, 2),
    CombatMount.GRIFFON: (RiderKind.HUMAN, 2),
    CombatMount.BONE_DRAGON: (RiderKind.LICHE, 3),
    CombatMount.FOREST_DRAGON: (RiderKind.WOOD_ELF, 4),
    CombatMount.WYVERN: (RiderKind.ORC_BOSS, 3),
    CombatMount.GIANT_WOLF: (RiderKind.GOBLIN, 1),
    CombatMount.GIANT_SPIDER: (RiderKind.GOBLIN, 1),
    CombatMount.GIANT_BOAR: (RiderKind.ORC, 2),
}
NPC_ONLY = (CombatMount.GIANT_WOLF, CombatMount.GIANT_SPIDER, CombatMount.GIANT_BOAR)
BARDABLE = (CombatMount.HORSE, CombatMount.BRETONNIAN_WARHORSE, CombatMount.ELVEN_STEED,
    CombatMount.SKELETAL_STEED, CombatMount.DEMIGRYPH, CombatMount.PEGASUS)
