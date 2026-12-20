"""Source-bound repeated-Stagger defeat; original Goblin equipment stays separate."""
from towr.domain.pc_demigryph_models import pc_kernel_attack_types
from dataclasses import replace

from towr.domain.injury_models import (
    MinionStaggerDefeatCause,MinionStaggerDefeatResult,MinionStaggerDefeatOutcome,
    MinionStaggerDefeatSpec,
)
from towr.domain.pc_npc_ability_models import pc_npc_stagger_defeat_spec


def _stagger_defeat_spec(state,target):
    from towr.domain.pc_actor_models import pc_actor_npc_snapshot
    snapshot=pc_actor_npc_snapshot(state,target)
    if target in state.source.npc_activation_order:
        spec=pc_npc_stagger_defeat_spec(snapshot.definition)
        if spec is not None and spec.outcome is MinionStaggerDefeatOutcome.FLED:return spec
    from towr.domain.pc_undead_minion_models import pc_undead_minion_source
    from towr.domain.undead_minion_models import undead_minion_stagger_defeat_spec
    undead=pc_undead_minion_source(state,target)
    if undead is not None:return undead_minion_stagger_defeat_spec(undead,target)
    if target in state.source.npc_activation_order:
        raise ValueError('Minion defeat requires its actual Dirty Coward or Undead Minion source')
    from towr.domain.pc_companion_effect_models import companion_profile
    from towr.domain.pc_undead_minion_models import pc_undead_minion_source
    from towr.domain.undead_minion_models import undead_minion_stagger_defeat_spec
    profile=companion_profile(state,target)
    source=pc_undead_minion_source(state,target)
    if not profile.undead or source is None:
        raise ValueError('companion destruction requires its actual canonical Undead Minion source')
    return undead_minion_stagger_defeat_spec(source,target)


