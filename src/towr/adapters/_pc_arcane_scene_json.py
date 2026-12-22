"""Shared JSON1 mapping for finite spirit and improvised magic opportunities."""
from dataclasses import asdict

from towr.adapters._json_common import build_value
from towr.domain.condition_models import Condition
from towr.domain.magic_models import SpellRange
from towr.domain.minion_defeat_models import NpcDefeatDisposition
from towr.domain.pc_arcane_observation_models import ArcaneObservationKind, PcArcaneObservation, PcSpite, SpiteBargain
from towr.domain.pc_formal_spell_scene_models import PcCombustibleObject, PcFireZone, PcRuntimeDispelAccess, PcWindShelter
from towr.domain.pc_ignite_missiles_models import PcAmmunitionKind, PcIgniteMissilesBatch
from towr.domain.pc_smash_models import PcSmashDamage, PcSmashObject, PcSmashThreshold
from towr.domain.pc_rust_models import PcRustObject, RustObjectKind
from towr.domain.pc_elemental_weather_models import (
    ComfortMode, EnvironmentMoment, WeatherKind, PcEnvironmentBoundary, PcEnvironmentZone,
    PcSpringSite, PcWaterNeed, PcWeatherHazard,
)
from towr.domain.pc_magic_source_models import PcSpellId
from towr.domain.pc_earth_spirit_models import EarthSpiritOrderKind, PcEarthSpiritOrder
from towr.domain.pc_pit_of_despair_models import PcInitialPitFact
from towr.domain.pc_apparition_models import ApparitionReaction, PcApparition, PcApparitionHelp
from towr.domain.pc_throw_voice_models import PcThrowVoice
from towr.domain.pc_necromancy_corpse_models import PcNecromancyCorpse
from towr.domain.corruption_models import ChaosExposureDegree
from towr.domain.faith_miracle_reinforcement_models import MiraclePortalSide
from towr.domain.pc_initial_material_models import PcInitialBurningActor
from towr.domain.pc_curse_of_years_models import PcAgeFact, PcInitialAgeingFact
from towr.domain.pc_seance_models import PcSeance, PcSeanceQuestion, PcInitialStolenVoice
from towr.domain.pc_truthbound_models import PcSpeechIntent
from towr.domain.pc_spectral_steed_models import PcSpectralSteed
from towr.domain.pc_spatial_miscast_models import PcMiscastHazard
from towr.domain.pc_spell_recast_models import PcMiscastRecastTarget, PcRecastRecipientBody
from towr.domain.pc_miscast_object_models import PcMiscastSmallObject
from towr.domain.pc_arcane_spill_models import PcArcaneSpill
from towr.domain.pc_feared_foe_models import PcFearedFoe
from towr.domain.pc_miscast_environment_models import PcFoodStock, PcUnnaturalWeather
from towr.domain.miscast_effect_models import MiscastIlluminationKind
from towr.domain.miscast_effect_models import MiscastFoodState
from towr.domain.pc_sunlight_blindness_models import PcZoneIllumination
from towr.domain.pc_mount_models import CombatMount, RiderKind
from towr.domain.pc_necromancy_item_models import PcBloodVial, PcThinkingSkull, PcSkullOrder, PcSkullStrike
from towr.domain.pc_raise_dead_models import RaiseDeadBody, RaiseDeadCorruption, RaiseDeadOrder, SkeletonOrder, SkeletonWeapon
from towr.domain.pc_bilocation_models import BilocationBody, InitialSpellBody, PcBilocation, PcBilocationPortalSide, PcBilocationTurn
from towr.domain.faith_undead_prayer_models import PortalSide, UndeadMind
from towr.domain.movement_models import MovementSpeed
from towr.domain.undead_creature_models import UndeadCreature, UndeadForm
from towr.domain.pc_spatial_illusion_models import (
    BeastSceneAction, PcCrystalColumn, PcShimmeringBeast, PcShimmeringBeastAction,PcShimmeringTwin, ShimmeringBeastSize,
)
from towr.domain.pc_social_illusion_models import (
    PcFriendlyFace, PcFoolsGold, PcGlamour, PcSocialIllusionCheck, PcSocialIllusionInspection,
)
from towr.domain.pc_improvised_spell_models import (
    ImprovisedArea, ImprovisedCondition, ImprovisedTier, PcImprovisedSpell,
    PettyAreaTargets, PettyDuration, PettyEffect, PettyHazard, PettyHazardTrigger,
)
from towr.domain.test_models import Skill, TestProfile


