"""Signals beyond the race result. Qualifying order is the strongest early signal of a new car
order, so it is weighted up in the first rounds of a regulation-reset season."""

from f1_core.ratings.elo import DnfReason, RaceOutcome, update_ratings
from f1_core.ratings.priors import REGULATION_RESETS, RatingParams, Ratings

_ACCIDENT = ("accident", "collision", "spun", "crash")
_MECHANICAL = (
    "engine", "gearbox", "transmission", "hydraulic", "brake", "suspension", "electric",
    "power", "oil", "water", "fuel", "overheat", "wheel", "exhaust", "turbo", "ers", "mechanical",
    "clutch", "driveshaft", "battery", "radiator", "throttle", "steering", "cooling", "pneumatic",
    "differential", "halfshaft", "vibration", "drivetrain", "tyre", "puncture",
)  # fmt: skip


def apply_round(
    prior: Ratings,
    qualifying: RaceOutcome | None,
    race: RaceOutcome,
    params: RatingParams = RatingParams(),  # noqa: B008 - frozen, safe as a default
) -> Ratings:
    """One race weekend: qualifying (if any) then the race."""
    if qualifying is not None and qualifying.finishing:
        prior = qualifying_update(prior, qualifying, params)
    return update_ratings(prior, race, params)


def dnf_reason(status: str | None) -> DnfReason | None:
    """Classify a Jolpica result status. None for finishers (incl. "+n Laps", "Lapped")."""
    if status is None or status in ("Finished", "Lapped") or status.startswith("+"):
        return None
    s = status.lower()
    if any(word in s for word in _ACCIDENT):
        return "accident"
    if any(word in s for word in _MECHANICAL):
        return "mechanical"
    return "other"


def qualifying_update(
    prior: Ratings,
    qualifying: RaceOutcome,
    params: RatingParams = RatingParams(),  # noqa: B008 - frozen, safe as a default
) -> Ratings:
    """Update from a qualifying order (positions = qualifying positions)."""
    early_reset = (
        qualifying.season in REGULATION_RESETS and qualifying.round <= params.reset_boost_rounds
    )
    weight = params.quali_weight_reset if early_reset else params.quali_weight
    return update_ratings(prior, qualifying, params, weight=weight)
