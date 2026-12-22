"""Private frames issued by one prepared encounter's canonical step owner.

Public PcMeleeState remains the cold-audited journal format. These frames are
never imported, accepted as public evidence or constructed through __new__.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field, fields, is_dataclass, replace
from types import UnionType
from typing import get_args, get_origin, get_type_hints

from towr.domain.pc_melee_result_models import _PcMeleeFrame, PcMeleeState


_FRAME_FIELDS = tuple(f.name for f in fields(PcMeleeState))


@dataclass(frozen=True, slots=True)
class _PcRuntimeFrame(_PcMeleeFrame):
    _owner: '_PcRuntimeOwner' = field(kw_only=True, repr=False, compare=False)
    _exited: tuple[str,...] = field(init=False,repr=False,compare=False)

    def __post_init__(self):
        if type(self._owner) is not _PcRuntimeOwner:
            raise TypeError('runtime frame requires its exact private step owner')
        self._owner.issue(self)

    @property
    def _runtime_features(self):
        return self._owner.features

    @property
    def exited_npc_ids(self):
        return self._exited


def _exact_types(annotation):
    if get_origin(annotation) is UnionType:
        return tuple(t for arg in get_args(annotation) for t in _exact_types(arg))
    return (annotation,)


class _PcRuntimeOwner:
    """Own the live frame and permit construction only inside a pure derivation."""
    def __init__(self, template, features):
        if type(template) is not PcMeleeState:
            raise TypeError('runtime template must have completed full initial admission')
        from towr.domain.pc_runtime_features import PcRuntimeFeatures
        if type(features) is not PcRuntimeFeatures or features != PcRuntimeFeatures.from_initial(template):
            raise ValueError('runtime mechanisms must match the complete prepared encounter')
        self.template = template
        self.features = features
        self.current = None
        self._issued = {}
        self._queries = {}
        self._derivation = None
        self._closed = False
        self.executed_actions = 0
        from towr.domain import pc_melee_result_models as frame_models
        from towr.domain.pc_faith_models import PcFaithActor
        from towr.domain.faith_morr_death_models import MorrMortalityLedger
        from towr.domain.pc_reinforcement_models import PcReinforcementState
        from towr.domain.pc_familiar_models import PcFamiliarState
        hints = get_type_hints(_PcMeleeFrame,globalns={**vars(frame_models),
            'PcFaithActor':PcFaithActor,'MorrMortalityLedger':MorrMortalityLedger,
            'PcReinforcementState':PcReinforcementState,'PcFamiliarState':PcFamiliarState})
        self._types = {name: _exact_types(hints[name]) for name in _FRAME_FIELDS}
        self._elements = {name: _exact_types(get_args(hints[name])[0])
            for name in _FRAME_FIELDS if get_origin(hints[name]) is tuple}
        self._definitions = {row.state.actor_id: row.definition for row in template.enemies}
        self._pc_ids = tuple(row.actor_id for row in template.party)
        self._npc_ids = tuple(self._definitions)
        # The animal's printed profile is static; its actual injury, position
        # and mounted/retained state remain in the canonical frame banks.
        from towr.domain.pc_mount_companion_sources import mount_companion_profile
        from towr.domain.pc_melee_result_models import validate_pc_melee_source_types
        self._pet_sources={row.actor_id:row for row in template.pets}
        self._companion_sources = {}
        self._companion_profiles = {}
        self._initial_mounts = {row.actor_id: row for row in template.mounts}
        for row in template.companions:
            actor = row.snapshot.state.actor_id
            mount = self._initial_mounts[row.rider_id]
            rider = (template.source.participant(row.rider_id)
                if row.rider_id in template.source.pc_activation_order
                else template.source.enemy(row.rider_id).definition.generated_components)
            profile = mount_companion_profile(mount.mount,
                barding=rider.armour is not None and rider.armour.barding)
            validate_pc_melee_source_types(row.snapshot.definition,profile.definition)
            if row.snapshot.definition != profile.definition:
                raise ValueError('runtime companion changed its canonical physical profile')
            self._companion_sources[actor] = row
            self._companion_profiles[actor] = profile
        values = {name: getattr(template, name) for name in _FRAME_FIELDS}
        self._derivation = (template, None)
        try:
            self.current = _PcRuntimeFrame(**values, _owner=self)
        finally:
            self._derivation = None

    def require_frame(self, frame):
        if (self._closed or type(frame) is not _PcRuntimeFrame or frame._owner is not self
                or self._issued.get(id(frame)) is not frame or frame.source is not self.template.source):
            raise ValueError('runtime query requires a frame issued by this live encounter')

    def require_current(self, frame):
        self.require_frame(frame)
        if frame is not self.current:
            raise ValueError('runtime transition requires its exact current before frame')

    def issue(self, frame):
        if self._closed or self._derivation is None:
            raise ValueError('runtime frames are constructed only by canonical projection or advice')
        before, proof = self._derivation
        if frame.source is not self.template.source:
            raise ValueError('runtime transition cannot replace its prepared source')
        history = frame.history
        if type(history) is not tuple:
            raise TypeError('runtime history requires exact ordered proofs')
        same = history is before.history
        if not same:
            same = len(history) == len(before.history) and all(a is b for a,b in zip(history,before.history))
        appended = (proof is not None and len(history) == len(before.history)+1
            and history[-1] is proof and all(a is b for a,b in zip(history,before.history)))
        if not same and not appended:
            raise ValueError('runtime derivation changed its actual proof prefix')
        exited=before.exited_npc_ids
        if appended:
            from towr.domain.pc_npc_exit_models import PcNpcExitProof
            from towr.domain.pc_persuade_models import PcPersuadeProof
            if type(proof) is PcPersuadeProof and proof.withdrew:
                exited=tuple(actor for actor in self._npc_ids if actor in (*exited,proof.offer.target_id))
            from towr.domain.pc_fascinating_rift_models import PcFascinatingRiftClose
            if type(proof) is PcNpcExitProof and frame.source.npc_broken_exit_policy is not None:
                members=set((*exited,proof.request.actor_id))
                exited=tuple(actor for actor in self._npc_ids if actor in members)
            if type(proof) is PcFascinatingRiftClose and proof.entrant_id in self._npc_ids:
                exited=tuple(actor for actor in self._npc_ids if actor in (*exited,proof.entrant_id))
        object.__setattr__(frame,'_exited',exited)
        for name in _FRAME_FIELDS:
            if name in ('source', 'history'):
                continue
            value, old = getattr(frame, name), getattr(before, name)
            if value is old:
                continue
            allowed = self._types[name]
            if type(value) not in allowed and not (tuple in tuple(get_origin(t) for t in allowed)
                    and type(value) is tuple):
                raise TypeError('runtime field changed its declared value type: '+name)
            if name in self._elements:
                known = {id(row): row for row in old}
                for row in value:
                    if type(row) not in self._elements[name]:
                        raise TypeError('runtime bank changed its declared row type: '+name)
                    if known.get(id(row)) is row:
                        continue
                    self._readmit_changed_row(name, row, frame)
            elif value is not None and is_dataclass(value):
                replace(value)
        if tuple(row.actor_id for row in frame.party) != self._pc_ids:
            raise ValueError('runtime PC bank changed source membership or order')
        if tuple(row.state.actor_id for row in frame.enemies) != self._npc_ids:
            raise ValueError('runtime NPC bank changed source membership or order')
        if tuple(row.snapshot.state.actor_id for row in frame.companions) != tuple(self._companion_sources):
            raise ValueError('runtime companion bank changed source membership or order')
        if tuple(row.actor_id for row in frame.pets)!=tuple(self._pet_sources):
            raise ValueError('runtime pet bank changed source membership or order')
        if bool(frame.pending or frame.pending_wound is not None) != (frame.pending_actor_id is not None):
            raise ValueError('runtime continuation lost its actual pending owner')
        from towr.domain.pc_runtime_features import PcMechanism
        banks = {
            PcMechanism.MAGIC: ('magic_pending','casting_window','ongoing_dispel_window',
                'magic_modifiers','magic_notes','npc_magic'),
            PcMechanism.MOUNTS: ('mounts','companions'),
            PcMechanism.OATHS: ('oaths',), PcMechanism.NETS: ('weighted_nets',),
            PcMechanism.BRIARROOT: ('briarroot_bindings',),
        }
        for mechanism,names in banks.items():
            if not self.features.active(mechanism) and any(getattr(frame,name) for name in names):
                raise ValueError('runtime frame introduced a mechanism absent from its complete source')
        self._issued[id(frame)] = frame

    def _readmit_changed_row(self, name, row, frame):
        if name == 'enemies':
            from towr.domain.injury_models import CharacterInjuryState, ProfileInjuryState
            from towr.domain.turn_models import CombatSide
            state = row.state
            from towr.domain.pc_changeling_models import changeling_transformation
            transform=changeling_transformation(frame,state.actor_id)
            definition=self._definitions.get(state.actor_id) if transform is None else transform.aspect.definition
            if row.definition is not definition and (transform is None or row.definition!=definition):
                raise ValueError('runtime NPC changed definition without its actual Changeling transformation')
            if (type(state.side) is not CombatSide
                    or type(state.injury) not in (CharacterInjuryState, ProfileInjuryState)):
                raise ValueError('runtime NPC changed its fixed definition, side type or injury role')
            original = self.template.enemy(state.actor_id)
            if state.side is not original.state.side:
                raise ValueError('runtime NPC changed its actual side')
            replace(state.injury.conditions)
            replace(state.injury)
            replace(state.current_resilience)
            replace(state)
            replace(row)
        else:
            if name=='pets':
                original=self._pet_sources.get(row.actor_id)
                if original is None or row.source!=original.source or row.snapshot.definition!=original.snapshot.definition or row.snapshot.state.side is not original.snapshot.state.side:
                    raise ValueError('runtime pet changed its fixed source, definition or side')
            if name == 'companions':
                original = self._companion_sources.get(row.snapshot.state.actor_id)
                if (original is None or row.rider_id != original.rider_id
                        or row.snapshot.definition is not original.snapshot.definition
                        or row.snapshot.state.side is not original.snapshot.state.side):
                    raise ValueError('runtime companion changed its fixed rider, definition or side')
            if not is_dataclass(row):
                return
            replace(row)
            if name == 'party':
                from towr.domain.pc_melee_models import _readmit_fate
                from towr.domain.pc_combat_equipment_models import validate_pc_weapon_inventory
                replace(row.injury)
                replace(row.injury.conditions)
                replace(row.daily_wounds)
                _readmit_fate(row.fate,row.actor_id)
                validate_pc_weapon_inventory(row,self.template.source.participant(row.actor_id),state=frame)

    def companion_profile(self, frame, actor):
        self.require_frame(frame)
        if type(actor) is not str or not actor.strip():
            raise TypeError('companion actor requires an exact nonempty identifier')
        row = next((row for row in frame.companions if row.snapshot.state.actor_id == actor),None)
        if row is None:
            raise ValueError('own mount profile requires an actual companion actor')
        original = self._companion_sources[actor]
        mounted = tuple(mount for mount in frame.mounts if mount.actor_id == row.rider_id)
        if (row.rider_id != original.rider_id or row.snapshot.definition is not original.snapshot.definition
                or row.snapshot.state.side is not original.snapshot.state.side
                or len(mounted) != 1 or mounted[0].mount is not self._initial_mounts[row.rider_id].mount):
            raise ValueError('companion profile changed its actual initial mount source')
        return self._companion_profiles[actor]

    def query(self, frame, operation, arguments, calculate):
        """Reuse a pure result only while this exact immutable view is issued.

        Argument types are part of the key: a str-enum, its wire string and
        bool/int aliases must never borrow each other's admission.
        """
        self.require_frame(frame)
        memo=self._queries.setdefault(id(frame),{})
        key=(operation,tuple((type(value),value) for value in arguments))
        if key not in memo:
            value=calculate()  # Failed evaluations are never retained.
            memo[key]=value
        return memo[key]

    @contextmanager
    def projection(self, before, proof):
        self.require_current(before)
        if self._derivation is not None:
            raise ValueError('runtime cannot nest actual transitions')
        self._derivation = (before, proof)
        try:
            yield
        finally:
            self._derivation = None

    def forecast(self, before, changes):
        self.require_frame(before)
        previous = self._derivation
        self._derivation = (before, None)
        try:
            return replace(before, **changes)
        finally:
            self._derivation = previous

    def apply(self, before, proof):
        """Derive and commit internally; callers cannot supply a purported after."""
        from towr.domain.pc_actor_models import _actor_query_operation
        from towr.domain.pc_melee_result_models import _project_pc_melee_transition
        from towr.domain._pc_melee_projection import project_pc_frame_step
        self.require_current(before)
        @_actor_query_operation
        def derive():
            with self.projection(before,proof):
                return _project_pc_melee_transition(before,proof,project_pc_frame_step,self.require_frame)
        after=derive()
        from towr.domain.pc_melee_result_models import pc_proof_executes_action
        self.require_current(before)
        self.require_frame(after)
        if (len(after.history) != len(before.history)+1 or after.history[-1] is not proof
                or any(a is not b for a,b in zip(after.history,before.history))):
            raise ValueError('runtime commit must append exactly its actual canonical proof')
        self.current = after
        self.executed_actions += int(pc_proof_executes_action(proof))
        return after

    def release_views(self):
        self._issued = {id(self.current): self.current}
        current=self._queries.get(id(self.current))
        self._queries={} if current is None else {id(self.current):current}

    def close(self):
        self._closed = True
        self._issued.clear()
        self._queries.clear()
        self.current = None
        self._derivation = None


def require_pc_execution_frame(state):
    """Public strict type or the exact live internal frame; no flag-based bypass."""
    if type(state) is PcMeleeState:
        return
    if type(state) is not _PcRuntimeFrame:
        raise TypeError('combat requires its exact public or owner-issued execution frame')
    state._owner.require_frame(state)


def pc_forecast_frame(state, **changes):
    if type(state) is _PcRuntimeFrame:
        return state._owner.forecast(state, changes)
    return replace(state, **changes)


def owned_pc_runtime_frame(state):
    if type(state) is _PcRuntimeFrame:
        state._owner.require_frame(state)
        return state
    return None


def pc_owned_query(state, operation, arguments, calculate):
    """Cold/public states always execute the complete ordinary query."""
    runtime=owned_pc_runtime_frame(state)
    return calculate() if runtime is None else runtime._owner.query(runtime,operation,arguments,calculate)


def readmit_pc_bound_frame(state):
    require_pc_execution_frame(state)
    if type(state) is PcMeleeState:
        replace(state)


def canonical_pc_bound_frame(state):
    """Export an actual issued prefix through the full public constructor.

    Source-bound physical receipts retain this cold-audited native snapshot,
    never a private runtime frame or a purported trusted after-state.
    """
    require_pc_execution_frame(state)
    if type(state) is PcMeleeState:return state
    owner=state._owner
    owner.require_current(state)
    return owner.query(state,'canonical-native-frame',(),
        lambda:PcMeleeState(**{name:getattr(state,name) for name in _FRAME_FIELDS}))
