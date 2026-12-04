#!/usr/bin/env python3
"""Builds personalized Windows & macOS VPN + SMB3 1-click onboarding ZIP kits."""

import datetime
import html
import io
import pathlib
import zipfile
from urllib.parse import quote


def _zip_write(zf, arcname, raw_bytes, executable=False):
    now_tuple = datetime.datetime.now().timetuple()[:6]
    zi = zipfile.ZipInfo(filename=arcname, date_time=now_tuple)
    zi.compress_type = zipfile.ZIP_DEFLATED
    zi.create_system = 3  # UNIX attributes preserved for macOS Finder (.command +x)
    mode = 0o100755 if executable else 0o100644
    zi.external_attr = mode << 16
    zf.writestr(zi, raw_bytes)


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


def _ps_quote(val):
    return "'" + str(val).replace("'", "''") + "'"


def _render_windows_mount_bat(username, server_ip, shares, peer_conf_name):
    ps_shares = ", ".join(_ps_quote(s) for s in shares)
    bat_lines = [
        "@echo off",
        "setlocal",
        "chcp 65001 >nul 2>&1",
        f"title Ket noi O dia Mang Storage Server - {username}",
        'set "SELF_BAT=%~f0"',
        'set "SELF_DIR=%~dp0"',
        (
            'powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "'
            "$raw = [System.IO.File]::ReadAllText($env:SELF_BAT, [System.Text.Encoding]::UTF8); "
            "$m = '# === PS_' + 'PAYLOAD_START ==='; "
            "$p = $raw.LastIndexOf($m); "
            "if ($p -lt 0) { exit 1 }; "
            'Invoke-Expression $raw.Substring($p + $m.Length)"'
        ),
        "exit /b %ERRORLEVEL%",
        "# === PS_PAYLOAD_START ===",
        "[Console]::OutputEncoding = [System.Text.Encoding]::UTF8",
        f"$ServerIP = {_ps_quote(server_ip)}",
        f"$UserName = {_ps_quote(username)}",
        f"$PeerConf = {_ps_quote(peer_conf_name)}",
        f"$DefaultShares = @({ps_shares})",
        "",
        "function Test-StoragePort($ip) {",
        "    $tcp = New-Object System.Net.Sockets.TcpClient",
        "    try {",
        "        $iar = $tcp.BeginConnect($ip, 445, $null, $null)",
        "        return ($iar.AsyncWaitHandle.WaitOne(2500, $false) -and $tcp.Connected)",
        "    } catch {",
        "        return $false",
        "    } finally {",
        "        $tcp.Close()",
        "    }",
        "}",
        "",
        'Write-Host ""',
        'Write-Host "==============================================================" -ForegroundColor Cyan',
        'Write-Host "  KET NOI STORAGE SERVER - TAI KHOAN: $UserName" -ForegroundColor Cyan',
        'Write-Host "==============================================================" -ForegroundColor Cyan',
        'Write-Host "[1/4] Kiem tra ket noi VPN toi $ServerIP:445 ..."',
        "",
        "$reachable = Test-StoragePort $ServerIP",
        "if (-not $reachable -and $PeerConf) {",
        '    $confCandidate = Join-Path $env:SELF_DIR "..\\1-VPN-WireGuard\\$PeerConf"',
        '    $wgExe = Join-Path $env:ProgramFiles "WireGuard\\wireguard.exe"',
        "    if ((Test-Path -LiteralPath $confCandidate) -and (Test-Path -LiteralPath $wgExe)) {",
        '        $ans = Read-Host "VPN chua bat. Tu dong kich hoat WireGuard ($PeerConf) ngay bay gio? [Y/n]"',
        '        if ([string]::IsNullOrWhiteSpace($ans) -or $ans -match "^[Yy]") {',
        "            try {",
        "                $fullConf = (Resolve-Path -LiteralPath $confCandidate).Path",
        '                Start-Process -FilePath $wgExe -ArgumentList "/installtunnelservice", $fullConf -Verb RunAs -Wait',
        '                Write-Host "      Dang doi ket noi VPN khoi dong..." -ForegroundColor Yellow',
        "                for ($i = 0; $i -lt 8; $i++) {",
        "                    Start-Sleep -Seconds 1",
        "                    if (Test-StoragePort $ServerIP) { $reachable = $true; break }",
        "                }",
        "            } catch {",
        '                Write-Host "      Khong the tu dong bat dich vu WireGuard. Vui long bat thu cong trong ung dung WireGuard." -ForegroundColor Yellow',
        "            }",
        "        }",
        "    }",
        "}",
        "",
        "if (-not $reachable) {",
        '    Write-Host ""',
        '    Write-Host "[!] CHUA KET NOI DUOC TOI STORAGE SERVER QUA VPN ($ServerIP:445)." -ForegroundColor Red',
        '    Write-Host "    Huong dan nhanh:" -ForegroundColor Yellow',
        '    Write-Host "    1. Cai dat WireGuard neu chua co: https://www.wireguard.com/install/"',
        "    if ($PeerConf) {",
        '        Write-Host "    2. Mo WireGuard -> Import tunnel(s) from file -> Chon: 1-VPN-WireGuard\\$PeerConf"',
        "    } else {",
        '        Write-Host "    2. Mo WireGuard -> Import file cau hinh VPN (.conf) cua ban"',
        "    }",
        '    Write-Host "    3. Bam [Activate] de bat VPN, sau do nhay dup lai file nay!"',
        '    Write-Host ""',
        '    Read-Host "Nhan Enter de dong cua so"',
        "    exit 1",
        "}",
        'Write-Host "      [OK] Ket noi VPN san sang ($ServerIP:445)." -ForegroundColor Green',
        "",
        'Write-Host "[2/4] Xac thuc tai khoan SMB ($UserName) ..."',
        '& net.exe use "\\\\$ServerIP\\IPC$" 2>$null | Out-Null',
        "$authed = ($LASTEXITCODE -eq 0)",
        "for ($try = 1; (-not $authed) -and ($try -le 3); $try++) {",
        '    $sec = Read-Host "      Nhap mat khau Storage (SMB) cho \'$UserName\'" -AsSecureString',
        "    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec)",
        "    try {",
        "        $plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)",
        "    } finally {",
        "        [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)",
        "    }",
        "    if ([string]::IsNullOrEmpty($plain)) { continue }",
        '    & net.exe use "\\\\$ServerIP\\IPC$" /delete /y 2>$null | Out-Null',
        '    & cmdkey.exe "/add:$ServerIP" "/user:$ServerIP\\$UserName" "/pass:$plain" | Out-Null',
        '    & net.exe use "\\\\$ServerIP\\IPC$" 2>$null | Out-Null',
        "    if ($LASTEXITCODE -eq 0) {",
        "        $authed = $true",
        '        Write-Host "      [OK] Da xac thuc va luu thong tin dang nhap vao Windows Credential Manager." -ForegroundColor Green',
        "    } else {",
        '        & cmdkey.exe "/delete:$ServerIP" 2>$null | Out-Null',
        '        Write-Host "      [!] Mat khau khong dung hoac tai khoan dang bi tam khoa. Vui long thu lai!" -ForegroundColor Red',
        "    }",
        "}",
        "if (-not $authed) {",
        '    Read-Host "Xac thuc that bai. Nhan Enter de dong"',
        "    exit 1",
        "}",
        "",
        'Write-Host "[3/4] Gan o dia mang (Map Network Drives) ..."',
        "$sharesToMount = New-Object System.Collections.Generic.List[string]",
        '$viewOut = & net.exe view "\\\\$ServerIP" 2>$null',
        "if ($LASTEXITCODE -eq 0 -and $viewOut) {",
        "    foreach ($ln in $viewOut) {",
        '        if ($ln -match "^(\\S+)\\s+Disk\\b") {',
        "            $sName = $Matches[1]",
        '            if ($sName -notmatch "\\$$" -and -not $sharesToMount.Contains($sName)) {',
        "                $sharesToMount.Add($sName)",
        "            }",
        "        }",
        "    }",
        "}",
        "foreach ($s in $DefaultShares) {",
        "    if ($s -and -not $sharesToMount.Contains($s)) { $sharesToMount.Add($s) }",
        "}",
        "",
        "$usedLetters = @{}",
        "$existingMap = @{}",
        "Get-PSDrive -PSProvider FileSystem | ForEach-Object {",
        "    $usedLetters[$_.Name.ToUpper()] = $true",
        "    if ($_.DisplayRoot) { $existingMap[$_.DisplayRoot.TrimEnd('\\').ToUpper()] = $_.Name.ToUpper() }",
        "}",
        "$candidateLetters = @('Z','Y','X','W','V','U','T','S','R','Q','P','O','N','M','L','K','J','I','H','G')",
        "$mountedCount = 0",
        "foreach ($share in $sharesToMount) {",
        '    $unc = "\\\\$ServerIP\\$share"',
        "    $upperUnc = $unc.ToUpper()",
        "    if ($existingMap.ContainsKey($upperUnc)) {",
        "        $drv = $existingMap[$upperUnc]",
        '        Write-Host "      [OK] O dia ${drv}: -> $unc (da san sang)" -ForegroundColor Green',
        "        $mountedCount++",
        "        continue",
        "    }",
        "    $freeLetter = $candidateLetters | Where-Object { -not $usedLetters.ContainsKey($_) } | Select-Object -First 1",
        "    if (-not $freeLetter) { break }",
        '    & net.exe use "${freeLetter}:" $unc /persistent:yes 2>$null | Out-Null',
        "    if ($LASTEXITCODE -eq 0) {",
        "        $usedLetters[$freeLetter] = $true",
        '        Write-Host "      [OK] Da gan o dia ${freeLetter}: -> $unc" -ForegroundColor Green',
        "        $mountedCount++",
        "    } else {",
        '        Write-Host "      [!] Khong co quyen truy cap hoac khong the gan $unc" -ForegroundColor Yellow',
        "    }",
        "}",
        "if ($sharesToMount.Count -eq 0) {",
        '    Write-Host "      [i] Tai khoan hien chua duoc gan thu muc du an SMB nao." -ForegroundColor Yellow',
        "}",
        "",
        'Write-Host "[4/4] Tao bieu tuong ngoai Desktop & mo File Explorer ..."',
        "try {",
        '    $desk = [Environment]::GetFolderPath("Desktop")',
        '    $lnkPath = Join-Path $desk "Storage Server ($UserName).lnk"',
        "    $wsh = New-Object -ComObject WScript.Shell",
        "    $sc = $wsh.CreateShortcut($lnkPath)",
        '    $sc.TargetPath = "$env:SystemRoot\\explorer.exe"',
        '    $sc.Arguments = "\\\\$ServerIP"',
        '    $sc.Description = "Mo nhanh Storage Server ($UserName)"',
        '    $sc.IconLocation = "$env:SystemRoot\\System32\\imageres.dll,137"',
        "    $sc.Save()",
        '    Write-Host "      [OK] Da tao shortcut Desktop: Storage Server ($UserName)" -ForegroundColor Green',
        "} catch {}",
        "",
        'Start-Process explorer.exe -ArgumentList "\\\\$ServerIP"',
        'Write-Host ""',
        'Write-Host "HOAN TAT! Cac o dia du an da duoc mo trong File Explorer." -ForegroundColor Green',
        'Read-Host "Nhan Enter de dong cua so"',
        "",
    ]
    return "\r\n".join(bat_lines).encode("utf-8")


