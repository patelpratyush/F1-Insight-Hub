"""What kind of place each circuit is, so its 3D scenery suits it.

Whether a circuit is permanent or temporary follows OpenF1's `circuit_type` (checked 2026-12-30),
with one refinement: circuits that mix public or service roads with purpose-built sections are
"hybrid". That and the surroundings are editorial. The scenery itself is generic: only the line,
its height and its corners come from data.
"""

from dataclasses import dataclass
from typing import Literal

Kind = Literal["permanent", "street", "hybrid"]
Surroundings = Literal["parkland", "desert", "urban"]


@dataclass(frozen=True)
class Setting:
    kind: Kind
    surroundings: Surroundings


CIRCUIT_SETTINGS: dict[str, Setting] = {
    "albert_park": Setting("hybrid", "parkland"),
    "americas": Setting("permanent", "parkland"),
    "bahrain": Setting("permanent", "desert"),
    "baku": Setting("street", "urban"),
    "catalunya": Setting("permanent", "parkland"),
    "hungaroring": Setting("permanent", "parkland"),
    "imola": Setting("permanent", "parkland"),
    "interlagos": Setting("permanent", "parkland"),
    "istanbul": Setting("permanent", "parkland"),
    "jeddah": Setting("street", "urban"),
    "losail": Setting("permanent", "desert"),
    "madring": Setting("hybrid", "urban"),
    "marina_bay": Setting("street", "urban"),
    "miami": Setting("hybrid", "urban"),
    "monaco": Setting("street", "urban"),
    "monza": Setting("permanent", "parkland"),
    "portimao": Setting("permanent", "parkland"),
    "red_bull_ring": Setting("permanent", "parkland"),
    "rodriguez": Setting("permanent", "parkland"),
    "sepang": Setting("permanent", "parkland"),
    "shanghai": Setting("permanent", "parkland"),
    "silverstone": Setting("permanent", "parkland"),
    "spa": Setting("permanent", "parkland"),
    "suzuka": Setting("permanent", "parkland"),
    "vegas": Setting("street", "urban"),
    "villeneuve": Setting("hybrid", "parkland"),
    "yas_marina": Setting("permanent", "urban"),
    "zandvoort": Setting("permanent", "parkland"),
}


def circuit_setting(ref: str | None) -> Setting | None:
    """None for a circuit nobody has described: the page then says its scenery is a placeholder."""
    return CIRCUIT_SETTINGS.get(ref or "")
