"""Actual Attack, Protection and equipment injury prices under Morr contact.

The native owner binds these to the complete admitted action/weapon source.
They preserve Wounds and mortal causes; using a hand is not healing.
"""
from dataclasses import dataclass,field,replace
from enum import Enum

from towr.domain.injury_models import CharacterInjuryState
from towr.domain.pc_heavy_wound_models import (
    PcBodyFact,validate_body_fact_sources,usable_hands,critical_for_action,critical_for_hand,
)
from towr.domain.pc_melee_models import PcWeaponHand,PcTwoHandedGrip
from towr.domain.turn_models import CombatActionKind
from towr.domain.weapon_inventory_models import WeaponGrip
from towr.domain.wound_expiry_models import _readmit_children
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from towr.domain.pc_npc_shield_models import PcNpcShieldRecoverProof


class MorrBodyUseKind(str,Enum):
    ATTACK='attack'
    HELP='help'
    PROTECTION='protection'
    EQUIPMENT='equipment'
    PRAYER='prayer'
    MIRACLE='miracle'
    CASTING='casting'
    RELOAD='reload'
    IMPROVISE='improvise'
    MEDICAL_RECOVER='medical_recover'
    MEDICAL_ACTION='medical_action'
    MUSIC_ACTION='music_action'
    MANOEUVRE='manoeuvre'
    MOVEMENT='movement'


@dataclass(frozen=True,slots=True)
class _Body:
    actor_id:str
    injury:CharacterInjuryState
    body_facts:tuple[PcBodyFact,...]


@dataclass(frozen=True,slots=True)
class MorrBodyUse:
    source_id:str
    target_id:str
    previous_state:CharacterInjuryState
    kind:MorrBodyUseKind
    used_hands:tuple[WeaponGrip,...]
    body_facts:tuple[PcBodyFact,...]=()
    state:CharacterInjuryState=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury
        if any(type(value) is not str or not value.strip() for value in (self.source_id,self.target_id)):
            raise TypeError('Morr body use requires its exact source and actor identifiers')
        if type(self.previous_state) is not CharacterInjuryState or type(self.kind) is not MorrBodyUseKind:
            raise TypeError('Morr body use requires its exact Character body and use kind')
        _injury(self.previous_state)
        _readmit_children(self.previous_state)
        validate_body_fact_sources(self.previous_state,self.body_facts)
        if (type(self.used_hands) is not tuple or any(type(hand) is not WeaponGrip for hand in self.used_hands)
                or WeaponGrip.BOTH in self.used_hands or len(set(self.used_hands))!=len(self.used_hands)):
            raise TypeError('Morr body use retains distinct actual Left/Right hands')
        body=_Body(self.target_id,self.previous_state,self.body_facts)
        if any(PcWeaponHand(hand.value) not in usable_hands(body) for hand in self.used_hands):
            raise ValueError('Morr body use cannot use an unavailable hand')
        hand=(PcTwoHandedGrip.BOTH if len(self.used_hands)==2 else
            PcWeaponHand(self.used_hands[0].value) if self.used_hands else None)
        if self.kind is MorrBodyUseKind.PROTECTION:
            after=critical_for_hand(body,hand)
        elif self.kind is MorrBodyUseKind.MANOEUVRE:
            after=critical_for_action(body,CombatActionKind.MANOEUVRE,used_hand=hand)
        elif self.kind is MorrBodyUseKind.HELP:
            after=critical_for_action(body,CombatActionKind.HELP,used_hand=hand)
        elif self.kind is MorrBodyUseKind.MOVEMENT:
            after=critical_for_action(body,None,used_hand=hand)
        elif self.kind in (MorrBodyUseKind.PRAYER,MorrBodyUseKind.MIRACLE,MorrBodyUseKind.CASTING,MorrBodyUseKind.RELOAD,MorrBodyUseKind.IMPROVISE,
                MorrBodyUseKind.MEDICAL_RECOVER,MorrBodyUseKind.MEDICAL_ACTION,MorrBodyUseKind.MUSIC_ACTION):
            after=critical_for_action(body,CombatActionKind.RECOVER
                if self.kind is MorrBodyUseKind.MEDICAL_RECOVER else CombatActionKind.IMPROVISE)
            for grip in self.used_hands:
                after=critical_for_hand(replace(body,injury=after),PcWeaponHand(grip.value))
        else:
            after=critical_for_action(body,CombatActionKind.ATTACK
                if self.kind is MorrBodyUseKind.ATTACK else None,used_hand=hand)
        object.__setattr__(self,'state',after)


@dataclass(frozen=True,slots=True)
class MorrNpcShieldRecovery:
    """The actual NPC Shield owner's paid pickup, with its anatomical price."""
    battle_id:str
    proof:'PcNpcShieldRecoverProof'

    def __post_init__(self):
        from towr.domain.pc_npc_shield_models import PcNpcShieldRecoverProof
        from towr.domain.faith_prayer_test_models import _same
        if type(self.battle_id) is not str or not self.battle_id.strip():raise TypeError('Shield Recover retains its actual battle')
        if type(self.proof) is not PcNpcShieldRecoverProof or not _same(self.proof,replace(self.proof)):
            raise TypeError('Shield Recover retains the exact actual NPC physical source')
        before,after=self.previous_state,self.state
        fields={'conditions':before.conditions}
        if type(before) is CharacterInjuryState:fields['active_wound_effects']=before.active_wound_effects
        if not _same(replace(after,**fields),before):raise ValueError('Shield Recover cannot alter Wounds or death')

    @property
    def target_id(self):return self.proof.actor_id
    @property
    def previous_state(self):return self.proof.previous_injury
    @property
    def state(self):return self.proof.injury
    @property
    def source_id(self):return self.proof.request.id
    @property
    def used_hands(self):
        if self.proof.champion_body is None:return ()
        from towr.domain.pc_npc_shield_models import _free_shield_hand_from_body
        hand=_free_shield_hand_from_body(self.proof.champion_body,creature_source=self.proof.creature_source)
        return () if hand is None else (hand,)
