from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import skipUnless

from django.db import connection, connections, transaction
from django.test import TestCase, TransactionTestCase
from rest_framework.test import APIClient

from accounts.models import User

from . import service
from .models import LedgerEntry, Subscription


def payment(user, reference="payment-ref"):
    return service.grant(
        user, 30, Subscription.Source.PROVIDER, LedgerEntry.Kind.PAYMENT,
        note="private ledger note", amount_minor=500, currency="USD", provider_ref=reference,
    )


class RefundTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", email="owner@example.test")
        self.other = User.objects.create_user("other", email="other@example.test")

    def test_invalid_grants_leave_no_ledger_or_entitlement(self):
        for options in (
            {"source": "admin", "kind": "refund"},
            {"source": "promo", "kind": "payment"},
            {"source": "provider", "kind": "admin", "provider_ref": "evt"},
            {"source": "unknown", "kind": "admin"},
            {"amount_minor": 1, "currency": "USD"},
            {"currency": "USD"},
            {"provider_ref": "evt"},
            {"source": "provider", "kind": "payment", "provider_ref": "evt", "amount_minor": 500},
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                service.grant(self.owner, 1, **{"source": "admin", "kind": "admin", **options})
        self.assertFalse(LedgerEntry.objects.exists())
        self.assertFalse(Subscription.objects.exists())
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.role, User.Role.USER)

    def test_partial_refunds_are_bounded_and_do_not_change_access(self):
        sub = payment(self.owner)
        sub.cancel_at_period_end = True
        sub.save(update_fields=["cancel_at_period_end"])
        first = service.record_refund(self.owner, "payment-ref", "refund-one", 200, "USD")
        second = service.record_refund(self.owner, "payment-ref", "refund-two", 300, "USD")
        self.assertEqual(first.refunded_payment.provider_ref, "payment-ref")
        self.assertEqual((first.kind, first.days, second.amount_minor), (LedgerEntry.Kind.REFUND, 0, 300))
        self.assertIsNone(service.record_refund(self.owner, "payment-ref", "refund-one", 200, "USD"))
        for reference, amount in (("refund-other", 1), ("refund-one", 201)):
            with self.assertRaises(ValueError):
                service.record_refund(self.owner, "payment-ref", reference, amount, "USD")
        self.assertEqual(first.refunded_payment.refunds.count(), 2)
        fresh = Subscription.objects.get(pk=sub.pk)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.role, User.Role.PRO)
        self.assertEqual((fresh.period_end, fresh.source, fresh.cancel_at_period_end),
                         (sub.period_end, sub.source, True))

    def test_invalid_refunds_and_reference_collisions_are_rejected(self):
        payment(self.owner)
        payment(self.other, "other-payment")
        service.record_refund(self.owner, "payment-ref", "used-refund", 100, "USD")
        for owner, original, reference, amount, currency in (
            (self.other, "payment-ref", "refund", 100, "USD"),
            (self.owner, "missing", "refund", 100, "USD"),
            (self.owner, "payment-ref", "refund", 100, "EUR"),
            (self.owner, "payment-ref", "refund", 100, "usd"),
            (self.owner, "payment-ref", "payment-ref", 100, "USD"),
            (self.owner, "payment-ref", "other-payment", 100, "USD"),
            (self.other, "other-payment", "used-refund", 100, "USD"),
            (self.owner, "payment-ref", "bad ref", 100, "USD"),
            (self.owner, "payment-ref", "refund", True, "USD"),
            (self.owner, "payment-ref", "refund", 0, "USD"),
            (self.owner, "payment-ref", "refund", -1, "USD"),
            (self.owner, "payment-ref", "refund", service.MAX_AMOUNT_MINOR + 1, "USD"),
        ):
            with self.subTest(original=original, reference=reference, amount=amount, currency=currency):
                with self.assertRaises(ValueError):
                    service.record_refund(owner, original, reference, amount, currency)
        with self.assertRaises(ValueError):
            payment(self.owner, "used-refund")
        self.assertEqual(LedgerEntry.objects.count(), 3)

    def test_rollback_and_payment_deletion_preserve_ledger_consistency(self):
        payment(self.owner)
        with self.assertRaisesRegex(RuntimeError, "test rollback"), transaction.atomic():
            service.record_refund(self.owner, "payment-ref", "refund", 500, "USD")
            raise RuntimeError("test rollback")
        self.assertFalse(LedgerEntry.objects.filter(provider_ref="refund").exists())
        refund = service.record_refund(self.owner, "payment-ref", "refund", 500, "USD")
        LedgerEntry.objects.get(provider_ref="payment-ref").delete()
        refund.refresh_from_db()
        self.assertIsNone(refund.refunded_payment_id)

    def test_unlinked_refund_blocks_new_refunds_only_until_reconciled(self):
        payment(self.owner)
        payment(self.other, "other-payment")
        linked = service.record_refund(self.owner, "payment-ref", "linked-refund", 100, "USD")
        orphan = LedgerEntry.objects.create(
            user=self.owner, kind=LedgerEntry.Kind.REFUND, amount_minor=300,
            currency="USD", provider_ref="unlinked-refund",
        )

        self.assertIsNone(service.record_refund(self.owner, "payment-ref", "linked-refund", 100, "USD"))
        with self.assertRaisesRegex(ValueError, "refund history must be reconciled"):
            service.record_refund(self.owner, "payment-ref", "new-refund", 200, "USD")
        self.assertIsNotNone(service.record_refund(self.other, "other-payment", "other-refund", 500, "USD"))
        self.assertFalse(LedgerEntry.objects.filter(provider_ref="new-refund").exists())

        orphan.refunded_payment_id = linked.refunded_payment_id
        orphan.save(update_fields=["refunded_payment"])
        with self.assertRaisesRegex(ValueError, "refund exceeds original payment"):
            service.record_refund(self.owner, "payment-ref", "new-refund", 200, "USD")
        self.assertIsNotNone(service.record_refund(self.owner, "payment-ref", "new-refund", 100, "USD"))

    def test_billing_history_redacts_notes_and_excludes_other_accounts(self):
        payment(self.owner)
        payment(self.other, "other-payment")
        service.record_refund(self.owner, "payment-ref", "refund", 200, "USD")
        client = APIClient()
        client.force_authenticate(self.owner)
        response = client.get("/api/v1/billing")
        self.assertEqual(response.status_code, 200)
        history = response.json()["history"]
        self.assertEqual([row["kind"] for row in history], ["refund", "payment"])
        self.assertEqual([row["note"] for row in history], ["", ""])
        for row in history:
            self.assertNotIn("provider_ref", row)
            self.assertNotIn("refunded_payment", row)
        self.assertNotContains(response, "private ledger note")


