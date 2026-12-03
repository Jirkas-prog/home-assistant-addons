"""Verify that the deny-by-default build context includes each runtime file."""
from pathlib import Path
import shlex
import unittest


class BuildContextTests(unittest.TestCase):
    def test_every_copy_source_is_present_in_the_build_context(self):
        root = Path(__file__).resolve().parent
        rules = (root / ".dockerignore").read_text().splitlines()
        self.assertEqual(rules[0], "*")
        allowed = {rule.removeprefix("!") for rule in rules if rule.startswith("!")}
        sources = []
        for line in (root / "Dockerfile").read_text().splitlines():
            fields = shlex.split(line)
            if fields and fields[0].upper() == "COPY":
                sources.extend(fields[1:-1])
        self.assertTrue(sources)
        for source in sources:
            with self.subTest(source=source):
                self.assertIn(source, allowed)
                self.assertTrue((root / source).is_file())
