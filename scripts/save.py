"""Back up and restore the saved game (the `lso-data` volume's lso.db). `make backup` and `make restore` run it inside
the app's image, with the volume at /data and the checkout's backups/ folder at /backups.

    python save.py backup            copy /data/lso.db to /backups/lso-YYYY-MM-DD-HHMMSS.db (safe while the game runs)
    python save.py check FILE        say what FILE holds, or fail if it isn't a healthy save
    python save.py restore FILE      check FILE, then make it /data/lso.db (only with the app stopped: make restore does that)

A backup is one self-contained SQLite file: the event log and the snapshot, the same as the live save. It's taken with
SQLite's backup API, so a write landing mid-copy can't tear it.
"""

from __future__ import annotations

import os
import sqlite3
import sys
import time
from pathlib import Path

DATA = Path(os.environ.get("LSO_DATA_DIR", "/data"))
LIVE = DATA / "lso.db"
OUT = Path(os.environ.get("LSO_BACKUP_DIR", "/backups"))


def summary(db: sqlite3.Connection) -> str:
    """What a save holds, in one line, or raise if it isn't one of ours."""
    try:
        ok = db.execute("PRAGMA integrity_check").fetchone()[0]
    except sqlite3.DatabaseError as e:
        raise SystemExit(f"not a save: {e}") from None
    if ok != "ok":
        raise SystemExit(f"not a healthy SQLite file: {ok}")
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    if not {"events", "snapshot", "meta"} <= tables:
        raise SystemExit("not a Last Stable Orbit save (no events/snapshot tables)")
    snap = db.execute("SELECT seq FROM snapshot WHERE id = 1").fetchone()
    if not snap:
        raise SystemExit("this save has no snapshot: nothing to restore")
    n, last = db.execute("SELECT count(*), max(ts) FROM events").fetchone()
    return f"{n} events, last change {ago(last)}"


def ago(ts: float | None) -> str:
    """How long ago, in words: the container's clock is UTC and the table's isn't, so no times of day."""
    if not ts:
        return "never"
    s = max(0, time.time() - ts)
    for size, unit in ((86400, "day"), (3600, "hour"), (60, "minute")):
        if s >= size:
            n = int(s // size)
            return f"{n} {unit}{'s' if n > 1 else ''} ago"
    return "just now"


def backup() -> None:
    if not LIVE.exists():
        print("No saved game yet: nothing to back up.")
        return
    OUT.mkdir(parents=True, exist_ok=True)
    # the name's time is the host's (make passes it in), so it matches the clock on the wall
    dest = OUT / f"lso-{os.environ.get('STAMP') or time.strftime('%Y-%m-%d-%H%M%S')}.db"
    part = dest.with_suffix(".part")
    src = sqlite3.connect(LIVE)  # only read: the backup API never writes to its source
    out = sqlite3.connect(part)
    with out:
        src.backup(out)
    src.close()
    out.execute("PRAGMA journal_mode=DELETE")  # one file, no -wal beside it
    line = summary(out)
    out.close()
    part.replace(dest)
    uid, gid = os.environ.get("HOST_UID"), os.environ.get("HOST_GID")
    if uid and gid:  # the container runs as root: hand the file to whoever ran make
        os.chown(dest, int(uid), int(gid))
    print(f"Backed up to backups/{dest.name} ({line})")


def open_backup(name: str) -> sqlite3.Connection:
    path = Path(name)
    if not path.exists():
        raise SystemExit(f"{name}: no such backup")
    return sqlite3.connect(f"file:{path}?mode=ro&immutable=1", uri=True)


def check(name: str) -> None:
    print(f"{Path(name).name}: {summary(open_backup(name))}")


def restore(name: str) -> None:
    src_path = Path(name)
    src = open_backup(name)
    line = summary(src)
    part = DATA / "lso.db.restoring"
    part.unlink(missing_ok=True)
    out = sqlite3.connect(part)
    with out:
        src.backup(out)
    src.close()
    out.close()
    for extra in ("lso.db-wal", "lso.db-shm"):  # the old save's, which would otherwise be replayed over the new one
        (DATA / extra).unlink(missing_ok=True)
    part.replace(LIVE)
    print(f"Restored {src_path.name} ({line})")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["backup"]:
            backup()
        case ["check", name]:
            check(name)
        case ["restore", name]:
            restore(name)
        case _:
            raise SystemExit(__doc__)
