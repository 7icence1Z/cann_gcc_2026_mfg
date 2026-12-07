# 诊断探针 q576dbg2：一次编译定位「臂被哪道闸拦住」（13 个负码 + 成功 -99）
$ErrorActionPreference = "Continue"
Set-Location "D:\cann_gcc_2026_mfg"
$Log = "build\qgrid_csr\_probe2.log"
"[start $(Get-Date -Format 'HH:mm:ss')]" | Out-File -FilePath $Log -Encoding utf8
function Say($s) { $s | Out-File -FilePath $Log -Encoding utf8 -Append; Write-Output $s }

python -X utf8 -B build\_v549ab\lock.py acq 1800 2>&1 | ForEach-Object { Say $_ }
if ($LASTEXITCODE -ne 0) { Say "lock failed"; exit 1 }
try {
  Say "=== stage ==="
  python -X utf8 -B build\qgrid_csr\_priv.py stage build\qgrid_csr\_probe q576dbg2 2>&1 | ForEach-Object { Say $_ }
  if ($LASTEXITCODE -ne 0) { Say "stage rc=$LASTEXITCODE"; exit 1 }
  Say "=== launch ==="
  python -X utf8 -B build\qgrid_csr\_priv.py launch q576dbg2 2>&1 | ForEach-Object { Say $_ }
  Say "=== poll ==="
  python -X utf8 -B build\qgrid_csr\_priv.py poll q576dbg2 2>&1 | ForEach-Object { Say $_ }
  Say "=== run qgOpen ==="
  python -X utf8 -B build\_v549ab\ub.py run q576dbg2 qgOpen q576dbg2 1 2>&1 | ForEach-Object { Say $_ }
  python -X utf8 -B -c "import sys; sys.path.insert(0,'build'); import _devlab; print('CODE qgOpen:', _devlab.sh('od -An -td8 -N8 /workspace/dsh/wr/ab/out_q576dbg2_qgOpen.bin', timeout=120).get('out'))" 2>&1 | ForEach-Object { Say $_ }
  Say "=== run c4like ==="
  python -X utf8 -B build\_v549ab\ub.py run q576dbg2 c4like q576dbg2 1 2>&1 | ForEach-Object { Say $_ }
  python -X utf8 -B -c "import sys; sys.path.insert(0,'build'); import _devlab; print('CODE c4like:', _devlab.sh('od -An -td8 -N8 /workspace/dsh/wr/ab/out_q576dbg2_c4like.bin', timeout=120).get('out'))" 2>&1 | ForEach-Object { Say $_ }
}
finally { python -X utf8 -B build\_v549ab\lock.py rel 2>&1 | ForEach-Object { Say $_ } }
