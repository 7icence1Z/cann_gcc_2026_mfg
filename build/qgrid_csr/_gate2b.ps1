# gate 2b: 臂真开形状（qgOpen）上的 A/B 逐字节 + 计时
$ErrorActionPreference = "Continue"
Set-Location "D:\cann_gcc_2026_mfg"
$Log = "build\qgrid_csr\_runs_qgOpen.log"
"[start $(Get-Date -Format 'HH:mm:ss')]" | Out-File -FilePath $Log -Encoding utf8
function Say($s) { $s | Out-File -FilePath $Log -Encoding utf8 -Append; Write-Output $s }

python -X utf8 -B build\_v549ab\lock.py acq 1800 2>&1 | ForEach-Object { Say $_ }
if ($LASTEXITCODE -ne 0) { Say "lock failed"; exit 1 }
try {
  Say "=== ship fx qgOpen ==="
  python -X utf8 -B build\qgrid_csr\_ship_fx.py qgOpen 2>&1 | ForEach-Object { Say $_ }
  Say "=== gate2b: qgOpen A=f511p B=q576, 1 pair reps=5 ==="
  python -X utf8 -B build\qgrid_csr\_pair2.py f511p q576 qgOpen 1 5 2>&1 | ForEach-Object { Say $_ }
  Say "=== gate3c: qgOpen 3 pairs reps=20 ==="
  python -X utf8 -B build\qgrid_csr\_pair2.py f511p q576 qgOpen 3 20 2>&1 | ForEach-Object { Say $_ }
}
finally { python -X utf8 -B build\_v549ab\lock.py rel 2>&1 | ForEach-Object { Say $_ } }
