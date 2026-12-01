"""Independent real paid Prayer preparations shared by effect-owner tests."""
from tests.unit.test_faith_prayer_action import actual_recover,started
from tests.unit.test_faith_sources import faith_talents
from towr.domain.condition_models import ConditionState
from towr.domain.faith_battle_source_models import FaithBattleSource
from towr.domain.faith_catalog import PrayerEffect,PrayerId,prayer_definition
from towr.domain.faith_favour_models import FaithFavourSource
from towr.domain.faith_morr_contact_models import MorrContactSnapshot
from towr.domain.faith_observance_models import FaithObservanceLedger
from towr.domain.faith_prayer_action_models import FaithPrayerActionRequest,faith_prayer_declaration
from towr.domain.faith_prayer_models import PrayerInstance
from towr.domain.fate_models import FateSecondActionSpendRequest,FateSessionState
from towr.domain.pc_battlefield_models import PcBattlefieldState
from towr.domain.spatial_models import SpatialBattleState,SpatialEntityPlacement,ZoneGraph
from towr.domain.talent_catalog import TalentOrigin
from towr.domain.talent_models import TalentOwnerFacts
from towr.domain.tool_inventory_models import ToolInventoryState
from towr.domain.turn_models import ActionSlotGrant,CombatActionSlotRequest
from towr.domain.weapon_catalog import WeaponKind
from towr.domain.weapon_inventory_models import WeaponGrip,WeaponInventoryState,WeaponItemLocation,WeaponItemSource,initial_weapon_inventory
from towr.domain.weapon_use_models import build_weapon_use
from towr.rules.fate_resolution import spend_fate_for_second_action
from towr.rules.turn_resolution import reserve_combat_action_slot



def prepared_prayer(prayer,*,actor='pc',second=False):
    definition=prayer_definition(prayer)
    ledger=FaithObservanceLedger(FaithFavourSource(actor,'battle',faith_talents(3,deity=definition.deity),
        TalentOwnerFacts(origin=TalentOrigin.EMPIRE_HUMAN),FaithBattleSource('gm:observance',True,0)))
    start=started(actor)
    clock=actual_recover(start).round_state if second else start.state
    slot_request=CombatActionSlotRequest('reserve:prayer',clock,actor,faith_prayer_declaration(prayer),
        ActionSlotGrant.FATE if second else ActionSlotGrant.STANDARD)
    if second:
        clock=spend_fate_for_second_action(FateSecondActionSpendRequest('spend:fate',
            FateSessionState('session',actor,1,1),slot_request)).slot_result.state
    else:
        clock=reserve_combat_action_slot(slot_request).state
    use=None
    target='npc' if actor=='pc' else 'pc'
    # These targets witness preparation only. Effect owners must still prove
    # their actual geometry, species, objects, tests and consequences.
    targets=('scene:subject',)
    if definition.effect_category is PrayerEffect.WEAPON_BLESSING:
        kind=WeaponKind.AXE if prayer is PrayerId.WINTERS_BITE else WeaponKind.STAFF
        inventory=initial_weapon_inventory(actor,(WeaponItemSource('held',kind,WeaponItemLocation.HELD,WeaponGrip.LEFT),))
        use=build_weapon_use(actor,inventory,inventory.items[0].id)
        targets=(use.primary_item_id,)
    elif prayer in (PrayerId.SHIELD_OF_MYRMIDIA,PrayerId.STAGS_LEAP):targets=(actor,)
    elif prayer in (PrayerId.MARTYR,PrayerId.STAY_MORRS_HAND):targets=(target,)
    activation=PrayerInstance('instance',actor,'battle',prayer,targets,1,start.request_id,
        source=ledger.miracles.access,activation_action_id='prayer',weapon_use=use)
    contact=None
    if prayer is PrayerId.STAY_MORRS_HAND:
        battlefield=PcBattlefieldState(SpatialBattleState(ZoneGraph(('near',)),(
            SpatialEntityPlacement(actor,'allies','near'),SpatialEntityPlacement(target,'enemies','near'))),((actor,target),))
        contact=MorrContactSnapshot('contact',actor,target,battlefield,WeaponInventoryState(),ToolInventoryState(),
            (WeaponGrip.LEFT,WeaponGrip.RIGHT),True,'gm:conscious',True,'prayer',ledger)
    return FaithPrayerActionRequest('prayer',ledger,clock,start,ConditionState(),2 if second else 1,
        activation,(),morr_contact=contact)


def declined_prayer_effect(action,effect):
    """Explicitly choose PC declines for this fixture's already rolled Tests.

    This constructs requested inputs, not an expected outcome or repaired
    source. Glorious fixtures supply their actual execution receipts directly.
    """
    from towr.domain.pc_prayer_test_fate_models import PcPrayerTestFate,pc_prayer_effect_tests
    from towr.domain.pc_melee_result_models import PcFateDecline
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    before=action.source_request.source
    choices=tuple(PcPrayerTestFate(test.source,test,PcFateDecline(test.source.actor_id,
        test.source.test.id,'test',before.source.participant(test.source.actor_id).fate_policy))
        for test in pc_prayer_effect_tests(effect) if test.source.actor_id in before.source.pc_activation_order)
    return PcPrayerEffectProof(action,effect,test_fates=choices)

