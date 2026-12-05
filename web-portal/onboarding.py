#!/usr/bin/env python3
"""Builds 1-click Windows & macOS LAN + VPN single virtual drive (STORAGE) ZIP kits with Win32 Vault / Keychain reboot persistence."""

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


_WINCRED_CSHARP = [
    "$credCode = @'",
    "using System;",
    "using System.Runtime.InteropServices;",
    "using System.Text;",
    "public static class WinCred {",
    "    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]",
    "    private struct CREDENTIAL {",
    "        public uint Flags;",
    "        public uint Type;",
    "        public string TargetName;",
    "        public string Comment;",
    "        public System.Runtime.InteropServices.ComTypes.FILETIME LastWritten;",
    "        public uint CredentialBlobSize;",
    "        public IntPtr CredentialBlob;",
    "        public uint Persist;",
    "        public uint AttributeCount;",
    "        public IntPtr Attributes;",
    "        public string TargetAlias;",
    "        public string UserName;",
    "    }",
    '    [DllImport("advapi32.dll", EntryPoint = "CredWriteW", CharSet = CharSet.Unicode, SetLastError = true)]',
    "    private static extern bool CredWrite([In] ref CREDENTIAL userCredential, [In] uint flags);",
    "    public static void Save(string target, string user, string password) {",
    '        byte[] bytes = Encoding.Unicode.GetBytes(password ?? "");',
    "        IntPtr blob = Marshal.AllocCoTaskMem(bytes.Length);",
    "        try {",
    "            Marshal.Copy(bytes, 0, blob, bytes.Length);",
    "            CREDENTIAL cred = new CREDENTIAL();",
    "            cred.Type = 2; // CRED_TYPE_DOMAIN_PASSWORD",
    "            cred.TargetName = target;",
    "            cred.UserName = user;",
    "            cred.CredentialBlobSize = (uint)bytes.Length;",
    "            cred.CredentialBlob = blob;",
    "            cred.Persist = 3; // CRED_PERSIST_ENTERPRISE",
    "            CredWrite(ref cred, 0);",
    "        } finally {",
    "            Marshal.FreeCoTaskMem(blob);",
    "        }",
    "    }",
    "}",
    "'@",
    'if (-not ("WinCred" -as [type])) { Add-Type -TypeDefinition $credCode -Language CSharp }',
]


def _render_windows_remount_ps1(username, password, primary_ip, all_ips):
    save_calls = [
        f"[WinCred]::Save({_ps_quote(ip)}, {_ps_quote(ip + chr(92) + username)}, $pass)"
        for ip in all_ips
        if ip
    ]
    lines = [
        *_WINCRED_CSHARP,
        f"$ip = {_ps_quote(primary_ip)}",
        f"$user = {_ps_quote(username)}",
        f"$pass = {_ps_quote(password)}",
        f'$unc = "\\\\$ip\\{UNIFIED_SHARE}"',
        *save_calls,
        '$drvFile = Join-Path $env:LOCALAPPDATA "StorageClient\\drive.txt"',
        '$drv = if (Test-Path -LiteralPath $drvFile) { (Get-Content -LiteralPath $drvFile -Raw).Trim() } else { "Z:" }',
        "for ($i = 0; $i -lt 45; $i++) {",
        "    $t = New-Object System.Net.Sockets.TcpClient",
        "    try { $ar = $t.BeginConnect($ip, 445, $null, $null); $ok = $ar.AsyncWaitHandle.WaitOne(1500, $false) -and $t.Connected } catch { $ok = $false } finally { $t.Close() }",
        "    if ($ok) {",
        '        if (-not (Test-Path -LiteralPath "$drv\\")) {',
        "            & net.exe use $drv /delete /y 2>$null | Out-Null",
        "            & net.exe use $drv $unc /persistent:yes 2>$null | Out-Null",
        "            if ($LASTEXITCODE -ne 0) {",
        '                & net.exe use $drv $unc $pass "/user:$ip\\$user" /persistent:yes 2>$null | Out-Null',
        "            }",
        "        }",
        "        break",
        "    }",
        "    Start-Sleep -Seconds 2",
        "}",
    ]
    return "\r\n".join(lines)