def validate_pc_minion_defeat_equipment(state) -> None:
    routed={}
    route_kinds={}
    acknowledged=set()
    from towr.domain.pc_melee_result_models import PcMinionStaggerDefeatProof
    from towr.domain.pc_demigryph_models import pc_kernel_resolution
    from towr.domain.pc_warped_form_models import PcWarpedFormTargetProof,PcWarpedFormMinionDefeatProof
    from towr.domain.pc_cleaving_blow_models import PcCleavingTargetProof,PcCleavingMinionDefeatProof
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.pc_drowned_prayer_models import PcDrownedPrayerEffect,PcDrownedMinionDefeatProof,drowned_minion_receipt
    from towr.domain.pc_magic_minion_models import magic_minion_effects,PcMagicMinionDefeatAck
    magic_effects=magic_minion_effects(state.history)
    magic_routed={}
    magic_acknowledged=set()
    attack_types=pc_kernel_attack_types()
    for index,proof in enumerate(state.history):
        if type(proof) is PcMagicMinionDefeatAck:
            target=proof.target_id
            if proof.effect_id in magic_acknowledged or proof.effect_id not in magic_routed:
                raise ValueError('Magic equipment ACK lost its one actual preceding non-Wound effect')
            if proof.effect.result.minion_stagger_defeat!=magic_routed[proof.effect_id]:
                raise ValueError('Magic equipment ACK replaced its actual source result')
            magic_acknowledged.add(proof.effect_id)
            acknowledged.add(target)
            continue
        if any(proof is row for row in magic_effects):
            defeat=proof.result.minion_stagger_defeat;target=proof.task.target_id
            spec=_stagger_defeat_spec(state,target)
            expected=MinionStaggerDefeatCause(proof.task.id+':minion-stagger-defeat',target,spec.rule_id,outcome=spec.outcome)
            if defeat.cause!=expected or defeat.state!=proof.result.state or proof.task.id in magic_routed:
                raise ValueError('Magic Minion defeat changed its actual effect/target/package or repeated a defeat')
            magic_routed[proof.task.id]=defeat
            routed[target]=defeat;route_kinds[target]='magic'
            continue
        wave=type(proof) in (PcWarpedFormTargetProof,PcCleavingTargetProof)
        attack=type(proof) in attack_types
        drowned=type(proof) is PcPrayerEffectProof and type(proof.effect) is PcDrownedPrayerEffect
        result=proof.effect.impact if drowned else proof.result if wave else pc_kernel_resolution(proof) if attack else None
        if result is not None and result.minion_stagger_defeat is not None:
            defeat=result.minion_stagger_defeat
            if type(defeat) is not MinionStaggerDefeatResult:
                raise TypeError('repeated-Stagger defeat requires its exact typed result')
            replace(defeat)
            target=proof.effect.result.source.target_id if drowned else proof.request.target_id
            spec=_stagger_defeat_spec(state,target)
            actual_spec=(proof.effect.impact_request.minion_stagger_defeat if drowned else
                proof.request.minion_stagger_defeat if wave else proof.request.kernel_request.minion_stagger_defeat)
            if type(actual_spec) is not MinionStaggerDefeatSpec:
                raise TypeError('repeated-Stagger defeat requires its actual typed request source')
            replace(actual_spec)
            identifier=proof.effect.impact_request.id if drowned else proof.request.id if wave else proof.request.kernel_request.id
            expected=MinionStaggerDefeatCause(identifier+':minion-stagger-defeat',target,spec.rule_id,
                outcome=spec.outcome)
            actual_state=result.state if wave or drowned else result.target_state
            if (defeat.cause!=expected or target in routed or actual_spec!=spec
                    or actual_state!=defeat.state):
                raise ValueError('repeated-Stagger defeat changed its actual target/source/outcome or repeated a defeat')
            routed[target]=defeat
            route_kinds[target]='drowned' if drowned else ('cleaving' if type(proof) is PcCleavingTargetProof else 'wave') if wave else 'attack'
        elif type(proof) is PcDrownedMinionDefeatProof:
            _,actual=drowned_minion_receipt(state.history[:index],proof)
            target=proof.target_id
            if (target in acknowledged or target not in routed or route_kinds[target]!='drowned'
                    or routed[target]!=actual or routed[target].cause!=proof.cause):
                raise ValueError('Drowned defeat ACK lacks its one actual paid non-Wound source')
            acknowledged.add(target)
        elif type(proof) is PcWarpedFormMinionDefeatProof:
            replace(proof)
            target=proof.target_id
            if target in acknowledged or target not in routed or route_kinds[target]!='wave':
                raise ValueError('wave defeat acknowledgement lacks its one actual preceding target')
            if routed[target].request_id!=proof.activation_id+':target:'+target+':minion-stagger-defeat':
                raise ValueError('wave defeat acknowledgement changed its activation source')
            acknowledged.add(target)
        elif type(proof) is PcCleavingMinionDefeatProof:
            replace(proof)
            target=proof.target_id
            if target in acknowledged or target not in routed or route_kinds[target]!='cleaving':
                raise ValueError('Cleaving defeat acknowledgement lacks its one actual preceding target')
            if (routed[target].request_id!=proof.wave_id+':target:'+target+':minion-stagger-defeat'
                    or proof.source!=routed[target].cause):
                raise ValueError('Cleaving defeat acknowledgement changed its actual wave source')
            acknowledged.add(target)
        elif type(proof) is PcMinionStaggerDefeatProof:
            if type(proof.source) is not MinionStaggerDefeatCause:
                raise TypeError('defeat acknowledgement requires its typed actual cause')
            replace(proof.source)
            target=proof.source.target_id
            if (target in acknowledged or target not in routed or route_kinds[target]!='attack'
                    or routed[target].cause!=proof.source):
                raise ValueError('defeat acknowledgement is detached, duplicated or precedes its actual source')
            acknowledged.add(target)
    for target,defeat in routed.items():
        count=state.pending.count(defeat.cause)
        expected=0 if route_kinds[target]=='magic' else int(target not in acknowledged)
        if count!=expected:
            raise ValueError('repeated-Stagger defeat must await or consume exactly one actual acknowledgement')
    from towr.domain.pc_last_rites_models import pc_last_rites_cleared_actor_ids
    acknowledged.update(pc_last_rites_cleared_actor_ids(state))
    for enemy,old in zip(state.enemies,state.source.npc_sources,strict=True):
        target=enemy.state.actor_id
        defeat=routed.get(target)
        from towr.domain.injury_models import ProfileDecapitationCause,ProfileDirectDeathCause,ProfileInjuryState,LastRitesMinionDestructionCause,ProfileCriticalDeathCause
        from towr.domain.injury_models import CharacterInjuryState
        cause=None if type(enemy.state.injury) is CharacterInjuryState else enemy.state.injury.defeat_cause
        if type(cause) is LastRitesMinionDestructionCause:
            from towr.domain.pc_last_rites_models import validate_pc_last_rites_minion_equipment
            if validate_pc_last_rites_minion_equipment(state,target,cause):acknowledged.add(target)
        elif type(cause) is ProfileCriticalDeathCause:
            from towr.domain.pc_profile_critical_models import profile_critical_death_receipt
            result=profile_critical_death_receipt(state.history,target,cause)
            if result.state!=enemy.state.injury:
                raise ValueError('Critical death changed its actual unchanged profile Wounds or Conditions')
        elif type(cause) is ProfileDirectDeathCause:
            from towr.domain.pc_magic_models import PcMagicEffectProof,PcMiscastRollProof,_ReplayD10
            from towr.domain.pc_magic_miscast_plan import PcMagicTaskKind
            from towr.domain.magic_models import MiscastTableEntryId
            from towr.rules.miscast_resolution import resolve_miscast_roll
            from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
            death=next((proof for proof in reversed(state.history) if type(proof) is PcMagicEffectProof
                and proof.task.id==cause.source_id and proof.task.target_id==target
                and proof.task.kind is PcMagicTaskKind.DEATH),None)
            roll=next((proof for proof in reversed(state.history) if type(proof) is PcMiscastRollProof
                and proof.request.target_id==target
                and proof.result.entry.id is MiscastTableEntryId.CATASTROPHIC_DEATH
                and death is not None and death.task.id==proof.result.request_id+':effect:0:death:'+target),None)
            from towr.domain.pc_pit_of_despair_models import PIT_RULE_ID, PcPitDeadline
            deadline=next((proof for proof in state.history if type(proof) is PcPitDeadline
                and proof.burial.actor_id==target and cause.source_id==proof.id+':death'
                and cause.rule_id == PIT_RULE_ID),None)
            from towr.domain.pc_necromancy_models import DESTROY_UNDEAD_RULE_ID, destroy_undead_cast
            destruction = None
            if cause.rule_id == DESTROY_UNDEAD_RULE_ID:
                death = next((proof for proof in reversed(state.history) if type(proof) is PcMagicEffectProof
                    and proof.task.id == cause.source_id and proof.task.target_id == target
                    and proof.task.kind is PcMagicTaskKind.DESTROY_UNDEAD and proof.result is None), None)
                if death is not None:
                    destruction = destroy_undead_cast(state.history, death.task)
            if roll is not None and cause.rule_id != 'RULE-MISCAST-TABLE:catastrophic_death':
                raise ValueError('direct NPC Miscast death changed its fatal rule')
            if (death is None or (roll is None and deadline is None and destruction is None)
                    or type(death.previous_injury) is not ProfileInjuryState
                    or death.previous_injury.defeated
                    or enemy.state.injury!=replace(death.previous_injury,defeated=True,defeat_cause=cause)):
                raise ValueError('direct NPC death lacks its actual live body and fatal source')
            if roll is not None:
                dice=_ReplayD10(roll.result.roll_values)
                expected_roll=resolve_miscast_roll(roll.request,roll.result.state,dice);dice.exhausted()
                if roll.result!=expected_roll:raise ValueError('direct NPC death changed its actual Miscast roll')
                validate_pc_melee_source_types(roll.result,expected_roll)
        elif type(cause) is ProfileDecapitationCause:
            from towr.domain.pc_melee_result_models import PcAttackProof
            from towr.domain.pc_demigryph_models import pc_kernel_resolution
            actual=next((proof for proof in state.history if type(proof) in pc_kernel_attack_types()
                and proof.request.target_id==target
                and proof.request.kernel_request.id+':wound'==cause.source_id),None)
            if (actual is None or actual.request.kernel_request.fixed_character_wound is None
                    or pc_kernel_resolution(actual).profile_wound is None
                    or pc_kernel_resolution(actual).profile_wound.state.defeat_cause!=cause):
                raise ValueError('NPC decapitation lacks its actual fixed-Wound source Attack')
        elif route_kinds.get(target)=='magic' and any(row.target_id==target for row in state.morr_protections):
            ward=next(row for row in state.morr_protections if row.target_id==target)
            if enemy.state.injury!=ward.state:
                raise ValueError('protected Magic Minion defeat changed its actual mortality body')
        elif cause!=(defeat.cause if defeat is not None else None):
            raise ValueError('NPC non-Wound defeat lacks its actual source Attack')
        if defeat is not None and route_kinds[target]!='magic' and enemy.state.injury!=defeat.state:
            raise ValueError('fleeing NPC injury changed after its actual defeat')
        from towr.domain.pc_npc_resilience_models import npc_current_resilience
        expected=replace(old.state,current_resilience=npc_current_resilience(state,target))
        if old.definition.generated_components is not None:
            from towr.domain.pc_npc_shield_models import NpcShieldLocation
            shield=next((item for item in state.npc_shields if item.actor_id==target),None)
            if shield is not None:
                held=shield.location is NpcShieldLocation.HELD
                expected=replace(expected,holds_shield=held)
        if old.definition.generated_components is not None:
            from towr.domain.weapon_inventory_models import WeaponItemLocation
            inventory=enemy.state.weapon_inventory
            held=inventory is not None and any(item.location is WeaponItemLocation.HELD for item in inventory.items)
            from towr.domain.pc_npc_weapon_inventory import npc_inventory_attack_ids
            expected=replace(expected,wields_weapon=held,
                available_attack_ids=npc_inventory_attack_ids(old.definition,inventory))
        if old.definition.id=='pc-book-npc:night_goblin_net_spear':
            from towr.domain.pc_net_models import expected_pc_npc_net_equipment
            expected=expected_pc_npc_net_equipment(state,target)
        if enemy.state.weapon_inventory is None and any(item.owner_id==target and item.ground is not None
                for item in getattr(state,'briarroot_dropped_weapons',())):
            expected=replace(expected,wields_weapon=False,available_attack_ids=())
        if target in acknowledged:
            expected=replace(expected,wields_weapon=False,available_attack_ids=())
        # This owner authenticates the equipment/availability consequences of
        # defeat, Net, Shield and mount receipts. The common inventory has its
        # own source/history validator in PcMeleeState; Reload progress and
        # physical item transitions must not be reclassified as a fleeing drop
        # merely because they add/change this independent runtime field.
        from towr.domain.tool_inventory_models import ToolInventoryState
        equipment=replace(enemy.state,injury=old.state.injury,weapon_inventory=None,tool_inventory=ToolInventoryState())
        if equipment!=replace(expected,weapon_inventory=None,tool_inventory=ToolInventoryState()):
            raise ValueError('PC owner changed NPC equipment outside the actual fleeing weapon drop')
