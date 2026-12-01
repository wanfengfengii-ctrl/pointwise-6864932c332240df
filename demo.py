import unittest

from tests.test_handoff import HandoffTests
from tests.test_receipts import ReceiptTests
from tests.test_takeover import TakeoverTests


def main():
    workflow = unittest.TestSuite((
        TakeoverTests('test_unshown_opening_leaves_in_flight_result_usable'),
        TakeoverTests('test_committed_opening_survives_lost_reply_and_rejects_stale_tail'),
        ReceiptTests('test_lost_reference_reply_replays_after_basis_change_and_reopen'),
        HandoffTests('test_manifest_uses_display_order_and_is_readable_after_reopen'),
    ))
    result = unittest.TextTestRunner(verbosity=2).run(workflow)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