def _render_windows_reset_bat(username, server_ip):
    lines = [
        "@echo off",
        "setlocal",
        "chcp 65001 >nul 2>&1",
        f"title Xoa Mat Khau SMB Da Luu - {username}",
        f"echo Dang ngat ket noi cu va xoa mat khau da luu cho {server_ip} ...",
        f'for /f "tokens=2" %%d in (\'net use ^| findstr /i "\\\\{server_ip}\\"\') do net use %%d /delete /y >nul 2>&1',
        f'net use "\\\\{server_ip}\\IPC$" /delete /y >nul 2>&1',
        f'cmdkey /delete:{server_ip} >nul 2>&1',
        "echo [OK] Da xoa thong tin dang nhap cu. Hay nhay dup Mount-Storage-Windows.bat de nhap mat khau moi!",
        "pause",
        "",
    ]
    return "\r\n".join(lines).encode("utf-8")


def _render_macos_mount_command(username, server_ip, shares, peer_conf_name):
    url_user = quote(username, safe="")
    quoted_shares = " ".join(f'"{s}"' for s in shares)
    lines = [
        "#!/bin/bash",
        "set -u",
        'SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"',
        f'SERVER_IP="{server_ip}"',
        f'USER_NAME="{username}"',
        f'URL_USER="{url_user}"',
        f'PEER_CONF="{peer_conf_name}"',
        f"SHARES=({quoted_shares})",
        "",
        'echo "=============================================================="',
        'echo "  KET NOI STORAGE SERVER (macOS) - TAI KHOAN: ${USER_NAME}"',
        'echo "=============================================================="',
        'echo "[1/2] Kiem tra ket noi VPN toi ${SERVER_IP}:445 ..."',
        "",
        'if ! nc -z -G 3 "${SERVER_IP}" 445 >/dev/null 2>&1; then',
        '    echo ""',
        '    echo "[!] CHUA KET NOI VPN WIREGUARD (khong the ket noi ${SERVER_IP}:445)."',
        '    echo "    1. Cai dat ung dung WireGuard tu Mac App Store."',
        '    if [[ -n "${PEER_CONF}" ]]; then',
        '        echo "    2. Import file: 1-VPN-WireGuard/${PEER_CONF} -> Bam [Activate]."',
        '        CONF_PATH="${SCRIPT_DIR}/../1-VPN-WireGuard/${PEER_CONF}"',
        '        [[ -f "${CONF_PATH}" ]] && open -R "${CONF_PATH}" >/dev/null 2>&1 || true',
        "    else",
        '        echo "    2. Import file cau hinh VPN (.conf) -> Bam [Activate]."',
        "    fi",
        '    echo "    3. Sau khi bat VPN, nhay dup lai file nay!"',
        "    osascript -e 'display alert \"Chưa bật VPN WireGuard\" message \"Vui lòng mở ứng dụng WireGuard, Import file cấu hình trong thư mục 1-VPN-WireGuard và bấm Activate trước khi mở ổ đĩa!\" as warning' >/dev/null 2>&1 || true",
        '    echo ""',
        '    read -r -p "Nhan Enter de dong cua so..." _',
        "    exit 1",
        "fi",
        "",
        'echo "      [OK] Ket noi VPN san sang!"',
        'echo "[2/2] Dang mo o dia mang tren Finder (tich chon Remember password in my keychain)..."',
        "",
        "if [[ ${#SHARES[@]} -eq 0 ]]; then",
        '    open "smb://${URL_USER}@${SERVER_IP}"',
        "else",
        '    for s in "${SHARES[@]}"; do',
        '        echo "      -> Mo smb://${USER_NAME}@${SERVER_IP}/${s}"',
        '        open "smb://${URL_USER}@${SERVER_IP}/${s}"',
        "        sleep 0.4",
        "    done",
        "fi",
        "",
        'echo ""',
        'echo "HOAN TAT! Cac thu muc du an da duoc hien thi trong Finder (Locations / Volumes)."',
        "sleep 1",
        "",
    ]
    return "\n".join(lines).encode("utf-8")