def _spite(row):
    return PcSpite(**dict(row, willpower=TestProfile(**row['willpower']) if 'willpower' in row else None))


def _observation(row):
    bargain = row.get('bargain')
    return PcArcaneObservation(**dict(row, kind=ArcaneObservationKind(row['kind']),
        skill=Skill(row['skill']) if 'skill' in row else None,
        bargain=SpiteBargain(**_spoken_line(bargain)) if bargain is not None else None))


def _spoken_line(row):
    if 'speech_intent' not in row:
        return row
    return dict(row,speech_intent=PcSpeechIntent(**row['speech_intent']))


def _spell(row):
    hazard = row.get('hazard')
    duration = row.get('duration')
    return PcImprovisedSpell(**dict(row, effect=PettyEffect(row['effect']), range=SpellRange(row['range']),
        tier=ImprovisedTier(row['tier']), area=ImprovisedArea(row['area']) if 'area' in row else None,
        additional_conditions=tuple(ImprovisedCondition(Condition(item['condition']), item.get('serious', False))
            for item in row.get('additional_conditions', ())),
        extra_zones=tuple(row.get('extra_zones', ())),
        area_targets=PettyAreaTargets(row['area_targets']) if 'area_targets' in row else None,
        profile_defeat_disposition=NpcDefeatDisposition(row['profile_defeat_disposition'])
            if 'profile_defeat_disposition' in row else None,
        hazard=None if hazard is None else _hazard(hazard),
        duration=None if duration is None else PettyDuration(**dict(duration,
            accessible_actor_ids=tuple(duration.get('accessible_actor_ids', ())))),
        condition=Condition(row['condition']) if 'condition' in row else None))


def _hazard(row):
    return PettyHazard(**dict(row, avoidance_skill=Skill(row['avoidance_skill']),
        failure_conditions=tuple(Condition(value) for value in row.get('failure_conditions', ())),
        profile_defeat_disposition=NpcDefeatDisposition(row['profile_defeat_disposition'])
            if row.get('profile_defeat_disposition') is not None else None,
        triggers=tuple(PettyHazardTrigger(value) for value in row.get('triggers', ()))))


def _combustible(row):
    return PcCombustibleObject(**dict(row,hazard=_hazard(row['hazard']) if 'hazard' in row else None))


def _fire_zone(row):
    return PcFireZone(**dict(row,hazard=_hazard(row['hazard'])))


def _wind_shelter(row):
    return PcWindShelter(**row)


def _dispel_access(row):
    return PcRuntimeDispelAccess(**dict(row, spell=PcSpellId(row['spell']),
        accessible_actor_ids=tuple(row['accessible_actor_ids'])))


def _ignite_missiles(row):
    return PcIgniteMissilesBatch(**dict(row, ammunition=PcAmmunitionKind(row['ammunition'])))


def _smash(row):
    return PcSmashObject(**dict(row, thresholds=tuple(
        PcSmashThreshold(item['minimum_potency'],PcSmashDamage(item['damage'])) for item in row['thresholds'])))


def _rust(row):
    return PcRustObject(**dict(row,kind=RustObjectKind(row['kind'])))


def _environment_zone(row):
    return PcEnvironmentZone(**dict(row,comfort=ComfortMode(row['comfort']) if 'comfort' in row else None))


def _environment_boundary(row):
    return PcEnvironmentBoundary(**dict(row,moment=EnvironmentMoment(row['moment'])))


def _weather_hazard(row):
    return PcWeatherHazard(**dict(row,kind=WeatherKind(row['kind']),hazard=_hazard(row['hazard'])))


def _spring_site(row):
    return PcSpringSite(**dict(row,downhill_zones=tuple(row.get('downhill_zones',()))))


