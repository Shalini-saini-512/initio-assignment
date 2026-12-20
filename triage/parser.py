"""Streaming reader. A malformed block never owns the next report's lines."""

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime


@dataclass(frozen=True, slots=True)
class Report:
    id: str
    time: str
    release: str
    user: str | None
    device: str
    crashed: bool
    trace: str


HEADER = re.compile(r"===\s+report\s+([^\s=]+)\s+===")
FIELD = re.compile(r"([\w-]+):\s*(.*)")
# A frame may omit a line number (Unknown Source, Native Method, R8).
FRAME = re.compile(r"^[ \t]*at[ \t]+([^\s(]+)[ \t]*\([^()\r\n]*\)", re.MULTILINE)
REQUIRED = {"time", "release", "device", "crashed"}


def blocks(lines: Iterable[str]) -> Iterator[list[str]]:
    """Keep broken delimiters and headerless records visible for invalid counts."""
    block = []
    seen_time = False
    for raw in lines:
        line = raw.rstrip("\r\n").removeprefix("\ufeff")
        part = line.strip()
        starts_time = part.startswith("time:")
        if part.startswith("===") or (starts_time and seen_time):
            if block:
                yield block
            block = []
            seen_time = False
        if block or part:
            block.append(line)
            seen_time |= starts_time
    if block:
        yield block


def parse(block: list[str]) -> Report | None:
    if not block or not (header := HEADER.fullmatch(block[0].strip())):
        return None
    values = {}
    start = 1
    while start < len(block):
        text = block[start].strip()
        if not text:
            start += 1
            continue
        match = FIELD.fullmatch(text)
        if not match:
            break
        key, value = match.groups()
        if key in REQUIRED or key == "user":
            if key in values:
                return None
            values[key] = value.strip()
        elif key != "issue_id" and REQUIRED <= values.keys():
            # A simple exception name like "Error: failed" starts the trace.
            break
        start += 1

    if not all(values.get(field) for field in REQUIRED):
        return None
    flag = values["crashed"].lower()
    trace = "\n".join(block[start:]).strip()
    if flag not in ("yes", "no") or not FRAME.search(trace):
        return None
    try:
        stamp = datetime.fromisoformat(values["time"])
        if stamp.tzinfo is None:
            return None
        # Fixed precision makes min/max on the stored strings chronological.
        utc = stamp.astimezone(UTC).isoformat(timespec="microseconds")
    except (ValueError, OverflowError):
        return None
    return Report(
        header[1],
        utc.replace("+00:00", "Z"),
        values["release"],
        values.get("user") or None,
        values["device"],
        flag == "yes",
        trace,
    )
