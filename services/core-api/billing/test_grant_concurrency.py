from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier, Event
from unittest.mock import patch

from django.db import connection, connections, transaction
from django.test import TestCase, TransactionTestCase, skipUnlessDBFeature
from django.utils import timezone

from accounts.models import Notification, User

from . import service
from .models import LedgerEntry, Subscription


def paid_grant(user, reference="test-event", **overrides):
    return service.grant(user, **{
        "days": 30, "source": Subscription.Source.PROVIDER, "kind": LedgerEntry.Kind.PAYMENT,
        "provider_ref": reference, "amount_minor": 500, "currency": "USD", **overrides,
    })


class GrantTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", email="owner@example.test")

    def test_provider_reference_required_and_reused_only_for_identical_grants(self):
        other = User.objects.create_user("other", email="other@example.test")
        for reference in (None, "", " ", "a b", "a\n", "a" * 101):
            with self.subTest(reference=reference), self.assertRaises(ValueError):
                paid_grant(self.owner, reference)
        self.assertFalse(Subscription.objects.exists())
        first = paid_grant(self.owner)
        deadline = first.period_end
        self.assertIsNone(paid_grant(self.owner))
        for changes in ({"days": 31}, {"amount_minor": 501}, {"currency": "EUR"},
                        {"kind": LedgerEntry.Kind.REFUND}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                paid_grant(self.owner, **changes)
        with self.assertRaises(ValueError):
            paid_grant(other)
        first.refresh_from_db()
        self.assertEqual(Subscription.objects.count(), 1)
        self.assertEqual(LedgerEntry.objects.count(), 1)
        self.assertNotEqual(first.user_id, other.pk)
        self.assertEqual(first.source, Subscription.Source.PROVIDER)
        self.assertEqual(first.period_end, deadline)

    def test_invalid_grant_inputs_leave_existing_and_new_accounts_unchanged(self):
        existing = paid_grant(self.owner)
        deadline = existing.period_end
        other = User.objects.create_user("untouched", email="untouched@example.test")
        invalid_inputs = (
            {"days": True}, {"days": 30.0}, {"days": "30"}, {"days": 0},
            {"days": service.MAX_DAYS + 1},
            {"amount_minor": True}, {"amount_minor": 500.0}, {"amount_minor": "500"},
            {"amount_minor": -1}, {"amount_minor": service.MAX_AMOUNT_MINOR + 1},
            {"currency": None}, {"currency": "US"}, {"currency": "usd"},
            {"currency": "U D"}, {"currency": "ÉUR"}, {"currency": 840},
            {"kind": LedgerEntry.Kind.REFUND}, {"kind": LedgerEntry.Kind.ADMIN},
        )
        for changes in invalid_inputs:
            with self.subTest(changes=changes):
                for owner in (self.owner, other):
                    with self.assertRaises(ValueError):
                        paid_grant(owner, "fresh-payment", **changes)
        existing.refresh_from_db()
        other.refresh_from_db()
        self.assertEqual(existing.period_end, deadline)
        self.assertEqual(Subscription.objects.count(), 1)
        self.assertEqual(LedgerEntry.objects.count(), 1)
        self.assertEqual(other.role, User.Role.USER)

    def test_grant_updates_a_stale_in_memory_role_without_downgrading_admin(self):
        User.objects.filter(pk=self.owner.pk).update(role=User.Role.ADMIN)
        service.grant(self.owner, 5, Subscription.Source.ADMIN, LedgerEntry.Kind.ADMIN)
        self.assertEqual(self.owner.role, User.Role.ADMIN)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.role, User.Role.ADMIN)


@skipUnlessDBFeature("has_select_for_update")
class ConcurrentGrantsTests(TransactionTestCase):
    def setUp(self):
        self.owner = User.objects.create_user("owner", email="owner@example.test")
        self.now = timezone.now()

    def parallel(self, *operations):
        gate = Barrier(len(operations), timeout=10)

        def run(operation):
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SET statement_timeout = '10s'")
                gate.wait()
                return operation()
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=len(operations)) as pool:
            return list(pool.map(run, operations))

    def test_concurrent_first_grants_stack(self):
        def grant():
            owner = User.objects.get(pk=self.owner.pk)
            service.grant(owner, 5, Subscription.Source.ADMIN, LedgerEntry.Kind.ADMIN)

        with patch("billing.service.timezone.now", return_value=self.now):
            self.parallel(grant, grant)
        self.assertEqual(Subscription.objects.get(user=self.owner).period_end, self.now + timedelta(days=10))
        self.assertEqual(LedgerEntry.objects.filter(user=self.owner).count(), 2)

    def test_concurrent_identical_reference_credits_only_once(self):
        def grant():
            return paid_grant(User.objects.get(pk=self.owner.pk)) is not None

        with patch("billing.service.timezone.now", return_value=self.now):
            self.assertCountEqual(self.parallel(grant, grant), [True, False])
        self.assertEqual(Subscription.objects.get(user=self.owner).period_end, self.now + timedelta(days=30))
        self.assertEqual(LedgerEntry.objects.count(), 1)

    def test_concurrent_cross_account_conflict_does_not_mutate_loser(self):
        other = User.objects.create_user("other", email="other@example.test")

        def grant(owner):
            try:
                return paid_grant(owner).user_id
            except ValueError:
                return None

        results = self.parallel(lambda: grant(self.owner), lambda: grant(other))
        self.assertEqual(results.count(None), 1)
        winner = next(pk for pk in results if pk is not None)
        self.assertEqual(Subscription.objects.get().user_id, winner)
        self.assertEqual(LedgerEntry.objects.get().user_id, winner)
        self.assertEqual(list(User.objects.filter(role=User.Role.PRO).values_list("pk", flat=True)), [winner])

    def expired_subscription(self):
        service.grant(self.owner, 1, Subscription.Source.ADMIN, LedgerEntry.Kind.ADMIN)
        Subscription.objects.filter(user=self.owner).update(period_end=self.now - timedelta(minutes=1))

    def test_simultaneous_expiry_counts_and_notifies_once(self):
        self.expired_subscription()
        gate = Barrier(2, timeout=10)
        expire_subscription = service._expire_subscription

        def expire_after_selection(user_id):
            gate.wait()
            return expire_subscription(user_id)

        with patch("billing.service._expire_subscription", side_effect=expire_after_selection):
            self.assertCountEqual(self.parallel(service.expire_due, service.expire_due), [0, 1])
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.role, User.Role.USER)
        self.assertEqual(Notification.objects.filter(user=self.owner, kind="pro_ended").count(), 1)

    def test_expiry_rechecks_period_after_concurrent_renewal(self):
        self.expired_subscription()
        selected = Event()
        expire_subscription = service._expire_subscription

        def expire_after_selection(user_id):
            selected.set()
            return expire_subscription(user_id)

        def expire():
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SET statement_timeout = '10s'")
                return service.expire_due()
            finally:
                connections.close_all()

        with (patch("billing.service._expire_subscription", side_effect=expire_after_selection),
              ThreadPoolExecutor(max_workers=1) as pool):
            with transaction.atomic():
                service.grant(self.owner, 5, Subscription.Source.ADMIN, LedgerEntry.Kind.ADMIN)
                expiry = pool.submit(expire)
                self.assertTrue(selected.wait(timeout=10), "expiry did not select the old period")
            self.assertEqual(expiry.result(timeout=12), 0)
        self.owner.refresh_from_db()
        self.assertEqual(self.owner.role, User.Role.PRO)
        self.assertFalse(Notification.objects.filter(user=self.owner, kind="pro_ended").exists())