def _render_windows_bat(username, password, target_ip, all_ips):
    save_calls = [
        f"[WinCred]::Save({_ps_quote(ip)}, {_ps_quote(ip + chr(92) + username)}, $pass)"
        for ip in all_ips
        if ip
    ]
    remount_script = _render_windows_remount_ps1(
        username, password, target_ip, all_ips
    )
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
        *_WINCRED_CSHARP,
        f"$ip = {_ps_quote(target_ip)}",
        f"$user = {_ps_quote(username)}",
        f"$pass = {_ps_quote(password)}",
        f'$unc = "\\\\$ip\\{UNIFIED_SHARE}"',
        "",
        "# 1. Write enterprise credentials directly to Windows Credential Manager Vault (CredWriteW)",
        *save_calls,
        "",
        "# 2. Clean stale sessions and map single virtual drive Z: using saved Vault credentials",
        'Get-SmbMapping -ErrorAction SilentlyContinue | Where-Object { $_.RemotePath -like "\\\\$ip\\*" -and $_.RemotePath -ne $unc } | Remove-SmbMapping -Force -UpdateProfile -ErrorAction SilentlyContinue',
        '& net.exe use "\\\\$ip\\IPC$" /delete /y 2>$null | Out-Null',
        '$zDrive = Get-PSDrive -Name Z -PSProvider FileSystem -ErrorAction SilentlyContinue',
        f'if ($zDrive -and $zDrive.DisplayRoot -and ($zDrive.DisplayRoot -ne $unc -or -not (Test-Path -LiteralPath "Z:\\"))) {{',
        '    Remove-SmbMapping -LocalPath "Z:" -Force -UpdateProfile -ErrorAction SilentlyContinue',
        '    & net.exe use Z: /delete /y 2>$null | Out-Null',
        "}",
        '$existing = Get-PSDrive -PSProvider FileSystem | Where-Object { $_.DisplayRoot -eq $unc -and (Test-Path -LiteralPath ($_.Name + ":\\")) } | Select-Object -First 1',
        "if ($existing) {",
        '    $drv = $existing.Name + ":"',
        "} else {",
        "    $used = (Get-PSDrive -PSProvider FileSystem).Name",
        "    $letter = @('Z','Y','X','W','V','U','T','S','R','Q','P') | Where-Object { $used -notcontains $_ } | Select-Object -First 1",
        '    $drv = "${letter}:"',
        "    & net.exe use $drv /delete /y 2>$null | Out-Null",
        "    & net.exe use $drv $unc /persistent:yes 2>$null | Out-Null",
        "    if ($LASTEXITCODE -ne 0) {",
        '        & net.exe use $drv $unc $pass "/user:$ip\\$user" /persistent:yes | Out-Null',
        "    }",
        "}",
        "",
        "# 3. Install silent Windows Startup auto-reconnect (zero password prompts after restart)",
        "try {",
        '    $appDir = Join-Path $env:LOCALAPPDATA "StorageClient"',
        "    New-Item -ItemType Directory -Path $appDir -Force | Out-Null",
        '    [System.IO.File]::WriteAllText((Join-Path $appDir "drive.txt"), $drv, [System.Text.Encoding]::ASCII)',
        '    $remountPs1 = Join-Path $appDir "remount.ps1"',
        f"    $remountContent = {_ps_quote(remount_script)}",
        "    [System.IO.File]::WriteAllText($remountPs1, $remountContent, [System.Text.Encoding]::UTF8)",
        '    $startupDir = [Environment]::GetFolderPath("Startup")',
        '    $vbsPath = Join-Path $startupDir "Storage-AutoMount.vbs"',
        '    $vbsBody = "CreateObject(""WScript.Shell"").Run ""powershell.exe -NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File """"" + $remountPs1 + """"""", 0, False"',
        "    [System.IO.File]::WriteAllText($vbsPath, $vbsBody, [System.Text.Encoding]::ASCII)",
        "} catch {}",
        "",
        "try {",
        '    (New-Object -ComObject Shell.Application).NameSpace("$drv\\").Self.Name = "Storage ($user)"',
        "} catch {}",
        'Start-Process explorer.exe -ArgumentList "$drv\\"',
        "",
    ]
    return "\r\n".join(lines).encode("utf-8")


