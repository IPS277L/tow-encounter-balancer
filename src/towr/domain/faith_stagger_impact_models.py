"""Canonical replay of actual K1 Stagger impacts without fresh RNG."""
from dataclasses import replace

from towr.domain.faith_prayer_test_models import _same
from towr.domain.resolution_models import StaggerImpactRequest,StaggerImpactResult
from towr.domain.wound_expiry_models import _readmit_children
from towr.rules.stagger_impact_resolution import resolve_stagger_impact


def canonical_faith_stagger_impact(request,recorded):
    if type(request) is not StaggerImpactRequest or type(recorded) is not StaggerImpactResult:
        raise TypeError('Faith retains its actual typed K1 Stagger impact and result')
    _readmit_children(request);_readmit_children(recorded)
    if not _same(request,replace(request)):raise ValueError('Faith changed its actual Stagger impact preparation')
    values=(tuple(recorded.character_wound.table_roll.values)
        if recorded.character_wound is not None and request.fixed_character_wound is None else ())
    class Dice:
        index=0
        def randint(self,lower,upper):
            if self.index>=len(values):raise ValueError('recorded Stagger impact omitted an actual Wound die')
            value=values[self.index];self.index+=1
            if type(value) is not int or not lower<=value<=upper:raise ValueError('recorded Stagger impact changed its actual Wound dice')
            return value
    class Decisions:
        def talisman_protection(self, **kwargs):
            from towr.domain.talisman_protection_models import RecordedTalismanProtection
            return RecordedTalismanProtection(recorded).talisman_protection(**kwargs)

        def intercept_familiar_wound(self,*,request):
            from towr.domain.familiar_wound_interception_models import validate_familiar_wound_interception
            receipt=recorded.familiar_destruction
            if receipt is not None:validate_familiar_wound_interception(request,receipt)
            return receipt
        def defer_character_wound(self,*,request):
            marker=recorded.deferred_character_wound
            if marker is None:return False
            if not _same(request,marker.source_request):raise ValueError('Stagger changed its actual unrolled Wound source')
            return True
        def choose_repeated_stagger(self,*,request,allowed_choices):
            return None if recorded.stagger is None else recorded.stagger.selected_choice
        def choose_wound_negation(self,*,request,table_roll,options):
            return None if recorded.character_wound is None else recorded.character_wound.negated_by_rule_id
        def choose_profile_wound_negation(self,*,request,options):
            return None if recorded.profile_wound is None else recorded.profile_wound.negated_by_rule_id
    dice=Dice()
    expected=resolve_stagger_impact(request,dice,decisions=Decisions())
    if dice.index!=len(values) or not _same(recorded,expected):
        raise ValueError('Faith Stagger impact differs from its actual recorded K1 resolution')
    return expected
