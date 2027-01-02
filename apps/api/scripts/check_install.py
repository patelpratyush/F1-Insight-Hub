"""Vercel's build command: starts the API from what was just installed, so a function that can't
start is never deployed. It connects to nothing. CI runs the same (.github/workflows/ci.yml).

vercel.json has to name both commands. Without them Vercel sees turbo.json at the top of the
repository and runs `pnpm install` and `turbo run build` instead, which install no Python at all.
"""

import importlib.util
import sys
from pathlib import Path


def main() -> None:
    for name in ("f1_api", "f1_core", "f1_db"):
        spec = importlib.util.find_spec(name)
        if spec is None or spec.origin is None:
            raise SystemExit(f"{name} isn't installed")
        # A link to the sources works during the build, but the sources aren't in the function.
        if not Path(spec.origin).resolve().is_relative_to(Path(sys.prefix).resolve()):
            raise SystemExit(f"{name} is only linked, not installed: use --no-editable")

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from pydantic import ValidationError
    from pydantic_settings import SettingsError

    try:
        from app import app  # type: ignore[import-not-found]
        from f1_db.storage import ObjectStore
        from fastapi.testclient import TestClient

        with TestClient(app) as client:
            status = client.get("/healthz").status_code
            # Loads boto3 and its description of S3, and reads the address. Sends nothing.
            _ = ObjectStore("https://storage.invalid", "k", "s", "b")._s3
            if app.state.store is not None:
                try:
                    _ = app.state.store._s3
                except ValueError:
                    raise SystemExit("S3_ENDPOINT must be a full https:// address") from None
    # Settings can hold passwords: name the setting, never print its value.
    except ValidationError as e:
        names = ", ".join(str(x["loc"][0]).upper() for x in e.errors(include_input=False))
        raise SystemExit(f"These environment variables have a wrong value: {names}") from None
    except SettingsError as e:
        raise SystemExit(f"An environment variable isn't valid JSON: {e}") from None
    if status != 200:
        raise SystemExit(f"/healthz answered {status}")
    print("The API starts from the installed packages.")

    # Everything the API needs is loaded now. See f1_api/fast_start.py.
    import f1_api
    from f1_api import fast_start

    packed = Path(__file__).resolve().parents[1] / "compiled.bin"
    count = fast_start.pack(Path(f1_api.__file__).resolve().parents[1], packed)
    print(f"Packed {count} translated modules, {packed.stat().st_size / 1e6:.0f} MB.")


if __name__ == "__main__":
    main()
