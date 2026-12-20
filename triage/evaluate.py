"""Offline pairwise evaluation. Labels are removed before parsing."""

from collections import Counter
from math import comb

from .grouping import Matcher, signature
from .parser import blocks, parse


def metrics(labels, predicted):
    def pairs(items):
        return sum(comb(n, 2) for n in Counter(items).values())

    good = pairs(zip(labels, predicted, strict=True))
    actual, proposed = pairs(labels), pairs(predicted)
    return {
        "groups": len(set(predicted)),
        "correct_pairs": good,
        "merged_pairs": proposed - good,
        "split_pairs": actual - good,
        "precision": good / proposed if proposed else 1,
        "recall": good / actual if actual else 1,
        "f1": 2 * good / (actual + proposed) if actual + proposed else 1,
    }


def evaluate(lines):
    matcher = Matcher()
    seen = set()
    labels, baseline, predicted = [], [], []
    next_id = 0
    for block in blocks(lines):
        clean, label = [], ""
        for line in block:
            if line.strip().startswith("issue_id:"):
                label = line.partition(":")[2].strip()
            else:
                clean.append(line)
        report = parse(clean)
        if not label or report is None or report.id in seen:
            continue
        seen.add(report.id)
        sig = signature(report.trace)
        issue = matcher.match(sig)
        if issue is None:
            next_id += 1
            issue = next_id
        matcher.remember(sig, issue)
        baseline.append((sig.kind, sig.site))
        predicted.append(issue)
        labels.append(label)
    if not labels:
        raise ValueError("No valid labelled reports found")
    return {
        "reports": len(labels),
        "labels": len(set(labels)),
        "exception_and_site": metrics(labels, baseline),
        "matcher": metrics(labels, predicted),
    }
