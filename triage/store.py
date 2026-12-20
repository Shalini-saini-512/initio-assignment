"""Transactional imports and reproducible, as-of-week views in SQLite."""

import json
import sqlite3
from collections.abc import Iterable
from dataclasses import asdict
from pathlib import Path

from .grouping import Matcher, Signature, short, signature
from .parser import blocks, parse

SCHEMA = """
CREATE TABLE IF NOT EXISTS imports (
    week INTEGER PRIMARY KEY, filename TEXT NOT NULL,
    added INTEGER DEFAULT 0, duplicates INTEGER DEFAULT 0, invalid INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS issues (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, reason TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS aliases (
    signature TEXT PRIMARY KEY, issue INTEGER NOT NULL REFERENCES issues,
    site TEXT NOT NULL, first_week INTEGER NOT NULL REFERENCES imports
);
CREATE TABLE IF NOT EXISTS reports (
    id TEXT PRIMARY KEY, issue INTEGER NOT NULL REFERENCES issues,
    week INTEGER NOT NULL REFERENCES imports, time TEXT NOT NULL,
    release TEXT NOT NULL, user TEXT, device TEXT NOT NULL, crashed INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS issue_week ON reports(issue, week);
CREATE INDEX IF NOT EXISTS issue_time ON reports(issue, time DESC, id);
CREATE TABLE IF NOT EXISTS traces (
    report TEXT PRIMARY KEY REFERENCES reports, body TEXT NOT NULL
);
"""


def connect(path: str | Path) -> sqlite3.Connection:
    db = sqlite3.connect(path, timeout=30)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    return db


def load_matcher(db):
    matcher = Matcher()
    for row in db.execute("SELECT * FROM aliases"):
        values = json.loads(row["signature"])
        values["frames"] = tuple(values["frames"])
        matcher.remember(Signature(**values), row["issue"])
    return matcher


def ingest(db: sqlite3.Connection, filename: str, lines: Iterable[str]) -> dict:
    """One file is one atomic week, even with zero accepted reports."""
    added = duplicates = invalid = 0
    with db:
        db.execute("BEGIN IMMEDIATE")
        week = db.execute("INSERT INTO imports(filename) VALUES (?)", (filename,)).lastrowid
        matcher = load_matcher(db)
        for block in blocks(lines):
            report = parse(block)
            if report is None:
                invalid += 1
                continue
            if db.execute("SELECT 1 FROM reports WHERE id=?", (report.id,)).fetchone():
                duplicates += 1
                continue

            sig = signature(report.trace)
            issue = matcher.match(sig)
            if issue is None:
                issue = db.execute(
                    "INSERT INTO issues(title, reason) VALUES (?,?)", (sig.title, sig.message)
                ).lastrowid
            if sig not in matcher.exact:
                matcher.remember(sig, issue)
                db.execute(
                    "INSERT INTO aliases VALUES (?,?,?,?)",
                    (json.dumps(asdict(sig)), issue, short(sig.site), week),
                )
            db.execute(
                "INSERT INTO reports VALUES (?,?,?,?,?,?,?,?)",
                (
                    report.id,
                    issue,
                    week,
                    report.time,
                    report.release,
                    report.user,
                    report.device,
                    report.crashed,
                ),
            )
            db.execute("INSERT INTO traces VALUES (?,?)", (report.id, report.trace))
            added += 1

        db.execute(
            "UPDATE imports SET added=?, duplicates=?, invalid=? WHERE week=?",
            (added, duplicates, invalid, week),
        )
        return dict(db.execute("SELECT * FROM imports WHERE week=?", (week,)).fetchone())


def reset(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        for table in ("traces", "reports", "aliases", "issues", "imports"):
            db.execute(f"DELETE FROM {table}")


def imports(db):
    return [dict(r) for r in db.execute("SELECT * FROM imports ORDER BY week")]


def status(first: int, last: int, previous: int | None, week: int) -> str:
    if last != week:
        return "quiet"
    if first == week:
        return "new"
    return "ongoing" if previous == week - 1 else "back"


STATS = """
SELECT i.id, i.title, i.reason, COUNT(*) AS reports, COUNT(DISTINCT user) AS users,
       MIN(time) AS first_seen, MAX(time) AS last_seen,
       MIN(week) AS first_week, MAX(week) AS last_week,
       MAX(CASE WHEN week < :week THEN week END) AS previous,
       COUNT(DISTINCT CASE WHEN week = :week THEN user END) AS users_now,
       COUNT(DISTINCT CASE WHEN week = :week AND crashed THEN user END) AS crash_users,
       SUM(week = :week) AS reports_now,
       SUM(week = :week AND crashed) AS crashes_now
FROM reports r JOIN issues i ON r.issue = i.id
WHERE week <= :week
GROUP BY i.id
ORDER BY users_now DESC, crash_users DESC, crashes_now DESC, reports_now DESC, i.id
"""


def issues(db, week):
    rows = [dict(r) for r in db.execute(STATS, {"week": week})]
    releases = {}
    for issue, version in db.execute(
        "SELECT DISTINCT issue, release FROM reports WHERE week<=? ORDER BY issue, release",
        (week,),
    ):
        releases.setdefault(issue, []).append(version)
    sites = {}
    for issue, site in db.execute(
        """
            SELECT issue, site FROM aliases WHERE first_week <= ?
            GROUP BY issue, site ORDER BY MIN(rowid)
            """,
        (week,),
    ):
        sites.setdefault(issue, []).append(site)
    for row in rows:
        row["status"] = status(row["first_week"], row["last_week"], row.pop("previous"), week)
        row["releases"] = releases[row["id"]]
        row["sites"] = sites[row["id"]]
    return rows


def snapshot(db, week=None):
    files = imports(db)
    if week is None:
        week = len(files)
    if week < 0 or week > len(files) or (files and week == 0):
        raise ValueError("Unknown week")
    return {"files": files, "week": week, "issues": issues(db, week)}


def details(db, issue: int, week: int, offset=0, limit=20):
    """Skip trace blobs during pagination. Fetch them only for selected rows."""
    by_week = {
        r["week"]: dict(r)
        for r in db.execute(
            """
            SELECT week, COUNT(*) AS reports, COUNT(DISTINCT user) AS users,
                   SUM(crashed) AS crashes
            FROM reports WHERE issue=? AND week<=? GROUP BY week
        """,
            (issue, week),
        )
    }
    if not by_week or week > len(imports(db)):
        raise ValueError("Unknown issue or week")
    timeline, last, first = [], None, min(by_week)
    for number in range(1, week + 1):
        item = by_week.get(number, {"week": number, "reports": 0, "users": 0, "crashes": 0})
        if item["reports"]:
            item["status"] = status(first, number, last, number)
            last = number
        else:
            item["status"] = "quiet" if last else "absent"
        timeline.append(item)
    rows = db.execute(
        """
        SELECT * FROM reports WHERE issue=? AND week<=?
        ORDER BY time DESC, id LIMIT ? OFFSET ?
    """,
        (issue, week, limit, offset),
    )
    return {"history": timeline, "reports": [dict(r) for r in rows]}


def trace(db, report_id: str):
    row = db.execute("SELECT body FROM traces WHERE report=?", (report_id,)).fetchone()
    if not row:
        raise ValueError("Unknown report")
    return row[0]
