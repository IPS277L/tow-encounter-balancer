"""Local Faith receipts and current Strictures, PG1.4 VII138–139.

The native owner must bind an observed action ID or GM judgement to its actual
source. This closed ledger does not guess whether an action violates a tenet,
invent a trial, execute a Miracle or interpret arbitrary rule text.
"""
from dataclasses import dataclass,field,replace
from enum import Enum

from towr.domain.faith_favour_models import FaithFavourSource
from towr.domain.faith_models import FaithMiracleLedger,MiracleUse,use_faith_miracle


class FaithObservanceKind(str,Enum):
    BREACH='breach'
    AMENDS='amends'
    PERMANENT_LOSS='permanent_loss'


def _identifier(value,label):
    if type(value) is not str or not value.strip():
        raise TypeError(label+' requires an exact nonempty identifier')


@dataclass(frozen=True,slots=True)
class FaithObservanceEvent:
    event_id:str
    actor_id:str
    battle_id:str
    kind:FaithObservanceKind
    source_id:str
    gm_confirmation_id:str|None=None

    def __post_init__(self):
        for name in ('event_id','actor_id','battle_id','source_id'):
            _identifier(getattr(self,name),'Faith '+name)
        if type(self.kind) is not FaithObservanceKind:
            raise TypeError('Faith observance requires its exact typed change')
        if self.gm_confirmation_id is not None:
            _identifier(self.gm_confirmation_id,'Faith GM confirmation')
        elif self.kind is not FaithObservanceKind.BREACH:
            raise ValueError('amends and permanent Faith loss require an actual GM confirmation')
        # A breach without a GM confirmation refers to an actual observed
        # action. Narrative breaches require a GM confirmation at their owner;
        # this component never classifies an event by spelling its source ID.


@dataclass(frozen=True,slots=True)
class FaithObservanceLedger:
    source:FaithFavourSource
    entries:tuple[FaithObservanceEvent|MiracleUse,...]=()
    benefits_active:bool=field(init=False)
    permanently_lost:bool=field(init=False)
    miracles:FaithMiracleLedger=field(init=False)

    def __post_init__(self):
        if type(self.source) is not FaithFavourSource:
            raise TypeError('Faith observance requires its complete typed actor source')
        if replace(self.source)!=self.source:
            raise ValueError('cached Faith source differs from its actual acquisitions')
        if type(self.entries) is not tuple:
            raise TypeError('Faith receipts retain their exact immutable order')
        active=self.source.active
        permanent=False
        miracles=FaithMiracleLedger(self.source.actor_id,self.source.access)
        ids=set()
        observations=set()
        for entry in self.entries:
            if type(entry) not in (FaithObservanceEvent,MiracleUse):
                raise TypeError('Faith ledger accepts only exact observance or Miracle expenditure receipts')
            if replace(entry)!=entry:
                raise ValueError('Faith receipt has changed cached source facts')
            if entry.actor_id!=self.source.actor_id or entry.battle_id!=self.source.battle_id:
                raise ValueError('Faith receipt belongs to another actor or battle')
            identifier=entry.event_id if type(entry) is FaithObservanceEvent else entry.use_id
            if identifier in ids:
                raise ValueError('Faith receipt identity cannot be repeated or reused across receipt kinds')
            ids.add(identifier)
            if type(entry) is MiracleUse:
                if not active or permanent:
                    raise ValueError('suspended or permanently lost Faith cannot spend a Miracle')
                # Reuse the actual finite resource history and its complete
                # source checks, rather than subtracting an invented charge.
                miracles=replace(miracles,uses=(*miracles.uses,entry))
                continue
            if entry.source_id in observations:
                raise ValueError('the same Faith observation cannot recur under an aliased receipt')
            observations.add(entry.source_id)
            if entry.kind is FaithObservanceKind.BREACH:
                active=False
            elif entry.kind is FaithObservanceKind.AMENDS:
                if permanent:
                    raise ValueError('permanent Faith loss cannot be restored by amends')
                if active:
                    raise ValueError('amends require actually suspended Faith')
                active=True
            else:
                if permanent:
                    raise ValueError('permanent Faith loss cannot be applied twice')
                active=False
                permanent=True
        object.__setattr__(self,'benefits_active',active and not permanent)
        object.__setattr__(self,'permanently_lost',permanent)
        object.__setattr__(self,'miracles',miracles)

    @property
    def effective_favour_source(self)->FaithFavourSource:
        """Preparation view derived from this ledger, not a new initial GM fact.

        Consumers must retain this ledger as provenance. Original acquisitions,
        GM origin and initial resource history stay on ``source`` unchanged.
        """
        _ledger(self)
        return replace(self.source,faith=replace(self.source.faith,
            strictures_observed=self.benefits_active,
            miracles_spent=self.miracles.access.miracles_spent))


def _ledger(ledger):
    if type(ledger) is not FaithObservanceLedger:
        raise TypeError('Faith continuation requires its exact current ledger')
    if replace(ledger)!=ledger:
        raise ValueError('cached Faith ledger differs from its actual ordered receipts')


def observe_faith_event(ledger:FaithObservanceLedger,event:FaithObservanceEvent)->FaithObservanceLedger:
    """Append one actual observation; no repeated breaches imply a GM verdict."""
    _ledger(ledger)
    if type(event) is not FaithObservanceEvent:
        raise TypeError('Faith observation requires its exact typed receipt')
    return replace(ledger,entries=(*ledger.entries,event))


def spend_faith_miracle(ledger:FaithObservanceLedger,*,use_id:str,action_id:str,
        scope_id:str,gm_scope_confirmed:bool)->FaithObservanceLedger:
    """Charge one permitted invocation, retaining current observance chronology.

    Execution of the accepted intervention and its action cost still belong to
    the concrete native effect owner; expenditure alone does not cause it.
    """
    _ledger(ledger)
    if not ledger.benefits_active:
        raise ValueError('current Faith benefits are suspended or permanently lost')
    spent=use_faith_miracle(ledger.miracles,use_id=use_id,battle_id=ledger.source.battle_id,
        action_id=action_id,scope_id=scope_id,gm_scope_confirmed=gm_scope_confirmed)
    return replace(ledger,entries=(*ledger.entries,spent.uses[-1]))
