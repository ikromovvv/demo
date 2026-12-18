from contextlib import closing
from datetime import timedelta
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.files.base import ContentFile
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Friendship, User, UserBlock
from .models import Clip, Demo, DemoUpload, Match, Reel, ReelLike


class ReelAccessTests(TestCase):
    def setUp(self):
        folder = self.enterContext(TemporaryDirectory())
        self.enterContext(override_settings(
            MEDIA_ROOT=folder, STORAGES={"default": {"BACKEND": "django.core.files.storage.FileSystemStorage"}},
            CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": self.id()}},
        ))
        self.owner = User.objects.create_user(username="author", profile_visibility="public", highlight_visibility="public")
        self.viewer = User.objects.create_user(username="viewer", email="viewer@example.test")
        self.a, self.b = APIClient(), APIClient()
        self.a.force_authenticate(self.owner)
        self.b.force_authenticate(self.viewer)
        demo = Demo.objects.create(original_name="fixture", size_bytes=1, sha256="f" * 64)
        DemoUpload.objects.create(demo=demo, user=self.owner)
        self.match = Match.objects.create(demo=demo, map_name="de_mirage", rounds_played=1,
                                          rating_formula="test", played_at=timezone.now())
        self.clip = Clip.objects.create(match=self.match, requested_by=self.owner, kind="moment", round_number=1,
                                        steamid="fake", player_name="private-name", start_tick=0, end_tick=100,
                                        status="ready", file=ContentFile(b"fixture only", name="test.mp4"))
        self.url = "/api/v1/reels"
        self.publish_url = f"{self.url}/clips/{self.clip.pk}/publish"
        self.version = self.rows(self.a, "mine")[0]["version"]

    def rows(self, client, scope="latest"):
        response = client.get(self.url, {"scope": scope})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "private, no-store")
        return response.json()["results"]

    def publish(self, audience="public", client=None, **kwargs):
        body = {"audience": audience, "version": self.version, "consent": True, **kwargs}
        return (client or self.a).post(self.publish_url, body, format="json")

    def test_file_size_cap_and_multi_match_publication(self):
        preview = f"{self.url}/clips/{self.clip.pk}/video?version={self.version}"
        with patch("matches.reels.MAX_REEL_BYTES", 1):
            self.assertEqual(self.a.get(preview).status_code, 413)
            self.assertEqual(self.publish().status_code, 400)
        self.clip.sources = [{"match_id": self.match.pk}]
        self.clip.save(update_fields=["sources"])
        self.assertEqual(self.publish().status_code, 400)
        self.assertFalse(Reel.objects.exists())

    def test_private_until_confirmed_no_bearer_media_link_and_revoke(self):
        self.assertEqual(self.rows(self.b), [])
        self.assertEqual(self.rows(self.b, "mine"), [])
        preview = f"{self.url}/clips/{self.clip.pk}/video?version={self.version}"
        self.assertEqual(self.b.get(preview).status_code, 404)
        with closing(self.a.get(preview)) as response:
            self.assertEqual(b"".join(response.streaming_content), b"fixture only")
        self.assertEqual(self.publish(client=self.b).status_code, 404)
        self.assertEqual(self.publish(consent=False).status_code, 400)
        self.assertEqual(self.publish(version="stale").status_code, 400)
        self.assertFalse(Reel.objects.exists())
        post = self.publish()
        self.assertEqual(post.status_code, 201)
        self.assertEqual(self.publish().status_code, 200)
        base = self.url + "/" + post.json()["id"]
        video = base + "/video"
        self.assertEqual(APIClient().get(video).status_code, 401)
        other = self.rows(self.b)[0]
        self.assertEqual(other["id"], post.json()["id"])
        self.assertFalse({"clip", "version", "url", "match_id", "steamid", "file"} & other.keys())
        with closing(self.b.get(video)) as response:
            self.assertEqual(response["Cache-Control"], "private, no-store")
            self.assertNotIn(self.clip.file.name, str(response.headers))
            self.assertEqual(b"".join(response.streaming_content), b"fixture only")
        self.assertEqual(self.a.put(base + "/like").status_code, 404)
        for _ in range(2):
            self.assertEqual(self.b.put(base + "/like").status_code, 204)
        self.assertEqual(self.rows(self.a, "mine")[0]["likes"], 1)
        self.assertTrue(self.rows(self.b)[0]["liked"])
        self.assertEqual(self.b.delete(base).status_code, 404)
        self.assertEqual(self.a.delete(base).status_code, 204)
        self.assertFalse(ReelLike.objects.exists())
        self.assertFalse(self.rows(self.b))
        self.assertEqual(self.b.get(video).status_code, 404)
        self.assertEqual(self.b.put(base + "/like").status_code, 404)
        self.assertNotEqual(self.publish().json()["id"], post.json()["id"])
        self.assertEqual(self.b.get(video).status_code, 404)

    def test_friend_audience_cannot_expand_and_blocks_apply_both_ways(self):
        self.owner.profile_visibility = "private"
        self.owner.save()
        self.assertEqual(self.publish().status_code, 400)
        self.owner.profile_visibility = "friends"
        self.owner.save()
        self.assertEqual(self.publish().status_code, 400)
        post = self.publish("friends").json()["id"]
        video = f"{self.url}/{post}/video"
        friendship = Friendship.objects.create(requester=self.viewer, addressee=self.owner)
        self.owner.profile_visibility = "public"
        self.owner.save()
        self.assertEqual(self.rows(self.b), [])
        self.assertEqual(self.b.get(video).status_code, 404)
        friendship.accepted = True
        friendship.save()
        self.assertEqual(len(self.rows(self.b, "friends")), 1)
        for first, second in [(self.owner, self.viewer), (self.viewer, self.owner)]:
            block = UserBlock.objects.create(blocker=first, blocked=second)
            self.assertFalse(self.rows(self.b))
            self.assertEqual(self.b.get(video).status_code, 404)
            self.assertEqual(self.b.put(f"{self.url}/{post}/like").status_code, 404)
            block.delete()
        self.owner.highlight_visibility = "private"
        self.owner.save()
        self.assertEqual(self.b.get(video).status_code, 404)
        self.assertTrue(self.rows(self.a, "mine")[0]["hidden"])
        self.assertEqual(self.a.delete(f"{self.url}/{post}").status_code, 204)

    def test_week_uses_match_date_and_replacement_media_never_inherits_consent(self):
        post = self.publish().json()["id"]
        self.assertEqual(len(self.rows(self.b, "week")), 1)
        for played_at in (None, timezone.now() - timedelta(days=8)):
            self.match.played_at = played_at
            self.match.save()
            self.assertFalse(self.rows(self.b, "week"))
        Clip.objects.filter(pk=self.clip.pk).update(file="clips/other.mp4")
        self.assertEqual(self.b.get(f"{self.url}/{post}/video").status_code, 404)
        self.assertFalse(self.rows(self.b))
        self.assertEqual(self.publish().status_code, 400)
        Clip.objects.filter(pk=self.clip.pk).update(status="rendering")
        self.assertFalse(self.rows(self.a, "mine"))
        self.assertEqual(self.publish().status_code, 404)

    def test_direct_link_rechecks_visibility_source_access_and_ownership(self):
        post = self.publish().json()["id"]
        video = f"{self.url}/{post}/video"
        def link():
            return self.b.get(self.url, {"post": post}).json()["results"]

        self.assertEqual(len(link()), 1)
        self.assertFalse(self.rows(self.b, "friends"))
        self.owner.highlight_visibility = "friends"
        self.owner.save()
        self.assertEqual(self.rows(self.a, "mine")[0]["audience"], "friends")
        self.assertFalse(link())
        self.assertEqual(self.b.get(video).status_code, 404)
        Friendship.objects.create(requester=self.viewer, addressee=self.owner, accepted=True)
        self.assertEqual(len(link()), 1)
        DemoUpload.objects.filter(user=self.owner).delete()
        self.assertFalse(link())
        self.assertEqual(self.b.get(video).status_code, 404)
        # A shared raw demo doesn't transfer another owner's publication.
        DemoUpload.objects.create(demo=self.match.demo, user=self.viewer)
        self.assertEqual(self.b.get(video).status_code, 404)
        self.assertEqual(self.publish(client=self.b).status_code, 404)
        self.assertEqual(self.a.delete(f"{self.url}/{post}").status_code, 204)
