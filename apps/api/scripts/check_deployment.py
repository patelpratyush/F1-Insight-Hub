"""Checks a deployment from the outside. Only reads, needs no credentials, sends nothing private.

    uv run python apps/api/scripts/check_deployment.py --api https://API --web https://WEB
    uv run python apps/api/scripts/check_deployment.py --web https://WEB     # the site alone

Ends with an error if something that should work doesn't. "Note" lines are worth a look.
"""

import argparse
import re
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

PAGES = ["/", "/calendar", "/standings", "/telemetry", "/replay", "/predictions", "/strategy",
         "/garage", "/methodology", "/news", "/about", "/sign-in"]  # fmt: skip
SECRETS = re.compile(
    r"(postgres(ql)?(\+asyncpg)?://[^\s\"']+:[^\s\"']+@|BETTER_AUTH_SECRET|S3_SECRET_KEY|re_[A-Za-z0-9]{20,})"
)
Say = Callable[[str, str, str], None]


def check_api(http: httpx.Client, api: str, web: str | None, say: Say) -> None:
    started = time.monotonic()
    alive = http.get(f"{api}/healthz")
    say("ok" if alive.status_code == 200 else "FAIL", "api answers",
        f"{alive.status_code} in {time.monotonic() - started:.1f} s")  # fmt: skip
    if alive.status_code != 200:
        return
    ready = http.get(f"{api}/readyz")
    say("ok" if ready.status_code == 200 else "FAIL", "api can reach what it needs", ready.text)
    races = http.get(f"{api}/v1/calendar")
    count = len(races.json()) if races.status_code == 200 else 0
    say("ok" if count else "FAIL", "calendar has races", f"{races.status_code}, {count} races")
    cache = races.headers.get("cache-control", "")
    say("ok" if "max-age" in cache else "note", "public answers can be cached", cache or "no")
    fresh: list[dict[str, Any]] = http.get(f"{api}/v1/meta/freshness").json()
    limit = datetime.now(UTC) - timedelta(days=2)
    late = [
        r["job"] for r in fresh
        if not r["last_success_at"] or datetime.fromisoformat(r["last_success_at"]) < limit
    ]  # fmt: skip
    say("note" if late or not fresh else "ok", "jobs ran in the last two days",
        f"not: {', '.join(late)}" if late else f"{len(fresh)} jobs")  # fmt: skip
    private = http.get(f"{api}/v1/favorites")
    say("ok" if private.status_code == 401 else "FAIL", "private data needs a sign-in",
        str(private.status_code))  # fmt: skip
    if web:
        for origin, wanted in ((web, True), ("https://not-ours.example", False)):
            allowed = http.get(f"{api}/v1/calendar", headers={"Origin": origin}).headers.get(
                "access-control-allow-origin"
            )
            say("ok" if (allowed == origin) == wanted else "FAIL",
                f"browser calls from {origin} {'allowed' if wanted else 'refused'}",
                allowed or "no header")  # fmt: skip


def check_web(http: httpx.Client, web: str, has_api: bool, say: Say) -> None:
    for path in PAGES:
        r = http.get(web + path)
        broken = r.status_code != 200 or "This page didn&#x27;t load" in r.text
        say("FAIL" if broken else "ok", f"page {path}", str(r.status_code))
        if leak := SECRETS.search(r.text):
            say("FAIL", f"page {path} shows a secret", leak.group()[:12] + "...")
        if not broken and "Showing saved data from" in r.text:
            say("FAIL" if has_api else "note", f"page {path}", "is showing saved data")
    home = http.get(web)
    for header in ("content-security-policy", "x-frame-options", "x-content-type-options"):
        say("ok" if header in home.headers else "FAIL", f"header {header}",
            home.headers.get(header, "missing")[:60])  # fmt: skip
    keys = http.get(f"{web}/api/auth/jwks")
    say("ok" if keys.status_code == 200 and "keys" in keys.text else "FAIL",
        "sign-in service answers", str(keys.status_code))  # fmt: skip
    saved = http.get(f"{web}/saved/index.json")
    good = saved.status_code == 200
    say("ok" if good else "FAIL", "saved data is deployed",
        f"{len(saved.json()['files'])} answers from {saved.json()['taken_at'][:10]}"
        if good else str(saved.status_code))  # fmt: skip
    car = http.head(f"{web}/models/car/car-low.glb")
    say("ok" if car.status_code == 200 else "FAIL", "car model is deployed", str(car.status_code))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api")
    parser.add_argument("--web")
    args = parser.parse_args()
    failed = 0

    def say(state: str, what: str, detail: str) -> None:
        nonlocal failed
        failed += state == "FAIL"
        print(f"{state:<5} {what}: {detail}")

    api, web = (u and u.rstrip("/") for u in (args.api, args.web))
    # A free database and api may both be asleep, so the first answer can take a while.
    with httpx.Client(timeout=60, follow_redirects=True) as http:
        try:
            if api:
                check_api(http, api, web, say)
        except httpx.HTTPError as e:
            say("FAIL", "api can't be reached", type(e).__name__)
        try:
            if web:
                check_web(http, web, bool(api), say)
        except httpx.HTTPError as e:
            say("FAIL", "web can't be reached", type(e).__name__)
    print(f"\n{'All good' if not failed else f'{failed} failed'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
