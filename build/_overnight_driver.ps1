$ErrorActionPreference = "Continue"
Set-Location "D:\cann_gcc_2026_mfg"
# 1) 等 v513 落地
for ($i = 0; $i -lt 40; $i++) {
  $lines = Get-Content build\shots_pending.tsv -Encoding utf8
  $hit = $lines | Where-Object { $_ -like "v513-armprobe*" }
  if ($hit) { break }
  Start-Sleep -Seconds 30
}
$hit = (Get-Content build\shots_pending.tsv -Encoding utf8) | Where-Object { $_ -like "v513-armprobe*" }
if (-not $hit) { Write-Output "v513 未落地（超时）"; exit 3 }
$t513 = [datetime]::Parse(($hit -split "`t")[3])
Write-Output ("v513 已发 " + $t513.ToString("HH:mm:ss"))
# 2) 到点 61 min 后把队列换成 v514 并发射
$target = $t513.AddMinutes(61)
while ((Get-Date) -lt $target) { Start-Sleep -Seconds 20 }
[IO.File]::WriteAllText("D:\cann_gcc_2026_mfg\build\research\speed\FIRE_QUEUE.txt", "v514-wburst`n", (New-Object System.Text.UTF8Encoding($false)))
python -X utf8 -u -B build\_fire_due.py 2>&1 | Select-Object -Last 12