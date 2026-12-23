"""Back up and verify the database and recordings. Run from the project folder.

python -m backend.backup_tool backup <folder>    create a backup
python -m backend.backup_tool verify <folder>    check a backup is complete

To restore: stop Studio, then copy studio.db and recordings/ from the backup into backend/data/.
"""
import os
import shutil
import sqlite3
import sys
import time
from pathlib import Path

DB = Path(os.getenv("STUDIO_DB", Path(__file__).resolve().parent / "data" / "studio.db"))
RECORDINGS = Path(os.getenv("STUDIO_RECORDINGS", str(DB.parent / "recordings")))


def backup(dest: Path) -> Path:
    if not DB.exists():
        raise SystemExit(f"No database at {DB}")
    out = dest / time.strftime("studio-%Y%m%d-%H%M%S")
    out.mkdir(parents=True)
    src, dst = sqlite3.connect(DB), sqlite3.connect(out / "studio.db")
    try:
        src.backup(dst)  # consistent even while Studio is running
    finally:
        src.close()
        dst.close()
    if RECORDINGS.exists():
        shutil.copytree(RECORDINGS, out / "recordings")
    return out


def verify(folder: Path) -> list[str]:
    db = sqlite3.connect(f"{(folder / 'studio.db').resolve().as_uri()}?mode=ro", uri=True)
    try:
        problems = []
        if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            problems.append("database integrity check failed")
        for room, name, size in db.execute("SELECT room_id, filename, size_bytes FROM recordings"):
            f = folder / "recordings" / room / name
            if not f.is_file() or f.stat().st_size != size:
                problems.append(f"missing or wrong size: {room}/{name}")
        return problems
    finally:
        db.close()


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in ("backup", "verify"):
        raise SystemExit(__doc__)
    target = Path(sys.argv[2])
    if sys.argv[1] == "backup":
        target = backup(target)
        print(f"Backup written to {target}")
    issues = verify(target)
    print("Backup verified." if not issues else "\n".join(issues))
    raise SystemExit(1 if issues else 0)
