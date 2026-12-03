"""Explicit C33/C38 scene facts, without deriving consciousness from Conditions.

Actor membership belongs to the scene owner. Terminal anatomy is a declared
GM outcome for a possible actual Wound, never an injury already inflicted.
"""
from __future__ import annotations
from dataclasses import dataclass,field,replace
from typing import TYPE_CHECKING

from towr.domain.faith_terminal_wound_models import MorrTerminalWoundFacts,FaithTerminalRestorationOutcome
from towr.domain.minion_defeat_models import NpcDefeatDisposition
if TYPE_CHECKING:
    from towr.domain.faith_miracle_models import FaithMiracleOffer
    from towr.domain.faith_world_context_models import FaithWorldContext
    from towr.domain.faith_portal_scene_models import FaithPortalScene
    from towr.domain.faith_ailment_prayer_models import FaithAilmentState,FaithBitterTreatmentFacts


def _id(value,label):
    if type(value) is not str or not value.strip():
        raise TypeError(label+' requires an exact nonempty identifier')


@dataclass(frozen=True,slots=True)
class FaithConsciousnessFact:
    id:str
    actor_id:str
    conscious:bool

    def __post_init__(self):
        _id(self.id,'consciousness fact')
        _id(self.actor_id,'consciousness actor')
        if type(self.conscious) is not bool:
            raise TypeError('current consciousness requires an explicit exact boolean')


@dataclass(frozen=True,slots=True)
class FaithCreatureFact:
    actor_id:str
    undead:bool

    def __post_init__(self):
        _id(self.actor_id,'Faith creature actor')
        if type(self.undead) is not bool:
            raise TypeError('Faith creature undead requires an explicit exact boolean')


