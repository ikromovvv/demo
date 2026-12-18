from django.utils import timezone
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest import mock
from uuid import uuid4

from django.conf import settings
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, TransactionTestCase, override_settings, skipUnlessDBFeature
from rest_framework.exceptions import ValidationError
from rest_framework.test import APIClient

from accounts.devices import digest
from accounts.models import Device, User

from .clips import RENDER_OPERATOR_LAST_SEEN_KEY
from .models import Clip, DemoUpload, Highlight, Match, Round
from .tests import TMP_MEDIA, DemoFlowTests, fake_result

AGENT = {"HTTP_AUTHORIZATION": "Agent test-agent-token"}
LOGO_MARK = "6BD6AC:gAA" + "A" * 381


@override_settings(RENDER_AGENT_TOKEN="test-agent-token", MEDIA_ROOT=TMP_MEDIA)
class ClipTests(TestCase):
    client_for = DemoFlowTests.client_for
    upload = DemoFlowTests.upload

    def setUp(self):
        self.enterContext(override_settings(CACHES={"default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": self.id()}}))
        patcher = mock.patch("matches.tasks.run_parser", side_effect=fake_result)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.c = self.client_for("owner")
        self.upload(self.c)
        self.match = Match.objects.get()
        self.h = Highlight.objects.filter(match=self.match).first()

    def queue(self, c=None, **kw):
        body = {"kind": "moment", "round_number": self.h.round_number, "steamid": self.h.steamid, **kw}
        return (c or self.c).post(f"/api/v1/matches/{self.match.id}/clips", body, format="json")

    def agent(self):
        return APIClient()

    def test_polling_has_a_separate_budget_from_profile_and_paid_writes(self):
        url = f"/api/v1/matches/{self.match.id}/clips"
        with mock.patch("matches.clips.ClipReadThrottle.rate", "1/min"):
            first = self.c.get(url)
            self.assertEqual(first.status_code, 200)
            self.assertIn("no-store", first["Cache-Control"])
            self.assertEqual(self.c.get(url).status_code, 429)
            self.assertEqual(self.c.get("/api/v1/auth/me").status_code, 200)
            self.assertIn(self.queue().status_code, (200, 201, 202))

    def test_queue_is_idempotent_and_padded_within_round(self):
        r = self.queue()
        self.assertEqual(r.status_code, 201, r.content)
        again = self.queue()
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.json()["id"], r.json()["id"])
        clip = Clip.objects.get()
        rnd = self.match.rounds.get(number=self.h.round_number)
        self.assertGreaterEqual(clip.start_tick, rnd.start_tick)
        self.assertLessEqual(clip.end_tick, rnd.end_tick + 2 * 64)  # may run a little past round_end, never into the next round
        self.assertEqual(clip.status, "queued")

    def test_rejects_unknown_player_and_round(self):
        self.assertEqual(self.queue(steamid="76561190000000000").status_code, 400)
        self.assertEqual(self.queue(round_number=99).status_code, 400)
        self.assertEqual(self.queue(kind="montage").status_code, 400)

    def test_other_users_cannot_see_or_queue(self):
        stranger = self.client_for("stranger")
        self.assertEqual(self.queue(c=stranger).status_code, 404)
        self.assertEqual(stranger.get(f"/api/v1/matches/{self.match.id}/clips").status_code, 404)

    def test_all_kills_montage_covers_every_kill_of_the_player(self):
        killer = self.match.kills[0]["attacker"]
        mine = [k for k in self.match.kills if k["attacker"] == killer and k["attacker_team"] != k["victim_team"]]
        body = {"kind": "montage", "steamid": killer, "all_kills": True}
        r = self.c.post(f"/api/v1/matches/{self.match.id}/clips", body, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(r.json()["all_kills"])
        clip = Clip.objects.get()
        self.assertEqual(sorted(clip.rounds), sorted({k["round"] for k in mine}))
        for k in mine:
            self.assertTrue(any(s <= k["tick"] <= e for s, e in clip.segments), k)
        again = self.c.post(f"/api/v1/matches/{self.match.id}/clips", body, format="json")
        self.assertEqual(again.json()["id"], r.json()["id"])  # idempotent, and not mixed up with highlight montages

    def test_weapon_kills_are_listed_and_recorded(self):
        from .clips import weapon_of

        first = self.match.kills[0]
        self.match.kills = [{**k, "weapon": "awp"} for k in self.match.kills]  # the fake parser gives no weapons
        self.match.save(update_fields=["kills"])
        first = self.match.kills[0]
        killer, weapon = first["attacker"], weapon_of(first)
        User.objects.filter(username="owner").update(steam_id=killer)
        mine = [k for k in self.match.kills if k["attacker"] == killer and k["attacker_team"] != k["victim_team"] and weapon_of(k) == weapon]
        data = self.c.get(f"/api/v1/weapon-kills?weapon={weapon}").json()
        self.assertEqual(data["weapons"][weapon], len(mine))
        self.assertEqual(sorted(r["round"] for r in data["matches"][0]["rounds"]), sorted({k["round"] for k in mine}))
        url = f"/api/v1/matches/{self.match.id}/clips"
        one = self.c.post(url, {"kind": "moment", "steamid": killer, "round_number": first["round"], "weapon": weapon}, format="json")
        self.assertEqual(one.status_code, 201, one.content)
        self.assertEqual(one.json()["options"]["weapon"], weapon)
        # Sending its own options back (editing) keeps the weapon and finds the same video.
        again = self.c.post(url, {"kind": "moment", "steamid": killer, "round_number": first["round"], "options": one.json()["options"]}, format="json")
        self.assertEqual(again.json()["id"], one.json()["id"])
        every = self.c.post(url, {"kind": "montage", "steamid": killer, "weapon": weapon}, format="json")
        self.assertEqual(every.status_code, 201, every.content)
        segments = Clip.objects.get(pk=every.json()["id"]).segments
        for k in mine:
            self.assertTrue(any(a <= k["tick"] <= b for a, b in segments), k)
        match = self.c.get(f"/api/v1/weapon-kills?weapon={weapon}").json()["matches"][0]
        self.assertEqual(match["video"]["id"], every.json()["id"])
        self.assertEqual(next(r for r in match["rounds"] if r["round"] == first["round"])["video"]["id"], one.json()["id"])
        self.assertEqual(self.c.post(url, {"kind": "montage", "steamid": killer, "weapon": "zeus"}, format="json").status_code, 400)

    def test_round_winning_kill_is_not_cut_off_at_round_end(self):
        killer = self.match.kills[0]["attacker"]
        k = next(k for k in self.match.kills if k["attacker"] == killer and k["attacker_team"] != k["victim_team"])
        rnd = self.match.rounds.get(number=k["round"])
        Match.objects.filter(pk=self.match.pk).update(kills=[{**k, "tick": rnd.end_tick}])  # kill lands on round_end
        self.match.refresh_from_db()
        r = self.c.post(f"/api/v1/matches/{self.match.id}/clips",
                        {"kind": "montage", "steamid": killer, "all_kills": True}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        (start, end), = Clip.objects.get().segments
        self.assertGreaterEqual(end - rnd.end_tick, 1 * 64)  # video keeps rolling after the kill

    def test_agent_needs_the_token(self):
        self.assertEqual(self.agent().post("/api/v1/render/claim", {}).status_code, 403)
        with override_settings(RENDER_AGENT_TOKEN=""):  # unset token disables the agent API
            self.assertEqual(self.agent().post("/api/v1/render/claim", {}, HTTP_AUTHORIZATION="Agent ").status_code, 403)

    def test_empty_operator_poll_records_heartbeat(self):
        a = self.agent()
        with mock.patch("matches.clips.time") as clock:
            clock.time.return_value = 1000
            r = a.post("/api/v1/render/claim", {}, format="json", **AGENT)
        self.assertEqual(r.status_code, 200)
        self.assertIsNone(r.json()["job"])
        self.assertEqual(cache.get(RENDER_OPERATOR_LAST_SEEN_KEY), 1000)
        self.assertEqual(cache.get("render-agent-last-seen"), 1000)

    def test_failed_operator_poll_does_not_refresh_operator_heartbeat(self):
        cache.set(RENDER_OPERATOR_LAST_SEEN_KEY, 1000, None)
        a = self.agent()
        a.raise_request_exception = False
        with mock.patch("matches.clips.time") as clock:
            clock.time.return_value = 1060
            with mock.patch("matches.clips.Clip.objects.filter", side_effect=RuntimeError("Queue lookup failed")):
                r = a.post("/api/v1/render/claim", {}, format="json", **AGENT)
        self.assertEqual(r.status_code, 500)
        self.assertEqual(cache.get(RENDER_OPERATOR_LAST_SEEN_KEY), 1000)
        self.assertEqual(cache.get("render-agent-last-seen"), 1060)

    def test_cache_write_failure_does_not_interrupt_claim_or_keepalive(self):
        clip_id = self.queue().json()["id"]
        a = self.agent()
        with mock.patch("matches.clips.cache") as failing_cache, self.assertLogs("matches.clips", level="WARNING") as logs:
            failing_cache.set.side_effect = OSError("Simulated cache failure")
            failing_cache.delete.side_effect = OSError("Simulated cache failure")
            claim = a.post("/api/v1/render/claim", {"agent": "pc1"}, format="json", **AGENT)
            self.assertEqual(claim.status_code, 200)
            self.assertEqual(claim.json()["job"]["id"], clip_id)
            self.assertEqual(Clip.objects.get(pk=clip_id).status, Clip.Status.RENDERING)
            self.silent_for(14)
            claimed_at = Clip.objects.get(pk=clip_id).claimed_at
            alive = self.job_post(a, clip_id, "alive")
            self.assertEqual(alive.status_code, 200)
            self.assertGreater(Clip.objects.get(pk=clip_id).claimed_at, claimed_at)
        self.assertEqual([call.args[0] for call in failing_cache.set.call_args_list],
                         ["render-agent-last-seen", RENDER_OPERATOR_LAST_SEEN_KEY, RENDER_OPERATOR_LAST_SEEN_KEY])
        self.assertEqual([record.getMessage() for record in logs.records],
                         ["Could not record render heartbeat in cache.",
                          "Could not update HUD render capabilities in cache.",
                          "Could not record render heartbeat in cache.",
                          "Could not record render heartbeat in cache."])

    def test_device_claim_and_keepalive_do_not_refresh_operator_heartbeat(self):
        Device.objects.create(user=User.objects.get(username="owner"), name="desktop",
                              access_hash=digest("desktop-access"), refresh_hash=digest("desktop-refresh"),
                              access_expires=timezone.now() + timedelta(minutes=5))
        clip_id = self.queue().json()["id"]
        a = self.agent()
        a.credentials(HTTP_AUTHORIZATION="Device desktop-access")
        with mock.patch("matches.clips.time") as clock:
            clock.time.return_value = 1000
            r = a.post("/api/v1/render/claim", {"agent": "desktop"}, format="json")
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["job"]["id"], clip_id)
            self.assertIsNone(cache.get(RENDER_OPERATOR_LAST_SEEN_KEY))
            self.assertEqual(cache.get("render-agent-last-seen"), 1000)
            clock.time.return_value = 1060
            r = a.post(f"/api/v1/render/jobs/{clip_id}/alive", {"agent": "desktop"}, format="json")
            self.assertEqual(r.status_code, 200)
            self.assertIsNone(cache.get(RENDER_OPERATOR_LAST_SEEN_KEY))
            self.assertEqual(cache.get("render-agent-last-seen"), 1000)

    def test_same_demo_does_not_share_private_clips(self):
        first = self.queue().json()
        other = self.client_for("shared")
        self.upload(other)
        endpoint = f"/api/v1/matches/{self.match.pk}/clips"
        self.assertEqual(other.get(endpoint).json(), [])
        second = self.queue(c=other).json()
        self.assertNotEqual(first["id"], second["id"])
        self.assertEqual([c["id"] for c in self.c.get(endpoint).json()], [first["id"]])

    def test_studio_capability_and_scoreboard(self):
        for options in [{"template": "unknown"}, {"broadcast_hud": "yes"}, {"template": []}]:
            self.assertEqual(self.queue(options=options).status_code, 400)
        clip = self.queue(options={"template": "pulse", "broadcast_hud": True}).json()
        self.assertFalse(clip["options"]["hud"])
        self.assertIsNone(self.claim(self.agent(), "old"))
        job = self.agent().post("/api/v1/render/claim", {"agent": "new", "studio_v1": True},
                                format="json", **AGENT).json()["job"]
        self.assertEqual(job["id"], clip["id"])
        self.assertEqual(job["options"]["template"], "pulse")
        frames = job["hud_timeline"]
        self.assertEqual([f["tick"] for f in frames], [100, 200, 300, 900])
        self.assertEqual([f["k"] for f in frames], [0, 1, 2, 2])
        self.assertEqual([f["score"] for f in frames], [[0, 0]] * 3 + [[1, 0]])

    def test_studio_hud_checks_hostility_and_keeps_team_order_at_halftime(self):
        Round.objects.create(match=self.match, number=2, start_tick=1000, end_tick=1900,
                             winner="CT", t_players=["b1", "b2"], ct_players=["a1", "a2"])

        def kill(tick, attacker, victim, attacker_team="", victim_team="", assister=None, round_number=1):
            return {"tick": tick, "round": round_number, "attacker": attacker, "victim": victim,
                    "attacker_team": attacker_team, "victim_team": victim_team, "assister": assister}

        self.match.kills = [
            kill(150, "a1", "b1", "T", "CT"),
            kill(200, "a2", "b2", assister="a1"),  # Recovered from the unambiguous round rosters.
            kill(250, "a1", "a2", "T", "T"),
            kill(300, "b1", "b2", "CT", "CT", "a1"),
            kill(350, "b1", "a2", "CT", "T", "a1"),  # Assister is the victim's teammate.
            kill(400, "a1", "a1", "T", "T"),
            kill(450, "a2", "a1", "T", "T"),  # Team kills and suicides still record deaths.
            kill(1050, "a1", "b1", "CT", "T", round_number=2),
            kill(1100, "a2", "b2", "CT", "T", "a1", round_number=2),
        ]
        self.match.save(update_fields=["kills"])
        created = self.queue(kind="round", round_number=1, steamid="a1", options={"broadcast_hud": True})
        self.assertEqual(created.status_code, 201, created.content)
        job = self.agent().post("/api/v1/render/claim", {"agent": "pc", "studio_v1": True},
                                format="json", **AGENT).json()["job"]
        frames = {frame["tick"]: frame for frame in job["hud_timeline"]}
        self.assertEqual([frames[350][key] for key in ("k", "d", "a")], [1, 0, 1])
        self.assertEqual([frames[450][key] for key in ("k", "d", "a")], [1, 2, 1])
        self.assertEqual([frames[1100][key] for key in ("k", "d", "a")], [2, 2, 2])
        self.assertEqual(frames[1000]["score"], [1, 0])
        self.assertEqual(frames[1900]["score"], [2, 0])

    def test_studio_hud_omits_unverified_counts_and_keeps_known_deaths(self):
        from .broadcast import timeline

        self.match.kills = [
            {"tick": 150, "round": 1, "attacker": "a1", "attacker_team": "T", "victim": "unknown:150"},
            {"tick": 200, "round": 1, "attacker": "a2", "attacker_team": "T", "victim": "b1",
             "victim_team": "CT", "assister": "unrostered"},
            {"tick": 250, "round": 1, "attacker": "a1", "attacker_team": "CT", "victim": "b2",
             "victim_team": "T"},  # Explicit sides conflict with recorded rosters.
            {"tick": 300, "round": 1, "victim": "a1"},
        ]
        frames = {frame["tick"]: frame for frame in timeline(self.match, "a1")}
        self.assertEqual(frames[100]["k"], 0)
        self.assertNotIn("k", frames[150])
        self.assertNotIn("k", frames[250])
        self.assertEqual(frames[300]["d"], 1)
        self.assertEqual(frames[300]["a"], 0)
        self.assertTrue(all(not {"k", "d", "a"} & frame.keys() for frame in timeline(self.match, "unrostered")))

    def test_legacy_price_key(self):
        from .pricing import DEFAULTS, key, normalize
        legacy = {k: v for k, v in DEFAULTS.items() if k not in ("template", "broadcast_hud", "beat", "shake", "freeze")}
        self.assertEqual(key(legacy), key(normalize({})))
        self.assertNotEqual(key(legacy), key(normalize({"template": "cinema"})))
        for feature in ("shake", "freeze", "beat", "broadcast_hud"):
            self.assertNotEqual(key(legacy), key(normalize({feature: True})))
            self.assertEqual(self.queue(options={feature: 1}).status_code, 400)

    def test_square_template_normalizes_single_montage_without_new_fees(self):
        from . import pricing

        def montage(options):
            return self.queue(kind="montage", rounds=[self.h.round_number], options=options)

        before = User.objects.get(username="owner").credits
        result = montage({"template": "square", "format": "4:3"})
        self.assertEqual(result.status_code, 201, result.content)
        square = result.json()
        self.assertEqual(square["options"], {**pricing.DEFAULTS, "template": "square", "format": "1:1"})
        self.assertEqual(square["credit_cost"], pricing.cost("montage", pricing.DEFAULTS))
        retry = montage({"template": "square", "format": "9:16"})
        self.assertEqual(retry.status_code, 200)
        self.assertEqual(retry.json()["id"], square["id"])
        self.assertEqual(User.objects.get(username="owner").credits, before - square["credit_cost"])
        classic = montage({"format": "1:1"})
        wide = montage({"format": "4:3"})
        self.assertEqual(classic.status_code, 201, classic.content)
        self.assertEqual(wide.status_code, 201, wide.content)
        ids = {square["id"], classic.json()["id"], wide.json()["id"]}
        self.assertEqual(len(ids), 3)
        self.assertEqual(ids, set(Clip.objects.values_list("id", flat=True)))
        self.assertEqual(wide.json()["options"]["format"], "4:3")
        for template in ("pulse", "cinema"):
            self.assertEqual(pricing.normalize({"template": template, "format": "1:1"})["format"], "1:1")
        self.assertEqual(pricing.normalize({"template": "hype", "format": "1:1"})["format"], "9:16")

    def test_square_claim_requires_literal_capability_for_either_marker(self):
        result = self.queue(options={"format": "1:1"})
        self.assertEqual(result.status_code, 201, result.content)
        square = result.json()
        result = self.queue(options={"template": "square"})
        self.assertEqual(result.status_code, 201, result.content)
        marked = result.json()
        # Even a stale or hand-built row with only the preset marker needs both capabilities.
        Clip.objects.filter(pk=marked["id"]).update(options={"template": "square"})

        def claim(**flags):
            return self.agent().post("/api/v1/render/claim", {"agent": "pc1", **flags}, format="json", **AGENT).json()["job"]

        for cap in ({}, {"square_v1": 1}, {"square_v1": "true"}, {"square_v1": False}):
            self.assertIsNone(claim(studio_v1=True, **cap))
        self.assertEqual(claim(square_v1=True)["id"], square["id"])
        self.assertIsNone(claim(square_v1=True))
        self.assertIsNone(claim(studio_v1=True))
        self.assertEqual(claim(square_v1=True, studio_v1=True)["id"], marked["id"])

    @override_settings(REDIS_URL=None)
    def test_hud_language_keys_are_compatible_and_capability_is_required_to_charge(self):
        from . import pricing

        def claim(**flags):
            return self.agent().post("/api/v1/render/claim", {"agent": "hud-pc", **flags}, format="json", **AGENT).json()["job"]

        def balance():
            return User.objects.get(username="owner").credits

        plain = self.queue()
        self.assertEqual(plain.status_code, 201)
        self.assertEqual(self.queue(options={"hud_lang": "ru"}).json()["id"], plain.json()["id"])
        english = self.queue(options={"broadcast_hud": True})
        self.assertEqual(english.status_code, 201)
        self.assertEqual(self.queue(options={"broadcast_hud": True, "hud_lang": "en"}).json()["id"], english.json()["id"])
        self.assertEqual(claim(studio_v1=True)["id"], plain.json()["id"])
        self.assertEqual(claim(studio_v1=True)["id"], english.json()["id"])
        before = balance()
        for value in ("ja", "RU", ["ru"], None, True):
            with self.subTest(value=value):
                response = self.queue(options={"broadcast_hud": True, "hud_lang": value})
                self.assertEqual(response.status_code, 400)
                self.assertIn("options", response.json())
        for language in pricing.HUD_LANGUAGES:
            localized = pricing.normalize({"broadcast_hud": True, "hud_lang": language})
            self.assertEqual(pricing.cost("moment", localized), english.json()["credit_cost"])
        options = {"broadcast_hud": True, "hud_lang": "ru"}
        url = "/api/v1/render/capabilities"
        claim(studio_v1=True, hud_i18n_v1=1)
        self.assertFalse(self.c.get(url).json()["localized_hud_available"])
        self.assertEqual(self.queue(options=options).json()["code"], "hud_lang_unavailable")
        self.assertEqual(balance(), before)
        claim(studio_v1=True, hud_i18n_v1=True)
        self.assertTrue(self.c.get(url).json()["localized_hud_available"])
        result = self.queue(options=options)
        self.assertEqual(result.status_code, 201, result.content)
        self.assertEqual(result.json()["credit_cost"], english.json()["credit_cost"])
        self.assertIsNone(claim(studio_v1=True))
        self.assertFalse(self.c.get(url).json()["localized_hud_available"])
        self.assertIsNone(claim(hud_i18n_v1=True))
        self.assertEqual(self.queue(options=options).json()["id"], result.json()["id"])
        job = claim(studio_v1=True, hud_i18n_v1=True)
        self.assertEqual(job["id"], result.json()["id"])
        self.assertEqual(job["options"]["hud_lang"], "ru")
        self.assertEqual(balance(), before - result.json()["credit_cost"])

    @override_settings(REDIS_URL=None)
    def test_hud_palette_single_clip_pricing_compatibility_and_claim(self):
        def claim(**flags):
            return self.agent().post("/api/v1/render/claim", {"agent": "hud-pc", **flags}, format="json", **AGENT).json()["job"]

        base = self.queue(options={"broadcast_hud": True})
        default = self.queue(options={"broadcast_hud": True, "hud_palette": "default"})
        self.assertEqual(default.json()["id"], base.json()["id"])
        self.assertEqual(self.queue(options={"hud_palette": "mint"}).json()["id"], self.queue().json()["id"])
        for palette in ("other", [], None, True):
            response = self.queue(options={"broadcast_hud": True, "hud_palette": palette})
            self.assertEqual(response.status_code, 400, response.content)
        self.assertEqual(claim(studio_v1=True)["id"], base.json()["id"])
        self.assertIsNotNone(claim())
        options = {"broadcast_hud": True, "hud_palette": "mint"}
        url = "/api/v1/render/capabilities"
        before = User.objects.get(username="owner").credits
        claim(studio_v1=True, hud_palette_v1=1)
        self.assertFalse(self.c.get(url).json()["hud_palette_available"])
        self.assertEqual(self.queue(options=options).json()["code"], "hud_palette_unavailable")
        self.assertEqual(User.objects.get(username="owner").credits, before)
        claim(studio_v1=True, hud_palette_v1=True)
        self.assertTrue(self.c.get(url).json()["hud_palette_available"])
        self.assertFalse(self.c.get(url).json()["localized_hud_available"])
        colored = self.queue(options=options)
        self.assertEqual(colored.status_code, 201, colored.content)
        self.assertEqual(colored.json()["credit_cost"], base.json()["credit_cost"])
        self.assertNotEqual(colored.json()["id"], base.json()["id"])
        self.assertIsNone(claim(studio_v1=True))
        self.assertFalse(self.c.get(url).json()["hud_palette_available"])
        self.assertIsNone(claim(hud_palette_v1=True))
        self.assertEqual(self.queue(options=options).json()["id"], colored.json()["id"])
        self.assertEqual(claim(studio_v1=True, hud_palette_v1=True)["options"]["hud_palette"], "mint")
        self.assertEqual(User.objects.get(username="owner").credits, before - colored.json()["credit_cost"])

    def test_branding_normalization_omits_empty_and_rejects_invalid_text(self):
        from . import pricing

        bare = pricing.normalize({})
        empty = pricing.normalize({"intro_text": "", "outro_text": "  ", "logo_text": " "})
        self.assertEqual(empty, bare)
        self.assertEqual(pricing.key(empty), pricing.key(bare))
        self.assertEqual(pricing.normalize({"intro_text": " Cafe\u0301 ", "logo_text": " cs2 "}),
                         {**bare, "intro_text": "Café", "logo_text": "CS2"})
        self.assertIn("outro_text", pricing.normalize({"outro_text": "é" * 32}))
        self.assertEqual(pricing.normalize({"intro_text": " " * 127 + "X"})["intro_text"], "X")
        with mock.patch("matches.pricing.unicodedata.category") as category:
            with self.assertRaises(ValidationError):
                pricing.normalize({"intro_text": " " * 128 + "X"})
            category.assert_not_called()
        for text in (0, None, [], "x" * 33, "\t", "a\n", "\x7f", "\u2028", "\u2029", "\u202e", "\ud800"):
            with self.subTest(text=text), self.assertRaises(ValidationError):
                pricing.normalize({"intro_text": text})
        for monogram in ("ß", "ab cd", "a!", "aaaaa"):
            with self.subTest(monogram=monogram), self.assertRaises(ValidationError):
                pricing.normalize({"logo_text": monogram})

    @override_settings(REDIS_URL=None)
    def test_branding_claim_requires_studio_and_capability_without_changing_prices(self):
        def claim(**flags):
            return self.agent().post("/api/v1/render/claim", {"agent": "brand-pc", **flags},
                                     format="json", **AGENT).json()["job"]

        base = self.queue()
        self.assertEqual(base.status_code, 201, base.content)
        self.assertEqual(self.queue(options={"intro_text": " "}).json()["id"], base.json()["id"])
        self.assertEqual(claim()["id"], base.json()["id"])
        options = {"intro_text": "  Finals ", "outro_text": "GG", "logo_text": "dl"}
        before = User.objects.get(username="owner").credits
        url = "/api/v1/render/capabilities"
        self.assertIsNone(claim(branding_v1=True))
        self.assertIsNone(claim(studio_v1=True, branding_v1=1))
        self.assertFalse(self.c.get(url).json()["branding_available"])
        self.assertEqual(self.queue(options=options).json()["code"], "branding_unavailable")
        self.assertEqual(User.objects.get(username="owner").credits, before)
        self.assertIsNone(claim(studio_v1=True, branding_v1=True))
        self.assertTrue(self.c.get(url).json()["branding_available"])
        branded = self.queue(options=options)
        self.assertEqual(branded.status_code, 201, branded.content)
        self.assertNotEqual(branded.json()["id"], base.json()["id"])
        self.assertEqual(branded.json()["credit_cost"], base.json()["credit_cost"])
        self.assertIsNone(claim(studio_v1=True))
        self.assertIsNone(claim(branding_v1=True))
        self.assertEqual(self.queue(options=options).json()["id"], branded.json()["id"])
        assigned = claim(studio_v1=True, branding_v1=True)
        self.assertEqual(assigned["id"], branded.json()["id"])
        self.assertEqual(assigned["options"]["intro_text"], "Finals")
        self.assertEqual(assigned["options"]["outro_text"], "GG")
        self.assertEqual(assigned["options"]["logo_text"], "DL")
        self.assertFalse(assigned["options"]["broadcast_hud"])
        self.assertEqual(User.objects.get(username="owner").credits, before - branded.json()["credit_cost"])

    def test_logo_mark_normalization_and_legacy_keys(self):
        from . import pricing

        bare = pricing.normalize({})
        self.assertEqual(pricing.normalize({"logo_mark": ""}), bare)
        normalized = pricing.normalize({"logo_mark": LOGO_MARK, "logo_text": " "})
        self.assertEqual(normalized, {**bare, "logo_mark": LOGO_MARK})
        self.assertEqual(pricing.cost("moment", normalized), pricing.cost("moment", bare))
        self.assertNotEqual(pricing.key(normalized), pricing.key(bare))
        for mark in (None, [], " " + LOGO_MARK, LOGO_MARK.lower(), LOGO_MARK[:-1],
                     LOGO_MARK[:-1] + "=", "ABCDEF:" + "A" * 384):
            with self.subTest(mark=mark), self.assertRaises(ValidationError):
                pricing.normalize({"logo_mark": mark})
        with self.assertRaises(ValidationError):
            pricing.normalize({"logo_mark": LOGO_MARK, "logo_text": "DS"})

    @override_settings(REDIS_URL=None)
    def test_shared_match_never_exposes_other_accounts_logo_mark(self):
        def claim(**flags):
            return self.agent().post("/api/v1/render/claim", {"agent": "logo-pc", **flags},
                                     format="json", **AGENT).json()["job"]

        owner = User.objects.get(username="owner")
        credits = owner.credits
        capabilities = "/api/v1/render/capabilities"
        self.assertIsNone(claim(studio_v1=True, logo_mark_v1=True))
        self.assertIsNone(claim(studio_v1=True, branding_v1=True, logo_mark_v1="true"))
        self.assertFalse(self.c.get(capabilities).json()["logo_mark_available"])
        self.assertEqual(self.queue(options={"logo_mark": LOGO_MARK}).json()["code"], "logo_mark_unavailable")
        owner.refresh_from_db()
        self.assertEqual(owner.credits, credits)
        self.assertFalse(Clip.objects.exists())
        flags = {"studio_v1": True, "branding_v1": True, "logo_mark_v1": True}
        self.assertIsNone(claim(**flags))
        self.assertTrue(self.c.get(capabilities).json()["logo_mark_available"])
        booked = self.queue(options={"logo_mark": LOGO_MARK})
        self.assertEqual(booked.status_code, 201, booked.content)
        self.assertIsNone(claim(studio_v1=True, branding_v1=True))
        assigned = claim(**flags)
        self.assertEqual(assigned["id"], booked.json()["id"])
        self.assertEqual(assigned["options"]["logo_mark"], LOGO_MARK)
        owner.refresh_from_db()
        self.assertEqual(owner.credits, credits - booked.json()["credit_cost"])

        Clip.objects.filter(pk=assigned["id"]).update(status="ready", file="logo-test.mp4")
        owner.steam_id = self.h.steamid
        owner.save(update_fields=["steam_id"])
        library = "/api/v1/highlight-library"
        owner_library = self.c.get(library)
        self.assertEqual(owner_library.status_code, 200)
        self.assertContains(owner_library, LOGO_MARK)
        owner.steam_id = None
        owner.save(update_fields=["steam_id"])
        other = self.client_for("shared-match", self.h.steamid)
        DemoUpload.objects.create(user=User.objects.get(username="shared-match"), demo=self.match.demo)
        self.assertEqual(other.get(f"/api/v1/matches/{self.match.id}/clips").json(), [])
        other_library = other.get(library)
        self.assertEqual(other_library.status_code, 200)
        self.assertNotContains(other_library, LOGO_MARK)

    def test_personal_hud_capabilities_are_private_and_revocable(self):
        owner = User.objects.get(username="owner")
        device = Device.objects.create(user=owner, name="desktop", access_hash=digest("hud-access"),
                                       refresh_hash=digest("hud-refresh"),
                                       access_expires=timezone.now() + timedelta(minutes=5))
        agent = self.agent()
        agent.credentials(HTTP_AUTHORIZATION="Device hud-access")
        flags = {"studio_v1": True, "hud_i18n_v1": True, "hud_palette_v1": True, "branding_v1": True}
        self.assertEqual(agent.post("/api/v1/render/heartbeat", flags, format="json").status_code, 200)
        url = "/api/v1/render/capabilities"
        self.assertTrue(self.c.get(url).json()["localized_hud_available"])
        self.assertTrue(self.c.get(url).json()["hud_palette_available"])
        self.assertTrue(self.c.get(url).json()["branding_available"])
        other = self.client_for("other").get(url).json()
        self.assertFalse(other["localized_hud_available"])
        self.assertFalse(other["hud_palette_available"])
        self.assertFalse(other["branding_available"])
        device.revoked_at = timezone.now()
        device.save(update_fields=["revoked_at"])
        self.assertFalse(self.c.get(url).json()["localized_hud_available"])
        self.assertFalse(self.c.get(url).json()["hud_palette_available"])

        self.assertFalse(self.c.get(url).json()["branding_available"])

    def test_shared_hud_cache_expires_and_withdraws_operator_profiles_independently(self):
        if not settings.REDIS_URL:
            self.skipTest("Requires the shared Redis cache.")
        from config.realtime import redis_client
        from .clips import HUD_PALETTE_FLAGS, LOCALIZED_HUD_FLAGS, _hud_availability, _record_hud_capability

        bucket = f"test-render-hud:{uuid4()}"
        redis = redis_client(settings.REDIS_URL)
        key = cache.make_key(bucket)
        self.addCleanup(redis.delete, key)
        owner = User.objects.get(username="owner")
        with mock.patch("matches.clips.OPERATOR_HUD_KEY", bucket):
            _record_hud_capability(None, LOCALIZED_HUD_FLAGS, agent="first")
            _record_hud_capability(None, LOCALIZED_HUD_FLAGS, agent="second")
            _record_hud_capability(None, HUD_PALETTE_FLAGS, agent="palette")
            _record_hud_capability(None, frozenset(), agent="first")
            self.assertIsNone(redis.zscore(key, "first"))
            required = (LOCALIZED_HUD_FLAGS, HUD_PALETTE_FLAGS, LOCALIZED_HUD_FLAGS | HUD_PALETTE_FLAGS)
            self.assertEqual(_hud_availability(owner, *required), (True, True, False))
            with mock.patch("matches.clips.time.time", return_value=redis.zscore(key, "palette") + 1):
                self.assertEqual(_hud_availability(owner, *required), (False, False, False))

    @override_settings(REDIS_URL=None)
    def test_uhd_admission_and_retry_require_current_operator_price_and_capability(self):
        from .clips import OPERATOR_UHD_KEY

        def claim(flag):
            return self.agent().post("/api/v1/render/claim", {"agent": "pc", "uhd_v1": flag},
                                     format="json", **AGENT).json()["job"]

        def queue(surcharge):
            return self.queue(options={"quality": "2160p", "uhd_surcharge": surcharge})

        def balance():
            return User.objects.get(username="owner").credits

        initial = balance()
        self.assertEqual(queue(7).json()["code"], "uhd_unavailable")
        with override_settings(RENDER_UHD_PLANS=("free",), RENDER_UHD_SURCHARGE="7"):
            self.assertIsNone(claim("true"))
            self.assertEqual(queue(7).json()["code"], "uhd_unavailable")
            self.assertIsNone(claim(True))
            self.assertEqual(queue(6).json()["code"], "uhd_price_changed")
            self.assertEqual(queue(True).json()["code"], "uhd_price_changed")
            self.assertFalse(Clip.objects.exists())
            self.assertEqual(balance(), initial)
            created = queue(7)
            self.assertEqual(created.status_code, 201, created.content)
            clip_id = created.json()["id"]
            self.assertEqual(created.json()["credit_cost"], 9)
            for flag in ("true", 1, False):
                self.assertIsNone(claim(flag))
            job = claim(True)
            self.assertEqual(job["id"], clip_id)
            self.assertEqual(job["max_output_bytes"], settings.CLIP_MAX_BYTES)
            cache.delete(OPERATOR_UHD_KEY)
            # An existing order remains readable without a new debit.
            self.assertEqual(queue(7).json()["id"], clip_id)
            with override_settings(RENDER_UHD_SURCHARGE="8"):
                self.assertEqual(queue(8).json()["id"], clip_id)
            Clip.objects.filter(pk=clip_id).update(status=Clip.Status.FAILED)
            self.assertEqual(queue(7).json()["code"], "uhd_unavailable")
            self.assertEqual(balance(), initial - 9)

    @override_settings(RENDER_UHD_PLANS=("free",), RENDER_UHD_SURCHARGE="7", REDIS_URL=None)
    def test_uhd_operator_withdrawal_keeps_other_capable_agents(self):
        def claim(agent, flag):
            return self.agent().post("/api/v1/render/claim", {"agent": agent, "uhd_v1": flag},
                                     format="json", **AGENT)

        url = "/api/v1/render/capabilities"
        initial = User.objects.get(username="owner").credits
        self.assertEqual(claim("first", True).status_code, 200)
        self.assertTrue(self.c.get(url).json()["uhd_available"])
        self.assertEqual(claim("first", False).status_code, 200)
        denied = self.queue(options={"quality": "2160p", "uhd_surcharge": 7})
        self.assertEqual(denied.json()["code"], "uhd_unavailable")
        self.assertEqual(User.objects.get(username="owner").credits, initial)
        self.assertFalse(Clip.objects.exists())

        claim("first", True)
        claim("second", True)
        claim("first", False)
        self.assertTrue(self.c.get(url).json()["uhd_available"])
        claim("second", False)
        self.assertFalse(self.c.get(url).json()["uhd_available"])

    def test_shared_uhd_cache_serializes_updates_and_limits_fleet_size(self):
        if not settings.REDIS_URL:
            self.skipTest("Requires the shared Redis cache.")
        from config.realtime import redis_client
        from .clips import _operator_uhd_available, _record_operator_uhd

        name = f"test-render-uhd:{uuid4()}"
        redis = redis_client(settings.REDIS_URL)
        key = cache.make_key(name)
        self.addCleanup(redis.delete, key)
        with mock.patch("matches.clips.OPERATOR_UHD_KEY", name), mock.patch("matches.clips.MAX_OPERATOR_UHD_AGENTS", 3):
            with ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(lambda index: _record_operator_uhd(f"test-{index}", True), range(12)))
            self.assertEqual(redis.zcard(key), 3)
            _record_operator_uhd("first", True)
            _record_operator_uhd("second", True)
            _record_operator_uhd("first", False)
            self.assertIsNone(redis.zscore(key, "first"))
            self.assertIsNotNone(redis.zscore(key, "second"))
            self.assertTrue(_operator_uhd_available())
            latest = redis.zrange(key, -1, -1, withscores=True)[0][1]
            with mock.patch("matches.clips.time.time", return_value=latest + 1):
                self.assertFalse(_operator_uhd_available())

    @override_settings(RENDER_UHD_PLANS=("free",), RENDER_UHD_SURCHARGE="0")
    def test_uhd_capabilities_are_private_device_scoped_and_revocable(self):
        owner = User.objects.get(username="owner")
        device = Device.objects.create(user=owner, name="desktop", access_hash=digest("uhd-access"),
                                       refresh_hash=digest("uhd-refresh"),
                                       access_expires=timezone.now() + timedelta(minutes=5))
        a = self.agent()
        a.credentials(HTTP_AUTHORIZATION="Device uhd-access")
        url = "/api/v1/render/capabilities"
        self.assertIn(APIClient().get(url).status_code, (401, 403))
        self.assertEqual(a.post("/api/v1/render/heartbeat", {"uhd_v1": True}, format="json").status_code, 200)
        self.assertEqual(self.c.get(url).json(),
                         {"uhd_available": True, "uhd_surcharge": 0, "localized_hud_available": False,
                          "hud_palette_available": False, "branding_available": False, "logo_mark_available": False})
        other = self.client_for("other")
        self.assertEqual(other.get(url).json(),
                         {"uhd_available": False, "uhd_surcharge": None, "localized_hud_available": False,
                          "hud_palette_available": False, "branding_available": False, "logo_mark_available": False})
        with override_settings(RENDER_UHD_PLANS=("pro",)):
            self.assertFalse(self.c.get(url).json()["uhd_available"])
        Device.objects.filter(pk=device.pk).update(revoked_at=timezone.now())
        self.assertFalse(self.c.get(url).json()["uhd_available"])

    def test_nonpositive_or_nonfinite_duration_is_unknown(self):
        agent = self.agent()
        for raw in ("-4", "0", "NaN", "inf", "-Infinity", "1e999", "bad", ""):
            with self.subTest(duration=raw):
                clip = Clip.objects.create(
                    match=self.match, requested_by=User.objects.get(username="owner"),
                    kind=Clip.Kind.MOMENT, round_number=1, start_tick=1, end_tick=30,
                    agent="pc1", operator_claim=True, status=Clip.Status.RENDERING,
                )
                response = agent.post(f"/api/v1/render/jobs/{clip.pk}/complete", {
                    "agent": "pc1", "duration_s": raw, "file": SimpleUploadedFile("clip.mp4", b"mp4"),
                }, **AGENT)
                self.assertEqual(response.status_code, 200, response.content)
                self.assertIsNone(response.json()["duration_s"])
                clip.refresh_from_db()
                self.assertIsNone(clip.duration_s)

    @override_settings(CLIP_MAX_BYTES=123456)
    def test_full_render_cycle(self):
        clip_id = self.queue().json()["id"]
        a = self.agent()
        job = a.post("/api/v1/render/claim", {"agent": "pc1"}, format="json", **AGENT).json()["job"]
        self.assertEqual(job["id"], clip_id)
        self.assertEqual(job["max_output_bytes"], 123456)
        self.assertIsNone(a.post("/api/v1/render/claim", {"agent": "pc1"}, format="json", **AGENT).json()["job"])

        demo = a.get(f"/api/v1/render/jobs/{clip_id}/demo", **AGENT)
        self.assertEqual(b"".join(demo.streaming_content)[:8], b"PBDEMS2\x00")

        wrong = a.post(f"/api/v1/render/jobs/{clip_id}/complete", {"agent": "pc2", "file": SimpleUploadedFile("c.mp4", b"x")}, **AGENT)
        self.assertEqual(wrong.status_code, 404)
        done = a.post(f"/api/v1/render/jobs/{clip_id}/complete",
                      {"agent": "pc1", "duration_s": "19.4", "file": SimpleUploadedFile("c.mp4", b"mp4-bytes")}, **AGENT)
        self.assertEqual(done.status_code, 200, done.content)

        listed = self.c.get(f"/api/v1/matches/{self.match.id}/clips").json()
        self.assertEqual(listed[0]["status"], "ready")
        self.assertTrue(listed[0]["url"].startswith("/media/clips/"))
        self.assertEqual(listed[0]["duration_s"], 19.4)

    def test_failures_retry_then_stop(self):
        clip_id = self.queue().json()["id"]
        a = self.agent()
        for expected in ["queued", "queued", "failed"]:
            a.post("/api/v1/render/claim", {"agent": "pc1"}, format="json", **AGENT)
            r = a.post(f"/api/v1/render/jobs/{clip_id}/fail", {"agent": "pc1", "error": "cs2 crashed"}, format="json", **AGENT)
            self.assertEqual(r.json()["status"], expected)
        self.assertEqual(self.queue().status_code, 201)  # a user can ask again after a final failure
        self.assertEqual(Clip.objects.get().status, "queued")

    def claim(self, a, name="pc1"):
        return a.post("/api/v1/render/claim", {"agent": name}, format="json", **AGENT).json()["job"]

    def job_post(self, a, clip_id, what, name="pc1"):
        return a.post(f"/api/v1/render/jobs/{clip_id}/{what}", {"agent": name}, format="json", **AGENT)

    def silent_for(self, minutes):
        Clip.objects.filter(status="rendering").update(claimed_at=timezone.now() - timedelta(minutes=minutes))

    def test_release_returns_the_job_without_spending_a_try(self):
        clip_id = self.queue().json()["id"]
        a = self.agent()
        self.claim(a)
        self.assertEqual(self.job_post(a, clip_id, "release", "other").status_code, 404)
        self.assertEqual(self.job_post(a, clip_id, "release").json()["status"], "queued")
        clip = Clip.objects.get()
        self.assertEqual((clip.status, clip.attempts, clip.claimed_at), ("queued", 0, None))
        self.assertEqual(self.job_post(a, clip_id, "release").status_code, 404)  # nothing left to give back
        self.assertEqual(self.claim(a)["id"], clip_id)

    def test_restarted_agent_gets_its_silent_job_back(self):
        clip_id = self.queue().json()["id"]
        a = self.agent()
        self.claim(a)
        self.assertIsNone(self.claim(a))  # just claimed: not taken back
        self.silent_for(5)
        self.assertIsNone(self.claim(a, "pc2"))  # another agent waits for the full timeout
        self.assertEqual(self.claim(a)["id"], clip_id)

    def test_alive_keeps_a_long_render(self):
        clip_id = self.queue().json()["id"]
        a = self.agent()
        self.claim(a)
        self.silent_for(14)
        self.assertEqual(self.job_post(a, clip_id, "alive", "pc2").status_code, 404)
        self.assertEqual(self.job_post(a, clip_id, "alive").status_code, 200)
        self.assertIsNone(self.claim(a, "pc2"))
        self.assertIsNone(self.claim(a))
        self.silent_for(16)
        self.assertEqual(self.claim(a, "pc2")["id"], clip_id)
        self.assertEqual(self.job_post(a, clip_id, "alive").status_code, 404)  # the old agent no longer holds it

    def test_operator_keepalive_refreshes_heartbeat_only_after_accepted_update(self):
        clip_id = self.queue().json()["id"]
        a = self.agent()
        with mock.patch("matches.clips.time") as clock:
            clock.time.return_value = 1000
            self.assertEqual(self.claim(a)["id"], clip_id)
            self.assertEqual(cache.get(RENDER_OPERATOR_LAST_SEEN_KEY), 1000)
            self.silent_for(14)
            claimed_at = Clip.objects.get(pk=clip_id).claimed_at
            clock.time.return_value = 1840
            self.assertEqual(a.post("/api/v1/render/claim", {}, HTTP_AUTHORIZATION="Agent wrong").status_code, 403)
            self.assertEqual(a.post(f"/api/v1/render/jobs/{clip_id}/alive", {}).status_code, 403)
            self.assertEqual(self.job_post(a, clip_id, "alive", "pc2").status_code, 404)
            for body in ({}, {"agent": ""}, {"agent": "   "}):
                with self.subTest(body=body):
                    r = a.post(f"/api/v1/render/jobs/{clip_id}/alive", body, format="json", **AGENT)
                    self.assertEqual(r.status_code, 400)
                    self.assertEqual(Clip.objects.get(pk=clip_id).claimed_at, claimed_at)
                    self.assertEqual(cache.get(RENDER_OPERATOR_LAST_SEEN_KEY), 1000)
            self.assertEqual(cache.get(RENDER_OPERATOR_LAST_SEEN_KEY), 1000)

            self.assertEqual(self.job_post(a, clip_id, "alive").status_code, 200)
            self.assertEqual(cache.get(RENDER_OPERATOR_LAST_SEEN_KEY), 1840)
            self.assertEqual(cache.get("render-agent-last-seen"), 1000)

            self.assertEqual(self.job_post(a, clip_id, "release").status_code, 200)
            clock.time.return_value = 1900
            self.assertEqual(self.job_post(a, clip_id, "alive").status_code, 404)
            self.assertEqual(cache.get(RENDER_OPERATOR_LAST_SEEN_KEY), 1840)

    def test_montage_queue_dedupe_and_segments(self):
        body = {"kind": "montage", "rounds": [self.h.round_number], "steamid": self.h.steamid}
        url = f"/api/v1/matches/{self.match.id}/clips"
        r = self.c.post(url, body, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.json()["rounds"], [self.h.round_number])
        self.assertEqual(self.c.post(url, body, format="json").json()["id"], r.json()["id"])
        # A moment clip of the same round can exist next to the montage.
        self.assertEqual(self.queue().status_code, 201)
        job = self.agent().post("/api/v1/render/claim", {"agent": "pc1"}, format="json", **AGENT).json()["job"]
        self.assertEqual(job["id"], r.json()["id"])
        self.assertEqual(len(job["segments"]), 1)
        self.assertLess(job["segments"][0][0], job["segments"][0][1])

    def test_montage_validation(self):
        url = f"/api/v1/matches/{self.match.id}/clips"
        for rounds in [[], "1", [99], list(range(1, 20))]:
            r = self.c.post(url, {"kind": "montage", "rounds": rounds, "steamid": self.h.steamid}, format="json")
            self.assertEqual(r.status_code, 400, rounds)


    def credits(self):
        return User.objects.get(username="owner").credits

    def test_options_set_the_price_and_are_charged(self):
        start = self.credits()
        r = self.queue(options={"quality": "1440p", "fps": 120, "slowmo": True, "priority": "fast"})
        self.assertEqual(r.status_code, 201, r.content)
        price = 2 + 3 + 4 + 1 + 3  # moment + 1440p + 120fps + slow-mo + fast queue
        self.assertEqual(r.json()["credit_cost"], price)
        self.assertEqual(self.credits(), start - price)
        # Asking again for the same options is free and returns the same clip.
        self.assertEqual(self.queue(options={"quality": "1440p", "fps": 120, "slowmo": True, "priority": "fast"}).json()["id"], r.json()["id"])
        self.assertEqual(self.credits(), start - price)
        # Different options are a different clip.
        other = self.queue(options={"quality": "720p"})
        self.assertNotEqual(other.json()["id"], r.json()["id"])

    def test_bad_options_and_no_credits(self):
        for bad in [{"quality": "8k"}, {"fps": 30}, {"format": "3:2"}, {"hud": "yes"}, {"bogus": 1}, "text"]:
            self.assertEqual(self.queue(options=bad).status_code, 400, bad)
        User.objects.filter(username="owner").update(credits=1)
        r = self.queue()
        self.assertEqual(r.status_code, 400)
        self.assertIn("credits", r.content.decode().lower())
        self.assertEqual(self.credits(), 1)
        self.assertFalse(Clip.objects.exists())

    def test_final_failure_refunds_once(self):
        start = self.credits()
        clip_id = self.queue().json()["id"]
        a = self.agent()
        for _ in range(3):
            a.post("/api/v1/render/claim", {"agent": "pc1"}, format="json", **AGENT)
            a.post(f"/api/v1/render/jobs/{clip_id}/fail", {"agent": "pc1", "error": "x"}, format="json", **AGENT)
        self.assertEqual(Clip.objects.get().status, "failed")
        self.assertEqual(self.credits(), start)  # charged 3, refunded 3
        self.assertTrue(Clip.objects.get().refunded)

    def test_fast_jobs_are_claimed_first_and_get_kill_ticks(self):
        slow = self.queue(options={"priority": "economy"}).json()["id"]
        fast = self.queue(options={"priority": "fast", "quality": "720p"}).json()["id"]
        job = self.agent().post("/api/v1/render/claim", {"agent": "pc1"}, format="json", **AGENT).json()["job"]
        self.assertEqual(job["id"], fast)
        self.assertEqual(job["options"]["quality"], "720p")
        self.assertTrue(job["kill_ticks"])  # a1's two kills in the fixture
        self.assertNotEqual(job["id"], slow)


