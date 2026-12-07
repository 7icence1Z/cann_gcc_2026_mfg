# gate 2 step B: 私有树（proj_qq）编译血统 v511-f2cast（A 臂，同机同工具链重建）
$ErrorActionPreference = "Continue"
Set-Location "D:\cann_gcc_2026_mfg"
$Log = "build\qgrid_csr\_build_f511p.log"
"[start $(Get-Date -Format 'HH:mm:ss')]" | Out-File -FilePath $Log -Encoding utf8
function Say($s) { $s | Out-File -FilePath $Log -Encoding utf8 -Append; Write-Output $s }

python -X utf8 -B build\_v549ab\lock.py acq 1800 2>&1 | ForEach-Object { Say $_ }
if ($LASTEXITCODE -ne 0) { Say "lock failed"; exit 1 }
try {
  Say "=== stage ==="
  python -X utf8 -B build\qgrid_csr\_priv.py stage ops\radius\v511-f2cast f511p 2>&1 | ForEach-Object { Say $_ }
  if ($LASTEXITCODE -ne 0) { Say "stage failed rc=$LASTEXITCODE"; exit 1 }
  Say "=== launch ==="
  python -X utf8 -B build\qgrid_csr\_priv.py launch f511p 2>&1 | ForEach-Object { Say $_ }
  Say "=== poll ==="
  python -X utf8 -B build\qgrid_csr\_priv.py poll f511p 2>&1 | ForEach-Object { Say $_ }
  Say "=== show ==="
  python -X utf8 -B build\qgrid_csr\_priv.py show f511p 2>&1 | ForEach-Object { Say $_ }
}
finally { python -X utf8 -B build\_v549ab\lock.py rel 2>&1 | ForEach-Object { Say $_ } }
