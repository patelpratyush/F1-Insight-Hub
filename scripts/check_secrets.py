"""Looks for credentials in the repository. Names the place and the kind, never the value.

  python3 scripts/check_secrets.py                 every tracked file
  python3 scripts/check_secrets.py --staged        what the next commit would add
  python3 scripts/check_secrets.py --since main    what the commits since then added

It knows the formats of the services we use, addresses with a password in them, and long random
values given to something called a key, secret, token or password. A made-up value in a test that
it takes for a real one gets `not-a-secret` on its line.
"""

import argparse
import math
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator
from pathlib import Path

ALLOW = "not-a-secret"
NAMED = r"[\w\-]*(?:key|secret|token|passw(?:or)?d|passwd)[\w\-]*"
VALUE = r"[0-9A-Za-z+/_\-]{20,}=*"
FORMATS = {
    "Google API key": r"\bAIza[0-9A-Za-z_\-]{35}\b",
    "GitHub token": r"\b(?:gh[pousr]_[0-9A-Za-z]{36,}|github_pat_[0-9A-Za-z_]{50,})\b",
    "Anthropic key": r"\bsk-ant-[0-9A-Za-z_\-]{20,}",
    "AWS or R2 key": r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b",
    "Neon password": r"\bnpg_[0-9A-Za-z]{10,}\b",
    "Resend key": r"\bre_[0-9A-Za-z]{8,}_[0-9A-Za-z]{16,}\b",
    "Stripe key": r"\b[sr]k_live_[0-9A-Za-z]{16,}",
    "Slack token": r"\bxox[abprs]-[0-9A-Za-z\-]{20,}",
    "private key": r"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----\s*(?:\\n)?[A-Za-z0-9+/]{20,}",
    "Vercel share link": r"_vercel_share=[0-9A-Za-z]{16,}",
    "Healthchecks address": r"\bhc-ping\.com/[0-9a-f]{8}-[0-9a-f]{4}-",
}
URL = re.compile(r"\b[a-z][a-z0-9+]*://[^\s:@/'\"`<>{}$*]+:([^\s@'\"`<>{}$*]{8,})@([^\s/'\"`:?]+)")
OUR_MACHINE = re.compile(
    r"(?i)^(?:localhost|127\.0\.0\.1|\[::1\]|[a-z]\w*|(?:.+\.)?(?:example|internal|invalid|test|example\.\w+))$"
)
# Something in brackets after it is a function being called.
ASSIGNED = re.compile(rf"(?i)\b{NAMED}['\"]?\s*[:=]\s*['\"`]?({VALUE})(?![\w(.])")
HEX = re.compile(r"(?i)\b(?:key|secret|token|password)\b.*?(?<![0-9a-f])([0-9a-f]{32})(?![0-9a-f])")
SKIP = re.compile(r"(?:^|/)(?:uv\.lock|pnpm-lock\.yaml)$|\.(?:glb|png|jpg|ico|woff2?|parquet)$")


def _random(value: str) -> bool:
    """Digits, letters and little repetition. Short words joined by dashes or slashes are names."""
    if not (re.search(r"\d", value) and re.search(r"[A-Za-z]", value)):
        return False
    if max(len(part) for part in re.split(r"[-_/]", value)) < 16:
        return False
    counts = [value.count(c) / len(value) for c in set(value)]
    return -sum(p * math.log2(p) for p in counts) > 3.5


def kinds(line: str) -> Iterator[str]:
    """What kinds of credential a line seems to hold."""
    if ALLOW in line:
        return
    for kind, pattern in FORMATS.items():
        if re.search(pattern, line):
            yield kind
            return
    if any(not OUR_MACHINE.match(m[2]) for m in URL.finditer(line)):
        yield "address with a password"
    elif HEX.search(line) or any(_random(m[1]) for m in ASSIGNED.finditer(line)):
        yield "random value given to a key, secret, token or password"


def _git(*args: str) -> str:
    return subprocess.run(  # noqa: S603
        ["git", *args],  # noqa: S607
        check=True,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
    ).stdout


def tracked() -> Iterator[tuple[str, str]]:
    for name in _git("ls-files", "-z").split("\0"):
        file = Path(name)
        if name and not SKIP.search(name) and file.is_file() and not file.is_symlink():
            text = file.read_bytes()
            if b"\0" not in text[:8000]:
                for number, line in enumerate(text.decode(errors="replace").splitlines(), 1):
                    yield f"{name}:{number}", line


def added(diff: str) -> Iterator[tuple[str, str]]:
    commit = name = ""
    number = 0
    for line in diff.splitlines():
        if line.startswith("commit "):
            commit = f" (commit {line[7:14]})"
        elif line.startswith("+++ "):
            name = line[6:].rstrip("\t")
        elif line.startswith("@@"):
            number = int(re.search(r"\+(\d+)", line)[1])  # type: ignore[index]
        elif line.startswith("+"):
            if not SKIP.search(name):
                yield f"{name}:{number}{commit}", line[1:]
            number += 1


def check(lines: Iterable[tuple[str, str]]) -> list[str]:
    return [f"{place}: {kind}" for place, line in lines for kind in kinds(line)]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--staged", action="store_true")
    parser.add_argument("--since")
    args = parser.parse_args()
    options = ("-U0", "--no-color", "--no-ext-diff")
    if args.staged:
        found = check(added(_git("diff", "--cached", *options)))
    elif args.since:
        found = check(
            added(_git("log", "-p", "--format=commit %H", *options, f"{args.since}..HEAD"))
        )
    else:
        found = check(tracked())
    for place in found:
        print(place)
    if found:
        print(
            "\nThis looks like a credential. If it is one and was pushed, revoke it first:\n"
            f"it stays in the history. If it is made up, put `{ALLOW}` in a comment there.",
            file=sys.stderr,
        )
    return bool(found)


if __name__ == "__main__":
    sys.exit(main())
