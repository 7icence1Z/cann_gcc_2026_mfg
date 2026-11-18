# ============================================================================
#  tools/remote/launch_cannlab.ps1
# ----------------------------------------------------------------------------
#  【来源】上游原文件（权威版本，改逻辑请改那一份）：
#    D:\cann2026\CANNJudge-总库\05-真机与W15-20261019\真机环境\CANNLab-browser-launcher.ps1
#    （2026-10-19 版，4738 B；同目录 打开CANNLab无代理浏览器.bat 只是它的双击入口）
#  【镜像】2026-11-18 镜像到本仓，**逻辑逐行原样复制，未改一个字符**（只在本文件顶端
#          加这段说明）。镜像的理由：让 tools/remote/ 自成一套可交接的工具箱，不必再
#          去 CANNJudge-总库 里翻；代价是上游若改动这里不会自动同步。
#          ⇒ 两份不一致时以**上游为准**，并把上游重新镜像过来。
#
#  它解决什么（上游注释原文摘要）：
#    Chrome 把 cdn-static.gitcode.com 解析到不可达的 CDN 边缘节点（实测
#    58.205.193.77 / .78 → TCP 443 死），CANNLab 的 JS/CSS 全部 ERR_CONNECTION_TIMED_OUT，
#    页面停在空的 Nuxt 骨架 —— 看起来像「平台挂了」。
#
#  原理（三步）：
#    1) 候选池 = 上次缓存的可用 IP ∪ 6 个内置已验证 IP ∪ 系统 DNS 的解析结果；
#    2) 对每个候选做 TLS + SNI 探测（SslStream.AuthenticateAsClient 带真实 SNI，
#       2.5 s 超时），第一个通的写进 %LOCALAPPDATA%\CANNLab\cdn-edge-cache.txt；
#    3) 用 --host-resolver-rules="MAP cdn-static.gitcode.com <好IP>" 拉起一个
#       **独立 profile 的专用 Chrome**（--user-data-dir=%USERPROFILE%\cannlab-chrome），
#       登录态存在那个 profile 里，跨会话保留；同时开 --remote-debugging-port=9222
#       供 tools/remote/cdp.mjs 接管。
#
#  用法：
#    powershell -NoProfile -ExecutionPolicy Bypass -File "D:\cann_gcc_2026_mfg\tools\remote\launch_cannlab.ps1"
#    powershell -NoProfile -ExecutionPolicy Bypass -File "...\launch_cannlab.ps1" -Diagnose     # 只打印探测表
#    powershell -NoProfile -ExecutionPolicy Bypass -File "...\launch_cannlab.ps1" -NoProbe      # 不探测，按系统 DNS 起
#    powershell -NoProfile -ExecutionPolicy Bypass -File "...\launch_cannlab.ps1" -KeepExisting # 只打印命令行
#
#  前置：**必须先关系统代理**（官方手册要求；上游已内置 --no-proxy-server，但系统级代理
#        对 gitcode 其它请求仍然生效）。
#  注：本文件里的 Set-Content 只写一个 ASCII 的 IP 到缓存文件，不涉及任何源文件编码。
# ============================================================================

# ============================================================================
#  CANNLab dedicated no-proxy browser launcher (auto CDN DNS fix)
# ----------------------------------------------------------------------------
#  Symptom this solves:
#    Chrome resolves cdn-static.gitcode.com to an unreachable CDN edge
#    (observed: 58.205.193.77 / .78 -> TCP 443 dead), so every CANNLab
#    JS/CSS request dies with ERR_CONNECTION_TIMED_OUT and the page stays on an
#    empty Nuxt skeleton. Looks like "the platform is broken".
#
#  Verified facts (2026-10-19):
#    - WSL curl -> 200 ; Windows curl -k -> 200 ; known edge IPs -> 200
#    - --disable-quic and --disable-features=DnsOverHttps do NOT help
#    - --host-resolver-rules="MAP cdn-static.gitcode.com <good-ip>" -> 15 ms OK
#
#  Strategy: candidate pool = cached good IP + built-in known-good IPs + system
#  DNS answers; probe TLS/SNI on 443; pin the first reachable one. The winner is
#  cached, so later launches start fast even when system DNS keeps returning a
#  dead edge.
# ============================================================================

param(
    [switch]$NoProbe,
    [switch]$KeepExisting,
    [switch]$Diagnose
)

$ErrorActionPreference = 'SilentlyContinue'

