#!/usr/bin/env python3
"""Builds simple 1-click Windows & macOS LAN + VPN SMB mount ZIP kits with embedded credentials."""

import datetime
import html
import io
import zipfile
from urllib.parse import quote


def _zip_write(zf, arcname, raw_bytes, executable=False):
    now_tuple = datetime.datetime.now().timetuple()[:6]
    zi = zipfile.ZipInfo(filename=arcname, date_time=now_tuple)
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.create_system = 3
    mode = 0o100755 if executable else 0o100644
    zi.external_attr = mode << 16
    zf.writestr(zi, raw_bytes)


def _ps_quote(val):
    return "'" + str(val).replace("'", "''") + "'"


def _sh_single_quote(val):
    return "'" + str(val).replace("'", "'\"'\"'") + "'"


def _render_inetloc_plist(smb_url):
    escaped_url = html.escape(smb_url, quote=True)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
        '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n'
        '<plist version="1.0">\n'
        "<dict>\n"
        "\t<key>URL</key>\n"
        f"\t<string>{escaped_url}</string>\n"
        "</dict>\n"
        "</plist>\n"
    ).encode("utf-8")


def _render_windows_bat(username, password, target_ip, shares):
    ps_shares = ", ".join(_ps_quote(s) for s in shares)
    lines = [
        "@echo off",
        'set "SELF_BAT=%~f0"',
        (
            'powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "'
            "$c=[IO.File]::ReadAllText($env:SELF_BAT,[Text.Encoding]::UTF8); "
            "$m='#PS_'+'START'; Invoke-Expression $c.Substring($c.LastIndexOf($m)+$m.Length)\""
        ),
        "exit /b",
        "#PS_START",
        f"$ip = {_ps_quote(target_ip)}",
        f"$user = {_ps_quote(username)}",
        f"$pass = {_ps_quote(password)}",
        f"$shares = @({ps_shares})",
        "",
        '& cmdkey.exe "/add:$ip" "/user:$ip\\$user" "/pass:$pass" | Out-Null',
        '& net.exe use "\\\\$ip\\IPC$" $pass "/user:$ip\\$user" 2>$null | Out-Null',
        "if ($shares.Count -eq 0) {",
        '    $v = & net.exe view "\\\\$ip" 2>$null',
        '    foreach ($ln in $v) { if ($ln -match "^(\\S+)\\s+Disk\\b" -and $Matches[1] -notmatch "\\$$") { $shares += $Matches[1] } }',
        "}",
        "foreach ($s in $shares) {",
        '    $unc = "\\\\$ip\\$s"',
        "    $already = Get-PSDrive -PSProvider FileSystem | Where-Object { $_.DisplayRoot -eq $unc }",
        "    if (-not $already) {",
        "        & net.exe use * $unc /persistent:yes 2>$null | Out-Null",
        "    }",
        "}",
        'Start-Process explorer.exe -ArgumentList "\\\\$ip"',
        "",
    ]
    return "\r\n".join(lines).encode("utf-8")


def _render_macos_command(username, password, target_ip, shares):
    u_enc = quote(username, safe="")
    p_enc = quote(password, safe="")
    cred = f"{u_enc}:{p_enc}" if password else u_enc
    sh_shares = " ".join(_sh_single_quote(s) for s in shares)
    lines = [
        "#!/bin/bash",
        f"SERVER={_sh_single_quote(target_ip)}",
        f"CRED={_sh_single_quote(cred)}",
        f"SHARES=({sh_shares})",
        "",
        "if [ ${#SHARES[@]} -eq 0 ]; then",
        '  open "smb://${CRED}@${SERVER}"',
        "else",
        '  for s in "${SHARES[@]}"; do',
        '    open "smb://${CRED}@${SERVER}/${s}"',
        "    sleep 0.3",
        "  done",
        "fi",
        "",
    ]
    return "\n".join(lines).encode("utf-8")


