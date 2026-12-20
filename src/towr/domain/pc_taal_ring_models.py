"""One physical Ring of Taal and its distinct Casting source (GM1.1 VI90)."""
from dataclasses import dataclass, replace

from towr.domain.pc_bilocation_models import BilocationBody
from towr.domain.turn_models import CombatActionDeclaration, CombatActionKind, ImproviseKind
from towr.domain.test_models import Skill, TestProfile

TAAL_RING_RULE_ID = 'RULE-MAGIC-ITEM-007:ring-of-taal'
TAAL_RING_ACTION = CombatActionDeclaration(CombatActionKind.IMPROVISE,
    improvise_kind=ImproviseKind.SPELL,improvise_approach_id='battle_magic')
TAAL_RING_PROFILE = TestProfile(4,4)


@dataclass(frozen=True, slots=True)
class RingOfTaalCast:
    id: str
    round_number: int
    body: BilocationBody | None = None

    def __post_init__(self):
        if type(self.id) is not str or not self.id.strip():
            raise ValueError('Ring of Taal cast needs its actual ID')
        if type(self.round_number) is not int or self.round_number < 1:
            raise ValueError('Ring of Taal cast requires its actual round')
        if self.body is not None and (type(self.body) is not BilocationBody or self.body.value=='both'):
            raise TypeError('Ring of Taal cast needs one physical body')


@dataclass(frozen=True, slots=True)
class RingOfTaalObservance:
    id: str
    round_number: int
    strictures_observed: bool

    def __post_init__(self):
        RingOfTaalCast(self.id,self.round_number)
        if type(self.strictures_observed) is not bool:
            raise TypeError('Ring of Taal observance needs an explicit GM verdict')


@dataclass(frozen=True, slots=True)
class RingOfTaal:
    strictures_observed: bool
    casts: tuple[RingOfTaalCast,...] = ()
    observance_events: tuple[RingOfTaalObservance,...] = ()

    def __post_init__(self):
        if type(self.strictures_observed) is not bool:
            raise TypeError('Ring of Taal requires explicit initial strictures observance')
        for rows, cls in ((self.casts,RingOfTaalCast),(self.observance_events,RingOfTaalObservance)):
            if type(rows) is not tuple or any(type(row) is not cls for row in rows):
                raise TypeError('Ring of Taal declarations require immutable typed rows')
            for row in rows: replace(row)
        if len({row.id for row in (*self.casts,*self.observance_events)}) != len(self.casts)+len(self.observance_events):
            raise ValueError('Ring of Taal declarations require distinct IDs')
        if len({row.round_number for row in self.casts}) != len(self.casts):
            raise ValueError('Ring of Taal can be used once per round by its wearer')
        if tuple(sorted({row.round_number for row in self.observance_events})) != tuple(row.round_number for row in self.observance_events):
            raise ValueError('Ring of Taal observance requires distinct chronological rounds')


def source_ring(source):
    return getattr(getattr(source,'enchanted_items',None),'ring_of_taal',None)


def actor_ring(state, actor):
    from towr.domain.pc_enchanted_drinks_models import actor_enchanted_items
    return actor_enchanted_items(state,actor).ring_of_taal


def ring_observed(state,actor):
    ring = actor_ring(state,actor)
    if ring is None:return False
    current=ring.strictures_observed
    for event in ring.observance_events:
        if event.round_number <= state.round_state.round_number:
            current=event.strictures_observed
    from towr.domain.pc_faith_models import actor_faith
    from towr.domain.talent_models import DeityId
    faith=actor_faith(state,actor) if state.faith_actors else None
    if faith is not None and faith.observance.source.access.deity is DeityId.TAAL:
        return current and faith.observance.benefits_active
    return current


def ring_faith_compatible(source):
    from towr.domain.faith_models import faith_access
    from towr.domain.talent_models import DeityId
    faith=getattr(source,'faith',None)
    return (faith is None or faith.strictures_observed
        or faith_access(source.talents,faith.miracles_spent).deity is not DeityId.TAAL)


def initial_ring_available(source):
    ring=source_ring(source)
    return ring is not None and ring.strictures_observed and ring_faith_compatible(source)


