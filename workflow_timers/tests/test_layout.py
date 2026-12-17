"""Run the layout model tests without starting Home Assistant."""
import importlib.util
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

ROOT = Path(__file__).resolve().parents[1] / "custom_components/scheduler"


def load_model():
    import types
    package = types.ModuleType("workflow_test_models")
    package.__path__ = [str(ROOT)]
    sys.modules[package.__name__] = package
    spec = importlib.util.spec_from_file_location("workflow_test_models.workflow_layout", ROOT / "workflow_layout.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


model = load_model()


class LayoutTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.tags = {"a": [model.MANAGED_TAG, "workflow-group:Pond", "workflow-skip:2030-01-01", "other"],
                     "b": [model.MANAGED_TAG], "external": ["workflow-group:House"]}
        self.store = SimpleNamespace(workflow_layout=[], schedules=dict.fromkeys(self.tags), async_save=AsyncMock())
        def put(sid, tags):
            self.tags[sid] = list(tags)
            self.store.tags = {tag: SimpleNamespace(schedules=[key for key, values in self.tags.items() if tag in values])
                               for values in self.tags.values() for tag in values}
        put("b", self.tags["b"])
        self.coordinator = SimpleNamespace(store=self.store, async_get_tags_for_schedule=lambda sid: list(self.tags[sid]),
                                           async_assign_tags_to_schedule=put)
        self.before = model.current_layout(self.store)
        self.after = [{"name": "House", "ids": ["b", "a"]}, {"name": "Pond", "ids": []}]

    async def test_migration_and_order(self):
        self.assertEqual(self.before, [{"name": "Pond", "ids": ["a"]}, {"name": "", "ids": ["b"]}])
        self.assertTrue(model.valid_layout(self.before, self.after))
        await model.save_layout(self.coordinator, self.before, self.after)
        self.assertEqual(model.current_layout(self.store), self.after)
        self.assertIn("workflow-skip:2030-01-01", self.tags["a"])
        self.assertIn("other", self.tags["a"])
        self.assertEqual(self.tags["external"], ["workflow-group:House"])
        self.store.async_save.assert_awaited_once()

    async def test_validation(self):
        for ids in [[], ["a", "a"], ["b", "external"]]:
            self.assertFalse(model.valid_layout(self.before, [{"name": "X", "ids": ids}]))
        for name in ["House", "x" * 61, "a\nb", "  "]:
            self.assertFalse(model.valid_layout(self.before, [self.after[0], {"name": name, "ids": []}]))

    async def test_failed_save_restores_tags_and_order(self):
        self.store.async_save.side_effect = OSError("test")
        with self.assertRaises(OSError):
            await model.save_layout(self.coordinator, self.before, self.after)
        self.assertEqual(model.current_layout(self.store), self.before)
        self.assertEqual(self.store.workflow_layout, [])