def _render_readme(username, vpn_ip, lan_ip, shares, peer_conf_name):
    share_str = ", ".join(shares) if shares else "(Tự động hiển thị theo phân quyền)"
    vpn_line = (
        f"   1. Mở WireGuard -> Import file '{peer_conf_name}' -> Bấm Activate."
        if peer_conf_name
        else "   1. Bật kết nối VPN WireGuard của bạn."
    )
    lines = [
        f"=== BỘ KẾT NỐI NHANH STORAGE SERVER ({username}) ===",
        "(Đã lưu sẵn tài khoản & mật khẩu bên trong các file script)",
        "",
        f"A. KHI Ở TRONG MẠNG LAN VĂN PHÒNG (KHÔNG CẦN VPN — Server: \\\\{lan_ip}):",
        "   - Windows : Nháy đúp 'Mount-LAN-Windows.bat'",
        "   - macOS   : Nháy đúp 'Mount-LAN-macOS.inetloc' (hoặc 'Mount-LAN-macOS.command')",
        "",
        f"B. KHI LÀM VIỆC TỪ XA QUA INTERNET (DÙNG VPN — Server: \\\\{vpn_ip}):",
        vpn_line,
        "   2. Windows : Nháy đúp 'Mount-VPN-Windows.bat'",
        "      macOS   : Nháy đúp 'Mount-VPN-macOS.inetloc' (hoặc 'Mount-VPN-macOS.command')",
        "",
        f"Thư mục dự án: {share_str}",
        "",
    ]
    return "\r\n".join(lines).encode("utf-8")


def build_client_kit_zip(
    username,
    password,
    user_record,
    projects_list,
    project_meta,
    compute_mode_fn,
    server_ip="10.10.10.1",
    lan_ip="192.168.1.73",
    peer_name="",
    conf_text="",
    qr_svg="",
    extras_dir=None,
):
    authorized_shares = [
        pid
        for pid in projects_list
        if compute_mode_fn(user_record, pid) in ("rw", "ro")
    ]
    peer_conf_name = f"{peer_name}.conf" if (peer_name and conf_text) else ""
    root = f"{username}-storage-kit"

    u_enc = quote(username, safe="")
    p_enc = quote(password, safe="")
    cred = f"{u_enc}:{p_enc}" if password else u_enc

    def inetloc_url(ip_addr):
        if len(authorized_shares) == 1:
            return f"smb://{cred}@{ip_addr}/{authorized_shares[0]}"
        return f"smb://{cred}@{ip_addr}"

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        _zip_write(
            zf,
            f"{root}/README.txt",
            _render_readme(
                username, server_ip, lan_ip, authorized_shares, peer_conf_name
            ),
        )
        if peer_conf_name:
            _zip_write(zf, f"{root}/{peer_conf_name}", conf_text.encode("utf-8"))
            if qr_svg:
                _zip_write(zf, f"{root}/{peer_name}-qr.svg", qr_svg.encode("utf-8"))

        # LAN Direct Scripts (No VPN required)
        if lan_ip:
            _zip_write(
                zf,
                f"{root}/Mount-LAN-Windows.bat",
                _render_windows_bat(username, password, lan_ip, authorized_shares),
            )
            _zip_write(
                zf,
                f"{root}/Mount-LAN-macOS.command",
                _render_macos_command(username, password, lan_ip, authorized_shares),
                executable=True,
            )
            _zip_write(
                zf,
                f"{root}/Mount-LAN-macOS.inetloc",
                _render_inetloc_plist(inetloc_url(lan_ip)),
            )

        # VPN Remote Scripts (10.10.10.1)
        _zip_write(
            zf,
            f"{root}/Mount-VPN-Windows.bat",
            _render_windows_bat(username, password, server_ip, authorized_shares),
        )
        _zip_write(
            zf,
            f"{root}/Mount-VPN-macOS.command",
            _render_macos_command(username, password, server_ip, authorized_shares),
            executable=True,
        )
        _zip_write(
            zf,
            f"{root}/Mount-VPN-macOS.inetloc",
            _render_inetloc_plist(inetloc_url(server_ip)),
        )

    return buf.getvalue()
