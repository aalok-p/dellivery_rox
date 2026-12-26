import unittest
from app.policy import find_promise, has_promise

class PromiseFilterTests(unittest.TestCase):
    def test_blocks_discount_and_refund(self):
        self.assertTrue(has_promise("I can give you a 10% off discount"))
        self.assertTrue(has_promise("we will refund your amount"))

    def test_blocks_indic_terms(self):
        self.assertTrue(has_promise("हम छूट दे सकते हैं"))
        self.assertTrue(has_promise("தள்ளுபடி கொடுக்கலாம்"))

    def test_allows_safe_reply(self):
        self.assertFalse(has_promise("I can help schedule a reattempt or return the order."))
        self.assertIsNone(find_promise("Delivery is scheduled for tomorrow evening."))

if __name__ == "__main__":
    unittest.main()
