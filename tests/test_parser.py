import io
import unittest

from triage.parser import blocks, parse


def report(
    rid="r1",
    user="a",
    release="1.0",
    crashed="yes",
    time="2026-11-02T09:23:00Z",
    trace="Error: too hot\n    at app.Oven.bake(Oven.kt:2)",
):
    user_line = "" if user is None else f"user: {user}\n"
    return (
        f"=== report {rid} ===\ntime: {time}\nrelease: {release}\n"
        f"{user_line}device: Pixel 8\ncrashed: {crashed}\n\n{trace}\n\n"
    )


def read(text):
    return [parse(block) for block in blocks(io.StringIO(text))]


class ParserTests(unittest.TestCase):
    def test_optional_user_crlf_bom_and_utc(self):
        raw = report(user=None, crashed="no", time="2026-11-02T14:53:00+05:30")
        (item,) = read("\ufeff" + raw.replace("\n", "\r\n"))
        self.assertEqual(item.time, "2026-11-02T09:23:00.000000Z")
        self.assertFalse(item.crashed)
        self.assertIsNone(item.user)
        self.assertTrue(item.trace.startswith("Error: too hot"))

    def test_recovers_between_bad_blocks(self):
        text = (
            report("")
            + "=== report ===\ntime: yesterday\n"
            + report("ok")
            + "=== report cut ===\ntime: 20"
            + "\n"
            + report("end")
        )
        self.assertEqual(
            [x.id if x else None for x in read(text)], [None, None, "ok", None, "end"]
        )

    def test_missing_header_and_empty_file(self):
        self.assertEqual(read("  \n\t"), [])
        self.assertEqual(read(report().split("\n", 1)[1]), [None])
        self.assertEqual(len(read(report() + report().split("\n", 1)[1])), 2)

    def test_invalid_fields_and_non_traces(self):
        for part in ("time", "release", "device", "crashed"):
            data = "\n".join(
                line for line in report().splitlines() if not line.startswith(part + ":")
            )
            self.assertEqual(read(data), [None])
        for args in [
            dict(time="yesterday"),
            dict(crashed="unknown"),
            dict(release=" "),
            dict(trace="<html>502</html>"),
            dict(trace="Error: oops"),
            dict(trace="at\nbroken.method\n(Source.java)"),
        ]:
            self.assertEqual(read(report(**args)), [None])

    def test_multiline_body_and_label(self):
        trace = "HttpError: 503\n{response}\n\tat beta.Client.send(Unknown Source)"
        text = report(trace=trace).replace("yes\n", "yes\nissue_id: ignored\n")
        self.assertEqual(read(text)[0].trace, trace)
