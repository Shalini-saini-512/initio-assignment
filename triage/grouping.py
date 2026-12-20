"""Extract evidence from a stack, then resolve it against known signatures."""

import re
from collections import defaultdict
from dataclasses import dataclass

from .parser import FRAME

PLATFORM = (
    "java.",
    "javax.",
    "sun.",
    "jdk.",
    "android.",
    "androidx.",
    "com.android.",
    "dalvik.",
    "libcore.",
    "kotlin.",
    "kotlinx.",
    "okhttp3.",
    "okio.",
    "retrofit2.",
    "com.squareup.",
    "com.google.android.",
    "io.reactivex.",
    "org.jetbrains.",
    "org.json.",
    "org.apache.",
    "org.xml.",
)
CAUSE = re.compile(r"^[ \t]*Caused by:\s*", re.MULTILINE)
UUID = re.compile(r"(?i)\b[\da-f]{8}-(?:[\da-f]{4}-){3}[\da-f]{12}\b")
NUMBER = re.compile(r"(?<![a-zA-Z])[-+]?\d+(?:[.,]\d+)?")
HTTP = re.compile(r"\bHTTP\s+(\d{3})\b", re.I)
HTTP_CODE = re.compile(r"\bHTTP\s+#", re.I)
SHARED = re.compile(
    r"(^|\.)(base\w*|util\w*|common|shared|\w*(?:helper|utils?|parser|adapter|mapper|client|factory|converter))\.",
    re.I,
)


def template(message: str) -> str:
    """Mask instance values but keep structured evidence like URL paths and keys."""
    s = message.strip()
    http = HTTP.search(s)
    s = re.sub(r"(https?://[^\s?]+)\?\S*", r"\1", s)
    s = UUID.sub("#", s)
    s = re.sub(r"(?<=/)#\.[a-zA-Z0-9]{1,8}\b", "#", s)
    s = re.sub(r"(?i)(?:0x|@)[0-9a-f]+|\b[0-9a-f]{6,}\b", "#", s)
    if "method '" not in s and ".permission." not in s:
        s = re.sub(r'(["\'])[^"\']{0,100}\1', '"#"', s)
    s = NUMBER.sub("#", s)
    # Single unquoted values also occur at the end of a descriptive prefix.
    if s.count(" ") >= 2:
        s = re.sub(r"(?<=: )[\w-]+$", "#", s)
    if http:
        s = HTTP_CODE.sub("HTTP " + http[1], s, count=1)
    return " ".join(s.split())[:260]


def normal_frame(symbol: str) -> str:
    # Ignore Kotlin coroutine ordinals and Java module versions.
    symbol = symbol.rsplit("/", 1)[-1]
    symbol = re.sub(r"\$\d+(?=[$.]|$)", "", symbol)
    return symbol.replace("$Companion.", ".")


def short(symbol: str) -> str:
    return ".".join(symbol.split(".")[-2:])


@dataclass(frozen=True, slots=True)
class Signature:
    kind: str
    message: str
    frames: tuple[str, ...]
    platform: bool

    @property
    def site(self) -> str:
        return self.frames[0]

    @property
    def name(self) -> str:
        return self.kind.rsplit(".", 1)[-1]

    @property
    def family(self) -> str:
        # A null dereference can become an explicit null precondition.
        if self.name == "NullPointerException" and not self.message:
            return "null-check"
        if self.name in (
            "IllegalArgumentException",
            "IllegalStateException",
        ) and self.message.lower().rstrip(".") in ("required value was null", "value was null"):
            return "null-check"
        return self.kind

    @property
    def context(self) -> str:
        """First caller outside the originating class and conversion layers."""
        owner = self.site.rpartition(".")[0]
        for frame in self.frames[1:]:
            if frame.rpartition(".")[0] == owner:
                continue
            if frame.endswith((".fromJson", ".toJson", ".invoke", ".convert")):
                continue
            return frame
        return ""

    @property
    def title(self) -> str:
        site = short(self.site)
        if SHARED.search(self.site) and self.context:
            site += " ← " + short(self.context)
        headline = self.message if HTTP.match(self.message) else self.name
        return f"{site} · {headline}"


