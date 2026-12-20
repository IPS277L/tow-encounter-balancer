"""Person-owned active Talisman, queried before any Wound is accepted."""
from towr.domain.talisman_models import TalismanKind
from towr.domain.talisman_protection_models import TalismanProtectionRoll


class PcTalismanProtectionDecisions:
    def __init__(self, state, base):
        self.state, self.base = state, base

    def __getattr__(self, name):
        return getattr(self.base, name)

    def talisman_protection(self, *, request_id, target_id, count, rng):
        from towr.domain.pc_talisman_models import actor_has_talisman
        active = actor_has_talisman(self.state, target_id, TalismanKind.PROTECTION)
        recorded = getattr(self.base, 'talisman_protection', None)
        if recorded is not None:
            result = recorded(request_id=request_id, target_id=target_id, count=count, rng=rng)
            if (result is not None) != active:
                raise ValueError('Talisman receipt must match its actual active owner')
            return result
        if active:
            if rng is None:
                raise ValueError('Talisman protection requires explicit RNG')
            return TalismanProtectionRoll(request_id, target_id,
                tuple(rng.randint(1, 10) for _ in range(count)))
        return None


def pc_talisman_protection_decisions(state, base):
    if type(base) is PcTalismanProtectionDecisions and base.state is state:
        return base
    if getattr(base, 'talisman_protection', None) is None:
        sources = (*state.source.party,
            *(row.definition.generated_components for row in state.source.npc_sources),
            *(row.source.npc for row in getattr(state, 'reinforcements', ())))
        if not any(getattr(getattr(source, 'talisman', None), 'kind', None) is TalismanKind.PROTECTION
                for source in sources):
            return base
    return PcTalismanProtectionDecisions(state, base)


def validate_native_protection(state, result, target):
    from towr.domain.pc_talisman_models import actor_has_talisman
    from towr.domain.talisman_protection_models import protection_receipt
    from towr.domain.bilocation_impact_models import BilocationHarm
    receipt = protection_receipt(result)
    reveal = getattr(result, 'bilocation_reveal', None)
    incoming = receipt is not None or any(getattr(result, name, None) is not None for name in (
        'character_wound', 'profile_wound', 'pending_character_wound', 'deferred_character_wound', 'familiar_destruction')) or (
            reveal is not None and reveal.harm is BilocationHarm.WOUND)
    if incoming:
        active = actor_has_talisman(state, target, TalismanKind.PROTECTION)
        if active != (receipt is not None) or receipt is not None and receipt.target_id != target:
            raise ValueError('Wound requires exactly its actual Talisman protection receipt')
