import tempfile
from datetime import timedelta
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from . import retention, tests
from .models import Clip, Demo, DemoUpload, Highlight, Match, Round
from .test_clips import AGENT, LOGO_MARK


@override_settings(RENDER_AGENT_TOKEN="test-agent-token", DEMO_RETENTION_DAYS=1)
class MultiMatchTests(TestCase):
    client_for = tests.DemoFlowTests.client_for
    upload = tests.DemoFlowTests.upload

    def setUp(self):
        self.enterContext(override_settings(CACHES={"default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": self.id()}}))
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.enterContext(override_settings(MEDIA_ROOT=folder.name))
        self.client = self.client_for("editor", "a1")
        self.agent = APIClient()
        self.files = [tests.DEMO_BYTES + end for end in (b"-first", b"-last")]
        with patch("matches.tasks.run_parser", side_effect=tests.fake_result):
            for data in self.files:
                self.assertEqual(self.upload(self.client, data).status_code, 201)
        self.a, self.b = Match.objects.order_by("id")
        self.b.tickrate = 128
        self.b.save()
        self.b.players.filter(steamid="a1").update(name="Different")
        self.url = f"/api/v1/matches/{self.a.pk}/clips"
        self.groups = [{"match_id": m.pk, "rounds": [1]} for m in (self.a, self.b)]
        self.body = {"kind": "montage", "steamid": "a1", "sources": self.groups,
                     "options": {"format": "4:3", "broadcast_hud": True}}
        self.initial = self.balance()

    def balance(self):
        return User.objects.get(username="editor").credits

    def request(self, **extra):
        return self.client.post(self.url, {**self.body, **extra}, format="json")

    def book(self):
        quote = self.request(preview=True)
        self.assertEqual(quote.status_code, 200, quote.content)
        booked = self.request(quote=quote.json()["quote"])
        self.assertEqual(booked.status_code, 201, booked.content)
        return booked.json()

    def claim(self, **extra):
        params = {"agent": "pc", "multi_match_v1": True, "studio_v1": True, "format_4_3": True, **extra}
        return self.agent.post("/api/v1/render/claim", params, format="json", **AGENT).json()["job"]

    def timeline_reads(self, queries):
        return sum(any(model._meta.db_table in q["sql"] for model in (Round, Highlight)) for q in queries)

    def test_single_match_batch_and_kills_only(self):
        for n in range(2, 13):
            base = n * 2000
            self.a.rounds.create(number=n, start_tick=base, end_tick=base + 1000)
            self.a.highlights.create(round_number=n, steamid="a1", start_tick=base + 100, end_tick=base + 200)
        for selection, reads in (({"rounds": list(range(1, 13))}, 2), ({"all_kills": True}, 1)):
            body = {"kind": "montage", "steamid": "a1", **selection}
            with CaptureQueriesContext(connection) as queries:
                result = self.client.post(self.url, body, format="json")
            self.assertEqual(result.status_code, 201, result.content)
            self.assertEqual(self.timeline_reads(queries), reads)
        invalid = {"kind": "moment", "round_number": 2**80, "steamid": "a1"}
        self.assertEqual(self.client.post(self.url, invalid, format="json").status_code, 400)

    def test_round_queries_stay_constant_for_two_and_twelve_rounds(self):
        for match in (self.a, self.b):
            for number in range(2, 8):
                base = number * 2000
                match.rounds.create(number=number, start_tick=base, end_tick=base + 1000)
                for player, start, end in (("a1", 480, 510), ("a1", 960, 1000), ("b1", 10, 50)):
                    match.highlights.create(round_number=number, steamid=player,
                                            start_tick=base + start, end_tick=base + end)
        # An unselected later round changes the allowed end padding only in the first match.
        self.a.rounds.create(number=9, start_tick=18000, end_tick=19000)

        def measured_request(**params):
            with CaptureQueriesContext(connection) as queries:
                response = self.request(**params)
            self.assertIn(response.status_code, (200, 201), response.content)
            return response.json(), self.timeline_reads(queries)

        small, small_reads = measured_request(preview=True)
        for group in self.groups:
            group["rounds"] = list(range(2, 8))
        large, large_reads = measured_request(preview=True)
        booked, booking_reads = measured_request(quote=large["quote"])
        self.assertEqual([small_reads, large_reads, booking_reads], [2, 2, 2])
        self.assertEqual(small["credit_cost"], large["credit_cost"])
        self.assertEqual(self.balance(), self.initial - large["credit_cost"])
        sources = Clip.objects.get(pk=booked["id"]).sources
        for source, rate in zip(sources, (64, 128), strict=True):
            expected = [[n * 2000 + 480 - 3 * rate,
                         n * 2000 + 1000 + (1 if n == 7 and rate == 128 else 2) * rate]
                        for n in range(2, 8)]
            self.assertEqual(source["segments"], expected)
        self.b.highlights.filter(steamid="a1", round_number=7).delete()
        self.assertIn("round_number", self.request(preview=True).json())
        self.assertEqual(self.balance(), self.initial - large["credit_cost"])

    @override_settings(RENDER_UHD_PLANS=("free",), RENDER_UHD_SURCHARGE="10", REDIS_URL=None)
    def test_uhd_montage_price_bound_to_quote_and_works_only_on_capable_agents(self):
        self.body["options"].update(quality="2160p", uhd_surcharge=10)
        self.assertEqual(self.request(preview=True).json()["code"], "uhd_unavailable")
        self.assertIsNone(self.claim(uhd_v1=True))
        quote = self.request(preview=True).json()
        self.assertEqual(quote["credit_cost"], 14)
        self.assertEqual(self.balance(), self.initial)
        with override_settings(RENDER_UHD_SURCHARGE="12"):
            self.assertEqual(self.request(quote=quote["quote"]).json()["code"], "uhd_price_changed")
            self.body["options"]["uhd_surcharge"] = 12
            self.assertEqual(self.request(quote=quote["quote"]).json()["code"], "quote_required")
            self.assertFalse(Clip.objects.exists())
            self.assertEqual(self.balance(), self.initial)
            booked = self.book()
            self.assertEqual(booked["credit_cost"], 16)
            self.assertEqual(self.balance(), self.initial - 16)
        self.assertIsNone(self.claim(uhd_v1="true"))
        self.assertIsNone(self.claim(uhd_v1=True, multi_match_v1=False))
        self.assertEqual(self.claim(uhd_v1=True)["id"], booked["id"])

    @override_settings(REDIS_URL=None)
    def test_logo_mark_is_signed_and_requires_one_capable_agent(self):
        self.body["options"].update(logo_mark=LOGO_MARK, hud_palette="mint")
        self.assertIsNone(self.claim(branding_v1=True, logo_mark_v1=True))
        self.assertIsNone(self.claim(agent="palette", hud_palette_v1=True))
        self.assertIsNone(self.claim(agent="no-multi", branding_v1=True, logo_mark_v1=True,
                                     hud_palette_v1=True, multi_match_v1=False))
        self.assertEqual(self.request(preview=True).json()["code"], "logo_mark_unavailable")
        flags = {"branding_v1": True, "logo_mark_v1": True, "hud_palette_v1": True}
        self.assertIsNone(self.claim(**flags))
        quote = self.request(preview=True).json()["quote"]
        self.body["options"]["logo_mark"] = "FF00FF" + LOGO_MARK[6:]
        self.assertEqual(self.request(quote=quote).json()["code"], "quote_required")
        self.assertEqual(self.balance(), self.initial)
        self.assertFalse(Clip.objects.exists())
        self.body["options"]["logo_mark"] = LOGO_MARK
        booked = self.request(quote=quote)
        self.assertEqual(booked.status_code, 201, booked.content)
        self.assertIsNone(self.claim(branding_v1=True, hud_palette_v1=True))
        assigned = self.claim(**flags)
        self.assertEqual(assigned["id"], booked.json()["id"])
        self.assertEqual(assigned["options"]["logo_mark"], LOGO_MARK)

    @override_settings(REDIS_URL=None)
    def test_branding_is_bound_to_quote_and_one_agent_must_support_every_option(self):
        original = self.request(preview=True).json()
        self.body["options"].update(intro_text="Opening", outro_text="Closing", hud_palette="mint")
        self.assertIsNone(self.claim(branding_v1=True))
        self.assertIsNone(self.claim(agent="palette", hud_palette_v1=True))
        self.assertIsNone(self.claim(agent="no-43", branding_v1=True, hud_palette_v1=True, format_4_3=False))
        self.assertEqual(self.request(preview=True).json()["code"], "branding_unavailable")
        self.assertIsNone(self.claim(branding_v1=True, hud_palette_v1=True))
        quote = self.request(preview=True).json()
        self.assertEqual(quote["credit_cost"], original["credit_cost"])
        self.body["options"]["outro_text"] = "Replay"
        self.assertEqual(self.request(quote=quote["quote"]).json()["code"], "quote_required")
        self.body["options"]["outro_text"] = "Closing"
        self.assertIsNone(self.claim(branding_v1=False, hud_palette_v1=True))
        self.assertEqual(self.request(quote=quote["quote"]).json()["code"], "branding_unavailable")
        self.assertEqual(self.balance(), self.initial)
        self.assertFalse(Clip.objects.exists())
        self.assertIsNone(self.claim(branding_v1=True, hud_palette_v1=True))
        booked = self.request(quote=quote["quote"])
        self.assertEqual(booked.status_code, 201, booked.content)
        self.assertIsNone(self.claim(hud_palette_v1=True))
        claimed = self.claim(branding_v1=True, hud_palette_v1=True)
        self.assertEqual([claimed["options"][k] for k in ("intro_text", "outro_text")], ["Opening", "Closing"])
        self.assertEqual(self.balance(), self.initial - quote["credit_cost"])

    def test_quote_then_one_charge_and_one_export(self):
        quote = self.request(preview=True).json()
        self.assertFalse(Clip.objects.exists())
        self.assertEqual(self.balance(), self.initial)
        self.assertEqual(self.request().status_code, 400)
        self.assertEqual(self.request(quote=quote["quote"], options={"fps": 120}).status_code, 400)
        with patch("matches.montage.QUOTE_TTL", -1):
            self.assertEqual(self.request(quote=quote["quote"]).status_code, 400)
        booked = self.book()
        self.assertEqual(booked["sources"], self.groups)
        self.assertEqual(booked["rounds"], [])
        self.assertEqual(booked["credit_cost"], quote["credit_cost"])
        self.assertEqual(self.request(preview=True).json()["credit_cost"], 0)

        self.assertEqual(self.request(quote=quote["quote"]).json()["id"], booked["id"])
        self.assertEqual(self.balance(), self.initial - quote["credit_cost"])
        self.assertIsNone(self.claim(multi_match_v1=False))
        self.assertIsNone(self.claim(format_4_3=False))
        self.assertIsNone(self.claim(studio_v1=False))
        job = self.claim()
        self.assertEqual(job["options"]["format"], "4:3")
        parts = job["sources"]
        self.assertEqual([s["tickrate"] for s in parts], [64, 128])
        self.assertEqual(parts[1]["player_name"], "Different")
        self.assertTrue(all(s["hud_timeline"] and s["kill_ticks"] for s in parts))
        seconds = sum((b-a)/s["tickrate"] for s in parts for a,b in s["segments"])
        self.assertEqual(quote["duration_s"], round(seconds, 2))
        url = f"/api/v1/render/jobs/{job['id']}"
        for i, data in enumerate(self.files):
            resp = self.agent.get(f"{url}/demo?source={i}", **AGENT)
            self.assertEqual(b"".join(resp.streaming_content), data)
        for tail in ("", "?source=-1", "?source=2", "?source=xyz"):
            self.assertEqual(self.agent.get(url + "/demo" + tail, **AGENT).status_code, 404)
        done = self.agent.post(url + "/complete", {"agent": "pc", "file": SimpleUploadedFile("c.mp4", b"test")}, **AGENT)
        self.assertEqual(done.status_code, 200, done.content)
        self.assertEqual(Clip.objects.get().status, "ready")

    @override_settings(REDIS_URL=None)
    def test_localized_hud_quote_requires_same_capable_agent_when_paid(self):
        self.body["options"]["hud_lang"] = "fr"
        self.assertEqual(self.request(preview=True).json()["code"], "hud_lang_unavailable")
        self.claim(hud_i18n_v1=True, format_4_3=False)
        self.claim(agent="legacy", hud_i18n_v1=False)
        self.assertEqual(self.request(preview=True).json()["code"], "hud_lang_unavailable")
        self.claim(hud_i18n_v1=True)
        quote = self.request(preview=True).json()
        self.body["options"]["hud_lang"] = "pt"
        self.assertEqual(self.request(quote=quote["quote"]).json()["code"], "quote_required")
        self.body["options"]["hud_lang"] = "fr"
        self.claim(hud_i18n_v1=True, multi_match_v1=False)
        self.assertEqual(self.request(quote=quote["quote"]).json()["code"], "hud_lang_unavailable")
        self.assertFalse(Clip.objects.exists())
        self.assertEqual(self.balance(), self.initial)
        self.claim(hud_i18n_v1=True)
        booking = self.request(quote=quote["quote"])
        self.assertEqual(booking.status_code, 201, booking.content)
        self.assertIsNone(self.claim(hud_i18n_v1=False))
        self.assertEqual(self.claim(hud_i18n_v1=True)["options"]["hud_lang"], "fr")

    @override_settings(REDIS_URL=None)
    def test_hud_palette_quote_binds_color_and_requires_one_fully_capable_agent(self):
        default = self.request(preview=True).json()
        self.body["options"]["hud_palette"] = "default"
        self.assertEqual(self.request(preview=True).json()["credit_cost"], default["credit_cost"])
        self.body["options"].update(hud_palette="mint", hud_lang="fr")
        self.claim(hud_palette_v1=True)
        self.claim(agent="language", hud_i18n_v1=True)
        self.claim(agent="no-4-3", format_4_3=False, hud_palette_v1=True, hud_i18n_v1=True)
        self.assertEqual(self.request(preview=True).json()["code"], "hud_palette_unavailable")
        self.claim(hud_palette_v1=True, hud_i18n_v1=True)
        quote = self.request(preview=True).json()
        self.assertEqual(quote["credit_cost"], default["credit_cost"])
        self.body["options"]["hud_palette"] = "sunset"
        self.assertEqual(self.request(quote=quote["quote"]).json()["code"], "quote_required")
        self.body["options"]["hud_palette"] = "mint"
        self.claim(hud_palette_v1=True, hud_i18n_v1=True, multi_match_v1=False)
        self.assertEqual(self.request(quote=quote["quote"]).json()["code"], "hud_palette_unavailable")
        self.assertFalse(Clip.objects.exists())
        self.assertEqual(self.balance(), self.initial)
        self.claim(hud_palette_v1=True, hud_i18n_v1=True)
        booking = self.request(quote=quote["quote"])
        self.assertEqual(booking.status_code, 201, booking.content)
        self.assertIsNone(self.claim(hud_i18n_v1=True))
        self.assertEqual(self.claim(hud_palette_v1=True, hud_i18n_v1=True)["options"]["hud_palette"], "mint")
        self.assertEqual(self.balance(), self.initial - quote["credit_cost"])

    def test_square_multi_match_quote_and_claim_capabilities(self):
        baseline = self.request(preview=True).json()
        self.body["options"] = {"template": "square", "format": "4:3", "broadcast_hud": True}
        preview = self.request(preview=True)
        self.assertEqual(preview.status_code, 200)
        quote = preview.json()
        self.assertEqual(quote["duration_s"], baseline["duration_s"])
        self.assertEqual(quote["credit_cost"], baseline["credit_cost"])
        self.assertEqual(self.balance(), self.initial)
        self.assertFalse(Clip.objects.exists())
        self.assertEqual(self.request(quote=baseline["quote"]).status_code, 400)

        # The preview and confirmation sign the normalized options, so equivalent inputs agree.
        self.body["options"]["format"] = "1:1"
        booked = self.request(quote=quote["quote"])
        self.assertEqual(booked.status_code, 201, booked.content)
        self.assertEqual(booked.json()["options"]["format"], "1:1")
        self.body["options"]["format"] = "9:16"
        self.assertEqual(self.request(quote=quote["quote"]).json()["id"], booked.json()["id"])
        self.assertEqual(self.request(preview=True).json()["credit_cost"], 0)
        self.assertEqual(self.balance(), self.initial - quote["credit_cost"])
        self.assertIsNone(self.claim())
        self.assertIsNone(self.claim(square_v1="true"))
        self.assertIsNone(self.claim(square_v1=True, multi_match_v1=False))
        self.assertIsNone(self.claim(square_v1=True, studio_v1=False))
        job = self.claim(square_v1=True, format_4_3=False)
        self.assertEqual(job["id"], booked.json()["id"])
        self.assertEqual(job["options"]["format"], "1:1")
        self.assertEqual(job["options"]["template"], "square")
        self.assertEqual(len(job["sources"]), 2)

    def test_stretched_replays_quote_and_agent_capabilities(self):
        plain = self.request(preview=True).json()
        self.body["options"].update(format="4:3-stretched", victim_pov=True)
        enhanced = self.request(preview=True).json()
        self.assertGreater(enhanced["duration_s"], plain["duration_s"])
        self.assertEqual(enhanced["credit_cost"], plain["credit_cost"] + 2)
        self.assertEqual(self.request(quote=plain["quote"]).status_code, 400)
        self.assertEqual(self.request(preview=True, weapon="awp").status_code, 400)
        self.book()
        self.assertEqual(self.balance(), self.initial - enhanced["credit_cost"])
        self.assertIsNone(self.claim(stretched_v1=True))
        self.assertIsNone(self.claim(victim_pov_v1=True))
        job = self.claim(stretched_v1=True, victim_pov_v1=True)
        self.assertEqual(job["options"]["format"], "4:3-stretched")
        for source in job["sources"]:
            self.assertTrue(source["hud_timeline"])
            self.assertEqual([v["tick"] for v in source["victim_views"]], [200, 300])

    def test_filtered_replays_are_private_and_skip_nearby_kills(self):
        from .analytics import _video
        other = self.client_for("other")
        self.assertEqual(self.upload(other, self.files[0]).status_code, 200)
        self.a.kills[0]["weapon"] = "awp"
        self.a.kills[1]["weapon"] = "ak47"
        self.a.save()
        data = {"kind": "moment", "steamid": "a1", "round_number": 1,
                "weapon": "awp", "options": {"victim_pov": True}}
        for client in (self.client, other):
            result = client.post(self.url, data, format="json")
            self.assertEqual(result.status_code, 201, result.content)
        self.assertEqual(Clip.objects.values("requested_by").distinct().count(), 2)
        job = self.claim(victim_pov_v1=True)
        self.assertEqual(job["kill_ticks"], [200])
        self.assertEqual([v["tick"] for v in job["victim_views"]], [200])
        clip = Clip.objects.get(pk=job["id"])
        clip.file, clip.status = "private/test.mp4", "ready"
        self.assertIn("?ticket=", _video(clip)["url"])

    def test_empty_replays_never_quote_or_charge(self):
        Match.objects.update(kills=[])
        self.body["options"]["victim_pov"] = True
        for result in (self.request(preview=True), self.request(),
                       self.client.post(self.url, {"kind": "round", "steamid": "a1",
                           "round_number": 1, "options": {"victim_pov": True}}, format="json")):
            self.assertEqual(result.status_code, 400)
            self.assertIn("options", result.json())
        self.assertFalse(Clip.objects.exists())
        self.assertEqual(self.balance(), self.initial)

    def test_legacy_stretched_export_remains_reusable(self):
        from importlib import import_module
        from django.apps import apps
        from django.db import connection
        from . import pricing
        migration = import_module("matches.migrations.0016_legacy_stretched")
        data = {"kind": "moment", "steamid": "a1", "round_number": 1, "options": {"format": "4:3"}}
        self.assertEqual(self.client.post(self.url, data, format="json").status_code, 201)
        clip = Clip.objects.get()
        original = clip.options_key
        clip.options = {k: v for k, v in clip.options.items()
                        if k not in ("template", "beat", "shake", "freeze", "broadcast_hud")}
        clip.save()
        self.book()
        editor = connection.schema_editor()
        ambiguous = Clip.objects.get(pk=clip.pk)
        ambiguous.pk = None
        ambiguous.options.pop("victim_pov")
        ambiguous.save()
        migration.relabel(apps, editor)
        ambiguous.refresh_from_db()
        self.assertEqual(ambiguous.options["format"], "4:3")
        self.assertEqual(ambiguous.options_key, original)
        clip.refresh_from_db()
        self.assertEqual(clip.options_key, pricing.key(pricing.normalize({"format": "4:3-stretched"})))
        self.assertEqual(Clip.objects.get(kind="montage").options["format"], "4:3")
        data["options"]["format"] = "4:3-stretched"
        before = self.balance()
        self.assertEqual(self.client.post(self.url, data, format="json").json()["id"], clip.id)
        self.assertEqual(self.balance(), before)
        migration.restore(apps, editor)
        clip.refresh_from_db()
        self.assertEqual(clip.options_key, original)

    def test_invalid_sources_never_debit(self):
        a, b = self.groups
        for groups in ([a], [b,a], [a,a], [a,{**b,"rounds":[True]}], [a,{**b,"rounds":[1,1]}],
                       [a,{**b,"rounds":[80]}], [a,{**b,"rounds":list(range(1,13))}]):
            self.assertEqual(self.request(sources=groups, preview=True).status_code, 400)
        self.assertEqual(self.request(steamid="b1", preview=True).status_code, 400)
        self.assertEqual(self.request(rounds=[1], preview=True).status_code, 400)
        Demo.objects.filter(pk=self.b.demo_id).update(file=None)
        self.assertEqual(self.request(preview=True).status_code, 400)
        DemoUpload.objects.filter(demo=self.b.demo).delete()
        self.assertEqual(self.request(preview=True).status_code, 404)
        self.assertFalse(Clip.objects.exists())
        self.assertEqual(self.balance(), self.initial)

    def test_secondary_retention_and_revocation(self):
        self.book()
        old = timezone.now() - timedelta(days=10)
        Demo.objects.update(raw_retention_until=old, retention_warned_at=old)
        self.assertEqual(retention.run(apply=True)["expired"], 0)
        DemoUpload.objects.filter(demo=self.b.demo).delete()
        self.assertIsNone(self.claim())
        self.assertEqual(Clip.objects.get().status, "failed")
        self.assertIsNone(self.claim())
        self.assertEqual(self.balance(), self.initial)

    def test_revocation_after_claim_denies_both_read_and_completion(self):
        self.book()
        url = f"/api/v1/render/jobs/{self.claim()['id']}"
        User.objects.filter(username="editor").update(steam_id=None)
        self.assertEqual(self.agent.get(url + "/demo?source=1", **AGENT).status_code, 404)
        result = self.agent.post(url + "/complete", {"agent": "pc", "file": SimpleUploadedFile("c.mp4", b"x")}, **AGENT)
        self.assertEqual(result.status_code, 410)
        self.assertEqual(self.balance(), self.initial)
        self.assertFalse(Clip.objects.get().file)
