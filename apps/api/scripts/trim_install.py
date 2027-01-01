"""Part of Vercel's build command: takes out installed files that the API never opens.

Every deployment keeps its own copy, and the free plan has 10 GB in all. Two kinds go:
botocore's descriptions of some 400 AWS services (we use S3), and the packages' own tests.
check_install.py runs afterwards, so a deployment that misses something is never made.
"""

import importlib.util
import shutil
import site
from pathlib import Path


def trim(packages: Path) -> int:
    data = packages / "botocore" / "data"
    services = [p for p in data.iterdir() if p.is_dir() and p.name != "s3"]
    tests = [p for p in packages.rglob("tests") if p.is_dir()]
    freed = 0
    for folder in [*services, *tests]:
        if folder.exists():  # one inside another is gone already
            freed += sum(f.stat().st_size for f in folder.rglob("*") if f.is_file())
            shutil.rmtree(folder)
    return freed


def main() -> None:
    if importlib.util.find_spec("pytest"):
        raise SystemExit("This is a development environment: left alone.")
    freed = sum(trim(Path(p)) for p in site.getsitepackages() if (Path(p) / "botocore").is_dir())
    print(f"Took out {freed / 1e6:.0f} MB the API never opens.")


if __name__ == "__main__":
    main()
