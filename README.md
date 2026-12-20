<<<<<<< HEAD
# Crash report categoriser

A local dashboard for grouping mobile crash reports, tracking issues across weekly files and ranking them by the number of people affected this week.

[Screen recording · 2 minutes · MP4](demo.mp4) · [Read the design and evaluation](DESIGN.md) · [Assignment](https://github.com/Inito-Team/hiring-assignments/blob/main/crash-report-categoriser/README.md)

## Run locally

Tested on Debian GNU/Linux 13 (x86-64), CPython 3.12.16, SQLite 3.55 and Chromium 143. The app uses the Python standard library, SQLite and plain browser JavaScript. There is no build step, package install, account or API key. The optional sample download is the only operation that needs internet access.

1. Install Python 3.11 or newer and a modern browser. On Windows, use the [Python installer](https://www.python.org/downloads/windows/) and run the commands below with `py -3` in place of `python3`. On macOS use the [macOS installer](https://www.python.org/downloads/macos/). On Debian 13 use `sudo apt update && sudo apt install python3`.
2. Extract the repository or clone it and open a terminal in the folder containing this README. Use a writable directory. Verify Python with `python3 --version`.
3. If the five sample text files are already in `data/`, skip the download. Otherwise run the first command below. It verifies the published archive's checksum before writing the five files. Sample data and local state are ignored by Git.
4. Start the dashboard with the second command, then open [http://127.0.0.1:8000](http://127.0.0.1:8000).

```sh
python3 tools/get_sample.py
python3 -m triage
```

If the download is blocked, [download the assignment ZIP](https://raw.githubusercontent.com/Inito-Team/hiring-assignments/main/crash-report-categoriser/sample-data.zip) and run `python3 tools/get_sample.py path/to/sample-data.zip`. Alternatively, extract its `crash-report-categoriser/data/` folder manually. If port 8000 is busy, use `python3 -m triage serve --port 8040` and open the address printed in the terminal.

## Review the weekly files

1. From **Choose weekly file**, select `data/reports-week1.txt` and confirm **Import week 1**. The summary shows accepted, duplicate and invalid records for this file.
2. Import `reports-week2.txt`, `reports-week3.txt` and `reports-week4.txt` one at a time in that order. Use **Quiet** in week 2 and **Back** in week 3 to follow `ISS-021`. The week selector replays earlier results without importing again.
3. Select an issue to see cumulative counts, UTC timestamps, affected releases, code locations, weekly history and an example trace. **All reports** lists each event in pages of 20. Select any report for its full trace. Search accepts IDs, methods, messages and releases.
4. **Reset** clears the entire local database after confirmation. Use it before reviewing a different app. Closing the tab or stopping the server with Ctrl+C retains state in `triage.sqlite3` in the current folder.

### Expected results with the published sample

| Week | Added | Duplicate | Invalid | New | Ongoing | Back | Quiet |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 5,525 | 54 | 19 | 37 | 0 | 0 | 0 |
| 2 | 6,275 | 71 | 19 | 2 | 36 | 0 | 1 |
| 3 | 6,272 | 52 | 19 | 1 | 37 | 1 | 1 |
| 4 | 6,338 | 76 | 19 | 0 | 36 | 0 | 4 |

These are this implementation's results. Only the 500-report evaluation subset has published issue labels.

## Tests and evaluation

Run from the repository root. The synthetic tests need no downloads. Two additional tests run when the official files are present. They check the labelled pairs and the four weekly imports, including persistence and reimport after reset.

```sh
python3 -m unittest discover -v
python3 -m triage evaluate data/labelled-sample.txt
```

Evaluation removes labels before grouping and uses a fresh in-memory matcher. It cannot modify dashboard state. Pairwise precision, recall and F1 are each 1.000 on the 500-report development sample. See [DESIGN.md](DESIGN.md) for the baseline and limitations.

### Optional terminal workflow

This sequence uses a separate database. The import command prints one JSON object per file with its summary and ranked issues. The dashboard can open the same database for report-level inspection.

```sh
python3 -m triage --db review.sqlite3 reset --yes
python3 -m triage --db review.sqlite3 import data/reports-week1.txt data/reports-week2.txt data/reports-week3.txt data/reports-week4.txt
python3 -m triage --db review.sqlite3 status --week 3
python3 -m triage --db review.sqlite3 serve
```

## Assumptions and boundaries

- One database represents one app. Each confirmed import advances one week, including empty, invalid-only or duplicate-only files. Import order determines status. Report times determine first and last seen.
- Input is UTF-8 with the assignment's JVM-style trace format. A report requires a nonempty single-token header ID, a time with UTC offset or Z, release, device, yes/no crash flag and at least one recognisable `at method(source)` frame. Malformed blocks count as invalid. A truncated trace with a complete frame can still be accepted.
- The first valid occurrence of a case-sensitive ID wins. Users are distinct by nonempty ID. Unknown users add reports only. A caught error and a crash can share an issue. Ranking tie-breaks and matching trade-offs are in the design note.
- The service listens on loopback. The SQLite file contains original traces and device information in plain text. Keep the database and raw inputs private. The recording uses only public sample data.

## AI assistance

OpenAI Codex generated the implementation, tests and documentation, inspected the sample, iterated on the grouping rules, and ran the checks. The demo records real browser interactions automated with Playwright. It is silent, with short captions below the screen capture. The second import starts at 00:26, the returning issue appears in week 3 and its details open at 01:00. The running categoriser uses deterministic local rules and never calls an AI service.
=======
# initio-assignment
>>>>>>> 0dd0a52ed3e51f735f23052e655b87e4b0fcfdcc
