import argparse
import platform
import sqlite3
import sys
from importlib import import_module

PROFILES = {
    "starter": ("rich",),
    "core": ("rich", "fastapi", "httpx", "uvicorn", "pydantic", "fakeredis"),
    "analytics": ("rich", "duckdb"),
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Check lab prerequisites without installing or starting anything.")
    parser.add_argument("--profile", choices=PROFILES, default="core")
    profile: str = parser.parse_args().profile

    print(f"{platform.system()} {platform.machine()} | Python {platform.python_version()} | SQLite {sqlite3.sqlite_version}")
    print(sys.executable)
    errors: list[str] = []
    if sys.version_info < (3, 14):
        errors.append("Use Python 3.14 or later; the ID lab uses uuid.uuid7().")
    if sqlite3.sqlite_version_info < (3, 37, 0):
        errors.append("Use a Python build with SQLite 3.37 or later; the orders labs use STRICT tables.")

    for name in PROFILES[profile]:
        try:
            module = import_module(name)
        except (ImportError, OSError) as error:
            errors.append(f"Cannot import {name}: {error}")
        else:
            if name == "pydantic" and not hasattr(module.BaseModel, "model_validate"):
                errors.append("The HTTP labs need pydantic>=2.")

    if errors:
        for error in errors:
            print(error, file=sys.stderr)
        print(f"Follow the {profile} setup in README.md, then rerun this check.", file=sys.stderr)
        return 1
    print(f"{profile.capitalize()} lab prerequisites are available.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
