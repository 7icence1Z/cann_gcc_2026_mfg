# 在桌面上开一个**看得见**的 Codex 交互会话，并且**接着某个已有会话**说下去。
#
# 与 build/_codex_tui.ps1 的差别只有一处：那个脚本用 `codex "<prompt>"` 开**新**会话，
# 这个脚本用 `codex resume <session-id> "<prompt>"` 在**已有**会话里追加一轮
# （所以不会产生新的 rollout 文件，判活要看原文件是否长大）。
#
# 为什么必须用真 TTY 窗口：`codex exec` 无头跑出来的 rollout 是 originator=codex_exec，
# `codex resume` 的 picker 只列交互会话；Start-Process 不带重定向（走 ShellExecute）
# 会新开一个真 TTY 控制台，rollout 记成 originator=codex-tui/source=vscode，picker 里可见。
#
# 关键坑（同名脚本已踩过）：-ArgumentList 必须是**一个**已引好号的字符串；
# 传数组时 PowerShell 用空格拼起来，提示词里的空格会把参数拆散。
#
# 用法：
#   pwsh -File build\_codex_tui_resume.ps1 -Session 01a20388-... -Prompt "接着做：..." -Effort high
#   pwsh -File build\_codex_tui_resume.ps1 -Session <id> -Prompt "..." -Model gpt-6.2-astra -WaitSeconds 40

param(
    [Parameter(Mandatory = $true)][string]$Session,
    [string]$Prompt = "",
    [string]$PromptFile = "",
    [string]$Model = "gpt-6.2-astra",
    [string]$Effort = "high",
    [string]$Cwd = "D:\cann_gcc_2026_mfg",
    [string]$Exe = "C:\Users\Lenovo\AppData\Local\Programs\OpenAI\Codex\bin\codex.exe",
    [int]$WaitSeconds = 40
)

$sess = Join-Path $env:USERPROFILE ".codex\sessions"

# 长提示词走文件，避开 PowerShell 的引号/反引号转义坑
if ($PromptFile) {
    if (-not (Test-Path $PromptFile)) { throw "提示词文件不存在：$PromptFile" }
    $Prompt = (Get-Content -Path $PromptFile -Raw -Encoding utf8).Trim()
}
if (-not $Prompt) { throw "必须给 -Prompt 或 -PromptFile" }
"prompt   = $($Prompt.Length) 字"
$old = @(Get-ChildItem $sess -Recurse -Filter ("*" + $Session + "*.jsonl") -ErrorAction SilentlyContinue)
if ($old.Count -ne 1) { throw "会话文件匹配到 $($old.Count) 个：$($old.FullName -join '; ')" }
$file = $old[0]
$sizeBefore = $file.Length
"resume   = $($file.Name)  当前 $([int]($sizeBefore / 1024)) KB"

# -c 的写法：值不含空格时不必加引号（加了会被 Powershell 的引号规则搅乱）
$line = 'resume ' + $Session + ' -m ' + $Model + ' -c model_reasoning_effort=' + $Effort +
        ' -C "' + $Cwd + '" "' + ($Prompt -replace '"', '\"') + '"'

$p = Start-Process -FilePath $Exe -ArgumentList $line -WorkingDirectory $Cwd -PassThru -WindowStyle Normal
Start-Sleep -Seconds $WaitSeconds

$file.Refresh()
"pid      = $($p.Id)  alive=$(-not $p.HasExited)"
"rollout  = $($file.Name)"
"size     = $sizeBefore → $($file.Length) B  (增长 $(($file.Length - $sizeBefore)) B)"
if ($file.Length -gt $sizeBefore) {
    $tail = Get-Content $file.FullName -Encoding utf8 -Tail 1
    "lastline = " + ($tail.Substring(0, [Math]::Min(300, $tail.Length)))
} else {
    "没长大：窗口可能没起来（无桌面会话），或 resume 被会话过大/交互提示卡住了。"
}
