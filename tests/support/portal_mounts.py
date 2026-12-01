"""Independent actual mounted Portal scene descriptions for C47 checks."""
from dataclasses import replace

from tests.unit.test_pc_prayer_action import description
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_portal_scene_models import FaithPortalScene,PortalBoundaryOffer,PortalRouteFact,PortalRouteRelation,PortalActorSideFact
from towr.domain.faith_scene_models import FaithCreatureFact
from towr.domain.faith_undead_prayer_models import PortalThresholdShape,PortalShapeKind,PortalSide,FaithUndeadCreatureFact,UndeadMind
from towr.domain.pc_mount_models import CombatMount,RiderKind


def mounted_portal_scene(*,mount=CombatMount.SKELETAL_STEED,mind=UndeadMind.MINDLESS,rider_undead=False):
    source=description(PrayerId.PORTALS_THRESHOLD);member=source.party[0]
    rider_kind=RiderKind.HUMAN if mount in (CombatMount.PEGASUS,CombatMount.DEMIGRYPH) else None
    member=replace(member,mount=mount,rider_kind=rider_kind,pc=replace(member.pc,reason=3,willpower=5),
        fate=replace(member.fate,rating=0,session_spend_limit=0),combat_equipment=())
    origin=source.facts.zone_id+':zone:0'
    shape=PortalThresholdShape('actual:mounted-line','gm:line',PortalShapeKind.LINE,(origin,))
    paths=tuple(PortalRouteFact('actual:mount-path:'+str(index),'gm:mount-path:'+str(index),origin,origin,
        PortalRouteRelation.CROSSING,origin,first,last,1) for index,(first,last) in enumerate((
        (PortalSide.FIRST,PortalSide.SECOND),(PortalSide.SECOND,PortalSide.FIRST))))
    context=source.battlefield.faith_context
    minds=(() if mind is None else (FaithUndeadCreatureFact('gm:mount-undead','pc:mount',mind),))
    if rider_undead:minds=(*minds,FaithUndeadCreatureFact('gm:rider-undead','pc',UndeadMind.SENTIENT))
    portal=FaithPortalScene(context.gm_confirmation_id,(PortalBoundaryOffer(shape,('pc',),paths),),minds,
        (PortalActorSideFact('actual:mounted-side','gm:side',shape.boundary_id,'pc',origin,PortalSide.FIRST),))
    context=replace(context,portal_scene=portal,creatures=(FaithCreatureFact('pc',rider_undead),FaithCreatureFact('minion1',False)))
    return replace(source,party=(member,),max_rounds=3,facts=replace(source.facts,unmounted=False),
        battlefield=replace(source.battlefield,faith_context=context))
