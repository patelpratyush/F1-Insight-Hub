"""The circuits' own turn numbers, placed on our reconstructed line.

No openly licensed source gives turn positions, so this is a small table kept by hand. The numbers
were read off each circuit's published Formula 1 map (checked 2026-12-30). The positions are ours:
metres along the line `build_circuit` makes, at the tightest point of the bend that carries the
number. A circuit that isn't listed, or whose lap is no longer the listed length, has no official
numbers, and its corners are counted from the start line and called estimates instead.

To add one: process a session, take the apexes from the circuit endpoint, and number them from the
circuit's map. Gentle bends that carry a number but aren't tight enough to be detected go in too.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from f1_core.telemetry.circuit import Corner

LENGTH_TOLERANCE = 0.012
MATCH_M = 45.0  # a turn's marked point and the detected apex can be this far apart


@dataclass(frozen=True)
class Turn:
    number: int
    at_m: float


# ref: (length of our line when the positions were taken, ((turn, metres), ...)). A long bend that
# detection sees as two parts repeats its number.
_TURNS: dict[str, tuple[float, tuple[tuple[int, float], ...]]] = {
    "monaco": (
        3235,
        (
            *((1, 185), (2, 548), (3, 722), (4, 861), (5, 1084), (6, 1197), (7, 1262), (8, 1344)),
            *((9, 1663), (10, 1998), (11, 2034), (12, 2281), (13, 2426), (14, 2471), (15, 2596)),
            *((16, 2639), (17, 2700), (18, 2811), (19, 2894)),
        ),
    ),
    "monza": (
        5749,
        (
            *((1, 888), (2, 932), (3, 1424), (4, 2091), (5, 2142), (6, 2496), (7, 2820)),
            *((8, 3881), (9, 3986), (10, 4086), (11, 5134)),
        ),
    ),
    "yas_marina": (
        5206,
        (
            *((1, 365), (2, 622), (3, 796), (4, 1044), (5, 1406), (6, 2605), (7, 2658), (8, 2850)),
            *((9, 3667), (10, 4035), (11, 4167), (12, 4303), (13, 4396), (14, 4512), (15, 4797)),
            (16, 5031),
        ),
    ),
    "silverstone": (
        5806,
        (
            *((1, 402), (2, 626), (3, 879), (4, 1018), (5, 1210), (6, 1958), (7, 2136), (8, 2507)),
            *((9, 3039), (10, 3539), (11, 3661), (12, 3818), (13, 3961), (14, 4103), (15, 4982)),
            *((16, 5436), (17, 5516), (18, 5650)),
        ),
    ),
    "suzuka": (
        5745,
        (
            *((1, 673), (2, 815), (3, 1077), (4, 1191), (5, 1341), (6, 1543), (7, 1708), (7, 1975)),
            *((8, 2250), (9, 2410), (10, 2729), (11, 2866), (12, 3124), (12, 3487), (13, 3750)),
            *((14, 3903), (15, 4898), (16, 5314), (17, 5371), (18, 5458)),
        ),
    ),
}


def official_turns(circuit_ref: str | None, length_m: float) -> tuple[Turn, ...]:
    """Empty when the circuit isn't listed or its lap length has changed, which means a new
    layout or a line too different to trust the positions on."""
    listed = _TURNS.get(circuit_ref or "")
    if listed is None or abs(length_m / listed[0] - 1) > LENGTH_TOLERANCE:
        return ()
    return tuple(Turn(n, at * length_m / listed[0]) for n, at in listed[1])


def number_corners(
    corners: Sequence[Corner], turns: Sequence[Turn], length_m: float
) -> list[list[int]]:
    """The turn numbers each corner carries, each turn going to one corner. A turn too gentle to be
    a corner is left out, and a corner with no turn gets an empty list."""
    out: list[list[int]] = [[] for _ in corners]

    def apart(corner: Corner, at: float) -> float:
        d = abs(corner.apex_m - at)
        return min(d, length_m - d)

    for turn in turns:
        if not corners:
            break
        i = min(range(len(corners)), key=lambda k: apart(corners[k], turn.at_m))
        within = [k for k, c in enumerate(corners) if c.start_m <= turn.at_m <= c.end_m]
        if within and i not in within:
            i = within[0]
        if (within or apart(corners[i], turn.at_m) <= MATCH_M) and turn.number not in out[i]:
            out[i].append(turn.number)
    return out
