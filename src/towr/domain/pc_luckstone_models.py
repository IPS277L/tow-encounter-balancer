"""The actual actor's declared Luckstone uses and immutable combat receipts."""
from dataclasses import replace

from towr.domain.condition_models import Condition
from towr.domain.talisman_models import TalismanKind
from towr.domain.test_models import LuckstoneUse, TestRequest, TestResult, _expected_initial_roll_parameters


def _owner(state, actor):
    from towr.domain.pc_bilocation_combat import bilocation_body_owners
    return bilocation_body_owners(state).get(actor, actor)


def _active_source(state, actor):
    from towr.domain.pc_talisman_models import actor_talisman
    source = actor_talisman(state, actor)
    return source if source is not None and source.kind is TalismanKind.LUCKSTONE else None


def _has_declared_uses(state):
    # No receipt traversal for the overwhelmingly common no-item encounter.
    descriptions = (*state.source.party,
        *(row.definition.generated_components for row in state.source.npc_sources),
        *(row.source.npc for row in getattr(state,'reinforcements',())))
    return any(getattr(getattr(row, 'talisman', None), 'uses', ()) for row in descriptions)


def _dawn_boundaries(scene):
    from towr.domain.pc_elemental_weather_models import EnvironmentMoment
    return () if scene is None else tuple(row for row in scene.environment_boundaries
        if row.moment in (EnvironmentMoment.DAWN,EnvironmentMoment.SUNRISE))


def validate_luckstone_dawns(sources, scene):
    """One actual calendar day even when both dawn and sunrise are named."""
    boundaries = {row.id:row.round_number for row in _dawn_boundaries(scene)}
    for source in sources:
        if source is None or not source.uses:
            continue
        by_round = {}
        for row in source.uses:
            if row.dawn_id is None:
                continue
            if row.dawn_id not in boundaries:
                raise ValueError('Luckstone use requires a declared dawn or sunrise in the actual scene')
            round_number = boundaries[row.dawn_id]
            by_round[round_number] = by_round.get(round_number,0)+row.count
        if any(count > 3 for count in by_round.values()):
            raise ValueError('Luckstone declarations exceed three dice for the same actual dawn')


def validate_scenario_luckstone_dawns(scenario):
    descriptions = (*scenario.party,*(row.definition.generated_components for row in scenario.npc_sources))
    if scenario.battlefield is not None:
        descriptions += tuple(row.npc for row in scenario.battlefield.daemon_rifts)
        context = scenario.battlefield.faith_context
        if context is not None:
            descriptions += tuple(row.npc for offer in context.miracle_offers for row in offer.reinforcements)
    validate_luckstone_dawns((getattr(row,'talisman',None) for row in descriptions),scenario.battlefield)


def _dawn_round(state, dawn_id=None):
    boundaries = _dawn_boundaries(state.source.battlefield)
    if dawn_id is not None:
        return next((row.round_number for row in boundaries if row.id == dawn_id),None)
    return max((row.round_number for row in boundaries if row.round_number <= state.round_state.round_number),default=0)


def _actual_results(proof):
    seen = {}
    for row in _evidence(proof):
        if type(row) is TestResult and row.trace.luckstone is not None:
            key = row.trace.request_id, row.trace.luckstone.actor_id
            previous = seen.setdefault(key, row)
            if previous != row:
                raise ValueError('Luckstone receipt aliases a different actual Test')
    return tuple(seen.values())


def _evidence(proof):
    from towr.domain.pc_oath_models import oath_step_evidence
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_terrain_models import PcTerrainTraversalProof
    from towr.domain.pc_battlefield_manoeuvre_models import PcBattlefieldChargeProof, PcBattlefieldRunProof, PcBattlefieldCarefulProof
    from towr.domain.pc_water_movement_models import PcWaterSwimmingProof
    from towr.domain.pc_interceptor_movement_models import PcInterceptorTerrainProof
    from towr.domain.pc_pit_of_despair_models import PcPitRelease
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_medical_models import PcMedicalTreatmentProof
    from towr.domain.pc_musician_effect_models import PcMusicianActionProof
    from towr.domain.pc_give_ground_models import PcGiveGroundProof, PcAfterGiveGroundProof
    from towr.domain.pc_briarroot_models import PcBriarrootProof
    from towr.domain.pc_brawn_displacement_models import PcBrawnShoveProof
    proof = pc_melee_proof_event(proof)
    if type(proof) in (PcGiveGroundProof,PcAfterGiveGroundProof,PcBriarrootProof,PcBrawnShoveProof):
        return ()  # Retain earlier Attack receipts, but no Test is rolled again.
    if type(proof) is PcTerrainTraversalProof:
        return (proof.result.athletics_test_request,proof.result.athletics_test_result)
    if type(proof) is PcBattlefieldChargeProof:
        return (proof.result.source_request.athletics_test,proof.result.athletics_test_result)
    if type(proof) is PcBattlefieldRunProof and proof.extension_result is not None:
        return (proof.extension_request.athletics_test,proof.extension_result.athletics_test_result)
    if type(proof) is PcBattlefieldCarefulProof:
        return (proof.result.awareness_test_request,proof.result.awareness_test_result)
    from towr.domain.pc_silver_horn_models import PcSilverHornActionProof,PcSilverHornTerrainProof
    if type(proof) in (PcWaterSwimmingProof,PcInterceptorTerrainProof,PcSilverHornActionProof,PcSilverHornTerrainProof):
        receipt = proof.fate.result
        return (receipt.source.test,receipt.test)
    if type(proof) is PcPitRelease:
        return (proof.test,)
    if type(proof) is PcMagicEffectProof:
        return (proof.result,)
    if type(proof) is PcMedicalTreatmentProof:
        return (proof.request.test,proof.execution.resolution.test_result)
    if type(proof) is PcMusicianActionProof:
        return (proof.result.source_request.leadership_test,proof.result.test_result)
    return oath_step_evidence(proof)


