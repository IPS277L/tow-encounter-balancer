"""Resolve C27 lifetime boundaries without creating turns or applying cleanup."""
from towr.domain.ongoing_spell_lifetime_models import OngoingSpellLifetimeRequest, OngoingSpellLifetimeResult


def resolve_ongoing_spell_lifetime(request: OngoingSpellLifetimeRequest) -> OngoingSpellLifetimeResult:
    return OngoingSpellLifetimeResult(request)
