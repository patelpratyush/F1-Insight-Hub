"""What Vercel builds (scripts/vercel-skip.sh) and stores (apps/api/scripts/trim_install.py)."""

import importlib.util
import json
import os
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
SKIP = ROOT / "scripts" / "vercel-skip.sh"


class Repo:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir()
        self.git("init", "-q", "-b", "main")
        for name in ("apps/web/src/a.ts", "apps/api/src/a.py", "docs/a.md"):
            self.write(name, "1")
        (path / "scripts").mkdir()
        shutil.copy(SKIP, path / "scripts")
        self.first = self.commit()

    def git(self, *args: str) -> str:
        who = ["-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false"]
        return subprocess.run(  # noqa: S603
            ["git", *who, *args],  # noqa: S607
            cwd=self.path,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def write(self, name: str, text: str) -> None:
        file = self.path / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)

    def commit(self) -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        return self.git("rev-parse", "HEAD")

    def skips(self, project: str, **env: str) -> bool:
        done = subprocess.run(  # noqa: S603
            ["bash", "../../scripts/vercel-skip.sh", project],  # noqa: S607
            cwd=self.path / "apps" / project,
            env={"PATH": os.environ["PATH"], "SKIP_TEST_REMOTE": str(self.path), **env},
            capture_output=True,
            text=True,
            check=False,
        )
        assert done.returncode in (0, 1), done.stderr
        return done.returncode == 0


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return Repo(tmp_path / "repo")


@pytest.mark.parametrize(
    ("changed", "web", "api"),
    [
        ("docs/a.md", True, True),
        (".github/workflows/ci.yml", True, True),
        ("apps/worker/src/x.py", True, True),
        ("apps/timer/src/index.ts", True, True),
        ("apps/web/src/a.ts", False, True),
        ("apps/web/vercel.json", False, True),
        ("apps/web/src/a.test.ts", True, True),
        ("apps/web/e2e/a.spec.ts", True, True),
        ("packages/ui/src/x.tsx", False, True),
        ("pnpm-lock.yaml", False, True),
        ("apps/api/src/a.py", True, False),
        ("apps/api/tests/test_a.py", True, True),
        ("packages/core-py/src/x.py", True, False),
        ("packages/db-py/src/x.py", True, False),
        ("uv.lock", True, False),
        ("scripts/vercel-skip.sh", False, False),
    ],
)
def test_builds_only_what_changed(repo: Repo, changed: str, web: bool, api: bool) -> None:
    repo.write(changed, (repo.path / "scripts/vercel-skip.sh").read_text() + "\n# 2\n")
    repo.commit()
    repo.git("branch", "work")
    repo.git("checkout", "-q", "work")
    repo.git("branch", "-q", "-f", "main", repo.first)  # main doesn't have it yet
    for env in ("production", "preview"):
        before = {"VERCEL_ENV": env, "VERCEL_GIT_PREVIOUS_SHA": repo.first}
        assert (repo.skips("web", **before), repo.skips("api", **before)) == (web, api)


def test_counts_everything_since_the_last_deployment(repo: Repo) -> None:
    repo.write("apps/api/src/a.py", "2")
    repo.commit()
    repo.write("docs/a.md", "2")
    repo.commit()
    assert not repo.skips("api", VERCEL_ENV="production", VERCEL_GIT_PREVIOUS_SHA=repo.first)


def test_a_new_branch_is_compared_with_main(repo: Repo) -> None:
    repo.git("checkout", "-q", "-b", "feature")
    repo.write("apps/web/src/a.ts", "2")
    repo.commit()
    repo.write("docs/a.md", "2")
    repo.commit()
    assert not repo.skips("web", VERCEL_ENV="preview")
    assert repo.skips("api", VERCEL_ENV="preview")


def test_bringing_main_into_a_branch_is_no_change_of_its_own(repo: Repo) -> None:
    repo.git("checkout", "-q", "-b", "words")
    repo.write("docs/a.md", "2")
    deployed = repo.commit()
    repo.git("checkout", "-q", "main")
    repo.write("apps/web/src/a.ts", "2")
    repo.write("apps/api/src/a.py", "2")
    repo.commit()
    repo.git("checkout", "-q", "words")
    repo.git("merge", "-q", "--no-edit", "main")
    env = {"VERCEL_ENV": "preview", "VERCEL_GIT_PREVIOUS_SHA": deployed}
    assert repo.skips("web", **env) and repo.skips("api", **env)
    repo.write("apps/api/src/a.py", "3")
    repo.commit()
    assert repo.skips("web", **env) and not repo.skips("api", **env)


def test_builds_when_in_doubt(repo: Repo) -> None:
    here = repo.first
    assert not repo.skips("api", VERCEL_ENV="production")  # never deployed
    assert not repo.skips("api", VERCEL_ENV="production", VERCEL_GIT_PREVIOUS_SHA=here)  # Redeploy
    gone = {"VERCEL_GIT_PREVIOUS_SHA": "0" * 40}
    assert not repo.skips("api", VERCEL_ENV="production", **gone)
    nowhere = {"SKIP_TEST_REMOTE": str(repo.path / "nowhere")}
    assert not repo.skips("api", VERCEL_ENV="preview", **nowhere)


def test_knows_every_workspace_package_a_deployment_contains() -> None:
    script = SKIP.read_text()
    todo = ["apps/api/pyproject.toml"]
    seen: set[str] = set()
    while todo:
        deps = tomllib.loads((ROOT / todo.pop()).read_text())["project"]["dependencies"]
        for folder in {d.removeprefix("f1-") for d in deps if d.startswith("f1-")} - seen:
            seen.add(folder)
            assert f"packages/{folder}-py " in script
            todo.append(f"packages/{folder}-py/pyproject.toml")
    assert seen == {"core", "db"}
    web = json.loads((ROOT / "apps/web/package.json").read_text())["dependencies"]
    for name in (n for n, version in web.items() if version.startswith("workspace:")):
        assert f"packages/{name.removeprefix('@f1/')} " in script


def test_takes_out_only_what_the_api_never_opens(tmp_path: Path) -> None:
    spec = importlib.util.spec_from_file_location("trim", ROOT / "apps/api/scripts/trim_install.py")
    assert spec and spec.loader
    trim = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(trim)
    keep = ["botocore/data/s3/1/service-2.json.gz", "botocore/data/endpoints.json", "numpy/a.py"]
    go = ["botocore/data/ec2/1/service-2.json.gz", "numpy/tests/a.py", "numpy/tests/tests/b.py"]
    for name in keep + go:
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("12345")
    assert trim.trim(tmp_path) == 15
    assert sorted(
        str(f.relative_to(tmp_path)) for f in tmp_path.rglob("*") if f.is_file()
    ) == sorted(keep)
    with pytest.raises(SystemExit):  # never this environment
        trim.main()
