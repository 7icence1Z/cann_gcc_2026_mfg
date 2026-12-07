# 修 probe 闸之后：重建 q576 + 门 2 回归（7 夹具逐字节）+ 门 3（qgOpen 臂真开，3 对 × 20 reps）
$ErrorActionPreference = "Continue"
Set-Location "D:\cann_gcc_2026_mfg"
$Log = "build\qgrid_csr\_runs_qgOpen2.log"
"[start $(Get-Date -Format 'HH:mm:ss')]" | Out-File -FilePath $Log -Encoding utf8
function Say($s) { $s | Out-File -FilePath $Log -Encoding utf8 -Append; Write-Output $s }

python -X utf8 -B build\_v549ab\lock.py acq 2400 2>&1 | ForEach-Object { Say $_ }
if ($LASTEXITCODE -ne 0) { Say "lock failed"; exit 1 }
try {
  Say "=== 重建 q576（probe 闸已修）==="
  python -X utf8 -B build\qgrid_csr\_priv.py stage ops\radius\v576-qgrid-csr q576 2>&1 | ForEach-Object { Say $_ }
  if ($LASTEXITCODE -ne 0) { Say "stage rc=$LASTEXITCODE"; exit 1 }
  python -X utf8 -B build\qgrid_csr\_priv.py launch q576 2>&1 | ForEach-Object { Say $_ }
  python -X utf8 -B build\qgrid_csr\_priv.py poll q576 2>&1 | ForEach-Object { Say $_ }
  Say "=== 门 2 回归：7 夹具逐字节（臂在这 7 个形状上仍应拒）==="
  python -X utf8 -B build\qgrid_csr\_pair2.py f511p q576 c4like,c4ms,c4sh,d2n2048,c5like,c2n4096,c8n1024 1 3 2>&1 | ForEach-Object { Say $_ }
  Say "=== 门 3：qgOpen（臂真开）3 对 × 20 reps ==="
  python -X utf8 -B build\qgrid_csr\_pair2.py f511p q576 qgOpen 3 20 2>&1 | ForEach-Object { Say $_ }
}
finally { python -X utf8 -B build\_v549ab\lock.py rel 2>&1 | ForEach-Object { Say $_ } }
