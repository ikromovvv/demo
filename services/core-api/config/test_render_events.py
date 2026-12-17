import json
from datetime import timedelta
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts import test_devices
from accounts.devices import digest
from accounts.models import Device, User
from matches import test_clips
from matches.models import Clip, DemoUpload, Highlight, Match
from matches.tasks import expire_clip_queue

from .live_events import clip_changed, device_changed


@override_settings(
    REALTIME_ENABLED=True,
    REALTIME_CHANNEL="test:render",
    REDIS_URL="redis://127.0.0.1:1/0",
)
class RenderHintTests(TestCase):
    def setUp(self):
        self.enterContext(override_settings(CACHES={"default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": self.id(),
        }}))
        self.publisher = self.enterContext(patch("config.live_events._publisher"))
        self.pipeline = self.publisher.return_value.pipeline.return_value.__enter__.return_value

    def hints(self):
        return [(call.args[0], json.loads(call.args[1])) for call in self.pipeline.publish.call_args_list]

    def assertHints(self, *pairs):
        self.assertEqual(self.hints(), [("test:render", {"user_id": user_id, "type": hint}) for user_id, hint in pairs])

    def test_disabled_rollbacks_and_missing_clip_owner_do_not_publish(self):
        with override_settings(REALTIME_ENABLED=False), self.assertNumQueries(0), self.captureOnCommitCallbacks(execute=True) as callbacks:
            clip_changed(1)
            device_changed(2)
        self.assertEqual(callbacks, [])
        with self.captureOnCommitCallbacks(execute=True) as callbacks, transaction.atomic():
            clip_changed(1)
            device_changed(2)
            transaction.set_rollback(True)
        self.assertEqual(callbacks, [])
        with self.captureOnCommitCallbacks(execute=True):
            clip_changed(None)
        self.publisher.assert_not_called()

    @override_settings(RENDER_AGENT_TOKEN="test-agent-token", MEDIA_ROOT=test_clips.TMP_MEDIA)
    def test_clip_lifecycle_only_invalidates_requester(self):
        self.c = test_clips.DemoFlowTests.client_for(self, "owner")
        owner = User.objects.get(username="owner")
        other = User.objects.create_user("viewer", email="viewer@example.test")
        with override_settings(REALTIME_ENABLED=False), patch("matches.tasks.run_parser", side_effect=test_clips.fake_result):
            test_clips.DemoFlowTests.upload(self, self.c)
        self.match = Match.objects.get()
        self.h = Highlight.objects.filter(match=self.match).first()
        DemoUpload.objects.create(user=other, demo=self.match.demo)

        agent = APIClient()
        with self.captureOnCommitCallbacks(execute=True):
            queued = test_clips.ClipTests.queue(self)
            self.assertEqual(queued.status_code, 201)
            self.assertEqual(test_clips.ClipTests.queue(self).status_code, 200)
            clip_id = queued.json()["id"]
        self.assertHints((owner.pk, "clips"))
        self.pipeline.reset_mock()

        def claim():
            return agent.post("/api/v1/render/claim", {"agent": "pc"}, format="json", **test_clips.AGENT).json()["job"]

        def job(action, agent_name="pc"):
            return agent.post(f"/api/v1/render/jobs/{clip_id}/{action}", {"agent": agent_name},
                              format="json", **test_clips.AGENT)

        with self.captureOnCommitCallbacks(execute=True), patch("matches.clips.make_poster"), patch("matches.clips._notify_clip"):
            self.assertEqual(claim()["id"], clip_id)
            self.assertEqual(job("alive").status_code, 200)
            self.assertEqual(job("release", "other").status_code, 404)
            self.assertEqual(job("release", "").status_code, 400)
            self.assertEqual(job("release", " ").status_code, 400)
            self.assertEqual(job("release").json()["status"], "queued")
            self.assertEqual(job("release").status_code, 404)
            self.assertEqual(claim()["id"], clip_id)
            self.assertEqual(job("fail").json()["status"], "queued")
            self.assertEqual(claim()["id"], clip_id)
            done = agent.post(f"/api/v1/render/jobs/{clip_id}/complete", {
                "agent": "pc", "file": SimpleUploadedFile("c.mp4", b"mp4"),
            }, **test_clips.AGENT)
            self.assertEqual(done.status_code, 200)
        self.assertHints(*[(owner.pk, "clips")] * 6)
        self.pipeline.reset_mock()

        Clip.objects.filter(pk=clip_id).update(status=Clip.Status.QUEUED, created_at=timezone.now() - timedelta(days=2))
        with self.captureOnCommitCallbacks(execute=True), patch("matches.clips._notify_clip"):
            self.assertEqual(expire_clip_queue(), 1)
        self.assertHints((owner.pk, "clips"))
        self.pipeline.reset_mock()
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(test_clips.ClipTests.queue(self).status_code, 201)
        self.assertHints((owner.pk, "clips"))
        self.pipeline.reset_mock()

        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(claim()["id"], clip_id)
            Clip.objects.filter(pk=clip_id).update(claimed_at=timezone.now() - timedelta(minutes=16))
            fresh = agent.post("/api/v1/render/claim", {"agent": "other"}, format="json", **test_clips.AGENT)
            self.assertEqual(fresh.json()["job"]["id"], clip_id)
            self.assertEqual(job("release").status_code, 404)
            clip = Clip.objects.get(pk=clip_id)
            self.assertEqual((clip.status, clip.agent, clip.attempts), (Clip.Status.RENDERING, "other", 2))
        self.assertHints((owner.pk, "clips"), (owner.pk, "clips"))
        self.pipeline.reset_mock()

        aged = timezone.now() - timedelta(seconds=95)
        device = Device.objects.create(
            user=owner, name="Owner desktop", access_hash=digest("live-owner"),
            refresh_hash=digest("live-owner-refresh"), access_expires=timezone.now() + timedelta(hours=1),
            last_seen=aged,
        )
        linked = APIClient()
        linked.credentials(HTTP_AUTHORIZATION="Device live-owner")
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(linked.post(f"/api/v1/render/jobs/{clip_id}/alive", {"agent": "other"}, format="json").status_code, 404)
            device.refresh_from_db()
            self.assertEqual(device.last_seen, aged)
            self.assertEqual(job("release", "other").status_code, 200)
            own = linked.post("/api/v1/render/claim", {"agent": "other"}, format="json")
            self.assertEqual(own.json()["job"]["id"], clip_id)
        self.assertHints((owner.pk, "clips"), (owner.pk, "devices"), (owner.pk, "clips"))
        self.pipeline.reset_mock()
        Device.objects.filter(pk=device.pk).update(last_seen=aged)
        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(linked.post(f"/api/v1/render/jobs/{clip_id + 1}/alive", {"agent": "other"}, format="json").status_code, 404)
            self.assertEqual(linked.post(f"/api/v1/render/jobs/{clip_id}/alive", {"agent": "pc"}, format="json").status_code, 404)
            device.refresh_from_db()
            self.assertEqual(device.last_seen, aged)
            for _ in range(2):
                response = linked.post(f"/api/v1/render/jobs/{clip_id}/alive", {"agent": "other"}, format="json")
                self.assertEqual(response.status_code, 200)
            device.refresh_from_db()
            self.assertGreater(device.last_seen, aged)
        self.assertHints((owner.pk, "devices"))

    def test_device_changes_and_recovery_only_invalidate_owner(self):
        test_devices.DeviceFlowTests.setUp(self)
        self.start = lambda: test_devices.DeviceFlowTests.start(self)
        with self.captureOnCommitCallbacks(execute=True):
            token = test_devices.DeviceFlowTests.authorize(self)
        self.assertHints((self.user.pk, "devices"))
        auth = {"HTTP_AUTHORIZATION": f"Device {token['access_token']}"}

        def render(path, data):
            response = self.agent.post(f"/api/v1/render/{path}", data, format="json", **auth)
            self.assertEqual(response.status_code, 200, response.content)

        self.pipeline.reset_mock()
        with self.captureOnCommitCallbacks(execute=True):
            render("claim", {})
            render("claim", {})
            render("heartbeat", {"state": "idle", "cpu": 1})
            render("heartbeat", {"state": "idle", "cpu": 10})
            render("heartbeat", {"state": "idle", "version": "2", "os": "windows"})
            Device.objects.update(last_seen=timezone.now() - timedelta(seconds=90))
            render("claim", {})
        self.assertHints(*[(self.user.pk, "devices")] * 4)
        self.pipeline.reset_mock()

        with self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(test_devices.post(self.agent, "device/refresh", {"refresh_token": token["refresh_token"]}).status_code, 200)
            self.assertEqual(test_devices.post(self.agent, "device/refresh", {"refresh_token": token["refresh_token"]}).status_code, 400)
            self.assertEqual(self.web.delete(f"/api/v1/auth/devices/{token['device_id']}").status_code, 404)
            second = test_devices.DeviceFlowTests.authorize(self)
            self.assertEqual(self.web.delete(f"/api/v1/auth/devices/{second['device_id']}").status_code, 204)
        self.assertHints(*[(self.user.pk, "devices")] * 3)
