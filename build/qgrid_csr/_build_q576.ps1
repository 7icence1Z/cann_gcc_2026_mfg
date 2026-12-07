# gate 2 step A: 私有树（proj_qq）编译 v576-qgrid-csr
$ErrorActionPreference = "Continue"
Set-Location "D:\cann_gcc_2026_mfg"
$Log = "build\qgrid_csr\_build_q576.log"
"[start $(Get-Date -Format 'HH:mm:ss')]" | Out-File -FilePath $Log -Encoding utf8
function Say($s) { $s | Out-File -FilePath $Log -Encoding utf8 -Append; Write-Output $s }

python -X utf8 -B build\_v549ab\lock.py acq 1800 2>&1 | ForEach-Object { Say $_ }
if ($LASTEXITCODE -ne 0) { Say "lock failed"; exit 1 }
try {
  Say "=== setup ==="
  python -X utf8 -B build\qgrid_csr\_priv.py setup 2>&1 | ForEach-Object { Say $_ }
  Say "=== stage ==="
  python -X utf8 -B build\qgrid_csr\_priv.py stage ops\radius\v576-qgrid-csr q576 2>&1 | ForEach-Object { Say $_ }
  Say "=== launch ==="
  python -X utf8 -B build\qgrid_csr\_priv.py launch q576 2>&1 | ForEach-Object { Say $_ }
  Say "=== poll ==="
  python -X utf8 -B build\qgrid_csr\_priv.py poll q576 2>&1 | ForEach-Object { Say $_ }
  Say "=== show ==="
  python -X utf8 -B build\qgrid_csr\_priv.py show q576 2>&1 | ForEach-Object { Say $_ }
  Say "=== instinfo ==="
  python -X utf8 -B build\_v549ab\ub.py instinfo 2>&1 | ForEach-Object { Say $_ }
}
finally { python -X utf8 -B build\_v549ab\lock.py rel 2>&1 | ForEach-Object { Say $_ } }
