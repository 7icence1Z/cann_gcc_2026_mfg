# 探针构建 q576dbg：验证「臂在真机上到底开不开」（哨兵 a.o0[0] = -2）
$ErrorActionPreference = "Continue"
Set-Location "D:\cann_gcc_2026_mfg"
$Log = "build\qgrid_csr\_probe.log"
"[start $(Get-Date -Format 'HH:mm:ss')]" | Out-File -FilePath $Log -Encoding utf8
function Say($s) { $s | Out-File -FilePath $Log -Encoding utf8 -Append; Write-Output $s }

python -X utf8 -B build\_v549ab\lock.py acq 1800 2>&1 | ForEach-Object { Say $_ }
if ($LASTEXITCODE -ne 0) { Say "lock failed"; exit 1 }
try {
  Say "=== stage probe ==="
  python -X utf8 -B build\qgrid_csr\_priv.py stage build\qgrid_csr\_probe q576dbg 2>&1 | ForEach-Object { Say $_ }
  if ($LASTEXITCODE -ne 0) { Say "stage rc=$LASTEXITCODE"; exit 1 }
  Say "=== launch ==="
  python -X utf8 -B build\qgrid_csr\_priv.py launch q576dbg 2>&1 | ForEach-Object { Say $_ }
  Say "=== poll ==="
  python -X utf8 -B build\qgrid_csr\_priv.py poll q576dbg 2>&1 | ForEach-Object { Say $_ }
  Say "=== run qgOpen (臂应开) ==="
  python -X utf8 -B build\_v549ab\ub.py run q576dbg qgOpen q576dbg 3 2>&1 | ForEach-Object { Say $_ }
  Say "=== 首元素 (期望 -2 ⇒ 臂跑了) ==="
  python -X utf8 -B -c "import sys; sys.path.insert(0,'build'); import _devlab; print(_devlab.sh('od -An -td8 -N8 /workspace/dsh/wr/ab/out_q576dbg_qgOpen.bin; ls -l /workspace/dsh/wr/ab/out_q576dbg_qgOpen.bin', timeout=120))" 2>&1 | ForEach-Object { Say $_ }
  Say "=== run c4like (臂应拒) ==="
  python -X utf8 -B build\_v549ab\ub.py run q576dbg c4like q576dbg 3 2>&1 | ForEach-Object { Say $_ }
  Say "=== 首元素 (期望 != -2 ⇒ 臂拒了) + 与 A 的差异数 ==="
  python -X utf8 -B -c "import sys; sys.path.insert(0,'build'); import _devlab; print(_devlab.sh('od -An -td8 -N8 /workspace/dsh/wr/ab/out_q576dbg_c4like.bin; cmp -l /workspace/dsh/wr/ab/out_q576dbg_c4like.bin /workspace/dsh/wr/ab/out_f511p_c4like.bin | wc -l', timeout=120))" 2>&1 | ForEach-Object { Say $_ }
  Say "=== qgOpen 与 A 的差异数 ==="
  python -X utf8 -B -c "import sys; sys.path.insert(0,'build'); import _devlab; print(_devlab.sh('cmp -l /workspace/dsh/wr/ab/out_q576dbg_qgOpen.bin /workspace/dsh/wr/ab/out_f511p_qgOpen.bin | wc -l; cmp -l /workspace/dsh/wr/ab/out_q576_qgOpen.bin /workspace/dsh/wr/ab/out_f511p_qgOpen.bin | wc -l', timeout=120))" 2>&1 | ForEach-Object { Say $_ }
}
finally { python -X utf8 -B build\_v549ab\lock.py rel 2>&1 | ForEach-Object { Say $_ } }
