$ErrorActionPreference = "Continue"
Set-Location D:\cann_gcc_2026_mfg
# 上一发真实时刻：v526-surowner @ 2026-11-22 04:47:00（本文件 04:31 写，目标 = +61 min 30 s）
$target = Get-Date "2026-11-22 05:48:30"
while ((Get-Date) -lt $target) { Start-Sleep -Seconds 10 }
"armed -> v528-nodup at $(Get-Date -Format 'HH:mm:ss')"
python -X utf8 -B -c "import io; io.open(r'build/research/speed/FIRE_QUEUE.txt','w',encoding='utf-8',newline='').write('v528-nodup' + chr(10))"
python -X utf8 -B build\_fire_due.py
Start-Sleep -Seconds 150
$line = Get-Content build\shots_pending.tsv -Encoding utf8 | Select-Object -Last 1
"pending last = $line"
$sid = $line.Split("`t")[1]
python -X utf8 -u -B build\_read_shot.py $sid