def _render_readme_txt(username, server_ip, share_rows, peer_conf_name):
    share_lines = (
        [
            f"  - {sid:<10} [{mode.upper():<2}]  {desc}"
            for sid, mode, desc in share_rows
        ]
        if share_rows
        else ["  (Hiện chưa gán thư mục dự án SMB nào — Quản trị viên có thể cấp thêm trên Portal)"]
    )
    vpn_step = (
        f"Mở WireGuard -> Chọn 'Import tunnel(s) from file' -> Chọn file:\r\n"
        f"     1-VPN-WireGuard\\{peer_conf_name}  --> Bấm [Activate] để bật VPN."
        if peer_conf_name
        else "Mở WireGuard -> Import file .conf do Quản trị viên cấp -> Bấm [Activate]."
    )
    lines = [
        "======================================================================",
        f"  BỘ CÀI ĐẶT NHANH STORAGE SERVER — TÀI KHOAN: {username}",
        "======================================================================",
        "",
        f"  • Tài khoản SMB : {username}",
        "  • Mật khẩu SMB  : (Nhập mật khẩu do Quản trị viên cung cấp)",
        f"  • Địa chỉ Server: \\\\{server_ip} (Windows)  |  smb://{username}@{server_ip} (macOS)",
        "",
        "  Các thư mục được phân quyền hiện tại:",
        *share_lines,
        "",
        "----------------------------------------------------------------------",
        "BƯỚC 1: CÀI ĐẶT & BẬT VPN WIREGUARD (CHỈ CẦN CÀI LẦN ĐẦU)",
        "----------------------------------------------------------------------",
        "  1. Tải & cài đặt ứng dụng WireGuard chính thức:",
        "     - Windows : https://www.wireguard.com/install/",
        "     - macOS   : Tải 'WireGuard' miễn phí trên Mac App Store",
        "     - Mobile  : Tải 'WireGuard' trên App Store / Google Play (quét file QR .svg)",
        f"  2. {vpn_step}",
        "     (VPN dùng chế độ Split-Tunnel: mạng Internet cá nhân vẫn đi trực tiếp,",
        "      không làm chậm tốc độ lướt web / họp trực tuyến của bạn.)",
        "",
        "----------------------------------------------------------------------",
        "BƯỚC 2A: DÀNH CHO MÁY WINDOWS 10 / WINDOWS 11 (1-CLICK MOUNT)",
        "----------------------------------------------------------------------",
        "  1. Giải nén toàn bộ file .zip này ra một thư mục (ví dụ Desktop/Downloads).",
        "  2. Mở thư mục '2-Windows' -> Nháy đúp vào 'Mount-Storage-Windows.bat'.",
        "  3. Nhập mật khẩu SMB của bạn 1 lần duy nhất:",
        "     - Script tự động lưu vào Windows Credential Manager,",
        "     - Tự động gắn các thư mục dự án thành ổ đĩa mạng (Z:, Y:, X:...),",
        f"     - Tự tạo biểu tượng 'Storage Server ({username})' ngoài màn hình Desktop!",
        "  * Lưu ý: Nếu sau này bạn đổi mật khẩu SMB, chỉ cần chạy 'Reset-SMB-Password.bat'.",
        "",
        "----------------------------------------------------------------------",
        "BƯỚC 2B: DÀNH CHO MÁY MACOS (MACBOOK / IMAC)",
        "----------------------------------------------------------------------",
        "  Cách 1 (Khuyên dùng — 1 click mở ngay trong Finder, không hỏi Gatekeeper):",
        "    - Mở thư mục '3-macOS' -> Nháy đúp vào '1-Click-Open-Storage.inetloc'",
        "      (hoặc nháy đúp trực tiếp từng dự án như 'PRJ001.inetloc').",
        "    - Nhập mật khẩu SMB -> Tích chọn 'Remember this password in my keychain' -> Connect!",
        "",
        "  Cách 2 (Mở đồng loạt tất cả ổ đĩa dự án):",
        "    - Nháy đúp 'Mount-All-Shares.command' (nếu macOS hỏi bảo mật lần đầu:",
        "      giữ phím Control + Click chuột phải vào file -> Chọn Open -> Open).",
        "======================================================================",
        "",
    ]
    return "\r\n".join(lines).encode("utf-8")


