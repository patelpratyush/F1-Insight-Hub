"""Walk-forward backtest on the recorded fixture, gated against the stored baseline.

    uv run python apps/worker/scripts/run_backtest.py --seasons 2014-2025 --n-sims 2000
    ... --write-baseline   # replace baselines/backtest_baseline.json (needs PR approval)
    ... --store            # also write per-season rows to backtest_results (DATABASE_URL)

Exit code 1 when the gate fails.
"""

import argparse
import asyncio
import json
import os
from pathlib import Path

from f1_core.backtest import BacktestReport, Baseline, check_gate, default_model, walk_forward
from f1_core.race_sim import MODEL_VERSION
from f1_db.session import make_engine, make_session_factory
from f1_worker.jobs.backtest_job import FIXTURE, load_fixture, parse_seasons, store_report

BASELINE = Path(__file__).resolve().parents[3] / "baselines" / "backtest_baseline.json"
RANK_FLOOR_MARGIN = 0.02  # floor = measured rank correlation minus this


def markdown(report: BacktestReport) -> str:
    lines = [
        f"### Backtest (model {MODEL_VERSION})",
        "",
        "| Group | Races | Brier win | Brier podium | Log loss win | Rank corr |",
        "|---|---|---|---|---|---|",
    ]
    rows = [(k, g) for k, g in report.groups.items()] + [
        (f"{s.season}{' (reset)' if s.reset else ''}", s.metrics) for s in report.seasons
    ]
    for name, m in rows:
        lines.append(
            f"| {name} | {m.n_races} | {m.brier_win:.4f} | {m.brier_podium:.4f}"
            f" | {m.log_loss_win:.4f} | {m.rank_corr:.3f} |"
        )
    return "\n".join(lines) + "\n"


async def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seasons", default="2014-2025")
    parser.add_argument("--n-sims", type=int, default=2000)
    parser.add_argument("--fixture", type=Path, default=FIXTURE)
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--write-baseline", action="store_true")
    parser.add_argument("--store", action="store_true")
    parser.add_argument("--markdown", type=Path, help="also write the metrics table here")
    args = parser.parse_args(argv)

    report = walk_forward(
        load_fixture(args.fixture, parse_seasons(args.seasons)), default_model, args.n_sims
    )
    table = markdown(report)
    print(table)
    if args.markdown:
        args.markdown.write_text(table)
    if args.store:
        engine = make_engine(os.environ["DATABASE_URL"])
        try:
            await store_report(make_session_factory(engine), report, MODEL_VERSION)
        finally:
            await engine.dispose()
    if args.write_baseline:
        baseline = Baseline(
            model_version=MODEL_VERSION,
            groups=report.groups,
            rank_corr_floor={
                k: round(g.rank_corr - RANK_FLOOR_MARGIN, 4) for k, g in report.groups.items()
            },
        )
        args.baseline.parent.mkdir(parents=True, exist_ok=True)
        args.baseline.write_text(json.dumps(baseline.to_json(), indent=2) + "\n")
        return 0
    gate = check_gate(report.groups, Baseline.from_json(json.loads(args.baseline.read_text())))
    print("gate:", "ok" if gate.ok else "FAILED", *gate.reasons, sep="\n")
    return 0 if gate.ok else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
