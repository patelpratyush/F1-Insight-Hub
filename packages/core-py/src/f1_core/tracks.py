"""Seeded track profiles keyed by Jolpica circuit ref. Values are editorial estimates on 0..1
(overtaking difficulty, power sensitivity, tyre degradation); unknown circuits are neutral."""

from f1_core.race_sim.model import NEUTRAL_TRACK, TrackProfile

TRACK_PROFILES: dict[str, TrackProfile] = {
    "albert_park": TrackProfile(0.55, 0.5, 0.4),
    "shanghai": TrackProfile(0.35, 0.55, 0.65),
    "suzuka": TrackProfile(0.7, 0.5, 0.6),
    "bahrain": TrackProfile(0.25, 0.55, 0.85),
    "jeddah": TrackProfile(0.4, 0.8, 0.35),
    "miami": TrackProfile(0.45, 0.6, 0.5),
    "imola": TrackProfile(0.8, 0.5, 0.45),
    "monaco": TrackProfile(1.0, 0.1, 0.2),
    "catalunya": TrackProfile(0.7, 0.45, 0.75),
    "villeneuve": TrackProfile(0.35, 0.7, 0.45),
    "red_bull_ring": TrackProfile(0.35, 0.65, 0.5),
    "silverstone": TrackProfile(0.45, 0.55, 0.75),
    "hungaroring": TrackProfile(0.85, 0.25, 0.6),
    "spa": TrackProfile(0.3, 0.8, 0.55),
    "zandvoort": TrackProfile(0.85, 0.35, 0.5),
    "monza": TrackProfile(0.3, 1.0, 0.35),
    "baku": TrackProfile(0.3, 0.85, 0.3),
    "marina_bay": TrackProfile(0.9, 0.25, 0.5),
    "americas": TrackProfile(0.4, 0.55, 0.65),
    "rodriguez": TrackProfile(0.5, 0.75, 0.4),
    "interlagos": TrackProfile(0.3, 0.6, 0.55),
    "vegas": TrackProfile(0.3, 0.85, 0.3),
    "losail": TrackProfile(0.6, 0.5, 0.9),
    "yas_marina": TrackProfile(0.55, 0.55, 0.45),
}


# Scheduled race length in laps on the current layout. A shortened or changed race may differ.
RACE_LAPS: dict[str, int] = {
    "albert_park": 58,
    "shanghai": 56,
    "suzuka": 53,
    "bahrain": 57,
    "jeddah": 50,
    "miami": 57,
    "imola": 63,
    "monaco": 78,
    "catalunya": 66,
    "villeneuve": 70,
    "red_bull_ring": 71,
    "silverstone": 52,
    "hungaroring": 70,
    "spa": 44,
    "zandvoort": 72,
    "monza": 53,
    "baku": 51,
    "marina_bay": 62,
    "americas": 56,
    "rodriguez": 71,
    "interlagos": 71,
    "vegas": 50,
    "losail": 57,
    "yas_marina": 58,
}


def track_profile(circuit_ref: str | None) -> TrackProfile:
    return TRACK_PROFILES.get(circuit_ref or "", NEUTRAL_TRACK)