class MergeTests(TestCase):
    def test_merge_sorts_and_joins(self):
        from .clips import _merge
        self.assertEqual(_merge([(500, 600), (100, 200), (180, 300)]), [[100, 300], [500, 600]])


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class StudioQueueTests(TestCase):
    setUp = ClipTests.setUp
    client_for = ClipTests.client_for
    upload = ClipTests.upload
    queue = ClipTests.queue

    def test_hype_defaults_and_refund_with_no_worker(self):
        from .tasks import expire_clip_queue

        before = User.objects.get(username="owner").credits
        result = self.queue(options={"template": "hype"}).json()
        self.assertEqual(result["options"]["format"], "9:16")
        self.assertTrue(result["options"]["beat"])
        self.assertEqual(self.queue(options={"template": "hype", "beat": True}).status_code, 200)
        self.assertEqual(expire_clip_queue(), 0)
        Clip.objects.update(created_at=timezone.now() - timedelta(hours=25))
        self.assertEqual(expire_clip_queue(), 1)
        self.assertEqual(expire_clip_queue(), 0)
        self.assertEqual(User.objects.get(username="owner").credits, before)
        self.assertTrue(Clip.objects.get().refunded)
        self.assertEqual(self.queue(options={"template": "hype"}).status_code, 201)
        self.assertEqual(expire_clip_queue(), 0)


@override_settings(MEDIA_ROOT=TMP_MEDIA)
class ConcurrentClipTests(TransactionTestCase):
    @skipUnlessDBFeature("has_select_for_update")
    def test_identical_submissions_debit_once(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from django.db import connections
        from .test_analytics import make_match, STEAM
        from .models import Round

        owner = User.objects.create_user(username="queue-test", steam_id=STEAM)
        match = make_match(owner, "1-queue.dem", (15, 10, 2))
        match.demo.file = "demos/queue.dem"
        match.demo.save()
        Round.objects.create(match=match, number=1, start_tick=100, end_tick=800)
        start = Barrier(2)

        def enqueue(_):
            try:
                client = APIClient()
                client.force_authenticate(owner)
                start.wait(timeout=10)
                response = client.post(f"/api/v1/matches/{match.pk}/clips", {
                    "kind": "round", "round_number": 1, "steamid": STEAM, "options": {"template": "hype"}
                }, format="json")
                return response.status_code
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(enqueue, range(2))), [200, 201])
        self.assertEqual(User.objects.get(pk=owner.pk).credits, owner.credits - Clip.objects.get().credit_cost)