def _render_macos_command(username, password, target_ip, all_ips):
    u_enc = quote(username, safe="")
    p_enc = quote(password, safe="")
    cred = f"{u_enc}:{p_enc}" if password else u_enc
    url = f"smb://{cred}@{target_ip}/{UNIFIED_SHARE}"
    plist_label = "com.storage.automount"
    escaped_url = html.escape(url, quote=True)
    keychain_cmds = [
        f'  security add-internet-password -U -a "$USER_NAME" -s {_sh_single_quote(ip)} -r "smb " -w "$RAW_PASS" >/dev/null 2>&1 || true'
        for ip in all_ips
        if ip
    ]
    lines = [
        "#!/bin/bash",
        f"USER_NAME={_sh_single_quote(username)}",
        f"RAW_PASS={_sh_single_quote(password)}",
        f"SMB_URL={_sh_single_quote(url)}",
        "",
        "# 1. Save SMB password permanently in macOS Login Keychain",
        'if [ -n "$RAW_PASS" ]; then',
        *keychain_cmds,
        "fi",
        "",
        "# 2. Configure macOS LaunchAgent to auto-mount silently after restart",
        'LA_DIR="$HOME/Library/LaunchAgents"',
        f'LA_PLIST="$LA_DIR/{plist_label}.plist"',
        'mkdir -p "$LA_DIR"',
        'cat >"$LA_PLIST" <<EOF',
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">',
        '<plist version="1.0">',
        "<dict>",
        "\t<key>Label</key>",
        f"\t<string>{plist_label}</string>",
        "\t<key>ProgramArguments</key>",
        "\t<array>",
        "\t\t<string>/bin/sh</string>",
        "\t\t<string>-c</string>",
        f"\t\t<string>for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15; do nc -z -G 2 {target_ip} 445 &gt;/dev/null 2&gt;&amp;1 &amp;&amp; open -g '{escaped_url}' &amp;&amp; exit 0; sleep 2; done</string>",
        "\t</array>",
        "\t<key>RunAtLoad</key>",
        "\t<true/>",
        "</dict>",
        "</plist>",
        "EOF",
        "",
        "# 3. Mount virtual drive now",
        'open "$SMB_URL"',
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
        "(Gắn thành 1 ổ đĩa ảo duy nhất Z:\\ trên Windows hoặc /Volumes/STORAGE trên macOS.",
        " Đã lưu trực tiếp mật khẩu vào Windows Credential Vault (CredWriteW) / macOS Keychain",
        " và tự động kết nối ngầm sau khi Restart máy — KHÔNG bao giờ hỏi lại mật khẩu!)",
        "",
        f"A. TRONG MẠNG LAN VĂN PHÒNG (KHÔNG CẦN VPN — \\\\{lan_ip}\\{UNIFIED_SHARE}):",
        "   - Windows : Nháy đúp 'Mount-LAN-Windows.bat'  --> Gắn ổ đĩa ảo Z: & tự nhớ sau khi Restart",
        "   - macOS   : Nháy đúp 'Mount-LAN-macOS.command' (lưu Keychain + tự mount khi Restart)",
        "",
        f"B. LÀM VIỆC TỪ XA QUA INTERNET (DÙNG VPN — \\\\{vpn_ip}\\{UNIFIED_SHARE}):",
        vpn_line,
        "   2. Windows : Nháy đúp 'Mount-VPN-Windows.bat'  --> Gắn ổ đĩa ảo Z: & tự nhớ sau khi Restart",
        "      macOS   : Nháy đúp 'Mount-VPN-macOS.command' (lưu Keychain + tự mount khi Restart)",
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
    all_ips = list(dict.fromkeys([ip for ip in (lan_ip, server_ip) if ip]))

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
                _render_windows_bat(username, password, lan_ip, all_ips),
            )
            _zip_write(
                zf,
                f"{root}/Mount-LAN-macOS.command",
                _render_macos_command(username, password, lan_ip, all_ips),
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
            _render_windows_bat(username, password, server_ip, all_ips),
        )
        _zip_write(
            zf,
            f"{root}/Mount-VPN-macOS.command",
            _render_macos_command(username, password, server_ip, all_ips),
            executable=True,
        )
        _zip_write(
            zf,
            f"{root}/Mount-VPN-macOS.inetloc",
            _render_inetloc_plist(f"smb://{cred}@{server_ip}/{UNIFIED_SHARE}"),
        )

    return buf.getvalue()
