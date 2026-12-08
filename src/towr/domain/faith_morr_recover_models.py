"""Non-healing paid Recover continuity under Morr's protection, PG1.4 V118/145.

This receipt records actual Condition benefits, matching UNTIL_REMOVED
cleanup, Prone/hand Critical prices and optional physical weapon/Shield
pickup. It never heals a Wound or clears a mortal cause. The native owner
binds its full before-source, selected interaction and anatomical facts.
"""
from dataclasses import dataclass,field,fields,is_dataclass,replace

from towr.domain.injury_models import (
    CharacterInjuryState,ProfileInjuryState,WoundConditionEffect,WoundEffectDuration,
)
from towr.domain.recover_models import (
    RecoverActionExecutionRequest,RecoverActionExecutionResult,RecoverMode,
    RecoverStandardChoice,RecoverStandardResult,RecoverConditionTarget,
    _expected_recover_execution,
)
from towr.rules.recover_resolution import _resolve_standard
from towr.domain.weapon_inventory_models import WeaponInventoryState,WeaponItemLocation,WeaponGrip,carrying_burden_rule_ids
from towr.domain.condition_models import Condition
from towr.domain.talent_models import AcquiredTalent
from towr.domain.pc_heavy_wound_models import (
    PcBodyFact,validate_body_fact_sources,critical_for_action,critical_for_hand,add_critical,restriction_sources,
    has_ongoing_condition,usable_hands,
)
from towr.domain.pc_melee_models import PcWeaponHand
from towr.domain.turn_models import CombatActionKind
from towr.domain.injury_models import WoundRestriction


def _canonical(value,cls,label):
    if type(value) is not cls:
        raise TypeError(label+' requires its exact actual typed source')
    if replace(value)!=value:
        raise ValueError(label+' differs from its canonical source')


def _readmit_children(value,seen=None):
    """Readmit cached children, including the clocks and execution receipt."""
    seen=set() if seen is None else seen
    if id(value) in seen:return
    seen.add(id(value))
    if is_dataclass(value):
        if replace(value)!=value:
            raise ValueError('Morr standard Recover changed a canonical source child')
        for item in fields(value):_readmit_children(getattr(value,item.name),seen)
    elif type(value) in (tuple,frozenset):
        for child in value:_readmit_children(child,seen)


