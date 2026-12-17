"""First-run and upgrade behavior for the persisted setup guide."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import studio
import webui


class SetupGuide(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        storage = patch.object(studio, "ROOT", Path(temp.name))
        storage.start()
        self.addCleanup(storage.stop)
        self.core = SimpleNamespace(targets=lambda: [])

    def test_first_language_starts_at_zero_and_each_step_survives_reload(self):
        self.assertIsNone(studio.config()["language"])
        self.assertNotIn("guideStep", studio.config())
        webui.handle(self.core, {"action": "language", "language": "cs"})
        self.assertEqual(webui.state(self.core)["guideStep"], 0)
        for step in (1, 2, 3, 4, 3, 0):
            with self.subTest(step=step):
                webui.handle(self.core, {"action": "guideStep", "step": step})
                self.assertEqual(studio.read("settings", {})["guideStep"], step)
                self.assertEqual(webui.state(self.core)["guideStep"], step)

    def test_language_is_shared_across_sessions_and_keeps_guide_position(self):
        second = SimpleNamespace(targets=lambda: [])
        self.assertIsNone(studio.config()["language"])
        webui.handle(self.core, {"action": "language", "language": "cs"})
        webui.handle(self.core, {"action": "guideStep", "step": 2})
        self.assertEqual(webui.state(second)["language"], "cs")
        webui.handle(second, {"action": "language", "language": "en"})
        for session in (self.core, second):
            state = webui.state(session)
            self.assertEqual(state["language"], "en")
            self.assertEqual(state["guideStep"], 2)

    def test_guide_requires_a_valid_language(self):
        for bad in (None, "", "de", 1, []):
            with self.subTest(language=bad), self.assertRaisesRegex(ValueError, "^invalid$"):
                studio.change("language", {"language": bad})
        for step in (0, 4, None):
            with self.subTest(step=step), self.assertRaisesRegex(ValueError, "^invalid$"):
                studio.change("guideStep", {"step": step})
        self.assertIsNone(studio.read("settings", None))

    def test_invalid_steps_preserve_the_last_saved_page(self):
        studio.change("language", {"language": "en"})
        studio.change("guideStep", {"step": 2})
        before = studio.config()
        for data in [{}] + [{"step": value} for value in (-1, 5, True, False, 2.0, "2", [], {})]:
            with self.subTest(data=data):
                with self.assertRaisesRegex(ValueError, "^invalid$"):
                    studio.change("guideStep", data)
                self.assertEqual(studio.config(), before)

    def test_language_change_does_not_restart_or_reopen_the_guide(self):
        studio.change("language", {"language": "en"})
        self.assertEqual(studio.config()["guideStep"], 0)
        studio.change("guideStep", {"step": 4})
        studio.change("language", {"language": "cs"})
        self.assertEqual(studio.config()["guideStep"], 4)
        studio.change("guideStep", {"step": None})
        studio.change("language", {"language": "en"})
        self.assertIsNone(webui.state(self.core)["guideStep"])
        studio.change("guideStep", {"step": 0})
        self.assertEqual(studio.config()["guideStep"], 0)

    def test_legacy_installation_stays_quiet_until_explicitly_opened(self):
        legacy = studio.config()
        legacy["language"] = "cs"
        legacy["guards"]["retry"].update(enabled=True, minutes=9)
        legacy["scripts"]["example"] = {"name": "Example", "enabled": False}
        studio.write("settings", legacy)
        self.assertNotIn("guideStep", webui.state(self.core))
        studio.change("language", {"language": "en"})
        self.assertEqual(studio.config(), dict(legacy, language="en"))
        studio.change("guideStep", {"step": 0})
        self.assertEqual(studio.config(), dict(legacy, language="en", guideStep=0))
