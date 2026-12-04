import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class ProductionSafetyTest(unittest.TestCase):
    def test_wireguard_enforces_strict_split_tunnel_without_dns_override(self):
        wg = (ROOT / "scripts" / "wireguard.sh").read_text()
        self.assertIn("AllowedIPs = 10.10.10.1/32", wg)
        self.assertNotIn("0.0.0.0/0", wg)
        self.assertNotIn("::/0", wg)
        self.assertNotRegex(wg, r"(?m)^\s*DNS\s*=")

    def test_firewall_blocks_vpn_internet_forwarding_and_public_smb(self):
        fw = (ROOT / "scripts" / "firewall.sh").read_text()
        self.assertIn("type filter hook input priority 0; policy drop;", fw)
        self.assertIn(
            'iifname "wg0" ip daddr 10.10.10.1 ip saddr 10.10.10.0/24 tcp dport 445 counter accept',
            fw,
        )
        self.assertIn('iifname "wg0" counter drop', fw)
        self.assertIn("type filter hook forward priority -10; policy accept;", fw)
        self.assertIn('oifname "wg0" counter drop', fw)
        self.assertIn("ip saddr $lan tcp dport 445 accept", fw)

    def test_docker_compose_files_are_non_privileged_and_loopback_bound(self):
        for rel in [
            "compose.yaml",
            "docker-lab/test-compose.yaml",
            "docker-lab/windows-compose.yaml",
            "docker-lab/portal-compose.yaml",
            "docker-lab/vpn-compose.yaml",
        ]:
            text = (ROOT / rel).read_text()
            self.assertNotIn("privileged:", text, rel)
            self.assertNotIn("devices:", text, rel)
            self.assertNotIn("/dev/", text, rel)
            for port_match in re.findall(
                r'["\']?([0-9.:]+:[0-9]+->(?:445|8080|51820)|[0-9.:]+:(?:445|8080|51820)(?:/udp)?)["\']?',
                text,
            ):
                self.assertTrue(
                    port_match.startswith("127.0.0.1:"),
                    f"Non-loopback port binding in {rel}: {port_match}",
                )

    def test_lab_backup_never_targets_production_repository(self):
        lab_bk = (ROOT / "docker-lab" / "backup.sh").read_text()
        self.assertIn("rclone:labdrive:storage-backup-lab", lab_bk)
        self.assertNotRegex(lab_bk, r"storage-backup(?![-a-z])")


if __name__ == "__main__":
    unittest.main()
