import io
import unittest

from tests.test_parser import report
from triage.evaluate import evaluate, metrics
from triage.grouping import Matcher, signature


def stack(heading, *locations):
    return heading + "".join(f"\n\tat {s}(Foo.kt:85)" for s in locations)


class GroupingTests(unittest.TestCase):
    def setUp(self):
        self.index = Matcher()

    def seed(self, text, issue=1):
        self.index.remember(signature(text), issue)

    def lookup(self, text):
        return self.index.match(signature(text))

    def test_wrappers_line_noise_suppression_and_values(self):
        inner = stack("StoreError: Row 42 is missing", "org.demo.Dao.find")
        self.seed(inner)
        other = (
            stack("RuntimeException", "org.demo.Launch.run")
            + "\nCaused by: "
            + inner.replace("42", "903").replace(":85", ":110")
            + "\n\tSuppressed: Error: cleanup failed\n\t\tat app.Cleanup.run(Foo.kt:6)"
        )
        self.assertEqual(self.lookup(other), 1)

    def test_shared_accessor_and_different_features(self):
        common = ("StateError: no view", "app.BasePage.getView")
        self.seed(stack(*common, "app.Inbox.bind"))
        self.assertIsNone(self.lookup(stack(*common, "app.Cart.bind")))

    def test_distinct_messages_same_site(self):
        self.seed(stack("IllegalStateException: account locked", "app.SignIn.check"))
        self.assertIsNone(
            self.lookup(stack("IllegalStateException: missing token", "app.SignIn.check"))
        )

    def test_changed_location_and_coroutine_index(self):
        msg = "StateError: Invoice 101 is already paid"
        self.seed(stack(msg, "app.Ledger.settle", "app.Shop$buy$1.invokeSuspend"))
        self.assertEqual(
            self.lookup(
                stack(
                    msg.replace("101", "72"),
                    "app.Billing.complete",
                    "app.Shop$buy$2.invokeSuspend",
                )
            ),
            1,
        )
        self.assertIsNone(self.lookup(stack(msg, "app.Pos.charge", "app.Cashier.checkOut")))

    def test_inserted_frame_and_same_failure_from_two_sites(self):
        msg = "OutOfMemoryError: Failed to allocate 100 bytes"
        self.seed(stack(msg, "app.Images.load", "app.Images.draw", "app.Row.bind"))
        self.assertEqual(self.lookup(stack(msg, "app.Images.draw", "app.Row.bind")), 1)
        self.assertEqual(
            self.lookup(stack(msg, "app.Images.scale", "app.Images.draw", "app.Row.bind")), 1
        )

    def test_http_code_and_path_retained(self):
        def http(status, path, page):
            return stack(
                f"ApiError: HTTP {status} for GET https://example.org/{path}?p={page}",
                "app.Network.send",
            )

        self.seed(http(403, "cart", 1))
        self.assertEqual(self.lookup(http(403, "cart", 2)), 1)
        self.assertIsNone(self.lookup(http(500, "cart", 1)))
        self.assertIsNone(self.lookup(http(403, "catalog", 1)))

    def test_platform_only_fallback_and_missing_message(self):
        self.seed(stack("IOException", "java.io.Stream.read"))
        self.assertIsNone(self.lookup(stack("IOException", "java.io.Stream.close")))
        self.assertEqual(self.lookup(stack("IOException", "java.io.Stream.read")), 1)

    def test_package_move_with_one_frame_and_no_message(self):
        self.seed(stack("NullPointerException", "old.cart.OrderRow.bind"))
        self.assertEqual(self.lookup(stack("NullPointerException", "ui.orders.OrderRow.bind")), 1)
        self.assertIsNone(self.lookup(stack("NullPointerException", "ui.orders.PriceRow.bind")))

    def test_nested_library_failure_uses_nearest_app_caller(self):
        inner = stack("IOException: Closed", "java.net.Socket.read")
        mid = stack("ExecutionException", "shop.Payment.poll")
        outer = stack("RuntimeException", "shop.Main.start")
        sig = signature("\nCaused by: ".join((outer, mid, inner)))
        self.assertEqual((sig.kind, sig.site), ("IOException", "shop.Payment.poll"))
        self.assertFalse(sig.platform)

    def test_same_site_does_not_override_json_path(self):
        def parse_field(index, field):
            return stack(
                f"JsonError: expected object at $.orders[{index}].{field}", "shop.Json.read"
            )

        self.seed(parse_field(1, "price"))
        self.assertEqual(self.lookup(parse_field(99, "price")), 1)
        self.assertIsNone(self.lookup(parse_field(1, "name")))

    def test_tie_does_not_merge_established_ids(self):
        self.seed(stack("Error: Order has expired", "app.A.one", "app.Main.open"), 1)
        self.seed(stack("Error: Order has expired", "app.B.two", "app.Main.open"), 2)
        self.assertIsNone(
            self.lookup(stack("Error: Order has expired", "app.C.three", "app.Main.open"))
        )

    def test_evaluator_removes_labels(self):
        data = "".join(report(str(i)).replace("yes\n", f"yes\nissue_id: {i}\n") for i in range(3))
        result = evaluate(io.StringIO(data))
        self.assertEqual(result["matcher"]["groups"], 1)
        self.assertEqual(result["matcher"]["merged_pairs"], 3)
        self.assertEqual(metrics("aab", "abb")["split_pairs"], 1)
