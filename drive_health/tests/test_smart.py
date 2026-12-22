"""Synthetic smartctl responses. Never open a disk, access sysfs or start smartctl."""
from datetime import datetime, timezone
import json
from pathlib import Path
import stat
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import smart

DISK = "/dev/sdz"
NVME = "/dev/nvme0n1"


def reply(rc=0, device=DISK, protocol="ATA", passed=True, messages=(), **fields):
    doc = dict(smartctl=dict(exit_status=rc, messages=[{"string": m} for m in messages]))
    if device:
        doc["device"] = dict(name=device, protocol=protocol)
    if passed is not None:
        doc["smart_status"] = dict(passed=passed)
    doc.update(fields)
    return subprocess.CompletedProcess([], rc, json.dumps(doc).encode(), b"")


class SmartTests(unittest.TestCase):
    def setUp(self):
        self.inspect = self.enterContext(patch("smart._inspect", return_value=("SATA", 1)))
        self.run = self.enterContext(patch("smart.subprocess.run", return_value=reply()))

    def read(self, answer, transport="SATA", device=DISK):
        self.inspect.return_value = (transport, 1)
        self.run.return_value = answer
        return smart.read_drive(device)

    def test_strict_whole_disk_paths_before_any_operation(self):
        for invalid in ("", None, {}, 2, "/dev/sdz1", "/dev/mmcblk0", "/dev/nvme0",
                        "/dev/nvme0n0", "/dev/nvme0n1p2", "/dev/mapper/disk", "/dev/sdA",
                        "/dev/disk/by-id/usb-fixture", "/dev/sdz\n", "/dev/sdz;id", "/dev/../dev/sda",
                        "/dev/sdz -t long", "-a", "/dev/sdz\0"):
            with self.subTest(path=invalid), self.assertRaises(ValueError):
                smart.read_drive(invalid)
        self.inspect.assert_not_called()
        self.run.assert_not_called()

    def test_exact_read_only_command_timeout_and_no_parent_secrets(self):
        with patch.dict("os.environ", {"SUPERVISOR_TOKEN": "private"}):
            output = smart.read_drive(DISK)
        self.assertEqual(self.inspect.call_count, 2)
        self.assertEqual((output["status"], output["reason"]), ("ok", ""))
        self.assertEqual(datetime.fromisoformat(output["checked"]).tzinfo, timezone.utc)
        cmd, = self.run.call_args.args
        self.assertEqual(cmd, ["/usr/sbin/smartctl", "-j", "-d", "sat", "-n", "standby,3,5",
                               "-i", "-H", "-A", "-l", "error", DISK])
        options = self.run.call_args.kwargs
        self.assertIs(options["shell"], False)
        self.assertIs(options["stdin"], subprocess.DEVNULL)
        self.assertNotIn("SUPERVISOR_TOKEN", options["env"])
        self.assertNotIn("private", str(options))
        self.assertGreater(options["timeout"], 0)
        self.assertLessEqual(options["timeout"], 20)

    def test_sata_health_identity_and_ata_vendor_attributes(self):
        table = [dict(id=i, name=n, raw={"value": v}) for i, n, v in (
            (5, "Reallocated_Sector_Ct", 2), (187, "Reported_Uncorrect", 0),
            (197, "Current_Pending_Sector", 4), (198, "Offline_Uncorrectable", 6),
            (199, "UDMA_CRC_Error_Count", 0), (5, "Vendor_Erase_Count", 99),
            (194, "Temperature_Celsius", 2**40))]
        answer = reply(model_name="  Example HDD  ", serial_number="private-id",
                       wwn=dict(naa=5, oui=0xabcdef, id=1), user_capacity=dict(bytes=4_000_000_000_000),
                       temperature=dict(current=31), power_on_time=dict(hours=0), power_cycle_count=8,
                       ata_smart_attributes=dict(table=table), ata_smart_error_log=dict(summary=dict(count=1)))
        out = self.read(answer)
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["model"], "Example HDD")
        self.assertEqual(out["capacity"], 4_000_000_000_000)
        self.assertEqual((out["temperature"], out["hours"], out["cycles"]), (31, 0, 8))
        self.assertEqual(out.pop("_serial"), "private-id")
        self.assertEqual(out.pop("_wwn"), "5abcdef000000001")
        self.assertNotIn("private-id", json.dumps(out))
        self.assertEqual({a["name"]: a["value"] for a in out["attributes"]},
                         dict(reallocated_sectors=2, reported_uncorrectable=0, pending_sectors=4,
                              offline_uncorrectable=6, crc_errors=0, ata_errors=1))

    def test_usb_sat_12_only_after_a_failed_read_and_never_without_power_guard(self):
        self.inspect.return_value = ("USB", 123)
        self.run.side_effect = [reply(5, passed=None, messages=["CHECK POWER MODE not implemented, exit(5)"]),
                                reply(model_name="USB-SATA fixture")]
        out = smart.read_drive(DISK)
        self.assertEqual((out["transport"], out["status"]), ("USB", "ok"))
        calls = [call.args[0] for call in self.run.call_args_list]
        self.assertEqual([cmd[3] for cmd in calls], ["sat", "sat,12"])
        for cmd in calls:
            self.assertEqual(cmd[4:6], ["-n", "standby,3,5"])

    def test_sleep_is_not_an_open_error_and_never_triggers_fallback(self):
        for answer in (reply(3, passed=None, power_mode={"name": "STANDBY_Y"}),
                       reply(3, device=None, passed=None, messages=["Device is in STANDBY (OS) mode, exit(3)\n"]),
                       reply(3, passed=None, messages=["Device is in SLEEP mode, exit(3)"])):
            self.run.reset_mock()
            out = self.read(answer, "USB")
            self.assertEqual((out["status"], out["reason"]), ("standby", "standby"))
            self.run.assert_called_once()
        for answer in (reply(2, device=None, passed=None), reply(3, device=None, passed=None)):
            out = self.read(answer, "USB")
            self.assertEqual((out["status"], out["reason"]), ("unknown", "unavailable"))

    def test_scsi_disk_health_counters_and_standby(self):
        log = {op: {"total_uncorrected_errors": index} for index, op in enumerate(("read", "write", "verify"))}
        out = self.read(reply(protocol="SCSI", vendor="Example", product="SAS", scsi_error_counter_log=log,
                              scsi_grown_defect_list=4, logical_unit_id="0x5000123456789ABC",
                              endurance_used={"current_percent": 23}), "SCSI")
        self.assertEqual(out["status"], "ok")
        self.assertEqual(out["model"], "Example SAS")
        self.assertEqual(out["_wwn"], "5000123456789abc")
        self.assertEqual({a["name"]: a["value"] for a in out["attributes"]},
                         dict(read_uncorrected=0, write_uncorrected=1, verify_uncorrected=2,
                              grown_defects=4, wear_percent=23))
        self.assertEqual(self.run.call_args.args[0][2:6], ["-d", "scsi", "-n", "standby,3"])
        out = self.read(reply(3, protocol="SCSI", passed=None,
                              messages=["Device is in STANDBY_Z BY TIMER mode, exit(3)"]), "SCSI")
        self.assertEqual(out["status"], "standby")

    def test_nvme_health_log_uses_decimal_data_units_and_allows_wear_above_100(self):
        log = dict(temperature=41, power_on_hours=1234, power_cycles=35, critical_warning=0,
                   available_spare=94, available_spare_threshold=5, percentage_used=105,
                   data_units_read=2, data_units_written=5, unsafe_shutdowns=8,
                   media_errors=0, num_err_log_entries=9)
        answer = reply(device=NVME, protocol="NVMe", nvme_smart_health_information_log=log,
                       nvme_total_capacity=12345678, user_capacity=dict(bytes=10000000))
        out = self.read(answer, "NVMe", NVME)
        self.assertEqual(out["status"], "ok")
        self.assertEqual((out["temperature"], out["hours"], out["cycles"]), (41, 1234, 35))
        self.assertEqual(out["capacity"], 10000000)
        self.assertEqual({a["name"]: a["value"] for a in out["attributes"]},
                         dict(critical_warning=0, spare_percent=94, spare_threshold_percent=5,
                              wear_percent=105, data_read_bytes=1024000, data_written_bytes=2560000,
                              unsafe_shutdowns=8, media_errors=0, error_log_entries=9))
        self.assertEqual(self.run.call_args.args[0], ["/usr/sbin/smartctl", "-j", "-d", "nvme",
                                                      "-i", "-H", "-A", NVME])
        for warning in (dict(nvme_smart_health_information_log=dict(critical_warning=4)),
                        dict(smart_status=dict(passed=False, nvme=dict(value=2)))):
            out = self.read(reply(8, device=NVME, protocol="NVMe", **warning), "NVMe", NVME)
            self.assertEqual((out["status"], out["reason"]), ("problem", "critical_warning"))

    def test_failure_is_never_retried_or_masked_by_optional_log_failure(self):
        for answer, expected in (
            (reply(passed=False), "smart_failed"), (reply(8), "smart_failed"),
            (reply(12, passed=False), "smart_failed"), (reply(16), "threshold"),
            (reply(ata_smart_attributes={"table": [{"when_failed": "now"}]}), "threshold")):
            self.run.reset_mock()
            out = self.read(answer, "USB")
            self.assertEqual((out["status"], out["reason"]), ("problem", expected))
            self.run.assert_called_once()

    def test_ambiguous_or_malformed_data_never_reads_as_ok(self):
        cases = [reply(passed=None), reply(passed=1), reply(passed="true"), reply(passed=[]),
                 reply(device="/dev/sda"), reply(protocol="NVMe"), reply(protocol=""),
                 reply(smart_support=dict(available=False)), reply(smart_support=dict(enabled=False)),
                 reply(messages=["Warning: This result is based on an Attribute check."]),
                 reply(smartctl={"exit_status": False}), reply(smartctl={"exit_status": 1}),
                 reply(smartctl={}), reply(smart_status=dict(nvme=dict(value="1"), passed=True))]
        cases += [reply(rc) for rc in (1, 2, 4, 32, 64, 128, -9)]
        cases += [subprocess.CompletedProcess([], 0, payload, b"") for payload in
                  (b"{", b"[]", b"null", b"\xff", b" " * (2 * 1024**2 + 1))]
        for index, answer in enumerate(cases):
            with self.subTest(case=index):
                self.assertEqual(self.read(answer)["status"], "unknown")

    def test_unavailable_optional_numbers_are_not_invented_or_converted_from_strings(self):
        out = self.read(reply(temperature={"current": 255}, power_on_time={"hours": False},
                              power_cycle_count=-1, user_capacity={"bytes": "1024"},
                              ata_smart_attributes={"table": [{"id": 5, "name": "Reallocated_Sector_Ct",
                                                               "raw": {"value": True}}]}))
        for key in ("temperature", "capacity", "hours", "cycles"):
            self.assertIsNone(out[key])
        self.assertEqual(out["attributes"], [])

    def test_identity_change_discards_the_whole_reading_before_retry(self):
        self.inspect.side_effect = [("USB", 1), ("USB", 2)]
        self.run.return_value = reply(serial_number="private", model_name="other drive")
        out = smart.read_drive(DISK)
        self.assertEqual((out["status"], out["reason"]), ("unknown", "unavailable"))
        self.assertNotIn("private", json.dumps(out))
        self.assertFalse(out["model"])
        self.run.assert_called_once()

    def test_permission_timeouts_and_missing_device_safe_errors(self):
        for failure, expected in (
            (FileNotFoundError("private"), "unavailable"), (PermissionError("private"), "permission"),
            (subprocess.TimeoutExpired("private", 12), "timeout")):
            self.run.reset_mock()
            self.run.side_effect = failure
            result = smart.read_drive(DISK)
            self.assertEqual((result["status"], result["reason"]), ("unknown", expected))
            self.assertNotIn("private", json.dumps(result))
            self.run.assert_called_once()
        self.run.side_effect = None
        result = self.read(reply(2, device=None, passed=None, messages=["Operation not permitted: private"]), "USB")
        self.assertEqual(result["reason"], "permission")
        self.assertNotIn("private", json.dumps(result))


