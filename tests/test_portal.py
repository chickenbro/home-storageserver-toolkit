import base64
import datetime
import http.client
import importlib.util
import io
import json
import os
import pathlib
import tempfile
import threading
import unittest
import zipfile
from http.server import ThreadingHTTPServer
from unittest import mock
from urllib.parse import urlencode

ROOT = pathlib.Path(__file__).resolve().parents[1]
PORTAL_DIR = ROOT / "web-portal"


def load_portal_server():
    import sys

    if str(PORTAL_DIR) not in sys.path:
        sys.path.insert(0, str(PORTAL_DIR))
    spec = importlib.util.spec_from_file_location(
        "portal_server", PORTAL_DIR / "server.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class PortalHTTPAndSecurityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = pathlib.Path(self.tmp.name)
        self.toolkit_dir = base / "toolkit"
        self.projects_dir = base / "projects"
        self.toolkit_dir.mkdir(parents=True)
        self.projects_dir.mkdir(parents=True)

        self.env_patch = mock.patch.dict(
            os.environ,
            {
                "STORAGE_BACKEND": "local",
                "PORTAL_PASSWORD": "UnitTestPortalPassword2026!",
            },
        )
        self.env_patch.start()
        self.wg_clients_dir = base / "wg-clients"
        self.wg_clients_dir.mkdir(parents=True)
        self.portal = load_portal_server()
        self.portal.STATE = self.toolkit_dir / "state.json"
        self.portal.AUDIT_LOG = self.toolkit_dir / "audit.log"
        self.portal.PROJECTS_DIR = self.projects_dir
        self.portal.WG_CLIENTS_DIR = self.wg_clients_dir
        self.portal.CLIENT_EXTRAS_DIR = base / "extras"
        self.portal.SECRETS_FILE = self.toolkit_dir / "client-secrets.json"

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), self.portal.Handler)
        self.port = self.server.server_port
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

        raw_auth = f"admin:{self.portal.daily_password()}".encode("utf-8")
        self.auth_header = "Basic " + base64.b64encode(raw_auth).decode()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.env_patch.stop()
        self.tmp.cleanup()

    def _request_bytes(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        hdrs = {"Host": f"localhost:{self.port}"}
        if headers:
            hdrs.update(headers)
        conn.request(method, path, body=body, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        conn.close()
        return resp, raw

    def _request(self, method, path, body=None, headers=None):
        resp, raw = self._request_bytes(method, path, body=body, headers=headers)
        return resp, raw.decode("utf-8")

    def test_rejects_invalid_host_header(self):
        resp, data = self._request(
            "GET",
            "/api/state",
            headers={"Host": "evil.example.com", "Authorization": self.auth_header},
        )
        self.assertEqual(resp.status, 403)
        self.assertIn("Invalid host", data)

    def test_requires_valid_daily_login_and_serves_separated_static_ui(self):
        # Verify DDMMYYYY!@# dynamic daily password formula across days
        d1 = datetime.datetime(2026, 12, 5, 9, 30, tzinfo=self.portal.VN_TZ)
        d2 = datetime.datetime(2026, 12, 6, 9, 30, tzinfo=self.portal.VN_TZ)
        self.assertEqual(self.portal.daily_password(d1), "05122026!@#")
        self.assertEqual(self.portal.daily_password(d2), "06122026!@#")

        # Unauthenticated GET / renders HTML Login Page (401, no native Basic Auth popup)
        resp, login_html = self._request("GET", "/")
        self.assertEqual(resp.status, 401)
        self.assertIsNone(resp.getheader("WWW-Authenticate"))
        self.assertIn('action="/login"', login_html)

        # Wrong password on POST /login returns 401
        resp_bad_login, _ = self._request(
            "POST",
            "/login",
            body=urlencode({"username": "admin", "password": "wrong"}),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(resp_bad_login.status, 401)

        # Valid dynamic daily password on POST /login sets HttpOnly session cookie & redirects
        resp_login, _ = self._request(
            "POST",
            "/login",
            body=urlencode(
                {"username": "admin", "password": self.portal.daily_password()}
            ),
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        self.assertEqual(resp_login.status, 303)
        set_cookie = resp_login.getheader("Set-Cookie", "")
        self.assertIn("storage_portal_session=", set_cookie)
        self.assertIn("HttpOnly", set_cookie)
        cookie_pair = set_cookie.split(";", 1)[0]

        resp_ok, html_body = self._request(
            "GET", "/", headers={"Cookie": cookie_pair}
        )
        self.assertEqual(resp_ok.status, 200)
        csp = resp_ok.getheader("Content-Security-Policy", "")
        self.assertIn("script-src 'self'", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("Storage Server Manager", html_body)
        self.assertIn('/static/styles.css', html_body)
        self.assertIn('/static/app.js', html_body)

        resp_css, css_body = self._request(
            "GET", "/static/styles.css", headers={"Authorization": self.auth_header}
        )
        self.assertEqual(resp_css.status, 200)
        self.assertIn("text/css", resp_css.getheader("Content-Type", ""))
        self.assertNotIn("transition: all", css_body)

        resp_js, js_body = self._request(
            "GET", "/static/app.js", headers={"Authorization": self.auth_header}
        )
        self.assertEqual(resp_js.status, 200)
        self.assertIn("javascript", resp_js.getheader("Content-Type", ""))
        self.assertIn("renderDashboard", js_body)

        resp_traversal, _ = self._request(
            "GET",
            "/static/../server.py",
            headers={"Authorization": self.auth_header},
        )
        self.assertEqual(resp_traversal.status, 404)

    def test_rejects_missing_or_wrong_csrf_on_post_and_api(self):
        resp, data = self._request(
            "POST",
            "/api/action",
            body=json.dumps({"action": "reconcile", "csrf": "wrong-token"}),
            headers={
                "Authorization": self.auth_header,
                "Content-Type": "application/json",
            },
        )
        self.assertEqual(resp.status, 403)
        self.assertIn("CSRF", data)

        form_body = urlencode({"action": "reconcile", "csrf": "bad"})
        resp_form, _ = self._request(
            "POST",
            "/",
            body=form_body,
            headers={
                "Authorization": self.auth_header,
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        self.assertEqual(resp_form.status, 403)

    def test_interactive_api_user_project_and_rbac_lifecycle(self):
        fake_admin = self.portal.load_admin_module()
        fake_admin.D = self.toolkit_dir
        fake_admin.B = self.projects_dir
        fake_admin.C = self.toolkit_dir / "smb.conf"
        fake_admin.local = True
        fake_admin.call = mock.MagicMock()
        fake_admin.group = mock.MagicMock()
        fake_admin.apply_project_acl = mock.MagicMock()
        fake_admin.sync = mock.MagicMock()
        fake_admin.user_exists = mock.MagicMock(return_value=False)

        with (
            mock.patch.object(self.portal, "load_admin_module", return_value=fake_admin),
            mock.patch.object(self.portal, "run", return_value="OK"),
        ):
            # 1. Create slug project 'nam-an' (from Name 'Nam An'), PRJ001, FINANCE, LIBRARY
            resp_slug, raw_slug = self._request(
                "POST",
                "/api/action",
                body=json.dumps(
                    {
                        "action": "project",
                        "project": "",
                        "name": "Nam An",
                        "description": "Du an Biet thu Nam An",
                    }
                ),
                headers={
                    "Authorization": self.auth_header,
                    "Content-Type": "application/json",
                    "X-CSRF-Token": self.portal.CSRF,
                },
            )
            self.assertEqual(resp_slug.status, 200, raw_slug)
            slug_proj = next(
                p
                for p in json.loads(raw_slug)["state"]["projects"]
                if p["id"] == "nam-an"
            )
            self.assertEqual(slug_proj["name"], "Nam An")
            self.assertEqual(slug_proj["description"], "Du an Biet thu Nam An")

            # Delete empty slug project 'nam-an' cleanly before standard RBAC checks
            resp_del_slug, raw_del_slug = self._request(
                "POST",
                "/api/action",
                body=json.dumps(
                    {
                        "action": "delete-project",
                        "project": "nam-an",
                        "confirm": "nam-an",
                    }
                ),
                headers={
                    "Authorization": self.auth_header,
                    "Content-Type": "application/json",
                    "X-CSRF-Token": self.portal.CSRF,
                },
            )
            self.assertEqual(resp_del_slug.status, 200, raw_del_slug)

            for share, desc in [
                ("1", "Villa Sunhouse Q2"),
                ("FINANCE", "Ke toan & hop dong"),
                ("LIBRARY", ""),
            ]:
                resp, raw = self._request(
                    "POST",
                    "/api/action",
                    body=json.dumps(
                        {"action": "project", "project": share, "description": desc}
                    ),
                    headers={
                        "Authorization": self.auth_header,
                        "Content-Type": "application/json",
                        "X-CSRF-Token": self.portal.CSRF,
                    },
                )
                self.assertEqual(resp.status, 200, raw)

            resp_desc, raw_desc = self._request(
                "POST",
                "/api/action",
                body=json.dumps(
                    {
                        "action": "update-project",
                        "project": "PRJ001",
                        "description": "Villa Sunhouse Q2 - Phase 2",
                    }
                ),
                headers={
                    "Authorization": self.auth_header,
                    "Content-Type": "application/json",
                    "X-CSRF-Token": self.portal.CSRF,
                },
            )
            self.assertEqual(resp_desc.status, 200, raw_desc)
            prj1_meta = next(
                p
                for p in json.loads(raw_desc)["state"]["projects"]
                if p["id"] == "PRJ001"
            )
            self.assertEqual(prj1_meta["description"], "Villa Sunhouse Q2 - Phase 2")

            # 2. Validation error surfaces clean user-facing reason (short password)
            resp_err, raw_err = self._request(
                "POST",
                "/api/action",
                body=json.dumps(
                    {
                        "action": "create-user",
                        "user": "designer01",
                        "password": "short",
                        "roles": ["Designer"],
                    }
                ),
                headers={
                    "Authorization": self.auth_header,
                    "Content-Type": "application/json",
                    "X-CSRF-Token": self.portal.CSRF,
                },
            )
            self.assertEqual(resp_err.status, 400)
            self.assertIn("12–128", json.loads(raw_err)["error"])

            # 3. Create user with Designer role + PRJ001 in one step
            resp_u, raw_u = self._request(
                "POST",
                "/api/action",
                body=json.dumps(
                    {
                        "action": "create-user",
                        "user": "designer01",
                        "password": "DesignerStrongPassword1!",
                        "roles": ["Designer"],
                        "projects": ["PRJ001"],
                    }
                ),
                headers={
                    "Authorization": self.auth_header,
                    "Content-Type": "application/json",
                    "X-CSRF-Token": self.portal.CSRF,
                },
            )
            self.assertEqual(resp_u.status, 200, raw_u)
            st = json.loads(raw_u)["state"]
            u_entry = st["users"][0]
            self.assertEqual(u_entry["username"], "designer01")
            self.assertEqual(
                u_entry["permissions"],
                {"PRJ001": "rw", "FINANCE": "none", "LIBRARY": "ro"},
            )

            # 4. Update roles & projects via interactive modal endpoint (update-user)
            resp_ed, raw_ed = self._request(
                "POST",
                "/api/action",
                body=json.dumps(
                    {
                        "action": "update-user",
                        "user": "designer01",
                        "roles": ["Viewer", "Accountant"],
                        "projects": ["PRJ001"],
                    }
                ),
                headers={
                    "Authorization": self.auth_header,
                    "Content-Type": "application/json",
                    "X-CSRF-Token": self.portal.CSRF,
                },
            )
            self.assertEqual(resp_ed.status, 200, raw_ed)
            perms_after = json.loads(raw_ed)["state"]["users"][0]["permissions"]
            self.assertEqual(
                perms_after,
                {"PRJ001": "ro", "FINANCE": "rw", "LIBRARY": "ro"},
            )

            # 4b. Export personalized Windows & macOS Client Onboarding ZIP (/api/client-kit)
            (self.wg_clients_dir / "designer01.conf").write_text(
                "[Interface]\nAddress = 10.10.10.5/32\nPrivateKey = FAKEKEY\n\n[Peer]\nAllowedIPs = 10.10.10.1/32\nEndpoint = naman-storage.duckdns.org:51820\n",
                encoding="utf-8",
            )
            resp_kit, kit_bytes = self._request_bytes(
                "GET",
                "/api/client-kit?user=designer01",
                headers={"Authorization": self.auth_header},
            )
            self.assertEqual(resp_kit.status, 200)
            self.assertEqual(resp_kit.getheader("Content-Type"), "application/zip")
            with zipfile.ZipFile(io.BytesIO(kit_bytes), "r") as zf:
                names = set(zf.namelist())
                self.assertIn("designer01-storage-kit/designer01.conf", names)
                self.assertIn("designer01-storage-kit/Mount-LAN-Windows.bat", names)
                self.assertIn("designer01-storage-kit/Mount-LAN-macOS.inetloc", names)
                self.assertIn("designer01-storage-kit/Mount-LAN-macOS.command", names)
                self.assertIn("designer01-storage-kit/Mount-VPN-Windows.bat", names)
                self.assertIn("designer01-storage-kit/Mount-VPN-macOS.inetloc", names)
                self.assertIn("designer01-storage-kit/Mount-VPN-macOS.command", names)
                win_bat = zf.read("designer01-storage-kit/Mount-VPN-Windows.bat")
                self.assertFalse(win_bat.startswith(b"\xef\xbb\xbf"))
                self.assertIn(b"\r\n", win_bat)
                self.assertIn(b"10.10.10.1", win_bat)
                self.assertIn(b"DesignerStrongPassword1!", win_bat)
                self.assertIn(b"\\STORAGE", win_bat)

                lan_bat = zf.read("designer01-storage-kit/Mount-LAN-Windows.bat")
                self.assertIn(b"DesignerStrongPassword1!", lan_bat)
                self.assertIn(b"\\STORAGE", lan_bat)

                mac_info = zf.getinfo("designer01-storage-kit/Mount-VPN-macOS.command")
                self.assertEqual((mac_info.external_attr >> 16) & 0o111, 0o111)
                mac_cmd = zf.read(mac_info)
                self.assertNotIn(b"\r\n", mac_cmd)
                self.assertIn(b"DesignerStrongPassword1%21", mac_cmd)
                self.assertIn(b"/STORAGE", mac_cmd)

            # 5. Disable user -> all effective permissions drop to none & kit export blocked
            resp_dis, raw_dis = self._request(
                "POST",
                "/api/action",
                body=json.dumps(
                    {
                        "action": "status",
                        "user": "designer01",
                        "change": "Disable",
                    }
                ),
                headers={
                    "Authorization": self.auth_header,
                    "Content-Type": "application/json",
                    "X-CSRF-Token": self.portal.CSRF,
                },
            )
            self.assertEqual(resp_dis.status, 200, raw_dis)
            u_dis = json.loads(raw_dis)["state"]["users"][0]
            self.assertTrue(u_dis["disabled"])
            self.assertEqual(
                u_dis["permissions"],
                {"PRJ001": "none", "FINANCE": "none", "LIBRARY": "none"},
            )
            resp_kit_dis, _ = self._request(
                "GET",
                "/api/client-kit?user=designer01",
                headers={"Authorization": self.auth_header},
            )
            self.assertEqual(resp_kit_dis.status, 400)

            # 6. Inspect share endpoint validates share, subdirectories & blocks traversal
            sub = self.projects_dir / "PRJ001" / "cad"
            sub.mkdir()
            (sub / "drawing.dwg").write_bytes(b"CAD-DATA")
            resp_sh, raw_sh = self._request(
                "GET",
                "/api/share?name=PRJ001&path=cad",
                headers={"Authorization": self.auth_header},
            )
            self.assertEqual(resp_sh.status, 200, raw_sh)
            sh_data = json.loads(raw_sh)["share"]
            self.assertEqual(sh_data["entries"][0]["name"], "drawing.dwg")

            resp_trav, _ = self._request(
                "GET",
                "/api/share?name=PRJ001&path=../../etc",
                headers={"Authorization": self.auth_header},
            )
            self.assertEqual(resp_trav.status, 400)

            # 7. Delete project blocks non-empty PRJ001 and deletes empty LIBRARY
            resp_del_fail, raw_del_fail = self._request(
                "POST",
                "/api/action",
                body=json.dumps(
                    {"action": "delete-project", "project": "PRJ001", "confirm": "PRJ001"}
                ),
                headers={
                    "Authorization": self.auth_header,
                    "Content-Type": "application/json",
                    "X-CSRF-Token": self.portal.CSRF,
                },
            )
            self.assertEqual(resp_del_fail.status, 400)
            self.assertIn("not empty", json.loads(raw_del_fail)["error"])

            resp_del_ok, raw_del_ok = self._request(
                "POST",
                "/api/action",
                body=json.dumps(
                    {
                        "action": "delete-project",
                        "project": "LIBRARY",
                        "confirm": "LIBRARY",
                    }
                ),
                headers={
                    "Authorization": self.auth_header,
                    "Content-Type": "application/json",
                    "X-CSRF-Token": self.portal.CSRF,
                },
            )
            self.assertEqual(resp_del_ok.status, 200, raw_del_ok)
            remaining_ids = [
                p["id"] for p in json.loads(raw_del_ok)["state"]["projects"]
            ]
            self.assertNotIn("LIBRARY", remaining_ids)
            self.assertIn("PRJ001", remaining_ids)


if __name__ == "__main__":
    unittest.main()