@dataclass(frozen=True,slots=True)
class MorrStandardRecover:
    target_id:str
    previous_state:CharacterInjuryState|ProfileInjuryState
    recover:RecoverActionExecutionResult
    body_facts:tuple[PcBodyFact,...]=field(default=(),kw_only=True)
    inventory_before:WeaponInventoryState|None=field(default=None,kw_only=True)
    inventory_after:WeaponInventoryState|None=field(default=None,kw_only=True)
    strength:int|None=field(default=None,kw_only=True)
    independent_conditions:frozenset[Condition]=field(default=frozenset(),kw_only=True)
    talents: tuple[AcquiredTalent, ...] = field(default=(), kw_only=True)
    state:CharacterInjuryState|ProfileInjuryState=field(init=False)
    used_hands:tuple[WeaponGrip,...]=field(init=False)

    def __post_init__(self):
        from towr.domain.faith_morr_death_models import _injury
        if type(self.target_id) is not str or not self.target_id.strip():
            raise TypeError('Morr standard Recover requires an exact nonempty target identifier')
        _injury(self.previous_state)
        _canonical(self.recover,RecoverActionExecutionResult,'Morr standard Recover')
        request=self.recover.source_request
        _canonical(request,RecoverActionExecutionRequest,'Morr standard Recover action')
        if request.mode is not RecoverMode.STANDARD or request.healing_potion is not None:
            raise ValueError('Morr standard Recover cannot replace Potion healing or an alternative Recover')
        _canonical(request.choice,RecoverStandardChoice,'Morr standard Recover choice')
        resolution=self.recover.resolution
        _canonical(resolution,RecoverStandardResult,'Morr standard Recover resolution')
        _readmit_children(self.recover)
        canonical=_expected_recover_execution(request,_resolve_standard(request.choice))
        if self.recover!=canonical:
            raise ValueError('Morr standard Recover changed its actual paid execution')
        chosen=tuple(target for target in (request.choice.staggered_target,request.choice.prone_target)
            if target is not None and target.entity_id==self.target_id)
        if self.target_id==request.actor_id:
            if self.previous_state.conditions!=request.actor_conditions:
                raise ValueError('Morr self Recover has stale injury Conditions')
        elif not chosen:
            raise ValueError('Morr ally Recover requires its actual chosen recipient')
        for target in chosen:
            _canonical(target,RecoverConditionTarget,'Morr Recover recipient')
            if target.conditions!=self.previous_state.conditions:
                raise ValueError('Morr Recover recipient has stale injury Conditions')
        changes_list=tuple(change for change in canonical.resolution.condition_changes if change.entity_id==self.target_id)
        if len(changes_list)>1:
            raise ValueError('Morr standard Recover cannot apply a subject transition twice')
        after=self.previous_state
        if changes_list:
            change=changes_list[0]
            if change.previous_conditions!=after.conditions:
                raise ValueError('Morr Recover changed its actual prior Conditions')
            changes={'conditions':change.conditions}
            if type(after) is CharacterInjuryState:
                changes['active_wound_effects']=tuple(effect for effect in after.active_wound_effects
                    if not (type(effect) is WoundConditionEffect
                        and effect.duration is WoundEffectDuration.UNTIL_REMOVED
                        and effect.condition in change.removed_conditions))
            after=replace(after,**changes)
        hands=()
        if (self.inventory_before is None)!=(self.inventory_after is None):
            raise ValueError('Morr Recover retains both actual inventories or neither')
        if (request.actor_id==self.target_id and request.choice.object_interaction is not None
                and self.inventory_before is None):
            raise ValueError('Morr Recover object use requires its actual physical inventory and hand price')
        if type(self.independent_conditions) is not frozenset or any(
                type(condition) is not Condition or condition is not Condition.BURDENED
                for condition in self.independent_conditions):
            raise TypeError('Morr Recover requires exact independent Carrying Conditions')
        if self.inventory_before is not None:
            if self.target_id!=request.actor_id or type(after) is not CharacterInjuryState:
                raise ValueError('physical Recover belongs to its actual Character actor')
            for inventory in (self.inventory_before,self.inventory_after):
                _canonical(inventory,WeaponInventoryState,'Morr Recover inventory')
                _readmit_children(inventory)
            if type(self.strength) is not int or self.strength<1:
                raise TypeError('Morr Recover inventory needs actual positive Strength')
            interaction=request.choice.object_interaction
            if interaction is None:
                raise ValueError('Recover equipment needs its actual paid object interaction')
            before,following=self.inventory_before,self.inventory_after
            if interaction.object_id==self.target_id+':shield':
                if before.shield_hand is not None or following.shield_hand is None:
                    raise ValueError('Recover must pick up its actual unavailable Shield')
                expected=replace(before,shield_hand=following.shield_hand)
                hands=(following.shield_hand,)
            else:
                item=before.item(interaction.object_id);picked=following.item(interaction.object_id)
                if item.location is not WeaponItemLocation.DROPPED or picked.location is not WeaponItemLocation.HELD:
                    raise ValueError('Recover must pick up its actual dropped physical weapon')
                hands=((WeaponGrip.LEFT,WeaponGrip.RIGHT) if picked.grip is WeaponGrip.BOTH else (picked.grip,))
                items=[]
                for old in before.items:
                    if old.id==item.id:items.append(replace(old,location=WeaponItemLocation.HELD,grip=picked.grip))
                    elif old.location is WeaponItemLocation.HELD and any(hand in hands for hand in
                            ((WeaponGrip.LEFT,WeaponGrip.RIGHT) if old.grip is WeaponGrip.BOTH else (old.grip,))):
                        items.append(replace(old,location=WeaponItemLocation.CARRIED,grip=None))
                    else:items.append(old)
                expected=replace(before,items=tuple(items),active_item_id=item.id)
            if following!=expected:
                raise ValueError('Recover changed other equipment, sources, resources or selection')
            from towr.domain.wound_expiry_models import _exact
            _exact(following,expected)
        elif self.strength is not None or self.independent_conditions or self.talents:
            raise ValueError('Recover Carrying facts require an actual physical transition')
        if type(after) is CharacterInjuryState:
            validate_body_fact_sources(self.previous_state,self.body_facts)
            body=_RecoverBody(self.target_id,after,self.body_facts)
            removed_prone=any(Condition.PRONE in change.removed_conditions for change in changes_list)
            if self.target_id==request.actor_id:
                if any(PcWeaponHand(hand.value) not in usable_hands(body) for hand in hands):
                    raise ValueError('Recover cannot use an actually unavailable hand')
                after=critical_for_action(body,CombatActionKind.RECOVER,removes_prone=removed_prone)
                for hand in hands:
                    after=critical_for_hand(replace(body,injury=after),PcWeaponHand(hand.value))
            elif removed_prone:
                after=add_critical(after,restriction_sources(after,WoundRestriction.REMOVING_PRONE_CAUSES_CRITICAL))
            if self.inventory_before is not None:
                from towr.domain.carrying_condition_models import carrying_conditions_after_change
                after=replace(after,conditions=carrying_conditions_after_change(after.conditions,
                    previously_overloaded=bool(carrying_burden_rule_ids(self.inventory_before,self.strength,talents=self.talents)),
                    overloaded=bool(carrying_burden_rule_ids(self.inventory_after,self.strength,talents=self.talents)),
                    independent_burdened=has_ongoing_condition(after,Condition.BURDENED)
                        or Condition.BURDENED in self.independent_conditions))
        elif self.body_facts:
            raise ValueError('Profile Recover cannot borrow Character anatomy')
        _injury(after)
        object.__setattr__(self,'state',after)
        object.__setattr__(self,'used_hands',hands)

    @property
    def source_id(self):return self.recover.request_id


@dataclass(frozen=True,slots=True)
class _RecoverBody:
    actor_id:str
    injury:CharacterInjuryState
    body_facts:tuple[PcBodyFact,...]