def _water_need(row):
    return PcWaterNeed(**dict(row,hazard=_hazard(row['hazard']) if 'hazard' in row else None))


def _earth_spirit_order(row):
    disposition = row.get('profile_defeat_disposition')
    return PcEarthSpiritOrder(**dict(row,kind=EarthSpiritOrderKind(row['kind']),
        hazard_triggers=tuple(PettyHazardTrigger(value) for value in row.get('hazard_triggers',())),
        profile_defeat_disposition=NpcDefeatDisposition(disposition) if disposition is not None else None))


def _crystal_column(row):
    return PcCrystalColumn(**dict(row,informed_actor_ids=tuple(row.get('informed_actor_ids',())),
        known_shots=tuple(tuple(pair) for pair in row.get('known_shots',()))))


def _changeling(row):
    from towr.domain.pc_changeling_models import ChangelingDisguise,ChangelingObservation
    return ChangelingDisguise(**dict(row,observations=tuple(ChangelingObservation(**item) for item in row.get('observations',()))))


def _shimmering_beast(row):
    return PcShimmeringBeast(**dict(row,size=ShimmeringBeastSize(row['size'])))


def _shimmering_beast_action(row):
    return PcShimmeringBeastAction(**dict(row,kind=BeastSceneAction(row['kind'])))


def _undead_creature(row):
    return UndeadCreature(**dict(row, mind=UndeadMind(row['mind']),
        form=UndeadForm(row['form']) if 'form' in row else None,
        speed=MovementSpeed(row['speed']) if 'speed' in row else None))


def _necromancy_corpse(row):
    raising = row.get('raising')
    return PcNecromancyCorpse(**dict(row, ritual_access_actor_ids=tuple(row['ritual_access_actor_ids']),
        dying_actions=tuple(row.get('dying_actions', ())), raising=None if raising is None else RaiseDeadBody(
            SkeletonWeapon(raising['weapon']), SkeletonOrder(**raising['order']),
            tuple(MiraclePortalSide(side['boundary_id'], PortalSide(side['side']))
                for side in raising.get('portal_sides', ())), tuple(raising.get('close_actor_ids', ())))))


def _blood_vial(row):
    fields = dict(row)
    if 'corruption_degree' in fields:
        fields['corruption_degree'] = ChaosExposureDegree(fields['corruption_degree'])
    return PcBloodVial(**fields)


def _initial_body(row):
    return dict(row,body=BilocationBody(row['body'])) if 'body' in row else row


