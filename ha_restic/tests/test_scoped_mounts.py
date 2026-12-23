"""Use only synthetic data. A probe of a dormant autofs path initiates a mount."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import storage


class ScopedMountTests(unittest.TestCase):
    def test_skip_unrelated_triggers_but_still_probe_the_expected_disk(self):
        target = Path("/share/LocalDisk")
        unrelated = Path("/media/Other")
        with patch("storage._mount_types", return_value={target: {"autofs"}, unrelated: {"autofs"}}), \
                patch("storage.Path.is_symlink", return_value=False), \
                patch("storage.shutil.disk_usage", side_effect=OSError("probe")) as usage:
            self.assertEqual(storage.list_mounts(only={str(target)}), {})
            usage.assert_called_once_with(target)
            usage.reset_mock()
            self.assertEqual(storage.list_mounts(), {})
            usage.assert_not_called()
            self.assertEqual(storage.list_mounts(rescan=True), {})
            self.assertCountEqual([c.args[0] for c in usage.call_args_list], [target, unrelated])
