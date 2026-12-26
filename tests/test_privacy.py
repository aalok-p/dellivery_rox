import unittest
from types import SimpleNamespace
from app.privacy import hash_phone, redact_text, safe_case_context

class PrivacyTests(unittest.TestCase):
    def case(self):
        return SimpleNamespace(
            id="case-1",
            brand="boAt",
            reason_code="ADDRESS_ISSUE",
            courier_remark="Address incomplete",
            attempt_no=1,
            payment_mode="COD",
            cod_amount=499,
            city="Pune",
            preferred_language="en",
            language="en",
            status="new",
            items=[{"name": "Earbuds", "qty": 1, "sku": "X1"}],
            customer_name="Rahul Sharma",
            customer_phone="919876543210",
            address_line1="Flat 302, MG Road",
            pincode="411001",
        )
    def test_redact_known_values_and_patterns(self):
        case = self.case()
        text = "Rahul Sharma 9876543210 Flat 302, MG Road 411001"
        redacted = redact_text(text, case)
        self.assertNotIn("Rahul", redacted)
        self.assertNotIn("9876543210", redacted)
        self.assertNotIn("MG Road", redacted)
        self.assertNotIn("411001", redacted)
        self.assertIn("[PHONE]", redacted)
        self.assertIn("[PINCODE]", redacted)

    def test_hash_phone_is_stable(self):
        self.assertEqual(hash_phone("9876543210"), hash_phone("+91 98765 43210"))
        self.assertNotEqual(hash_phone("9876543210"), hash_phone("9876543211"))

    def test_safe_case_context_excludes_pii(self):
        context = safe_case_context(self.case())
        self.assertEqual(context["city"], "Pune")
        self.assertNotIn("customer_phone", context)
        self.assertNotIn("customer_name", context)
        self.assertNotIn("address_line1", context)
        self.assertNotIn("pincode", context)
        self.assertEqual(context["items"], [{"name": "Earbuds", "qty": 1}])


if __name__ == "__main__":
    unittest.main()
