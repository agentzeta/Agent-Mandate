import unittest

from agent_mandate import MandateEngine, Denied


class AgentMandateTests(unittest.TestCase):
    def setUp(self):
        self.now = 2_000_000_000
        self.engine = MandateEngine(now=lambda: self.now)
        self.mandate = self.engine.create_mandate(
            human_id="human:arifa",
            agent_id="agent:procurement-v1",
            purpose="Buy approved inference capacity",
            currency="USD",
            per_payment_limit=2_500,
            total_limit=10_000,
            valid_until=self.now + 86_400,
            allowed_beneficiaries=["compute-acme", "storage-co"],
            allowed_categories=["cloud-compute", "storage"],
        )
        self.request = {
            "agent_id": "agent:procurement-v1",
            "beneficiary": "compute-acme",
            "merchant_category": "cloud-compute",
            "amount": 2_000,
            "currency": "USD",
            "purpose": "Buy approved inference capacity",
            "nonce": "job-001",
        }

    def authorize(self, request=None, operation="op-1", fence=1):
        return self.engine.authorize(self.mandate["mandate_id"], request or self.request, operation, fence)

    def test_happy_path_is_unknown_until_provider_observation(self):
        self.assertEqual(self.authorize()["status"], "UNKNOWN")

    def test_exact_retry_is_idempotent(self):
        self.assertEqual(self.authorize(), self.authorize())

    def test_operation_id_conflict(self):
        self.authorize()
        with self.assertRaises(Denied):
            self.authorize({**self.request, "amount": 1_000})

    def test_duplicate_request_new_operation_denied(self):
        self.authorize()
        with self.assertRaises(Denied):
            self.authorize(operation="op-2")

    def test_changed_beneficiary_denied(self):
        with self.assertRaises(Denied):
            self.authorize({**self.request, "beneficiary": "attacker"})

    def test_changed_category_denied(self):
        with self.assertRaises(Denied):
            self.authorize({**self.request, "merchant_category": "gift-card"})

    def test_changed_purpose_denied(self):
        with self.assertRaises(Denied):
            self.authorize({**self.request, "purpose": "Buy gift cards"})

    def test_changed_agent_denied(self):
        with self.assertRaises(Denied):
            self.authorize({**self.request, "agent_id": "agent:other"})

    def test_currency_switch_denied(self):
        with self.assertRaises(Denied):
            self.authorize({**self.request, "currency": "EUR"})

    def test_per_payment_limit(self):
        with self.assertRaises(Denied):
            self.authorize({**self.request, "amount": 2_501})

    def test_total_limit_includes_reserved(self):
        for n in range(4):
            request = {**self.request, "nonce": f"job-{n}", "amount": 2_500}
            self.authorize(request, operation=f"op-{n}")
        with self.assertRaises(Denied):
            self.authorize({**self.request, "nonce": "overflow", "amount": 1}, operation="overflow")

    def test_failed_payment_releases_reserve(self):
        self.authorize()
        self.engine.reconcile("op-1", "FAILED", "provider-1", "signed_provider_webhook")
        mandate = self.engine.mandates[self.mandate["mandate_id"]]
        self.assertEqual((mandate["reserved"], mandate["spent"]), (0, 0))

    def test_confirmed_payment_moves_reserve_to_spent(self):
        self.authorize()
        self.engine.reconcile("op-1", "CONFIRMED", "provider-1", "signed_provider_webhook")
        mandate = self.engine.mandates[self.mandate["mandate_id"]]
        self.assertEqual((mandate["reserved"], mandate["spent"]), (0, 2_000))

    def test_terminal_observation_is_idempotent(self):
        self.authorize()
        first = self.engine.reconcile("op-1", "CONFIRMED", "provider-1", "signed_provider_webhook")
        self.assertEqual(first, self.engine.reconcile("op-1", "CONFIRMED", "provider-1", "signed_provider_webhook"))

    def test_terminal_conflict_denied(self):
        self.authorize()
        self.engine.reconcile("op-1", "FAILED", "provider-1", "signed_provider_webhook")
        with self.assertRaises(Denied):
            self.engine.reconcile("op-1", "CONFIRMED", "provider-2", "signed_provider_webhook")

    def test_revoke_blocks_new_payment(self):
        self.engine.revoke(self.mandate["mandate_id"], "human:arifa")
        with self.assertRaises(Denied):
            self.authorize()

    def test_only_issuer_can_revoke(self):
        with self.assertRaises(Denied):
            self.engine.revoke(self.mandate["mandate_id"], "agent:procurement-v1")

    def test_stale_fence_denied(self):
        with self.assertRaises(Denied):
            self.authorize(fence=0)

    def test_expiry_denied(self):
        self.now += 86_401
        with self.assertRaises(Denied):
            self.authorize()

    def test_boolean_amount_denied(self):
        with self.assertRaises(Denied):
            self.authorize({**self.request, "amount": True})

    def test_nan_is_not_serializable(self):
        with self.assertRaises((Denied, ValueError)):
            self.authorize({**self.request, "amount": float("nan")})

    def test_extra_request_field_denied(self):
        with self.assertRaises(Denied):
            self.authorize({**self.request, "memo": "surprise"})

    def test_dispute_requires_terminal_outcome(self):
        self.authorize()
        with self.assertRaises(Denied):
            self.engine.open_dispute("op-1", "human:arifa", "Service not delivered")

    def test_dispute_is_evidence_linked(self):
        self.authorize()
        self.engine.reconcile("op-1", "CONFIRMED", "provider-1", "signed_provider_webhook")
        result = self.engine.open_dispute("op-1", "human:arifa", "Service not delivered")
        self.assertEqual(result["dispute_status"], "OPEN")

    def test_duplicate_dispute_denied(self):
        self.authorize()
        self.engine.reconcile("op-1", "CONFIRMED", "provider-1", "signed_provider_webhook")
        self.engine.open_dispute("op-1", "human:arifa", "Service not delivered")
        with self.assertRaises(Denied):
            self.engine.open_dispute("op-1", "human:arifa", "Again")

    def test_dispute_window(self):
        self.authorize()
        self.engine.reconcile("op-1", "CONFIRMED", "provider-1", "signed_provider_webhook")
        self.now += 8 * 24 * 3600
        with self.assertRaises(Denied):
            self.engine.open_dispute("op-1", "human:arifa", "Too late")

    def test_audit_chain(self):
        self.authorize()
        self.assertTrue(self.engine.verify_audit_chain())

    def test_audit_tamper_detected(self):
        self.authorize()
        self.engine.events[0]["body"] = "{}"
        self.assertFalse(self.engine.verify_audit_chain())

    def test_evidence_export_has_limitations(self):
        self.authorize()
        packet = self.engine.export_evidence("op-1")
        self.assertTrue(packet["audit_chain_valid"])
        self.assertGreaterEqual(len(packet["limitations"]), 4)

    def test_mandate_needs_real_restriction(self):
        with self.assertRaises(Denied):
            self.engine.create_mandate(
                human_id="h", agent_id="a", purpose="p", currency="USD",
                per_payment_limit=1, total_limit=1, valid_until=self.now + 10,
            )


if __name__ == "__main__":
    unittest.main()

