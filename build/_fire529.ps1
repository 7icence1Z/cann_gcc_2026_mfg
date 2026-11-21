$ErrorActionPreference = "Continue"
Set-Location D:\cann_gcc_2026_mfg
# ASCII ONLY in this file (see NEXT_DAY section 8: a mangled CJK comment once swallowed a newline).
# Target: last real fire v528-nodup @ 04:31:07 + >= 60 min  => 05:33:30 (62 min 23 s).
$target = [datetime]::ParseExact("2026-11-22 05:33:30", "yyyy-MM-dd HH:mm:ss", $null)
if ($target -eq $null -or $target.Year -ne 2026) { throw "bad target" }

# Hard cadence assertion: never trust the plan, always recompute from the ledger.
$lastLine = Get-Content build\shots_pending.tsv -Encoding utf8 | Where-Object { $_.Trim() -ne "" } | Select-Object -Last 1
$lastFields = $lastLine.Split("`t")
$lastRaw = $lastFields[$lastFields.Length - 1].Trim()
$lastFire = [datetime]::ParseExact($lastRaw, "yyyy-MM-dd'T'HH:mm:ss", $null)
$gapMin = ($target - $lastFire).TotalMinutes
"last fire = $($lastFire.ToString('yyyy-MM-dd HH:mm:ss'))  ($($lastFields[0]))"
"gap to target = $([math]::Round($gapMin,1)) min"
if ($gapMin -lt 60.0) { throw "CADENCE VIOLATION: gap $([math]::Round($gapMin,1)) min < 60 min" }

while ((Get-Date) -lt $target) { Start-Sleep -Seconds 5 }
"firing v529-nodupallhit at $((Get-Date).ToString('HH:mm:ss'))"
python -X utf8 -B -c "import io; io.open(r'build/research/speed/FIRE_QUEUE.txt','w',encoding='utf-8',newline='').write('v529-nodupallhit' + chr(10))"
python -X utf8 -B build\_fire_due.py
Start-Sleep -Seconds 175
$line = Get-Content build\shots_pending.tsv -Encoding utf8 | Select-Object -Last 1
"pending last = $line"
$sid = $line.Split("`t")[1]
python -X utf8 -u -B build\_read_shot.py $sid
