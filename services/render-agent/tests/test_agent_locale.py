import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from string import Formatter
from unittest.mock import Mock, patch

import agent
import agent_locale as language


class AgentLanguageTests(unittest.TestCase):
    def test_language_precedence_and_fallback(self):
        with patch.dict(os.environ, {"DEMOLENS_LANG": "pt_BR.UTF-8"}), patch.object(language, "system_language", return_value="ru-RU"):
            self.assertEqual(language.select_language("uz-Latn-UZ"), "uz")
            self.assertEqual(language.select_language(None), "pt")
            del os.environ["DEMOLENS_LANG"]
            self.assertEqual(language.select_language(None), "ru")
            for unsupported in ("ja", "fr--CA", "not a tag"):
                self.assertEqual(language.select_language(unsupported), "en")

    def test_all_console_messages_keep_placeholders(self):
        def fields(text):
            return sorted(name for _, name, _, _ in Formatter().parse(text) if name is not None)

        for key, translations in language._TEXT.items():
            self.assertEqual(len(translations), len(language.LANGUAGES), key)
            for text in translations:
                self.assertTrue(text.strip(), key)
                self.assertEqual(fields(text), fields(translations[0]), key)
        for code in language.LANGUAGES:
            parser, lang = agent.console_parser(["--lang", code, "--help"])
            self.assertEqual(code, lang)
            self.assertIn(language.message(code, "description"), parser.format_help())

    def test_status_is_localized_and_machine_outputs_unchanged(self):
        # Exercise the console in a fresh process without reading the user's auto-start settings.
        script = "import agent; agent.autostart.installed = lambda: False; agent.main()"
        with tempfile.TemporaryDirectory() as work:
            def run(*args):
                return subprocess.check_output(
                    [sys.executable, "-c", script, "--lang", "ru", *args],
                    cwd=Path(agent.__file__).resolve().parent,
                    env={**os.environ, "RENDER_WORK_DIR": work, "PYTHONIOENCODING": "utf-8"}, encoding="utf-8",
                ).strip()
            self.assertEqual(run("--version"), agent.VERSION)
            self.assertEqual(run("--status").splitlines()[0], "версия " + agent.VERSION)
            self.assertIsInstance(json.loads(run("--stats")), dict)

    def test_background_process_never_requests_or_logs_a_link_code(self):
        with patch.object(agent, "WINDOWLESS", True), patch.object(agent, "_post") as post, patch.object(agent, "log") as log:
            api = agent.Api("https://example.invalid", "test", "local", lang="uz")
            with self.assertRaises(SystemExit):
                api._link_device()
            post.assert_not_called()
            log.assert_called_once_with(language.message("uz", "link_console"))

    def test_heartbeat_matches_claim_and_missing_fonts_disable_translation(self):
        api = agent.Api("https://example.invalid", "test", "local")
        api.token = ""
        api.post_json = Mock(return_value={"job": None})
        with patch("agent.find_spec", return_value=object()), patch("studio.supports_localized_hud", return_value=False):
            api.heartbeat("idle")
            api.claim()
        heartbeat, claim = (call.args[1] for call in api.post_json.call_args_list)
        self.assertTrue(claim["studio_v1"])
        self.assertTrue(claim["hud_palette_v1"])
        self.assertFalse(claim["hud_i18n_v1"])
        for key, value in claim.items():
            if key != "agent":
                self.assertEqual(heartbeat[key], value)
