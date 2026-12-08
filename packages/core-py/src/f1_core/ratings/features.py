"""Signals beyond the race result. Qualifying order is the strongest early signal of a new car
order, so it is weighted up in the first rounds of a regulation-reset season."""

from f1_core.ratings.elo import RaceOutcome, update_ratings
from f1_core.ratings.priors import REGULATION_RESETS, RatingParams, Ratings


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