ARCANE_SCENE_FIELDS = (('spites', _spite), ('arcane_observations', _observation), ('improvised_spells', _spell),
    ('miscast_recast_targets', lambda row: PcMiscastRecastTarget(**dict(row,
        target_ids=tuple(row.get('target_ids', ())), zones=tuple(row.get('zones', ())),
        recipient_bodies=tuple(PcRecastRecipientBody(body['actor_id'],BilocationBody(body['body']))
            for body in row.get('recipient_bodies', ()))))),
    ('miscast_small_objects', lambda row: PcMiscastSmallObject(**row)),
    ('arcane_spills', lambda row: PcArcaneSpill(**row)),
    ('feared_foes', lambda row: PcFearedFoe(**dict(row,
        informed_observer_ids=tuple(row.get('informed_observer_ids',()))))),
    ('food_stocks', lambda row: PcFoodStock(**dict(row,state=MiscastFoodState(row['state'])))),
    ('unnatural_weather', lambda row: PcUnnaturalWeather(**dict(row,zones=tuple(row['zones']),
        hazard_ids=tuple(row.get('hazard_ids',()))))),
    ('illumination', lambda row: PcZoneIllumination(**dict(row,kind=MiscastIlluminationKind(row['kind'])))),
    ('undead_creatures', _undead_creature),
    ('wind_shelters', _wind_shelter), ('combustible_objects', _combustible), ('initial_burning_actors', lambda row: PcInitialBurningActor(**_initial_body(row))), ('fire_zones', _fire_zone),
    ('runtime_dispel_access', _dispel_access), ('ignite_missiles', _ignite_missiles), ('smash_objects', _smash),
    ('rust_objects', _rust), ('environment_zones', _environment_zone),
    ('environment_boundaries', _environment_boundary), ('weather_hazards', _weather_hazard),
    ('spring_sites', _spring_site), ('water_needs', _water_need), ('earth_spirit_orders', _earth_spirit_order),
    ('changelings',lambda row: _changeling(row)),
    ('crystal_columns',_crystal_column), ('shimmering_beasts',_shimmering_beast), ('shimmering_twins',lambda row: PcShimmeringTwin(**row)),
    ('shimmering_beast_actions',_shimmering_beast_action),
    ('friendly_faces',lambda row: PcFriendlyFace(**dict(row,body=InitialSpellBody(row['body']) if 'body' in row else None))),
    ('fools_gold',lambda row: PcFoolsGold(**row)),
    ('glamours',lambda row: PcGlamour(**dict(row,body=InitialSpellBody(row['body']) if 'body' in row else None))),
    ('social_illusion_checks',lambda row: PcSocialIllusionCheck(**dict(row,spell=PcSpellId(row['spell'])))),
    ('social_illusion_inspections',lambda row: PcSocialIllusionInspection(**dict(row,spell=PcSpellId(row['spell'])))),
    ('apparitions',lambda row: PcApparition(**dict(row,reaction=ApparitionReaction(row['reaction']),
        imagined_wound_dice=tuple(row.get('imagined_wound_dice',())),
        body=InitialSpellBody(row['body']) if 'body' in row else None))),
    ('apparition_help',lambda row: PcApparitionHelp(**_initial_body(row))),
    ('initial_pit_burials',lambda row: PcInitialPitFact(**_initial_body(row))),
    ('throw_voices',lambda row: PcThrowVoice(**dict(row,listener_ids=tuple(row['listener_ids'])))),
    ('necromancy_corpses', _necromancy_corpse),
    ('age_facts', lambda row: PcAgeFact(**row)),
    ('initial_ageing', lambda row: PcInitialAgeingFact(**dict(_initial_body(row),dice=tuple(row['dice'])))),
    ('initial_stolen_voices', lambda row: PcInitialStolenVoice(**row)),
    ('spectral_steeds', lambda row: PcSpectralSteed(**dict(row, mount=CombatMount(row['mount']),
        rider_kind=RiderKind(row['rider_kind']) if 'rider_kind' in row else None,
        portal_sides=tuple(MiraclePortalSide(side['boundary_id'],PortalSide(side['side']))
            for side in row.get('portal_sides',()))))),
    ('seances', lambda row: PcSeance(**dict(row, questions=tuple(PcSeanceQuestion(**_spoken_line(question))
        for question in row['questions'])))),
    ('blood_vials', _blood_vial),
    ('thinking_skulls', lambda row: PcThinkingSkull(**row)),
    ('skull_orders', lambda row: PcSkullOrder(**row)),
    ('skull_strikes', lambda row: PcSkullStrike(**row)),
    ('raise_dead_orders', lambda row: RaiseDeadOrder(**dict(row, order=SkeletonOrder(**row['order'])))),
    ('raise_dead_corruption', lambda row: RaiseDeadCorruption(**dict(row, degree=ChaosExposureDegree(row['degree'])))),
    ('bilocations',lambda row: PcBilocation(**dict(row,turns=tuple(
        PcBilocationTurn(turn['round_number'],BilocationBody(turn['physical_body'])) for turn in row['turns']),
        second_portal_sides=tuple(PcBilocationPortalSide(side['boundary_id'],PortalSide(side['side']))
            for side in row.get('second_portal_sides',()))))))