class DeviceValidationTests(unittest.TestCase):
    def setUp(self):
        # All lookups below are mocked, including stat, symlink resolution and
        # every read of sysfs. This suite is safe even on a host with /dev/sdz.
        self.run = self.enterContext(patch("smart.subprocess.run", return_value=reply()))
        self.node = SimpleNamespace(st_mode=stat.S_IFBLK, st_rdev=8, st_dev=1, st_ino=3)
        self.enterContext(patch.object(Path, "lstat", return_value=self.node))
        self.enterContext(patch("smart.os.major", return_value=8, create=True))
        self.enterContext(patch("smart.os.minor", return_value=16, create=True))
        self.block = self.enterContext(patch.object(Path, "resolve",
                                       return_value=Path("/sys/devices/pci/usb1/1-2/block/sdz")))
        self.partition = self.enterContext(patch.object(Path, "exists", return_value=False))
        self.files = {"dev": "8:16", "diskseq": "42", "vendor": "ATA"}
        self.enterContext(patch.object(Path, "read_text", autospec=True,
                                       side_effect=lambda path: self.files[path.name]))

    def test_verified_usb_node(self):
        self.assertEqual(smart.read_drive(DISK)["transport"], "USB")
        self.run.assert_called_once()

    def test_refuse_non_block_alias_partition_mismatches_and_missing_sequence(self):
        for mode in (stat.S_IFREG, stat.S_IFLNK, stat.S_IFCHR, stat.S_IFDIR):
            self.node.st_mode = mode
            self.assertEqual(smart.read_drive(DISK)["status"], "unknown")
        self.node.st_mode = stat.S_IFBLK
        self.partition.return_value = True
        self.assertEqual(smart.read_drive(DISK)["status"], "unknown")
        self.partition.return_value = False
        for invalid in ({"dev": "8:17"}, {"diskseq": ""}):
            with patch.dict(self.files, invalid):
                self.assertEqual(smart.read_drive(DISK)["status"], "unknown")
        self.block.return_value = Path("/sys/devices/block/sda")
        self.assertEqual(smart.read_drive(DISK)["status"], "unknown")
        self.run.assert_not_called()
