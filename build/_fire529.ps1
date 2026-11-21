$ErrorActionPreference = "Continue"
Set-Location D:\cann_gcc_2026_mfg
# ASCII ONLY in this file. Root cause of the 04:31:07 accident: a CJK comment line
# got its trailing full-width paren mangled by the writer, swallowing the newline and
# leaving the $target assignment inside the comment => $target = $null => the while
# loop never ran => immediate fire. Guard added below.
$target = [datetime]::ParseExact("2026-11-22 04:47:00", "yyyy-MM-dd HH:mm:ss", $null)
if ($target -eq $null -or $target.Year -ne 2026) { throw "bad target" }
"target = $($target.ToString('yyyy-MM-dd HH:mm:ss'))  now = $((Get-Date).ToString('HH:mm:ss'))"
while ((Get-Date) -lt $target) { Start-Sleep -Seconds 5 }
"firing v529-nodupallhit at $((Get-Date).ToString('HH:mm:ss'))"
python -X utf8 -B -c "import io; io.open(r'build/research/speed/FIRE_QUEUE.txt','w',encoding='utf-8',newline='').write('v529-nodupallhit' + chr(10))"
python -X utf8 -B build\_fire_due.py
Start-Sleep -Seconds 170
python -X utf8 -u -B build\_read_shot.py 6b0200000000000000000000 2>&1 | Select-Object -Last 1
$line = Get-Content build\shots_pending.tsv -Encoding utf8 | Select-Object -Last 1
"pending last = $line"
$sid = $line.Split("`t")[1]
python -X utf8 -u -B build\_read_shot.py $sid