def selected_taal_ring_cast(state):
    turn=state.round_state.active_turn
    if turn is None:return None
    actor=turn.actor_id
    ring=actor_ring(state,actor)
    if ring is None or not ring.casts or not ring_observed(state,actor):return None
    from towr.domain.pc_actor_models import pc_actor_injury
    from towr.domain.injury_models import injury_is_defeated
    from towr.domain.condition_models import Condition
    from towr.domain.pc_magic_actor_models import actor_magic_hand
    from towr.domain.pc_bilocation_combat import declared_bilocation_placement,active_bilocation_channel
    if active_bilocation_channel(state) is not None:return None
    injury=pc_actor_injury(state,actor)
    if injury_is_defeated(injury) or any(injury.conditions.has(c) for c in (Condition.BROKEN,Condition.DEFENCELESS)):
        return None
    if actor_magic_hand(state,actor) is None:return None
    if turn.action_slots and (turn.action_slots[-1].executed or turn.action_slots[-1].declaration!=TAAL_RING_ACTION):
        return None
    return next((row for row in ring.casts if row.round_number==state.round_state.round_number
        and declared_bilocation_placement(state,actor,row.body)==actor),None)


def is_ring_cast(request):
    return request.rule_id==TAAL_RING_RULE_ID


def release_from_ring(state, index):
    """Trace a released spell to the physical item across actual repeats."""
    from towr.domain.pc_countercasting_models import completed_casting_proofs
    from towr.domain.pc_spell_recast_models import PcRecastSpellRelease
    release=next(iter(completed_casting_proofs((state.history[index],))),None)
    while type(release) is PcRecastSpellRelease:
        identifier=release.source.application.source_option_id
        origin=next(((position,prior) for position in range(index-1,-1,-1)
            for prior in completed_casting_proofs((state.history[position],))
            if prior.source_id==identifier),None)
        if origin is None:return False
        index,release=origin
    return release is not None and hasattr(release,'request') and is_ring_cast(release.request.casting_request)


def ring_casting_state(magic):
    return replace(magic,casting_lore_id='battle_magic' if magic.ring_casting_active else None,
        casting_successes=magic.ring_casting_successes,
        latest_casting_roll_successes=magic.ring_latest_successes,
        ring_casting_active=False,ring_casting_successes=0,ring_latest_successes=0)


def merge_ring_casting_state(previous, result, *, miscast=False):
    if miscast:
        return replace(previous,miscast_dice=result.miscast_dice,casting_lore_id=None,
            casting_successes=0,latest_casting_roll_successes=0,
            ring_casting_active=False,ring_casting_successes=0,ring_latest_successes=0)
    return replace(previous,miscast_dice=result.miscast_dice,
        ring_casting_active=result.casting_lore_id is not None,
        ring_casting_successes=result.casting_successes,
        ring_latest_successes=result.latest_casting_roll_successes)


def casting_source_level(state, actor, request):
    from towr.domain.pc_magic_actor_models import actor_wizard_level
    return 2 if is_ring_cast(request) else actor_wizard_level(state,actor)


def ring_casting_test(state,actor,identifier,*,casting=True):
    from towr.domain.pc_magic_actor_models import actor_willpower_test
    return actor_willpower_test(state,actor,identifier,casting=casting,ring=True)


def ring_casting_intent(state,actor,test):
    from towr.domain.pc_casting_intent_models import PcCastingIntent,_ward_sources,_traits
    from towr.domain.pc_magic_models import spell_plan
    from towr.domain.pc_magic_source_models import PcSpellId
    from towr.domain.pc_actor_models import pc_active_actor_ids
    from towr.domain.pc_gauntlet_models import gauntlet_interference_test
    plan=spell_plan(state,actor,max(1,len(pc_active_actor_ids(state))),
        only_spell=PcSpellId.OAKEN_SHIELD,lore_id='battle_magic',ring_cast=True)
    intent=PcCastingIntent(PcSpellId.OAKEN_SHIELD,plan.targets or (actor,))
    qualities=_traits(state,actor,'battle_magic',test,intent.target_priority,_ward_sources(state))
    test=replace(test,quality_modifiers=(*test.quality_modifiers,*qualities))
    return intent,gauntlet_interference_test(state,actor,intent.target_priority,test)
