# 在用户的桌面上开一个**看得见、且会进 picker** 的 Codex 交互会话。
#
# 为什么需要它：`codex exec`（无头）写下的 rollout 是 `originator=codex_exec/source=exec`，
# `codex resume` 的 picker 只列交互会话 ⇒ 用户在列表里看不到。
# 用 Start-Process 不带重定向（走 ShellExecute）会新开一个真 TTY 的控制台窗口，
# rollout 就记成 `originator=codex-tui/source=vscode`，picker 里能看到，用户也能实时看。
#
# 关键坑：-ArgumentList 必须是**一个**已引好号的字符串；
# 传数组时 PowerShell 用空格拼起来，提示词里的空格会把参数拆散
# （会报 `error: unexpected argument '2_roxy/REPORT.md' found`）。
#
# 用法：
#   pwsh -File build\_codex_tui.ps1 -Prompt "读 2_roxy/REPORT.md，先不改文件，等我指令"
#   pwsh -File build\_codex_tui.ps1 -Prompt "..." -Model gpt-6.2-astra -Cwd D:\cann_gcc_2026_mfg

param(
    [Parameter(Mandatory = $true)][string]$Prompt,
    [string]$Model = "gpt-6.2-astra",
    [string]$Cwd = "D:\cann_gcc_2026_mfg",
    [string]$Exe = "C:\Users\Lenovo\AppData\Local\Programs\OpenAI\Codex\bin\codex.exe",
    [int]$WaitSeconds = 25
)

$sess = Join-Path $env:USERPROFILE ".codex\sessions"
$before = @(Get-ChildItem $sess -Recurse -Filter *.jsonl -ErrorAction SilentlyContinue)
$line = '-m ' + $Model + ' -C "' + $Cwd + '" "' + ($Prompt -replace '"', '\"') + '"'
$p = Start-Process -FilePath $Exe -ArgumentList $line -PassThru -WindowStyle Normal
Start-Sleep -Seconds $WaitSeconds

$after = @(Get-ChildItem $sess -Recurse -Filter *.jsonl -ErrorAction SilentlyContinue)
$new = $after | Where-Object { $before.FullName -notcontains $_.FullName } | Sort-Object LastWriteTime | Select-Object -Last 1
"pid      = $($p.Id)  alive=$(-not $p.HasExited)"
if ($new) {
    $meta = (Get-Content $new.FullName -Encoding utf8 -TotalCount 1)
    $orig = if ($meta -match '"originator":"([^"]*)"') { $matches[1] } else { "?" }
    $src = if ($meta -match '"source":"([^"]*)"') { $matches[1] } else { "?" }
    $sid = if ($new.Name -match '([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})') { $matches[1] } else { "?" }
    "rollout  = $($new.Name)"
    "originator=$orig source=$src   (picker 可见 : $($orig -ne 'codex_exec'))"
    "session  = $sid"
} else {
    "没捕捉到新 rollout：窗口可能没起来（无桌面会话）或参数仍被拆散。"
}
