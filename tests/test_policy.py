import io
import pathlib
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
import admin


class Policy(unittest.TestCase):
    def test_full_rbac_matrix_all_roles(self):
        expected = {
            "System Admin": ("none", "none", "none", "none"),
            "Director": ("rw", "rw", "rw", "rw"),
            "Project Manager": ("rw", "none", "none", "ro"),
            "Designer": ("rw", "none", "none", "ro"),
            "Viewer": ("ro", "none", "none", "ro"),
            "Accountant": ("none", "none", "rw", "none"),
            "Backup Operator": ("none", "none", "none", "none"),
        }
        self.assertEqual(set(admin.roles), set(expected))
        for role, (assigned, other, finance, library) in expected.items():
            u = {"roles": [role], "projects": ["PRJ001"]}
            self.assertEqual(admin.mode(u, "PRJ001"), assigned, role)
            self.assertEqual(admin.mode(u, "PRJ002"), other, role)
            self.assertEqual(admin.mode(u, "FINANCE"), finance, role)
            self.assertEqual(admin.mode(u, "LIBRARY"), library, role)

    def test_scope_and_disabled_override(self):
        u = {"roles": ["Designer"], "projects": ["PRJ001", "PRJ002"]}
        self.assertEqual(admin.mode(u, "PRJ001"), "rw")
        self.assertEqual(admin.mode(u, "PRJ002"), "rw")
        self.assertEqual(admin.mode(u, "PRJ003"), "none")
        self.assertEqual(admin.mode(u, "LIBRARY"), "ro")
        u["disabled"] = True
        for p in ["PRJ001", "PRJ002", "PRJ003", "FINANCE", "LIBRARY"]:
            self.assertEqual(admin.mode(u, p), "none")

    def test_multi_role_aggregation_and_revocation(self):
        u = {
            "roles": ["Designer", "Viewer", "Accountant"],
            "projects": ["PRJ001"],
        }
        self.assertEqual(admin.mode(u, "PRJ001"), "rw")
        self.assertEqual(admin.mode(u, "PRJ002"), "none")
        self.assertEqual(admin.mode(u, "FINANCE"), "rw")
        self.assertEqual(admin.mode(u, "LIBRARY"), "ro")
        u["roles"].remove("Designer")
        self.assertEqual(admin.mode(u, "PRJ001"), "ro")
        u["roles"].remove("Viewer")
        self.assertEqual(admin.mode(u, "PRJ001"), "none")
        self.assertEqual(admin.mode(u, "LIBRARY"), "none")
        self.assertEqual(admin.mode(u, "FINANCE"), "rw")
        u["roles"].append("Director")
        for p in ["PRJ001", "PRJ002", "FINANCE", "LIBRARY"]:
            self.assertEqual(admin.mode(u, p), "rw")
        u["disabled"] = True
        for p in ["PRJ001", "PRJ002", "FINANCE", "LIBRARY"]:
            self.assertEqual(admin.mode(u, p), "none")

    def test_validators_and_project_resolution(self):
        for valid in [
            "nam-an",
            "biet-thu-thao-dien",
            "PRJ001",
            "PRJ12345678",
            "FINANCE",
            "LIBRARY",
        ]:
            self.assertTrue(admin.valid_project_id(valid), valid)
        for invalid in [
            "a",
            "storage",
            "finance",
            "NAM-AN",
            "-nam-an",
            "nam--an",
            "../PRJ001",
            "a" * 27,
        ]:
            self.assertFalse(admin.valid_project_id(invalid), invalid)
        self.assertEqual(admin.slugify_project("Nam An"), "nam-an")
        self.assertEqual(
            admin.slugify_project("Biệt Thự Thảo Điền"), "biet-thu-thao-dien"
        )
        for valid_u in ["a", "designer01", "pm_user_2"]:
            self.assertTrue(admin.valid_username(valid_u), valid_u)
        for invalid_u in ["", "1user", "Admin", "bad-user", "a" * 25]:
            self.assertFalse(admin.valid_username(invalid_u), invalid_u)
        self.assertEqual(admin.resolve_project_input("2"), "FINANCE")
        self.assertEqual(admin.resolve_project_input("3"), "LIBRARY")
        self.assertEqual(admin.resolve_project_input("prj009"), "PRJ009")
        self.assertEqual(admin.resolve_project_input("Nam An"), "nam-an")
        with mock.patch("builtins.input", return_value="7"):
            self.assertEqual(admin.resolve_project_input("1"), "PRJ007")
        with self.assertRaises(ValueError):
            admin.resolve_project_input("0")

    def test_pick_and_pick_many_menus(self):
        with mock.patch("sys.stdout", new_callable=io.StringIO):
            with mock.patch("builtins.input", return_value="2"):
                self.assertEqual(admin.pick(["A", "B", "C"]), "B")
            with mock.patch("builtins.input", return_value="0"):
                with self.assertRaisesRegex(ValueError, "Cancelled"):
                    admin.pick(["A", "B"])
            with mock.patch("builtins.input", return_value="9"):
                with self.assertRaisesRegex(ValueError, "Invalid selection"):
                    admin.pick(["A", "B"])
            with self.assertRaisesRegex(ValueError, "No items available"):
                admin.pick([])
            with mock.patch("builtins.input", return_value="3,1,3"):
                self.assertEqual(admin.pick_many(["R1", "R2", "R3"]), ["R3", "R1"])

    def test_render_smb_conf_collaborative_acl_masks(self):
        conf = admin.render_smb_conf(["PRJ001", "FINANCE"])
        self.assertIn("server min protocol = SMB3_00", conf)
        self.assertIn("access based share enum = yes", conf)
        self.assertIn("[STORAGE]", conf)
        self.assertIn("valid users = @st_users", conf)
        self.assertIn("hide unreadable = yes", conf)
        self.assertIn("valid users = @st_prj001_rw @st_prj001_ro", conf)
        self.assertIn("write list = @st_prj001_rw", conf)
        self.assertIn("create mask = 0660", conf)
        self.assertIn("force create mode = 0660", conf)
        self.assertIn("directory mask = 2770", conf)
        self.assertIn("force directory mode = 2770", conf)

    def test_old_shared_preservation_and_persistent_setup(self):
        root = pathlib.Path(__file__).resolve().parents[1]
        setup_sh = (root / "old-shared" / "server" / "setup.sh").read_text()
        self.assertNotIn("guest only = yes", setup_sh)
        self.assertIn("guest ok = yes", setup_sh)
        self.assertIn("nofail,x-systemd.device-timeout=5s", setup_sh)
        self.assertIn("smbcontrol all reload-config", setup_sh)

        sample_block = (
            "# BEGIN OLD-SHARED\n"
            "[old-disk]\n"
            "    path = /media/naman/DATA\n"
            "    guest ok = yes\n"
            "    force user = naman\n"
            "# END OLD-SHARED"
        )
        with mock.patch.object(admin, "_extract_old_shared_block", return_value=sample_block):
            conf = admin.render_smb_conf(["nam-an"])
            self.assertIn("map to guest = Bad User", conf)
            self.assertIn("[old-disk]", conf)
            self.assertNotIn("guest only = yes", conf)


if __name__ == "__main__":
    unittest.main()
