"""Load the .env beside this file, then run Python with the given arguments.

Usage:  python run_with_env.py -m your_module [args]
Prints only whether each key is set, never its value.
"""
import os
import subprocess
import sys
from pathlib import Path

ENV_FILE = Path(__file__).with_name(".env")
CHECK = ("DEEPSEEK_API_KEY", "MOXIE_SERVICE_TOKEN", "MOXIE_SERVICE_URL")


def load_env(path: Path) -> None:
    if not path.exists():
        print(f"[env] no .env at {path}")
        return
    # utf-8-sig also handles the BOM that some Windows editors add
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        # a non-empty variable already set in the terminal takes priority
        if value and not os.environ.get(key):
            os.environ[key] = value


def main() -> int:
    load_env(ENV_FILE)
    for name in CHECK:
        print(f"[env] {name}: {'set' if os.environ.get(name) else 'MISSING'}")
    if len(sys.argv) < 2:
        return 0
    return subprocess.call([sys.executable, *sys.argv[1:]])


if __name__ == "__main__":
    raise SystemExit(main())