$Domain     = 'cdn-static.gitcode.com'
$Chrome     = 'C:\Program Files\Google\Chrome\Application\chrome.exe'
$ProfileDir = Join-Path $env:USERPROFILE 'cannlab-chrome'
$StartUrl   = 'https://gitcode.com/?tn=cannlab-environment'
$CacheDir   = Join-Path $env:LOCALAPPDATA 'CANNLab'
$CacheFile  = Join-Path $CacheDir 'cdn-edge-cache.txt'

# Edge IPs verified reachable from this machine (safe fallback when DNS lies).
$KnownGood = @(
    '119.147.111.76',
    '183.60.152.179',
    '14.29.44.94',
    '119.147.112.105',
    '183.61.228.76',
    '183.3.202.29'
)

function Test-Tls([string]$ip, [string]$sni, [int]$timeoutMs = 2500) {
    $tcp = New-Object System.Net.Sockets.TcpClient
    try {
        $ar = $tcp.BeginConnect($ip, 443, $null, $null)
        if (-not ($ar.AsyncWaitHandle.WaitOne($timeoutMs, $false) -and $tcp.Connected)) { return $false }
        $cb = [System.Net.Security.RemoteCertificateValidationCallback] { param($s, $c, $ch, $e) $true }
        $ssl = New-Object System.Net.Security.SslStream($tcp.GetStream(), $false, $cb)
        $ssl.AuthenticateAsClient($sni)
        $ok = $ssl.IsAuthenticated
        $ssl.Close()
        return $ok
    } catch { return $false }
    finally { $tcp.Close() }
}

function Get-Candidates {
    $list = New-Object System.Collections.Generic.List[string]
    if (Test-Path $CacheFile) {
        (Get-Content $CacheFile -ErrorAction SilentlyContinue) | ForEach-Object {
            $v = $_.Trim()
            if ($v) { [void]$list.Add($v) }
        }
    }
    foreach ($ip in $KnownGood) { [void]$list.Add($ip) }
    $dnsIps = Resolve-DnsName -Name $Domain -Type A -ErrorAction SilentlyContinue |
              Where-Object { $_.IPAddress } |
              Select-Object -ExpandProperty IPAddress
    foreach ($ip in $dnsIps) { [void]$list.Add($ip) }
    ,($list | Select-Object -Unique)
}

$candidates = Get-Candidates
$chosen = $null
$report = @()

if (-not $NoProbe) {
    foreach ($ip in $candidates) {
        $ok = Test-Tls $ip $Domain
        $report += ('{0,-16} {1}' -f $ip, $(if ($ok) { 'OK' } else { 'dead' }))
        if ($ok -and -not $chosen) { $chosen = $ip }
    }
}

if ($Diagnose) {
    Write-Host "[CANNLab] TLS probe for $Domain :" -ForegroundColor Cyan
    $report | ForEach-Object { Write-Host "  $_" }
    if ($chosen) { Write-Host "[CANNLab] Would pin: $chosen" -ForegroundColor Green }
    else { Write-Host "[CANNLab] No reachable edge found." -ForegroundColor Red }
    return
}

if ($chosen) {
    if (-not (Test-Path $CacheDir)) { New-Item -ItemType Directory -Path $CacheDir -Force | Out-Null }
    Set-Content -Path $CacheFile -Value $chosen -Encoding ASCII
} else {
    Write-Host "[CANNLab] WARNING: no reachable CDN edge; launching with system DNS." -ForegroundColor Yellow
    Write-Host "[CANNLab] Run with -Diagnose to see the probe table." -ForegroundColor Yellow
}

$argLine = @(
    '--no-proxy-server',
    '--remote-debugging-port=9222',
    '--remote-allow-origins=*',
    ('--user-data-dir="{0}"' -f $ProfileDir)
) -join ' '

if ($chosen) {
    $argLine += (' --host-resolver-rules="MAP {0} {1}"' -f $Domain, $chosen)
    Write-Host "[CANNLab] CDN edge pinned to $chosen" -ForegroundColor Green
}

$argLine += (' "{0}"' -f $StartUrl)

if ($KeepExisting) {
    Write-Host "[CANNLab] Would run: `"$Chrome`" $argLine"
    return
}

Write-Host "[CANNLab] Launching dedicated no-proxy Chrome (separate profile)..." -ForegroundColor Cyan
Start-Process -FilePath $Chrome -ArgumentList $argLine
