#!/usr/bin/env python3
"""Builds 1-click Windows & macOS LAN + VPN single virtual drive (STORAGE) ZIP kits."""

import datetime
import html
import io
import zipfile
from urllib.parse import quote

UNIFIED_SHARE = "STORAGE"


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


def _render_windows_bat(username, password, target_ip):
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
        f'$unc = "\\\\$ip\\{UNIFIED_SHARE}"',
        "",
        '& cmdkey.exe "/add:$ip" "/user:$ip\\$user" "/pass:$pass" | Out-Null',
        'Get-SmbMapping -ErrorAction SilentlyContinue | Where-Object { $_.RemotePath -like "\\\\$ip\\*" -and $_.RemotePath -ne $unc } | Remove-SmbMapping -Force -ErrorAction SilentlyContinue',
        '$zDrive = Get-PSDrive -Name Z -PSProvider FileSystem -ErrorAction SilentlyContinue',
        f'if ($zDrive -and $zDrive.DisplayRoot -and $zDrive.DisplayRoot -ne $unc -and $zDrive.DisplayRoot -like "*\\{UNIFIED_SHARE}") {{',
        '    & net.exe use Z: /delete /y 2>$null | Out-Null',
        "}",
        "$existing = Get-PSDrive -PSProvider FileSystem | Where-Object { $_.DisplayRoot -eq $unc } | Select-Object -First 1",
        "if ($existing) {",
        '    $drv = $existing.Name + ":"',
        "} else {",
        "    $used = (Get-PSDrive -PSProvider FileSystem).Name",
        "    $letter = @('Z','Y','X','W','V','U','T','S','R','Q','P') | Where-Object { $used -notcontains $_ } | Select-Object -First 1",
        '    $drv = "${letter}:"',
        '    & net.exe use $drv $unc $pass "/user:$ip\\$user" /persistent:yes | Out-Null',
        "}",
        "try {",
        '    (New-Object -ComObject Shell.Application).NameSpace("$drv\\").Self.Name = "Storage ($user)"',
        "} catch {}",
        'Start-Process explorer.exe -ArgumentList "$drv\\"',
        "",
    ]
    return "\r\n".join(lines).encode("utf-8")


def _render_macos_command(username, password, target_ip):
    u_enc = quote(username, safe="")
    p_enc = quote(password, safe="")
    cred = f"{u_enc}:{p_enc}" if password else u_enc
    url = f"smb://{cred}@{target_ip}/{UNIFIED_SHARE}"
    lines = [
        "#!/bin/bash",
        f"open {_sh_single_quote(url)}",
        "",
    ]
    return "\n".join(lines).encode("utf-8")


def _render_readme(username, vpn_ip, lan_ip, shares, peer_conf_name):
    share_str = ", ".join(shares) if shares else "(Tự động cập nhật theo phân quyền)"
    vpn_line = (
        f"   1. Mở WireGuard -> Import file '{peer_conf_name}' -> Bấm Activate."
        if peer_conf_name
        else "   1. Bật kết nối VPN WireGuard của bạn."
    )
    lines = [
        f"=== Ổ ĐĨA MẠNG STORAGE SERVER ({username}) ===",
        "(Gắn thành 1 ổ đĩa ảo duy nhất Z:\\ trên Windows hoặc /Volumes/STORAGE trên macOS,",
        " tự động ẩn/hiện các thư mục dự án ngay lập tức khi Admin phân quyền)",
        "",
        f"A. TRONG MẠNG LAN VĂN PHÒNG (KHÔNG CẦN VPN — \\\\{lan_ip}\\{UNIFIED_SHARE}):",
        "   - Windows : Nháy đúp 'Mount-LAN-Windows.bat'  --> Gắn ổ đĩa ảo Z:",
        "   - macOS   : Nháy đúp 'Mount-LAN-macOS.inetloc' (hoặc 'Mount-LAN-macOS.command')",
        "",
        f"B. LÀM VIỆC TỪ XA QUA INTERNET (DÙNG VPN — \\\\{vpn_ip}\\{UNIFIED_SHARE}):",
        vpn_line,
        "   2. Windows : Nháy đúp 'Mount-VPN-Windows.bat'  --> Gắn ổ đĩa ảo Z:",
        "      macOS   : Nháy đúp 'Mount-VPN-macOS.inetloc' (hoặc 'Mount-VPN-macOS.command')",
        "",
        f"Dự án hiện có quyền: {share_str}",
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

        if lan_ip:
            _zip_write(
                zf,
                f"{root}/Mount-LAN-Windows.bat",
                _render_windows_bat(username, password, lan_ip),
            )
            _zip_write(
                zf,
                f"{root}/Mount-LAN-macOS.command",
                _render_macos_command(username, password, lan_ip),
                executable=True,
            )
            _zip_write(
                zf,
                f"{root}/Mount-LAN-macOS.inetloc",
                _render_inetloc_plist(f"smb://{cred}@{lan_ip}/{UNIFIED_SHARE}"),
            )

        _zip_write(
            zf,
            f"{root}/Mount-VPN-Windows.bat",
            _render_windows_bat(username, password, server_ip),
        )
        _zip_write(
            zf,
            f"{root}/Mount-VPN-macOS.command",
            _render_macos_command(username, password, server_ip),
            executable=True,
        )
        _zip_write(
            zf,
            f"{root}/Mount-VPN-macOS.inetloc",
            _render_inetloc_plist(f"smb://{cred}@{server_ip}/{UNIFIED_SHARE}"),
        )

    return buf.getvalue()