@dataclass(frozen=True,slots=True)
class FaithSceneContext:
    gm_confirmation_id:str
    consciousness:tuple[FaithConsciousnessFact,...]
    terminal_wounds:tuple[MorrTerminalWoundFacts,...]
    creatures:tuple[FaithCreatureFact,...]=()
    terminal_restorations:tuple[FaithTerminalRestorationOutcome,...]=()
    world:FaithWorldContext|None=None
    ailments:tuple[FaithAilmentState,...]=()
    ailment_treatments:tuple[FaithBitterTreatmentFacts,...]=()
    portal_scene:FaithPortalScene|None=None
    summon_defeat_disposition:NpcDefeatDisposition|None=field(default=None,kw_only=True)
    martyr_defeat_disposition:NpcDefeatDisposition|None=field(default=None,kw_only=True)
    nearby_profile_defeat_disposition:NpcDefeatDisposition|None=field(default=None,kw_only=True)
    summon_arrival_same_portal_side_confirmed:bool=field(default=False,kw_only=True)
    miracle_offers:tuple[FaithMiracleOffer,...]=field(default=(),kw_only=True)
    shallya_merciful_actor_ids:tuple[str,...]|None=field(default=None,kw_only=True)

    def __post_init__(self):
        from towr.domain.faith_miracle_models import FaithMiracleOffer
        _id(self.gm_confirmation_id,'Faith scene GM confirmation')
        merciful=self.shallya_merciful_actor_ids
        if merciful is not None:
            if type(merciful) is not tuple:
                raise TypeError('Shallya mercy retains an exact immutable GM-classified actor tuple')
            for actor in merciful:_id(actor,'Shallya merciful Human attacker')
            if len(set(merciful))!=len(merciful):
                raise ValueError('Shallya merciful attackers cannot repeat')
        if type(self.miracle_offers) is not tuple:
            raise TypeError('Miracle offers retain an immutable tuple of actual GM permissions')
        offers=set()
        for offer in self.miracle_offers:
            if type(offer) is not FaithMiracleOffer or replace(offer)!=offer:
                raise TypeError('Miracle offers retain their exact canonical typed source')
            if offer.gm_confirmation_id!=self.gm_confirmation_id or offer.id in offers:
                raise ValueError('Miracle offers cannot borrow another GM scene or alias an identity')
            identities=(offer.id,*(row.id for row in (*offer.recoveries,*offer.returns,*offer.reinforcements)))
            if offers.intersection(identities):
                raise ValueError('Miracle permissions and outcomes cannot alias another scene source')
            offers.update(identities)
        if type(self.summon_arrival_same_portal_side_confirmed) is not bool:
            raise TypeError('summon arrival Portal side confirmation requires an exact explicit boolean')
        if self.summon_defeat_disposition is not None:
            if type(self.summon_defeat_disposition) is not NpcDefeatDisposition:
                raise TypeError('summoned profile defeat requires its exact typed GM disposition')
            if self.summon_defeat_disposition not in (NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
                raise ValueError('summoned profile defeat allows only killed or knocked out')
        if self.martyr_defeat_disposition is not None:
            if type(self.martyr_defeat_disposition) is not NpcDefeatDisposition:
                raise TypeError('Martyr profile defeat requires its exact typed GM disposition')
            if self.martyr_defeat_disposition not in (NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
                raise ValueError('Martyr profile defeat allows only killed or knocked out')
        if self.nearby_profile_defeat_disposition is not None:
            if type(self.nearby_profile_defeat_disposition) is not NpcDefeatDisposition:
                raise TypeError('nearby profile defeat requires its exact typed GM disposition')
            if self.nearby_profile_defeat_disposition not in (NpcDefeatDisposition.KILLED,NpcDefeatDisposition.KNOCKED_OUT):
                raise ValueError('nearby profile defeat allows only killed or knocked out')
        if self.portal_scene is not None:
            from towr.domain.faith_portal_scene_models import FaithPortalScene
            if (type(self.portal_scene) is not FaithPortalScene
                    or replace(self.portal_scene)!=self.portal_scene):
                raise TypeError('Portal scene requires its exact canonical typed physical source')
            if self.portal_scene.gm_confirmation_id!=self.gm_confirmation_id:
                raise ValueError('Portal facts belong to a different actual GM scene confirmation')
        if self.world is not None:
            from towr.domain.faith_world_context_models import FaithWorldContext
            from towr.domain.faith_world_models import world_source
            world_source(self.world,FaithWorldContext)
            if self.world.gm_confirmation_id!=self.gm_confirmation_id:
                raise ValueError('Faith world belongs to another actual GM scene confirmation')
        if (type(self.consciousness) is not tuple or type(self.terminal_wounds) is not tuple
                or type(self.creatures) is not tuple or type(self.terminal_restorations) is not tuple
                or type(self.ailments) is not tuple or type(self.ailment_treatments) is not tuple):
            raise TypeError('Faith scene facts require exact immutable tuples')
        ids=set(offers);actors=set();outcomes=set()
        for fact in self.consciousness:
            if type(fact) is not FaithConsciousnessFact or replace(fact)!=fact:
                raise TypeError('Faith consciousness retains its exact canonical typed fact')
            if fact.id in ids or fact.actor_id in actors:
                raise ValueError('Faith consciousness cannot repeat an identity or actor')
            ids.add(fact.id);actors.add(fact.actor_id)
        for fact in self.terminal_wounds:
            if type(fact) is not MorrTerminalWoundFacts or replace(fact)!=fact:
                raise TypeError('terminal anatomy retains its exact canonical typed GM outcome')
            key=(fact.target_id,fact.entry_id)
            if fact.id in ids or key in outcomes:
                raise ValueError('Faith scene facts cannot alias identities or repeat a target Wound outcome')
            ids.add(fact.id);outcomes.add(key)
        restorations=set()
        for fact in self.terminal_restorations:
            if type(fact) is not FaithTerminalRestorationOutcome or replace(fact)!=fact:
                raise TypeError('terminal restoration retains its complete typed GM outcome')
            key=(fact.target_id,fact.entry_id)
            if fact.id in ids or key in restorations:
                raise ValueError('restoration facts cannot alias identities or repeat a target Wound outcome')
            original=next((row for row in self.terminal_wounds if (row.target_id,row.entry_id)==key),None)
            if original is None:raise ValueError('restoration requires its declared original terminal anatomy')
            if original.body_destroyed:raise ValueError('restoration cannot restore a destroyed body')
            from towr.domain.faith_terminal_wound_models import MorrLimb
            from towr.domain.weapon_inventory_models import WeaponGrip
            if (WeaponGrip.LEFT in fact.usable_hands and MorrLimb.LEFT_ARM in original.severed_limbs
                    or WeaponGrip.RIGHT in fact.usable_hands and MorrLimb.RIGHT_ARM in original.severed_limbs):
                raise ValueError('restoration cannot regrow a declared severed arm')
            ids.add(fact.id);restorations.add(key)
        creature_actors=set()
        from towr.domain.faith_ailment_prayer_models import FaithAilmentState
        ailment_actors=set()
        for state in self.ailments:
            if type(state) is not FaithAilmentState or replace(state)!=state:
                raise TypeError('initial ailments retain their actual canonical source states')
            if state.actor_id in ailment_actors:raise ValueError('initial ailment bodies cannot alias')
            ailment_actors.add(state.actor_id)
        from towr.domain.faith_ailment_prayer_models import FaithBitterTreatmentFacts
        for treatment in self.ailment_treatments:
            if type(treatment) is not FaithBitterTreatmentFacts or replace(treatment)!=treatment:
                raise TypeError('Bitter treatment retains its actual typed conditional GM context')
            if treatment.id in ids:raise ValueError('Bitter treatment identity cannot alias another scene fact')
            patient=next((row for row in self.ailments if row.actor_id==treatment.target_id),None)
            if patient is None or not set(treatment.available_ailment_ids)<={row.id for row in patient.ailments}:
                raise ValueError('Bitter treatment requires its actual initial available patient ailments')
            ids.add(treatment.id)
        for fact in self.creatures:
            if type(fact) is not FaithCreatureFact or replace(fact)!=fact:
                raise TypeError('Faith creature retains its exact canonical typed fact')
            if fact.actor_id in creature_actors:
                raise ValueError('Faith creature facts cannot repeat an actor')
            creature_actors.add(fact.actor_id)
        if self.portal_scene is not None:
            minds={row.actor_id for row in self.portal_scene.undead_minds}
            if any(row.actor_id in minds and not row.undead for row in self.creatures):
                raise ValueError('Portal undead mind contradicts a confirmed non-undead creature')

    def undead_status(self,actor_id:str)->bool|None:
        """One fact need not be duplicated just because another Prayer uses it."""
        _id(actor_id,'actual creature')
        fact=next((row for row in self.creatures if row.actor_id==actor_id),None)
        if fact is not None:return fact.undead
        if self.portal_scene is not None and any(row.actor_id==actor_id for row in self.portal_scene.undead_minds):
            return True
        return None

    def validate_actors(self,actor_ids:tuple[str,...])->None:
        """Bind every declared fact to the complete actual participant roster."""
        if replace(self)!=self:
            raise ValueError('Faith scene facts differ from their canonical source')
        if type(actor_ids) is not tuple:
            raise TypeError('Faith scene admission requires an exact participant tuple')
        for actor in actor_ids:_id(actor,'actual participant')
        if len(set(actor_ids))!=len(actor_ids):
            raise ValueError('actual participant identifiers cannot repeat')
        actual=set(actor_ids)
        if self.shallya_merciful_actor_ids is not None and not set(self.shallya_merciful_actor_ids)<=actual:
            raise ValueError('Shallya mercy classification references an actor outside the actual participants')
        for offer in self.miracle_offers:
            offer.validate_actors(actor_ids)
            for recovery in offer.recoveries:
                if recovery.patient_source is not None:recovery.patient_source.validate_offers(self.miracle_offers)
        if self.world is not None:
            for fact in self.world.manann_water:
                if fact.body_source is not None:
                    fact.body_source.validate_actors(actor_ids)
                    fact.body_source.validate_offers(self.miracle_offers)
        if (any(fact.actor_id not in actual for fact in self.consciousness)
                or any(fact.target_id not in actual for fact in self.terminal_wounds)
                or any(fact.target_id not in actual for fact in self.terminal_restorations)
                or any(state.actor_id not in actual for state in self.ailments)
                or any(row.actor_id not in actual or row.target_id not in actual for row in self.ailment_treatments)
                or any(fact.actor_id not in actual for fact in self.creatures)):
            raise ValueError('Faith scene fact references an actor outside the actual participants')
