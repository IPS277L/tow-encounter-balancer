"""Literal ongoing Prayer effects, PG1.4 VII141/143/144/148.

These queries consume actual paid/current sources. They do not grant a move,
Fly, a Casting action or a lifetime; the corresponding native owners retain
their real input and decide when an effect's duration has ended.
"""
from dataclasses import dataclass,replace

from towr.domain.faith_catalog import PrayerId,prayer_definition
from towr.domain.faith_observance_models import FaithObservanceLedger
from towr.domain.faith_prayer_effect_source_models import PaidPrayerEffectSource,validate_paid_prayer_effect_source,paid_prayer_slot_key
from towr.domain.faith_prayer_models import _instances,_spatial,prayer_bonus,stags_leap_speed
from towr.domain.magic_models import CastingTestRequest
from towr.domain.pc_battlefield_models import PcBattlefieldState,_zone_distance,battlefield_range
from towr.domain.ranged_weapon_profiles import RangedWeaponRange
from towr.domain.talent_models import DeityId
from towr.domain.test_models import QualityModifier,TestQuality


def _id(value,label):
    if type(value) is not str or not value.strip():raise TypeError(label+' requires an exact nonempty identifier')


def _battlefield(value):
    if type(value) is not PcBattlefieldState:raise TypeError('Prayer effects require the exact current battlefield')
    _spatial(value.spatial)
    if replace(value)!=value:raise ValueError('Prayer battlefield differs from its canonical positions')


def _sources(sources,battle_id,battlefield):
    _id(battle_id,'Prayer battle')
    _battlefield(battlefield)
    if type(sources) is not tuple:raise TypeError('Prayer effect sources retain their exact immutable order')
    owners={};slots=set()
    for source in sources:
        validate_paid_prayer_effect_source(source)
        activation=source.activation
        slot=paid_prayer_slot_key(source)
        if slot in slots:raise ValueError('Prayer effect bank cannot spend the same actual slot under different names')
        slots.add(slot)
        if activation.battle_id!=battle_id:raise ValueError('Prayer effect belongs to another battle')
        if source.activation_battlefield.spatial.graph!=battlefield.spatial.graph:
            raise ValueError('Prayer effect cannot borrow another battlefield graph')
        if activation.activation_round>battlefield.spatial.round_number:
            raise ValueError('Prayer effect cannot precede its actual activation')
        previous=owners.get(activation.actor_id)
        if previous is not None and previous!=source.observance:
            raise ValueError('one Prayer owner must retain one actual current observance history')
        owners[activation.actor_id]=source.observance
    _instances(tuple(source.activation for source in sources))


@dataclass(frozen=True,slots=True)
class VegetatedPrayerZone:
    gm_confirmation_id:str
    zone_id:str
    vegetation_present:bool

    def __post_init__(self):
        _id(self.gm_confirmation_id,'Prayer vegetation GM source')
        _id(self.zone_id,'Prayer vegetation Zone')
        if type(self.vegetation_present) is not bool:
            raise TypeError('Prayer vegetation requires an exact GM fact')


def tanglefoot_difficult(sources:tuple[PaidPrayerEffectSource,...],vegetation:tuple[VegetatedPrayerZone,...],
        actor_id:str,zone_id:str,*,battle_id:str,battlefield:PcBattlefieldState,
        current_observances:tuple[FaithObservanceLedger,...])->bool:
    """The selected vegetated Zone is Difficult, except owner/Taal-Favoured."""
    _sources(sources,battle_id,battlefield)
    _id(actor_id,'Tanglefoot moving actor');_id(zone_id,'Tanglefoot queried Zone')
    battlefield.spatial.placement_for(actor_id)
    if not battlefield.spatial.graph.contains(zone_id):raise ValueError('Tanglefoot queries an absent actual Zone')
    if type(vegetation) is not tuple or any(type(row) is not VegetatedPrayerZone for row in vegetation):
        raise TypeError('Tanglefoot retains exact typed immutable vegetation facts')
    for row in vegetation:replace(row)
    if len({row.zone_id for row in vegetation})!=len(vegetation):
        raise ValueError('a Zone requires one actual vegetation fact')
    if type(current_observances) is not tuple:
        raise TypeError('Taal exceptions require actual current Faith histories')
    current={source.activation.actor_id:source.observance for source in sources}
    explicit_owners=set()
    for ledger in current_observances:
        if type(ledger) is not FaithObservanceLedger:raise TypeError('Taal exception requires its exact Faith ledger')
        if replace(ledger)!=ledger:raise ValueError('Taal exception cannot replace current observance')
        owner=ledger.source.actor_id
        if ledger.source.battle_id!=battle_id or owner in explicit_owners:
            raise ValueError('Taal exception cannot borrow another battle or duplicate an owner')
        battlefield.spatial.placement_for(owner)
        if owner in current and current[owner]!=ledger:
            raise ValueError('Tanglefoot and Favour retain the same actual current observance')
        explicit_owners.add(owner)
        current[owner]=ledger
    actor_faith=current.get(actor_id)
    favoured=(actor_faith is not None and actor_faith.benefits_active
        and actor_faith.miracles.access.has_favour and actor_faith.miracles.access.deity is DeityId.TAAL)
    applicable=False
    for source in sources:
        if source.activation.prayer_id is not PrayerId.TANGLEFOOT:continue
        targets=source.activation.target_ids
        if len(targets)!=1:raise ValueError('Tanglefoot requires one actual selected Zone')
        selected=targets[0]
        actual=source.activation_battlefield
        if not actual.spatial.graph.contains(selected):raise ValueError('Tanglefoot selected an absent actual Zone')
        fact=next((row for row in vegetation if row.zone_id==selected),None)
        if fact is None or not fact.vegetation_present:
            raise ValueError('Tanglefoot requires the actual selected Zone\u2019s GM-confirmed vegetation')
        if _zone_distance(actual.spatial.graph,actual.spatial.placement_for(source.activation.actor_id).zone_id,selected)>2:
            raise ValueError('Tanglefoot selected Zone exceeded Long at the actual activation')
        if source.active and selected==zone_id and source.activation.actor_id!=actor_id and not favoured:
            applicable=True
    return applicable