def signature(trace: str) -> Signature:
    # Suppressed cleanup failures are siblings, not the cause of the crash.
    primary = re.sub(r"^[ \t]+Suppressed:[^\n]*(?:\n[ \t]+[^\n]*)*", "", trace, flags=re.M)
    parts = CAUSE.split(primary)
    root = parts[-1].strip().partition("\n")[0]
    kind, _, message = root.partition(":")
    if FRAME.match(root) or not root:
        kind, message = "Stack trace", ""
    else:
        kind = kind.split()[-1] if kind.strip() else "Error"
    fallback = ()
    for part in reversed(parts):
        symbols = tuple(dict.fromkeys(normal_frame(m[1]) for m in FRAME.finditer(part)))
        if symbols and not fallback:
            fallback = symbols
        app = tuple(f for f in symbols if not f.startswith(PLATFORM))
        if app:
            return Signature(kind, template(message), app[:6], False)
    fallback = fallback or tuple(m[1] for m in FRAME.finditer(trace)) or ("unknown",)
    return Signature(kind, template(message), fallback[:3], True)


def related_text(a: str, b: str) -> bool:
    if a == b:
        return True
    if not a or not b or HTTP.match(a) or HTTP.match(b) or "$." in a or "$." in b:
        return False
    # Values such as locale codes may be words. Require five stable tokens
    # and agreement on the beginning of the error before relaxing equality.
    x, y = a.split(), b.split()
    common = len(set(x) & set(y))
    return x[:2] == y[:2] and common >= 5 and common >= 0.70 * max(len(set(x)), len(set(y)))


def confidence(a: Signature, b: Signature) -> int:
    """Ordered evidence tiers. Zero means there isn't enough to link safely."""
    if a.family != b.family or a.platform != b.platform:
        return 0
    if a.kind != b.kind:
        return 5 if a.frames[:2] == b.frames[:2] else 0
    if not related_text(a.message, b.message):
        return 0
    if a.platform:
        return 5 if a.site == b.site else 0

    shared = set(a.frames) & set(b.frames)
    if a.site == b.site:
        # A common binding accessor can fail independently on two screens.
        if SHARED.search(a.site) and a.context and b.context and a.context != b.context:
            return 0
        return 6 if a.frames[:2] == b.frames[:2] else 5

    # New helper inserted above an existing site, or a renamed leaf with
    # a stable caller. A common distant event loop is insufficient.
    if a.site in b.frames[1:3] or b.site in a.frames[1:3]:
        return 4 if len(shared) > 1 or a.message else 0
    if len(a.frames) > 1 and len(b.frames) > 1 and a.frames[1] == b.frames[1]:
        if a.message and (len(a.message.split()) >= 3 or len(shared) > 1):
            return 3
    if short(a.site) == short(b.site) and (
        a.message or shared or len(a.frames) == len(b.frames) == 1
    ):
        return 2
    return 0


class Matcher:
    """Index every observed variant. Never re-key or merge existing issues."""

    def __init__(self):
        self.exact: dict[Signature, int] = {}
        self.by_frame = defaultdict(set)

    @staticmethod
    def keys(sig):
        for frame in sig.frames[:3]:
            yield sig.family, frame
        yield sig.family, short(sig.site)

    def remember(self, sig: Signature, issue: int):
        self.exact[sig] = issue
        for key in self.keys(sig):
            self.by_frame[key].add(sig)

    def match(self, sig: Signature) -> int | None:
        if sig in self.exact:
            return self.exact[sig]
        candidates = set().union(*(self.by_frame.get(k, ()) for k in self.keys(sig)))
        best, winners = 0, set()
        for prior in candidates:
            score = confidence(sig, prior)
            if score > best:
                best, winners = score, {self.exact[prior]}
            elif score == best and score:
                winners.add(self.exact[prior])
        return next(iter(winners)) if len(winners) == 1 else None
