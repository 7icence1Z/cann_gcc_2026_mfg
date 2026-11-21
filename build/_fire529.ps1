$ErrorActionPreference = "Continue"
Set-Location D:\cann_gcc_2026_mfg
# ASCII ONLY in this file (NEXT_DAY section 8: a mangled CJK comment once swallowed a newline).
# Target: last real fire v528-nodup @ 04:31:07 + >= 60 min  => 05:33:30 (62 min 23 s).

function Get-LastFire {
    $line = Get-Content build\shots_pending.tsv -Encoding utf8 | Where-Object { $_.Trim() -ne "" } | Select-Object -Last 1
    $f = $line.Split("`t")
    $raw = $f[$f.Length - 1].Trim()
    return [pscustomobject]@{
        Name = $f[0]
        Time = [datetime]::ParseExact($raw, "yyyy-MM-dd'T'HH:mm:ss", $null)
    }
}

function Assert-Cadence([datetime]$t, [string]$when) {
    $last = Get-LastFire
    $gap = ($t - $last.Time).TotalMinutes
    "[$when] last=$($last.Name) $($last.Time.ToString('HH:mm:ss'))  gap=$([math]::Round($gap,1)) min"
    if ($gap -lt 60.0) { throw "CADENCE VIOLATION at $when : gap $([math]::Round($gap,1)) min < 60 min" }
}

$target = [datetime]::ParseExact("2026-11-22 05:33:30", "yyyy-MM-dd HH:mm:ss", $null)
if ($target -eq $null -or $target.Year -ne 2026) { throw "bad target" }

Assert-Cadence $target "arm-time"
while ((Get-Date) -lt $target) { Start-Sleep -Seconds 5 }

# Re-assert right before submitting: a second armed job could have fired while we slept.
Assert-Cadence (Get-Date) "pre-submit"
"firing v529-nodupallhit at $((Get-Date).ToString('HH:mm:ss'))"
python -X utf8 -B -c "import io; io.open(r'build/research/speed/FIRE_QUEUE.txt','w',encoding='utf-8',newline='').write('v529-nodupallhit' + chr(10))"
python -X utf8 -B build\_fire_due.py
Start-Sleep -Seconds 175
$line = Get-Content build\shots_pending.tsv -Encoding utf8 | Select-Object -Last 1
"pending last = $line"
$sid = $line.Split("`t")[1]
python -X utf8 -u -B build\_read_shot.py $sid
