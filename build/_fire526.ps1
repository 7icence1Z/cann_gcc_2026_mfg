$ErrorActionPreference = "Continue"
Set-Location D:\cann_gcc_2026_mfg
$target = Get-Date "2026-11-22 04:47:00"
while ((Get-Date) -lt $target) { Start-Sleep -Seconds 10 }
"armed -> v526-surowner at $(Get-Date -Format 'HH:mm:ss')"
python -X utf8 -B -c "import io; io.open(r'build/research/speed/FIRE_QUEUE.txt','w',encoding='utf-8',newline='').write('v526-surowner' + chr(10))"
python -X utf8 -B build\_fire_due.py
Start-Sleep -Seconds 150
$line = Get-Content build\shots_pending.tsv -Encoding utf8 | Select-Object -Last 1
"pending last = $line"
$sid = $line.Split("`t")[1]
python -X utf8 -u -B build\_read_shot.py $sid