def build_client_kit_zip(
    username,
    user_record,
    projects_list,
    project_meta,
    compute_mode_fn,
    server_ip="10.10.10.1",
    peer_name="",
    conf_text="",
    qr_svg="",
    extras_dir=None,
):
    meta_map = project_meta or {}
    share_rows = []
    for pid in projects_list:
        m = compute_mode_fn(user_record, pid)
        if m in ("rw", "ro"):
            desc = str((meta_map.get(pid) or {}).get("description") or "").strip()
            share_rows.append((pid, m, desc))

    authorized_shares = [sid for sid, _, _ in share_rows]
    peer_conf_name = f"{peer_name}.conf" if (peer_name and conf_text) else ""
    root = f"{username}-storage-kit"
    url_user = quote(username, safe="")

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        _zip_write(
            zf,
            f"{root}/HUONG-DAN-KET-NOI.txt",
            _render_readme_txt(username, server_ip, share_rows, peer_conf_name),
        )

        if peer_conf_name:
            _zip_write(
                zf,
                f"{root}/1-VPN-WireGuard/{peer_conf_name}",
                conf_text.encode("utf-8"),
            )
            if qr_svg:
                _zip_write(
                    zf,
                    f"{root}/1-VPN-WireGuard/{peer_name}-mobile-qr.svg",
                    qr_svg.encode("utf-8"),
                )

        _zip_write(
            zf,
            f"{root}/2-Windows/Mount-Storage-Windows.bat",
            _render_windows_mount_bat(
                username, server_ip, authorized_shares, peer_conf_name
            ),
        )
        _zip_write(
            zf,
            f"{root}/2-Windows/Reset-SMB-Password.bat",
            _render_windows_reset_bat(username, server_ip),
        )

        _zip_write(
            zf,
            f"{root}/3-macOS/1-Click-Open-Storage.inetloc",
            _render_inetloc_plist(f"smb://{url_user}@{server_ip}"),
        )
        for sid in authorized_shares:
            _zip_write(
                zf,
                f"{root}/3-macOS/{sid}.inetloc",
                _render_inetloc_plist(f"smb://{url_user}@{server_ip}/{sid}"),
            )
        _zip_write(
            zf,
            f"{root}/3-macOS/Mount-All-Shares.command",
            _render_macos_mount_command(
                username, server_ip, authorized_shares, peer_conf_name
            ),
            executable=True,
        )

        if extras_dir:
            ep = pathlib.Path(extras_dir)
            if ep.is_dir():
                total_extra = 0
                for item in sorted(ep.iterdir()):
                    if item.is_file() and not item.name.startswith("."):
                        try:
                            sz = item.stat().st_size
                            if sz <= 25 * 1024 * 1024 and (total_extra + sz) <= 50 * 1024 * 1024:
                                _zip_write(
                                    zf,
                                    f"{root}/4-Extras/{item.name}",
                                    item.read_bytes(),
                                )
                                total_extra += sz
                        except OSError:
                            continue

    return buf.getvalue()