def parse_arcane_scene(raw, *, path, error_type):
    values = {key: tuple(build_value(error_type, f'{path}/{key}/{index}', parser, row)
        for index, row in enumerate(raw.get(key, ())))
        for key, parser in ARCANE_SCENE_FIELDS}
    if 'daemon_rifts' in raw:
        from towr.adapters._faith_reinforcement_json import _npc
        from towr.domain.miscast_effect_models import MiscastDaemonInitialCourse
        from towr.domain.pc_daemon_rift_models import PcDaemonRift

        def parse_daemon(row, item_path):
            return PcDaemonRift(row['caster_id'], row['gm_confirmation_id'],
                _npc(row['npc'], path=item_path+'/npc', error_type=error_type), row['zone'],
                MiscastDaemonInitialCourse(row['course']), NpcDefeatDisposition(row['profile_defeat_disposition']),
                NpcDefeatDisposition(row['manifestation_defeat_disposition']),
                tuple(row.get('close_actor_ids', ())), tuple(MiraclePortalSide(side['boundary_id'], PortalSide(side['side']))
                    for side in row.get('portal_sides', ())))

        values['daemon_rifts'] = tuple(build_value(error_type, f'{path}/daemon_rifts/{index}',
            parse_daemon, row, f'{path}/daemon_rifts/{index}') for index, row in enumerate(raw['daemon_rifts']))
    if 'fascinating_rifts' in raw:
        from towr.domain.pc_fascinating_rift_models import PcFascinatingRift, PcRiftEmergence, PcRiftRestraint

        def parse_rift(row):
            return PcFascinatingRift(row['caster_id'], row['gm_confirmation_id'], row['zone'],
                tuple(row['witness_ids']), tuple(PcRiftRestraint(**item) for item in row.get('restraints', ())),
                None if 'emergence' not in row else PcRiftEmergence(**row['emergence']))

        values['fascinating_rifts'] = tuple(build_value(error_type, f'{path}/fascinating_rifts/{index}',
            parse_rift, row) for index, row in enumerate(raw['fascinating_rifts']))
    if 'miscast_hazard' in raw:
        row = raw['miscast_hazard']
        values['miscast_hazard'] = build_value(error_type, f'{path}/miscast_hazard', lambda: PcMiscastHazard(
            row['gm_confirmation_id'], tuple(PettyHazardTrigger(value) for value in row['triggers']),
            NpcDefeatDisposition(row['profile_defeat_disposition']),
            tuple(Condition(value) for value in row.get('failure_conditions', ()))))
    return values


def arcane_scene_document(scene):
    values = {key: [{name: value for name, value in asdict(row).items()
        if value is not None and (name not in ('fire','hazard_triggers','second_portal_sides','portal_sides','initially_mounted','imagined_wound_dice',
            'extra_wound_die','additional_conditions','additional_wounds','recipient_bodies') or value)}
        for row in getattr(scene, key)] for key, _ in ARCANE_SCENE_FIELDS
        if getattr(scene, key)}
    for row in values.get('arcane_observations',()):
        if 'bargain' in row:
            _omit_empty_speech_intent(row['bargain'])
    for row in values.get('seances',()):
        for question in row['questions']:
            _omit_empty_speech_intent(question)
            if question['replacement_answer'] is None:
                del question['replacement_answer']
    if scene.daemon_rifts:
        from towr.adapters._faith_reinforcement_json import _npc_document

        values['daemon_rifts'] = [dict(caster_id=row.caster_id, gm_confirmation_id=row.gm_confirmation_id,
            npc=_npc_document(row.npc), zone=row.zone, course=row.course.value,
            profile_defeat_disposition=row.profile_defeat_disposition.value,
            manifestation_defeat_disposition=row.manifestation_defeat_disposition.value,
            close_actor_ids=list(row.close_actor_ids), portal_sides=[asdict(side) for side in row.portal_sides])
            for row in scene.daemon_rifts]
    if scene.fascinating_rifts:
        values['fascinating_rifts'] = [{key: value for key, value in asdict(row).items() if value is not None}
            for row in scene.fascinating_rifts]
    if scene.miscast_hazard is not None:
        values['miscast_hazard'] = asdict(scene.miscast_hazard)
    return values


def _omit_empty_speech_intent(row):
    intent = row.get('speech_intent')
    if intent is None:
        row.pop('speech_intent',None)
    elif intent['truthful_replacement'] is None:
        del intent['truthful_replacement']
