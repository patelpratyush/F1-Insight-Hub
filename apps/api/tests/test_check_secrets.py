"""scripts/check_secrets.py. The values are put together here, so this file holds none itself."""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "check_secrets.py"
MIX = "q7Rk2vXz9LmT4wBn8sYc"  # 20 characters, no pattern


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_secrets", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check = _load()

REAL = [
    "AI" + "za" + (MIX * 2)[:35],
    "gh" + "p_" + (MIX * 2)[:36],
    "github" + "_pat_" + MIX + "_" + MIX * 2,
    "sk-" + "ant-api03-" + MIX,
    "AK" + "IA" + "Q7RK2VXZ9LMT4WBN",
    "np" + "g_" + MIX,
    "-----BEGIN " + "PRIVATE KEY-----\\n" + MIX * 2,
    "post" + f"gres://f1:{MIX}@ep-cool-name.eu.aws.neon.tech/f1",
    "https" + f"://hc-ping.com/{'1a2b3c4d'}-0000-4000-8000-000000000000",
    f"S3_SECRET_KEY={MIX * 2}",
    f'  "client_secret": "{MIX * 2}",',
    "- Delete the key `" + "0123456789abcdef" * 2 + "`",
]
MADE_UP = [
    "GEMINI_API_KEY=your_gemini_api_key_here",
    "BETTER_AUTH_SECRET: ci-secret-ci-secret-ci-secret-ci-secret",
    "S3_SECRET_KEY: ${{ secrets.S3_SECRET_KEY }}",
    "postgresql+asyncpg://f1:f1f1f1f1f1@localhost:5432/f1",
    "postgresql://USER:PASSWORD@HOST/DB",
    'object_key="telemetry/2097/1/R/tel_d/3.parquet",',
    "applicationServerKey: urlBase64ToUint8Array(vapidKey),",
    "uses: actions/checkout@11bd71901bbe5b1630ceea73d27597364c9af683",
    "ETag: 0123456789abcdef0123456789abcdef",
    f"TOKEN={MIX * 2}  # not-a-secret",
]


@pytest.mark.parametrize("line", REAL)
def test_finds(line: str) -> None:
    found = check.check([("a.py:3", line)])
    assert len(found) == 1
    assert found[0].startswith("a.py:3: ")
    assert MIX not in found[0] and "0123456789abcdef" not in found[0]


@pytest.mark.parametrize("line", MADE_UP)
def test_leaves_alone(line: str) -> None:
    assert check.check([("a.py:3", line)]) == []


def test_stops_a_commit_and_sees_what_a_later_one_took_out(tmp_path: Path) -> None:
    def git(*args: str) -> str:
        who = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        done = subprocess.run(  # noqa: S603
            ["git", *who, *args],  # noqa: S607
            cwd=tmp_path,
            check=True,
            capture_output=True,
            text=True,
        )
        return done.stdout.strip()

    def run(*args: str) -> tuple[int, str]:
        done = subprocess.run(  # noqa: S603
            [sys.executable, str(SCRIPT), *args],
            cwd=tmp_path,
            check=False,
            capture_output=True,
            text=True,
            env={"PATH": os.environ["PATH"]},
        )
        assert REAL[0] not in done.stdout + done.stderr
        return done.returncode, done.stdout

    git("init", "-q", "-b", "main")
    (tmp_path / "a.txt").write_text("one\n")
    git("add", "-A")
    git("commit", "-q", "-m", "first")
    first = git("rev-parse", "HEAD")
    assert run() == (0, "")

    (tmp_path / "a.txt").write_text(f"one\ntwo\n{REAL[0]}\n")
    git("add", "-A")
    assert run("--staged") == (1, "a.txt:3: Google API key\n")
    git("commit", "-q", "-m", "oops")
    assert run() == (1, "a.txt:3: Google API key\n")

    (tmp_path / "a.txt").write_text("one\n")
    git("commit", "-q", "-a", "-m", "taken out")
    assert run() == (0, "")
    code, text = run("--since", first)
    assert code == 1
    assert text.startswith("a.txt:3 (commit ") and text.endswith("): Google API key\n")


def test_this_repository_holds_none() -> None:
    done = subprocess.run(  # noqa: S603
        [sys.executable, str(SCRIPT)],
        cwd=SCRIPT.parents[1],
        capture_output=True,
        text=True,
        check=False,
    )
    assert (done.returncode, done.stdout) == (0, "")