def luckstone_spent_from_history(state, actor):
    """One stock for the whole identity, including both Bilocation bodies."""
    return tuple(result for proof in state.history for result in _actual_results(proof)
        if result.trace.luckstone.actor_id == actor)


def prepare_luckstone_test(state, actor, test):
    """Read the exact declaration after ordinary Test modifiers are prepared."""
    if test.luckstone is None and not _has_declared_uses(state):
        return test
    owner = _owner(state, actor)
    source = _active_source(state, owner)
    if test.luckstone is not None:
        test = replace(test, luckstone=None)
    if source is None or not source.uses or test.automatic_failure_rule_id is not None:
        return test
    declaration = next((row for row in source.uses if row.test_id == test.id), None)
    if declaration is None:
        return test
    current_day = _dawn_round(state)
    declared_day = 0 if declaration.dawn_id is None else _dawn_round(state,declaration.dawn_id)
    if declared_day != current_day:
        return test
    from towr.domain.pc_medical_models import effective_medical_injury
    if effective_medical_injury(state, actor).conditions.has(Condition.DRAINED):
        return test
    spent = luckstone_spent_from_history(state, owner)
    if any(row.trace.request_id == test.id for row in spent):
        return test
    current_ids = {row.test_id for row in source.uses if (
        0 if row.dawn_id is None else _dawn_round(state,row.dawn_id)) == current_day}
    budget = source.initial_lucky_dice if current_day == 0 else 3
    if declaration.count + sum(row.trace.luckstone.count for row in spent
            if row.trace.request_id in current_ids) > budget:
        raise ValueError('Luckstone daily stock is exhausted')
    if _expected_initial_roll_parameters(test)[5] + declaration.count > test.profile.maximum_dice:
        return test
    return replace(test, luckstone=LuckstoneUse(declaration.count, declaration.timing, actor_id=owner))


def validate_luckstone_step(state, proof):
    """Readmit each actual rolled use against the encountered owner's stock."""
    from towr.domain.pc_oath_models import native_test_actor, oath_test_request
    from towr.domain.pc_melee_result_models import pc_melee_proof_event
    from towr.domain.pc_magic_models import PcMagicEffectProof
    from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
    from towr.domain.pc_pit_of_despair_models import PcPitRelease, pit_release_source
    from towr.domain.pc_screaming_skull_models import PcSkullAttackProof
    proof = pc_melee_proof_event(proof)
    results = _actual_results(proof)
    if not results:
        return
    requests = {row.id: row for row in _evidence(proof) if type(row) is TestRequest}
    for actual in results:
        use = actual.trace.luckstone
        if type(use) is not LuckstoneUse:
            raise TypeError('native Luckstone receipt must retain its exact typed declaration')
        replace(use)
        request = requests.get(actual.trace.request_id)
        if type(proof) is PcMagicEffectProof:
            task = proof.task
            actor = task.target_id
            if task.kind is PcMagicTaskKind.RECAST_SMASH_RESISTANCE:
                from towr.domain.pc_smash_models import recast_smash_holder_test,_current_holder
                target,request = recast_smash_holder_test(state,task)
                actor = _current_holder(state,target)
            elif task.kind is PcMagicTaskKind.PIT_RESISTANCE:
                from towr.domain.pc_pit_of_despair_models import pit_test
                request = pit_test(state,task)
            elif task.kind is PcMagicTaskKind.RALLY:
                from towr.domain.pc_formal_buff_models import rally_test
                request = rally_test(state,task)
            elif task.kind is PcMagicTaskKind.CURSE_RESISTANCE:
                from towr.domain.pc_cowardly_flight_models import curse_resistance
                request = curse_resistance(state,task).test
            elif task.kind is PcMagicTaskKind.MIND_RAZOR_RESISTANCE:
                from towr.domain.pc_illusion_spell_models import mind_razor_test
                request = mind_razor_test(state,task)
            elif task.kind is PcMagicTaskKind.MISCAST_RIFT_WITNESS:
                from towr.domain.pc_fascinating_rift_models import fascinating_rift_test
                request = fascinating_rift_test(state,task)
            elif task.kind is PcMagicTaskKind.SPELL_HAZARD:
                from towr.domain.pc_magic_models import magic_hazard_test
                request = magic_hazard_test(state,task)
        elif type(proof) is PcPitRelease:
            actor = proof.actor_id
            _,_,request = pit_release_source(state)
        elif type(proof) is PcSkullAttackProof:
            actor = proof.order.target_id if actual is proof.result.defender_test else None
        else:
            from towr.domain.pc_faith_oath_models import faith_oath_tests
            direct = faith_oath_tests(proof)
            if direct is not None:
                actor = next((owner for owner,source,_ in direct if source.id == actual.trace.request_id),None)
            else:
                actor = native_test_actor(state, proof, actual.trace.request_id)
                if actor is None:
                    actor = getattr(proof,'actor_id',None)
        if actor is None or _owner(state, actor) != use.actor_id:
            raise ValueError('Luckstone receipt cannot borrow another actor\'s actual Test')
        if request is None:
            raise ValueError('Luckstone receipt lost its actual prepared Test')
        request = oath_test_request(proof, request)
        expected = prepare_luckstone_test(state,actor,request)
        if expected.luckstone != use or request.luckstone != use:
            raise ValueError('Luckstone receipt changed its declared use or spent it twice')