@skipUnless(connection.vendor == "postgresql", "Refund concurrency relies on PostgreSQL row locks.")
class RefundConcurrencyTests(TransactionTestCase):
    def parallel_refunds(self, *events):
        barrier = Barrier(len(events), timeout=10)

        def refund(event):
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SET statement_timeout = '10s'")
                barrier.wait()
                entry = service.record_refund(*event)
                return "recorded" if entry else "replay"
            except ValueError:
                return "rejected"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(events)) as pool:
            return list(pool.map(refund, events))

    def test_parallel_partial_refunds_cannot_exceed_the_payment(self):
        owner = User.objects.create_user("owner", email="owner@example.test")
        payment(owner)
        outcomes = self.parallel_refunds(
            (owner, "payment-ref", "refund-one", 300, "USD"),
            (owner, "payment-ref", "refund-two", 300, "USD"),
        )
        self.assertCountEqual(outcomes, ["recorded", "rejected"])
        original = LedgerEntry.objects.get(provider_ref="payment-ref")
        self.assertEqual(list(original.refunds.values_list("amount_minor", flat=True)), [300])

    def test_parallel_exact_replay_at_full_payment_amount(self):
        owner = User.objects.create_user("owner", email="owner@example.test")
        payment(owner)
        event = (owner, "payment-ref", "refund", 500, "USD")
        self.assertCountEqual(self.parallel_refunds(event, event), ["recorded", "replay"])
        self.assertEqual(LedgerEntry.objects.filter(provider_ref="refund").count(), 1)

    def test_parallel_cross_account_refund_reference_collision(self):
        owner = User.objects.create_user("owner", email="owner@example.test")
        other = User.objects.create_user("other", email="other@example.test")
        payment(owner)
        payment(other, "other-payment")
        outcomes = self.parallel_refunds(
            (owner, "payment-ref", "shared-refund", 500, "USD"),
            (other, "other-payment", "shared-refund", 500, "USD"),
        )
        self.assertCountEqual(outcomes, ["recorded", "rejected"])
        refund = LedgerEntry.objects.get(provider_ref="shared-refund")
        self.assertEqual(refund.user_id, refund.refunded_payment.user_id)
