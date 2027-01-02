"""Vercel's Python runtime looks here for `app`. Everywhere else runs `f1_api.main:create_app`."""

import time
from pathlib import Path

from f1_api import fast_start

HERE = Path(__file__).resolve().parent
fast_start.use(HERE / "_vendor", HERE / "compiled.bin")  # before anything large is loaded

from f1_api.main import create_app  # noqa: E402

app = create_app()
app.state.start_cpu_ms = round(time.process_time() * 1000)  # shown by /healthz
