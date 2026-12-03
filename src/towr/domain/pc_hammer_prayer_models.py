"""Hammer of Sigmar from paid physical items and accepted native HITs.

The existing on-hit Condition owner applies fire during the original Attack.
Its pending Character Wound therefore retains Ablaze through the normal
Fate/completion path. The bank consumes invocations, never a second action.
"""
from dataclasses import replace

from towr.domain.attack_models import ConditionOnHitSpec,DamageImpactSpec
from towr.domain.condition_models import Condition
from towr.domain.faith_catalog import PrayerId
from towr.domain.faith_hammer_trigger_models import (
    HAMMER_FIRST_HIT_RULE_ID,HammerPrayerAttack,HammerPrayerBank,HammerPrayerBattleEnd,
)


def pc_hammer_prayer_bank(state)->HammerPrayerBank:
    from towr.domain.pc_prayer_effect_models import PcPrayerEffectProof
    from towr.domain.faith_weapon_prayer_models import FaithWeaponPrayerSource
    from towr.domain.faith_attack_source_models import FaithWeaponAttackWitness
    from towr.domain.pc_faith_models import fold_pc_faith_actors
    from towr.domain.pc_demigryph_models import pc_kernel_attack_types,pc_kernel_resolution
    bank=HammerPrayerBank(state.source.id)
    if not getattr(state,'faith_actors',()):return bank
    sources={}
    from towr.domain.pc_faith_battle_end_models import PcFaithBattleEndProof,pc_faith_battle_ended
    # Authenticate the complete native duration boundary before folding it as
    # a finite pure bank event; historical ignitions remain actual receipts.
    pc_faith_battle_ended(state)
    for index,proof in enumerate(state.history):
        if type(proof) is PcFaithBattleEndProof:
            if bank.events:bank=replace(bank,events=(*bank.events,HammerPrayerBattleEnd(state.source.id,proof.id)))
            continue
        if (type(proof) is PcPrayerEffectProof and type(proof.effect) is FaithWeaponPrayerSource
                and proof.effect.source.activation.prayer_id is PrayerId.HAMMER_OF_SIGMAR):
            paid=proof.effect.source
            sources[paid.activation.instance_id]=paid
            bank=replace(bank,events=(*bank.events,paid))
        elif type(proof) in pc_kernel_attack_types() and bank.pending_ids:
            if type(proof.request.kernel_request.attack.impact_spec) is not DamageImpactSpec:continue
            use=None if proof.weapon_intent is None else proof.weapon_intent.attack_use
            if use is None or use.primary is None:continue
            owners={row.actor_id:row.observance for row in
                fold_pc_faith_actors(state.source,state.history[:index])}
            current=[]
            for identity in bank.pending_ids:
                paid=sources[identity]
                if paid.activation.weapon_use.primary_item_id not in use.item_ids:continue
                owner=owners.get(paid.activation.actor_id)
                if owner is None:raise ValueError('Hammer source lost its actual current Faith owner')
                current.append(FaithWeaponPrayerSource(replace(paid,observance=owner),use))
            witness=FaithWeaponAttackWitness(state.source.id,use,use.skill,
                proof.request.kernel_request,pc_kernel_resolution(proof))
            bank=replace(bank,events=(*bank.events,HammerPrayerAttack(witness,tuple(current))))
    return bank


def pc_hammer_hit_effects(state,use)->tuple[ConditionOnHitSpec,...]:
    if use is None or use.primary is None or not getattr(state,'faith_actors',()):return ()
    from towr.domain.pc_prayer_effect_models import pc_prayer_weapon_effects
    sources=tuple(row for row in pc_prayer_weapon_effects(state,use).sources
        if row.source.active and row.source.activation.prayer_id is PrayerId.HAMMER_OF_SIGMAR)
    if not sources:return ()
    pending=pc_hammer_prayer_bank(state).pending_ids
    return ((ConditionOnHitSpec(Condition.ABLAZE,HAMMER_FIRST_HIT_RULE_ID),)
        if any(row.source.activation.instance_id in pending for row in sources) else ())
