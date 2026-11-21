$ErrorActionPreference = "Continue"
Set-Location D:\cann_gcc_2026_mfg
$target = Get-Date "2026-11-22 02:43:30"
while ((Get-Date) -lt $target) { Start-Sleep -Seconds 10 }
"armed -> v519-ubref at $(Get-Date -Format 'HH:mm:ss')"
Set-Content -Path build\research\speed\FIRE_QUEUE.txt -Value "v519-ubref" -Encoding utf8
python -X utf8 -B build\_fire_due.py
Start-Sleep -Seconds 150
$line = Get-Content build\shots_pending.tsv -Encoding utf8 | Select-Object -Last 1
"pending last = $line"
$sid = $line.Split("`t")[1]
python -X utf8 -u -B build\_read_shot.py $sid
