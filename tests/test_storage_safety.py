import importlib.util
import pathlib
import subprocess
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "storage_wizard", ROOT / "scripts" / "storage.py"
)
storage_wizard = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(storage_wizard)


class StorageSafetyTest(unittest.TestCase):
    def _base_disk(self, **overrides):
        disk = {
            "name": "nvme1n1",
            "path": "/dev/nvme1n1",
            "type": "disk",
            "size": 2000398934016,
            "model": "Samsung SSD 990 PRO",
            "serial": "S7HENJ0X123456",
            "fstype": None,
            "mountpoints": [],
            "ro": False,
            "rm": False,
            "children": [],
        }
        disk.update(overrides)
        return disk

    def test_empty_whole_disk_without_signatures_is_eligible(self):
        with tempfile.TemporaryDirectory() as tmp:
            holders = pathlib.Path(tmp) / "holders"
            holders.mkdir()
            fake_path = mock.MagicMock()
            fake_path.iterdir.return_value = iter([])
            wipe = subprocess.CompletedProcess(
                args=[], returncode=0, stdout='{"signatures": []}', stderr=""
            )
            with (
                mock.patch.object(storage_wizard.p, "Path", return_value=fake_path),
                mock.patch.object(storage_wizard.s, "run", return_value=wipe),
            ):
                self.assertTrue(storage_wizard.eligible(self._base_disk()))

    def test_os_partitioned_mounted_or_signed_disks_are_locked(self):
        cases = [
            self._base_disk(serial=None),
            self._base_disk(ro=True),
            self._base_disk(rm=True),
            self._base_disk(fstype="ext4"),
            self._base_disk(mountpoints=["/"]),
            self._base_disk(
                children=[
                    {
                        "name": "nvme0n1p1",
                        "path": "/dev/nvme0n1p1",
                        "fstype": "vfat",
                        "mountpoints": ["/boot/efi"],
                    }
                ]
            ),
        ]
        for disk in cases:
            self.assertFalse(storage_wizard.eligible(disk), str(disk))

        fake_path = mock.MagicMock()
        fake_path.iterdir.return_value = iter([])
        signed_wipe = subprocess.CompletedProcess(
            args=[],
            returncode=0,
            stdout='{"signatures": [{"type": "zfs_member"}]}',
            stderr="",
        )
        with (
            mock.patch.object(storage_wizard.p, "Path", return_value=fake_path),
            mock.patch.object(storage_wizard.s, "run", return_value=signed_wipe),
        ):
            self.assertFalse(storage_wizard.eligible(self._base_disk()))


if __name__ == "__main__":
    unittest.main()
