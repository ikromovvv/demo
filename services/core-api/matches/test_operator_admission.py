from datetime import timedelta

from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.devices import digest
from accounts.models import Device, User

from .models import Clip, Round
from .test_crosscheck import STEAM, make_match

CAPABILITIES_URL = "/api/v1/render/capabilities"
OPERATOR_AUTH = "Agent admission-operator-token"
DEVICE_AUTH = "Device admission-device-token"


@override_settings(
    REDIS_URL=None,
    RENDER_AGENT_TOKEN="admission-operator-token",
    RENDER_OPERATOR_MAX_ACTIVE="1",
    RENDER_OPERATOR_MAX_ACTIVE_CREDITS="4",
    RENDER_UHD_PLANS=("free",),
    RENDER_UHD_SURCHARGE="7",
)
class OperatorAdmissionTests(TestCase):
    def setUp(self):
        self.enterContext(override_settings(CACHES={"default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": self.id(),
        }}))
        self.owner = User.objects.create_user("admission-owner", email="admission-owner@example.test")
        self.match = make_match(self.owner, "operator-admission.dem", (15, 10, 2))
        self.match.demo.file = "demos/operator-admission.dem"
        self.match.demo.save(update_fields=["file"])
        Round.objects.create(match=self.match, number=1, start_tick=100, end_tick=800)
        self.client = APIClient()
        self.client.force_authenticate(self.owner)

    def request_clip(self, **options):
        return self.client.post(
            f"/api/v1/matches/{self.match.pk}/clips",
            {"kind": "round", "round_number": 1, "steamid": STEAM, "options": options},
            format="json",
        )

    def claim(self, auth=OPERATOR_AUTH, *, clip_id=None, **flags):
        path = "/api/v1/render/claim" if clip_id is None else f"/api/v1/render/claim/{clip_id}"
        response = APIClient().post(
            path,
            {"agent": "admission-agent", **flags},
            format="json",
            HTTP_AUTHORIZATION=auth,
        )
        self.assertEqual(response.status_code, 200, response.content)
        return response.json()["job"]

    def make_device(self):
        return Device.objects.create(
            user=self.owner,
            name="Private renderer",
            access_hash=digest("admission-device-token"),
            refresh_hash=digest("admission-device-refresh"),
            access_expires=timezone.now() + timedelta(minutes=5),
        )

    def assert_rejected_without_charge(self, **options):
        response = self.request_clip(**options)
        self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(response.json()["code"], "operator_capacity_unavailable")
        self.assertFalse(Clip.objects.exists())
        self.assertEqual(User.objects.get(pk=self.owner.pk).credits, self.owner.credits)

    def test_export_larger_than_full_operator_budget_is_rejected(self):
        self.assert_rejected_without_charge(quality="1440p")

    def test_paused_and_partial_configuration_prevent_charging(self):
        for max_active in ("0", None, "invalid"):
            with self.subTest(max_active=max_active), override_settings(RENDER_OPERATOR_MAX_ACTIVE=max_active):
                self.assert_rejected_without_charge()

    @override_settings(RENDER_AGENT_TOKEN="")
    def test_capped_operator_without_token_requires_a_personal_claim_poll(self):
        self.assert_rejected_without_charge()
        self.make_device()
        self.assertIsNone(self.claim(DEVICE_AUTH))
        response = self.request_clip()
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(self.claim(DEVICE_AUTH)["id"], response.json()["id"])

    @override_settings(
        RENDER_AGENT_TOKEN="",
        RENDER_OPERATOR_MAX_ACTIVE=None,
        RENDER_OPERATOR_MAX_ACTIVE_CREDITS=None,
    )
    def test_unconfigured_limits_preserve_queue_admission_without_operator_token(self):
        response = self.request_clip()
        self.assertEqual(response.status_code, 201, response.content)

    def test_private_device_requires_matching_claim_flags(self):
        self.make_device()
        with override_settings(RENDER_OPERATOR_MAX_ACTIVE="0"):
            self.assertIsNone(self.claim(DEVICE_AUTH))
            self.assert_rejected_without_charge(format="4:3")

            self.assertIsNone(self.claim(DEVICE_AUTH, format_4_3=True))
            response = self.request_clip(format="4:3")
            self.assertEqual(response.status_code, 201, response.content)
            job = self.claim(DEVICE_AUTH, format_4_3=True)
            self.assertEqual(job["id"], response.json()["id"])
            self.assertEqual(User.objects.get(pk=self.owner.pk).credits, self.owner.credits - response.json()["credit_cost"])

    @override_settings(RENDER_OPERATOR_MAX_ACTIVE="0")
    def test_focused_poll_does_not_provide_general_personal_capacity(self):
        self.make_device()
        self.assertIsNone(self.claim(DEVICE_AUTH, clip_id=1, format_4_3=True))
        self.assert_rejected_without_charge(format="4:3")

        self.assertIsNone(self.claim(DEVICE_AUTH, format_4_3=True))
        self.assertIsNone(self.claim(DEVICE_AUTH, clip_id=1))
        response = self.request_clip(format="4:3")
        self.assertEqual(response.status_code, 201, response.content)

    @override_settings(RENDER_OPERATOR_MAX_ACTIVE_CREDITS="25")
    def test_focused_poll_does_not_publish_or_clear_uhd_and_hud_profiles(self):
        self.make_device()
        flags = {"uhd_v1": True, "studio_v1": True, "hud_i18n_v1": True}
        self.assertIsNone(self.claim(DEVICE_AUTH, clip_id=1, **flags))
        unavailable = self.client.get(CAPABILITIES_URL).json()
        self.assertFalse(unavailable["uhd_available"])
        self.assertFalse(unavailable["localized_hud_available"])

        self.assertIsNone(self.claim(DEVICE_AUTH, **flags))
        self.assertIsNone(self.claim(DEVICE_AUTH, clip_id=1))
        available = self.client.get(CAPABILITIES_URL).json()
        self.assertTrue(available["uhd_available"])
        self.assertTrue(available["localized_hud_available"])

    @override_settings(RENDER_OPERATOR_MAX_ACTIVE="0")
    def test_revoked_private_device_does_not_allow_admission(self):
        device = self.make_device()
        self.assertIsNone(self.claim(DEVICE_AUTH, format_4_3=True))
        device.revoked_at = timezone.now()
        device.save(update_fields=["revoked_at"])
        self.assert_rejected_without_charge(format="4:3")

    def test_temporary_saturation_does_not_block_queue_admission(self):
        first = self.request_clip()
        self.assertEqual(first.status_code, 201, first.content)
        self.assertEqual(self.claim()["id"], first.json()["id"])

        second = self.request_clip(quality="720p")
        self.assertEqual(second.status_code, 201, second.content)
        self.assertIsNone(self.claim())
        self.assertEqual(Clip.objects.get(pk=second.json()["id"]).status, Clip.Status.QUEUED)

    @override_settings(RENDER_OPERATOR_MAX_ACTIVE_CREDITS="25")
    def test_operator_4k_and_hud_unavailable_when_paused_or_invalid(self):
        self.assertIsNone(self.claim(uhd_v1=True, studio_v1=True, hud_i18n_v1=True))
        available = self.client.get(CAPABILITIES_URL).json()
        self.assertTrue(available["uhd_available"])
        self.assertTrue(available["localized_hud_available"])
        for max_active in ("0", None, "invalid"):
            with self.subTest(max_active=max_active), override_settings(RENDER_OPERATOR_MAX_ACTIVE=max_active):
                unavailable = self.client.get(CAPABILITIES_URL).json()
                self.assertFalse(unavailable["uhd_available"])
                self.assertIsNone(unavailable["uhd_surcharge"])
                self.assertFalse(unavailable["localized_hud_available"])
