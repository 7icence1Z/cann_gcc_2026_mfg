$ErrorActionPreference = "Continue"
Set-Location D:\cann_gcc_2026_mfg
$target = Get-Date "2026-11-22 03:46:40"
while ((Get-Date) -lt $target) { Start-Sleep -Seconds 10 }
"armed -> v520-tab2x at $(Get-Date -Format 'HH:mm:ss')"
# 队列一律用 Python 写（PS 5.1 的 Set-Content -Encoding utf8 会写 BOM，2026-11-22 02:43 已因此白丢一个整点）
python -X utf8 -B -c "import io; io.open(r'build/research/speed/FIRE_QUEUE.txt','w',encoding='utf-8',newline='').write('v520-tab2x' + chr(10))"
python -X utf8 -B build\_fire_due.py
Start-Sleep -Seconds 150
$line = Get-Content build\shots_pending.tsv -Encoding utf8 | Select-Object -Last 1
"pending last = $line"
$sid = $line.Split("`t")[1]
python -X utf8 -u -B build\_read_shot.py $sid