def waterwalk_allows_water_traversal(sources:tuple[PaidPrayerEffectSource,...],actor_id:str,*,
        battle_id:str,battlefield:PcBattlefieldState)->bool:
    """Permission for an actual water traversal owner; never a move or Fly."""
    _sources(sources,battle_id,battlefield)
    _id(actor_id,'Waterwalk actor');battlefield.spatial.placement_for(actor_id)
    for source in sources:
        if source.activation.prayer_id is PrayerId.WATERWALK and source.activation.target_ids!=(source.activation.actor_id,):
            raise ValueError('Waterwalk affects only the actual praying actor')
    return any(source.active and source.activation.prayer_id is PrayerId.WATERWALK
        and source.activation.actor_id==actor_id for source in sources)


def heed_not_the_witch_traits(sources:tuple[PaidPrayerEffectSource,...],casting:CastingTestRequest,
        affected_actor_ids:tuple[str,...],*,battle_id:str,battlefield:PcBattlefieldState,
        body_owners:dict[str,str]|None=None)->tuple[QualityModifier,...]:
    """Grim for Casting affecting the owner or an actual current ally Short.

    The actual spell owner binds affected IDs to its selected spell source;
    this query neither selects targets nor admits a native Casting action.
    """
    _sources(sources,battle_id,battlefield)
    if type(casting) is not CastingTestRequest:raise TypeError('the ward modifies an actual typed Casting Test')
    if replace(casting)!=casting or replace(casting.test)!=casting.test:
        raise ValueError('the ward retains the actual Casting Test source')
    battlefield.spatial.placement_for(casting.caster_id)
    if type(affected_actor_ids) is not tuple or not affected_actor_ids:
        raise TypeError('the ward retains actual immutable affected actor IDs')
    for actor in affected_actor_ids:
        _id(actor,'Casting affected actor');battlefield.spatial.placement_for(actor)
    if len(set(affected_actor_ids))!=len(affected_actor_ids):raise ValueError('Casting affected actors cannot repeat')
    owners = {} if body_owners is None else body_owners
    for source in sources:
        if source.activation.prayer_id is not PrayerId.HEED_NOT_THE_WITCH:continue
        owner=source.activation.actor_id
        if source.activation.target_ids!=(owner,):raise ValueError('the ward belongs to its actual praying owner')
        if not source.active:continue
        placement=battlefield.spatial.placement_for(owner)
        if any(owners.get(actor,actor)==owner
                or (battlefield.spatial.placement_for(actor).side_id==placement.side_id
                and battlefield_range(battlefield,owner,actor) in (RangedWeaponRange.CLOSE,RangedWeaponRange.SHORT))
                for actor in affected_actor_ids):
            return (QualityModifier(prayer_definition(PrayerId.HEED_NOT_THE_WITCH).rule_id,TestQuality.GRIM),)
    return ()


def paid_shield_bonus(sources:tuple[PaidPrayerEffectSource,...],target_id:str,*,
        battle_id:str,battlefield:PcBattlefieldState)->int:
    _sources(sources,battle_id,battlefield)
    return prayer_bonus(tuple(source.activation for source in sources if source.active),target_id,
        PrayerId.SHIELD_OF_MYRMIDIA,battlefield=battlefield,battle_id=battle_id)


def paid_stags_leap_speed(sources:tuple[PaidPrayerEffectSource,...],actor_id:str,unrestricted_speed,injury,*,
        battle_id:str,battlefield:PcBattlefieldState):
    _sources(sources,battle_id,battlefield)
    battlefield.spatial.placement_for(actor_id)
    return stags_leap_speed(tuple(source.activation for source in sources if source.active),battle_id,
        actor_id,unrestricted_speed,injury)
