# How a report becomes an issue

## 1. When do two reports describe the same failure?

A wrapper often describes what the app was trying to do. Its cause tells us what failed. The matcher takes the deepest cause, ignores suppressed cleanup errors and walks back up the chain for the nearest application frames. If all frames belong to libraries, it uses the top library site. The original trace is always available.

Each signature keeps the exception, a message template and up to six distinct application methods. The matcher removes line numbers, coroutine ordinals, request parameters, UUIDs and other volatile values. It retains HTTP status, endpoint and JSON field names. If a shared helper throws, the first caller outside the helper and its conversion layers can separate two otherwise identical failures.

An exception plus its first app method would be simpler. On the labelled sample it joined binding failures from two screens and split allocation failures around the same image decoder. Even the number of groups looked right.

| Method on 500 labelled reports | Groups | Incorrectly joined pairs | Missed pairs | Pair F1 |
| --- | ---: | ---: | ---: | ---: |
| Root exception and first site | 37 | 384 | 884 | 0.905 |
| Templates and caller matching | 37 | 0 | 0 | 1.000 |

The evaluator strips labels before parsing and counts unordered pairs. All 6,922 positive pairs were recovered. The sample informed these rules, so the score measures fit on this sample. Obfuscation, unfamiliar libraries and identical errors in the same helper remain risks.

## 2. Who is hurting this week?

Sort by distinct known users in the latest file, descending. Break ties by distinct users who crashed, then crashes, reports and finally ascending issue ID. A quiet issue always falls behind active ones. An anonymous report contributes to volume, never to reach. All-time user counts are distinct across weeks.

Ranking by report volume can put a retry loop ahead of a widespread problem. In week 1 the widget failure generated 475 reports from only two known users. The draft failure reached 221 people with only 225 reports. A test also pits eight failures from one user against two from two users. Reach wins, even if those two errors were caught. That trade-off favours breadth over severity.

## 3. How does an issue survive a move?

SQLite assigns an ID once. A hash of the newest stack would change when code moves. Instead an exact signature reuses its stored ID. For an unseen variant, a frame index supplies candidates from the same exception family. With compatible messages, the matcher prefers the same site, then a nearby inserted method, a shared caller with corroborating text or frames, and finally a package move. A narrow exception links a bare null dereference to a null precondition at the same leading sites. Tied issues stay separate. New variants become aliases without rewriting old IDs.

In the sample, DraftStore.autosave becomes DraftRepository.persistDraft. The editor callback survives a coroutine renumbering and the draft error retains its wording. The resulting issue contains 967 reports. A complete rewrite with neither shared code nor caller evidence can split an issue. A false link can also propagate through aliases. Immutable IDs make a bad join expensive, so uncertain ties start a new issue.

## 4. What breaks at 1,000 times the volume?

The four imports stored 24,410 reports in about 65 MiB of SQLite. Linear extrapolation gives 24.4 million reports and about 63 GiB at the same trace mix. The parser streams blocks, and trace bodies sit outside the aggregate scan. I would expect the repeated scan for exact distinct users and the single writer to hurt interactive latency before parsing exhausts memory. A burst of unique messages sharing one method could also make candidate comparisons quadratic.

I kept exact SQL counts here. Adding weekly user counts would double-count returning users. At scale I would maintain per-issue, per-week counters plus an indexed table of each user's first affected week, compress traces separately and partition ingestion by app. The extrapolation assumes a similar workload. I did not run a 1,000× load test.
