"""One actual Combatant replacement committed atomically with its Wound cause."""
from dataclasses import replace

from towr.domain.faith_prayer_test_models import _same
from towr.domain.familiar_lifecycle_models import FamiliarDestructionRequest,FamiliarDestructionResult
from towr.domain.familiar_models import FamiliarPresence
from towr.domain.pc_familiar_models import pc_familiar
from towr.domain.talent_catalog import FamiliarEffect


class PcFamiliarWoundDecisions:
    def __init__(self,state,base):self.state,self.base,self.spent=state,base,set()
    def __getattr__(self,name):return getattr(self.base,name)

    def intercept_familiar_wound(self,*,request):
        actor=request.target_id
        component=pc_familiar(self.state,actor)
        if (component is None or actor in self.spent or not component.facts.alive
                or component.facts.presence is not FamiliarPresence.MANIFESTED
                or not component.facts.participation_confirmed
                or FamiliarEffect.COMBATANT not in component.access.effects):return None
        from towr.domain.injury_models import ProfileWoundRequest
        wound=request if type(request) is ProfileWoundRequest else request.wound
        # Native Lady tactics already choose this concrete supplied resource.
        # A table-dependent manual cancellation is never queried with fake dice.
        from towr.domain.talent_lady_negation_models import LADY_NEGATION_RULE_ID
        if any(option.rule_id.startswith(LADY_NEGATION_RULE_ID+':') for option in getattr(wound,'negation_options',())):
            return None
        self.spent.add(actor)
        return FamiliarDestructionResult(FamiliarDestructionRequest(
            request.id+':familiar:'+component.facts.id,actor,component.access,component.facts,wound=request))


def pc_familiar_wound_decisions(state,base):
    if not getattr(state,'familiars',()):return base
    if type(base) is PcFamiliarWoundDecisions and base.state is state:return base
    return PcFamiliarWoundDecisions(state,base)


def familiar_wound_receipts(proof):
    """Finite result-carrier paths; source frames and requests are never walked."""
    result=[];visited=set()
    paths=('result','resolution','execution','attack','profile_wound','stagger_impact',
        'wound_result','targets','impact','internal_damage','ears_ringing','follow_ups','familiar_destruction','effect')
    def collect(value):
        if value is None or id(value) in visited:return
        visited.add(id(value))
        if type(value) is FamiliarDestructionResult:
            if not _same(value,replace(value)):raise ValueError('Familiar Wound receipt changed its complete cause')
            previous=next((row for row in result if row.id==value.id),None)
            if previous is not None:
                if not _same(previous,value):raise ValueError('Familiar receipt identity aliases a different actual Wound')
                return
            result.append(value);return
        if type(value) in (tuple,list):
            for item in value:collect(item)
            return
        for name in paths:
            child=getattr(value,name,None)
            if child is not None:collect(child)
    collect(proof)
    return tuple(result)


def apply_familiar_wound_receipts(before,proof,updates):
    receipts=familiar_wound_receipts(proof)
    if not receipts:return
    from towr.domain.pc_familiar_lifecycle_models import PcFamiliarDestructionProof,project_familiar_lifecycle
    if len({row.owner_id for row in receipts})!=len(receipts):
        raise ValueError('one Familiar cannot replace multiple Wounds in a single resolution')
    bank=list(updates.get('familiar_destructions',before.familiar_destructions))
    for receipt in receipts:
        expected=PcFamiliarWoundDecisions(before,None).intercept_familiar_wound(request=receipt.source.wound)
        if expected is None or not _same(receipt,expected):
            raise ValueError('Combatant receipt differs from the actual live owner, cause or cancellation priority')
        destruction=PcFamiliarDestructionProof(before,receipt)
        changes=project_familiar_lifecycle(before,destruction,wound_parent=True)
        updated=next(row for row in changes['familiars'] if row.owner_id==receipt.owner_id)
        updates['familiars']=tuple(updated if row.owner_id==receipt.owner_id else row
            for row in updates.get('familiars',before.familiars))
        if destruction.grimoire_drop is not None:
            from towr.domain.pc_grimoire_models import actor_tools_updates
            updates.update(actor_tools_updates(before,receipt.owner_id,destruction.grimoire_drop.after,prior_updates=updates))
        bank.append(destruction)
    updates['familiar_destructions']=tuple(bank)
