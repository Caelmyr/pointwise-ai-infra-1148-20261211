"""Keep the intake, mounting and inspection history in the same local room."""
from contextlib import contextmanager
from pathlib import Path
import sqlite3


SCHEMA = '''
CREATE TABLE IF NOT EXISTS trial (
    name TEXT PRIMARY KEY,
    document TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS mounting (
    run TEXT PRIMARY KEY,
    evidence TEXT REFERENCES trial(name),
    document TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS work (
    name TEXT PRIMARY KEY,
    run TEXT NOT NULL REFERENCES mounting(run),
    document TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS face (
    work TEXT REFERENCES work(name),
    revision INTEGER NOT NULL CHECK(revision IN (0, 1)),
    document TEXT NOT NULL,
    PRIMARY KEY(work, revision)
);
CREATE TABLE IF NOT EXISTS scan (
    ordinal INTEGER PRIMARY KEY,
    work TEXT NOT NULL REFERENCES work(name),
    attempt TEXT NOT NULL,
    revision INTEGER NOT NULL,
    accepted INTEGER NOT NULL CHECK(accepted IN (0, 1)),
    document TEXT NOT NULL,
    UNIQUE(work, attempt),
    FOREIGN KEY(work, revision) REFERENCES face(work, revision)
);
CREATE UNIQUE INDEX IF NOT EXISTS single_accept ON scan(work) WHERE accepted = 1;
'''


class Room:
    def __init__(self, filename):
        self.filename = Path(filename)
        self.filename.parent.mkdir(parents=True, exist_ok=True)
        with self.session() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def session(self, write=False):
        db = sqlite3.connect(self.filename, isolation_level=None, timeout=3)
        try:
            db.execute('PRAGMA foreign_keys = ON')
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()
