# gate 2: A/B OUTBIN 逐字节（7 夹具）；gate 3: c4like 交替配对计时
$ErrorActionPreference = "Continue"
Set-Location "D:\cann_gcc_2026_mfg"
$Log = "build\qgrid_csr\_runs.log"
"[start $(Get-Date -Format 'HH:mm:ss')]" | Out-File -FilePath $Log -Encoding utf8
function Say($s) { $s | Out-File -FilePath $Log -Encoding utf8 -Append; Write-Output $s }

python -X utf8 -B build\_v549ab\lock.py acq 1800 2>&1 | ForEach-Object { Say $_ }
if ($LASTEXITCODE -ne 0) { Say "lock failed"; exit 1 }
try {
  Say "=== gate2: 7 fixtures, A=f511p(lineage) B=q576(v576), reps=3 ==="
  python -X utf8 -B build\qgrid_csr\_pair2.py f511p q576 c4like,c4ms,c4sh,d2n2048,c5like,c2n4096,c8n1024 1 3 2>&1 | ForEach-Object { Say $_ }
  Say "=== gate3: c4like 3 pairs, reps=20 ==="
  python -X utf8 -B build\qgrid_csr\_pair2.py f511p q576 c4like 3 20 2>&1 | ForEach-Object { Say $_ }
  Say "=== gate3b: c4ms 对照(本臂不开) 2 pairs ==="
  python -X utf8 -B build\qgrid_csr\_pair2.py f511p q576 c4ms,c4x4 1 20 2>&1 | ForEach-Object { Say $_ }
}
finally { python -X utf8 -B build\_v549ab\lock.py rel 2>&1 | ForEach-Object { Say $_ } }
