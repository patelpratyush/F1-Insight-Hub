"""Known answers of the strategy model, which the browser's copy of it is tested against.

uv run python apps/api/scripts/strategy_golden.py
"""

import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from f1_core.strategy import Stint, Strategy, StrategyParams, compare_strategies, verdict
from f1_core.strategy.timeline import scale_wear, strategy_timeline
from f1_core.strategy.tyres import default_tyre_models
from f1_core.tracks import track_profile

OUT = Path(__file__).resolve().parents[2] / "web" / "src" / "lib" / "strategy-model.golden.json"
N = 20_000
CASES: list[dict[str, Any]] = [
    {"circuit": None, "wear": 1.0, "fuel": 0.03, "wet": False, "sc_lap": None, "laps": 57,
     "plans": [[("MEDIUM", 27), ("HARD", 30)], [("SOFT", 19), ("MEDIUM", 19), ("MEDIUM", 19)]]},
    {"circuit": "monaco", "wear": 1.0, "fuel": 0.05, "wet": False, "sc_lap": 30, "laps": 78,
     "plans": [[("SOFT", 32), ("HARD", 46)], [("HARD", 33), ("MEDIUM", 45)]]},
    {"circuit": "silverstone", "wear": 1.7, "fuel": 0.03, "wet": False, "sc_lap": 12, "laps": 52,
     "plans": [[("MEDIUM", 25), ("HARD", 27)], [("HARD", 27), ("MEDIUM", 25)]]},
    {"circuit": "spa", "wear": 0.5, "fuel": 0.0, "wet": True, "sc_lap": None, "laps": 44,
     "plans": [[("INTERMEDIATE", 44)], [("WET", 20), ("INTERMEDIATE", 24)], [("SOFT", 44)]]},
]  # fmt: skip


def golden() -> list[dict[str, Any]]:
    out = []
    for case in CASES:
        tyres = default_tyre_models(track_profile(case["circuit"]))
        params = StrategyParams(
            total_laps=case["laps"],
            pit_loss_s=22.5,
            safety_car_probability=0.4,
            wet=case["wet"],
            tyres=tyres if case["wear"] == 1 else scale_wear(tyres, case["wear"]),
            fuel_effect_s=case["fuel"],
        )
        plans = [Strategy([Stint(c, n) for c, n in plan]) for plan in case["plans"]]
        lines = [strategy_timeline(params, p, case["sc_lap"]) for p in plans]
        compared = compare_strategies(params, plans, N, seed=7)
        rounded = [
            {
                "cumulative_s": [round(x, 6) for x in line.cumulative_s],
                "tyre_age": line.tyre_age,
                "stops": [asdict(s) for s in line.stops],
            }
            for line in lines
        ]
        simulated = [
            {k: round(v, 4) if isinstance(v, float) else v for k, v in asdict(c).items()}
            for c in compared
        ]
        out.append(
            {**case, "timelines": rounded, "simulated": simulated, "verdict": verdict(compared, N)}
        )
    return out


if __name__ == "__main__":
    OUT.write_text(json.dumps(golden(), separators=(",", ":")) + "\n")
    print(f"wrote {OUT}")
