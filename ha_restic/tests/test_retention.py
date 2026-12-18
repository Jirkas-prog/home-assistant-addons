import unittest
import sys
from pathlib import Path
from datetime import datetime, timedelta, timezone
from unittest.mock import Mock, call

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from retention import Generation, make_room, normal_removals


START = datetime(2025, 1, 6, 12, tzinfo=timezone.utc)  # Monday


def generation(day):
    return Generation(str(day), START + timedelta(days=day))


class NormalRetentionTests(unittest.TestCase):
    def test_empty_and_single_pair(self):
        self.assertEqual(normal_removals([]), [])
        self.assertEqual(normal_removals([generation(0)]), [])

    def test_seven_days_and_four_overlapping_weeks(self):
        pairs = [generation(i) for i in range(35)]
        shuffled = pairs[1::2] + pairs[::2]
        original = shuffled.copy()
        keep = {13, 20, 27, *range(28, 35)}
        expected = [pair for i, pair in enumerate(pairs) if i not in keep]
        self.assertEqual(normal_removals(shuffled), expected)
        self.assertEqual(shuffled, original)

    def test_gaps_count_only_days_and_weeks_with_backups(self):
        # Two months apart, each of the latest seven pairs still wins its day.
        pairs = [generation(60 * i) for i in range(9)]
        self.assertEqual(normal_removals(pairs), pairs[:2])

    def test_week_spanning_new_year_counts_once(self):
        sunday = datetime(2024, 12, 29, 12, tzinfo=timezone.utc)
        days = [0, 1, 7, *range(14, 22)]
        pairs = [Generation(str(d), sunday + timedelta(days=d)) for d in days]
        # Jan 5 wins over Dec 30. Jan 12 is the newest backup in ISO week 2.
        self.assertEqual([p.id for p in normal_removals(pairs)], ["1"])

    def test_local_midnight_and_repeated_clock_hour(self):
        before = Generation("before", datetime.fromisoformat("2025-10-25T23:58+02:00"))
        after = Generation("after", datetime.fromisoformat("2025-10-26T00:01+02:00"))
        first = Generation("first", datetime.fromisoformat("2025-10-26T02:55+02:00"))
        second = Generation("second", datetime.fromisoformat("2025-10-26T02:05+01:00"))
        self.assertEqual(normal_removals([after, before]), [])
        self.assertEqual(normal_removals([second, first]), [first])

    def test_identical_timestamps_still_keep_one_pair(self):
        a, b = Generation("a", START), Generation("b", START)
        self.assertEqual(normal_removals([b, a]), [a])
        self.assertEqual(normal_removals([a, b]), [a])

    def test_invalid_identity_timestamp_or_list(self):
        with self.assertRaises(ValueError):
            Generation(" ", START)
        with self.assertRaises(ValueError):
            Generation("test", START.replace(tzinfo=None))
        with self.assertRaises(ValueError):
            normal_removals([generation(0), None])
        with self.assertRaises(ValueError):
            normal_removals([generation(0), Generation("0", START + timedelta(days=1))])


class PressureTests(unittest.TestCase):
    def setUp(self):
        self.pairs = [generation(day) for day in (3, 0, 2, 1)]
        self.remove = Mock(return_value=None)

    def test_exact_capacity_keeps_everything(self):
        free = Mock(return_value=100)
        self.assertEqual(make_room(self.pairs, free, 100, self.remove), [])
        free.assert_called_once_with()
        self.remove.assert_not_called()

    def test_remeasure_after_each_deletion_even_if_no_blocks_freed(self):
        free = Mock(side_effect=[20, 20, 100])
        removed = make_room(self.pairs, free, 100, self.remove)
        self.assertEqual(removed, [generation(0), generation(1)])
        self.assertEqual(self.remove.call_args_list, [call(p) for p in removed])
        self.assertEqual(free.call_count, 3)

    def test_insufficient_space_never_deletes_the_last_pair(self):
        free = Mock(side_effect=[0, 10, 20, 30])
        with self.assertRaises(RuntimeError):
            make_room(self.pairs, free, 100, self.remove)
        self.assertEqual(self.remove.call_args_list, [call(generation(i)) for i in range(3)])

    def test_first_or_only_backup_cannot_make_room(self):
        for pairs in ([], [generation(3)]):
            with self.assertRaises(RuntimeError):
                make_room(pairs, lambda: 5, 6, self.remove)
        self.remove.assert_not_called()

    def test_mount_or_delete_error_stops_immediately(self):
        with self.assertRaises(OSError):
            make_room(self.pairs, Mock(side_effect=OSError()), 20, self.remove)
        self.remove.assert_not_called()
        with self.assertRaises(OSError):
            make_room(self.pairs, Mock(side_effect=[0, OSError()]), 20, self.remove)
        self.remove.assert_called_once_with(generation(0))
        self.remove.reset_mock()
        self.remove.side_effect = OSError("delete failed")
        with self.assertRaises(OSError):
            make_room(self.pairs, lambda: 0, 20, self.remove)
        self.remove.assert_called_once_with(generation(0))

    def test_invalid_inputs_never_trigger_deletion(self):
        for invalid in (-1, 1.5, True, None, "20"):
            with self.assertRaises(ValueError):
                make_room(self.pairs, lambda: 0, invalid, self.remove)
            with self.assertRaises(ValueError):
                make_room(self.pairs, lambda: invalid, 20, self.remove)
        with self.assertRaises(ValueError):
            make_room(self.pairs + [generation(0)], lambda: 0, 20, self.remove)
        self.remove.assert_not_called()


if __name__ == "__main__":
    unittest.main()
