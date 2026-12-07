# Wait for the running codex TUI turn to finish, then send a headless follow-up
# (codex exec resume) into the SAME session. ASCII only on purpose: Windows
# PowerShell 5.1 parses .ps1 as ANSI unless the file carries a BOM, and Chinese
# text in this file broke parsing once already. The Chinese prompt lives in a
# separate UTF-8 file and is passed as ONE argv element via array splatting.
param(
    [Parameter(Mandatory = $true)][string]$Session,
    [Parameter(Mandatory = $true)][string]$PromptFile,
    [string]$Cwd = "D:\cann_gcc_2026_mfg",
    [string]$Exe = "C:\Users\Lenovo\AppData\Local\Programs\OpenAI\Codex\bin\codex.exe",
    [int]$MaxMinutes = 60,
    [int]$IdleSeconds = 420
)

$sess = Join-Path $env:USERPROFILE ".codex\sessions"
$f = @(Get-ChildItem $sess -Recurse -Filter ("*" + $Session + "*.jsonl") -ErrorAction SilentlyContinue)
if ($f.Count -ne 1) { throw "session files matched: $($f.Count)" }
$file = $f[0]
"watch    = $($file.Name)"
"start    = $([int]($file.Length / 1024)) KB at $(Get-Date -Format 'HH:mm:ss')"

$deadline = (Get-Date).AddMinutes($MaxMinutes)
$lastLen = $file.Length
$lastChange = Get-Date
$done = ""
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 20
    $file.Refresh()
    if ($file.Length -ne $lastLen) { $lastLen = $file.Length; $lastChange = Get-Date }
    $tail = Get-Content $file.FullName -Encoding utf8 -Tail 30 -ErrorAction SilentlyContinue
    if ($tail -match '"type":"task_complete"') { $done = "task_complete"; break }
    if (((Get-Date) - $lastChange).TotalSeconds -ge $IdleSeconds) { $done = "idle ${IdleSeconds}s"; break }
}
if (-not $done) { $done = "timeout" }
"turn end = $done at $(Get-Date -Format 'HH:mm:ss')  size=$([int]($file.Length / 1024)) KB"
if ($done -eq "timeout") { "giving up, not sending the correction (avoid two writers on one rollout)"; exit 0 }

$prompt = (Get-Content -Path $PromptFile -Raw -Encoding utf8).Trim()
"prompt   = $($prompt.Length) chars"
$log = Join-Path $Cwd ("build\_codex_fix_{0}.log" -f (Get-Date -Format "HHmmss"))
$arguments = @("exec", "resume", $Session, "-m", "gpt-6.2-astra",
               "-c", "model_reasoning_effort=high", "--cd", $Cwd, $prompt)
"calling  = codex exec resume $Session  ->  $log"
Push-Location $Cwd
try {
    & $Exe @arguments *> $log
    "exit code = $LASTEXITCODE"
} finally {
    Pop-Location
}
if (Test-Path $log) {
    "log tail:"
    Get-Content $log -Encoding utf8 -Tail 12
}
