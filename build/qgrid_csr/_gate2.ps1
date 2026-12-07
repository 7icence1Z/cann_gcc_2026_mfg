# gate 2: devlab real-machine compile + OUTBIN byte-for-byte A/B (v576-qgrid-csr vs lineage v511-f2cast)
$ErrorActionPreference = "Continue"
$Root = "D:\cann_gcc_2026_mfg"
Set-Location $Root
$Log = "build\qgrid_csr\_gate2.log"
$FXS = @("c4like", "c4ms", "c4sh", "d2n2048", "c5like", "c2n4096", "c8n1024")
$B = "v576-qgrid-csr"
$A = "v511-f2cast"

function Say($s) { $s | Tee-Object -FilePath $Log -Append }

"[gate2 start $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')]" | Set-Content -Encoding utf8 $Log
Say "fixtures = $($FXS -join ', ')   A=$A  B=$B"

python -X utf8 -B build\_v549ab\lock.py acq 1800 2>&1 | Tee-Object -FilePath $Log -Append
$rcLock = $LASTEXITCODE
if ($rcLock -ne 0) { Say "!!! lock failed rc=$rcLock, abort"; exit 1 }

try {
  $ls = (python -X utf8 -B build\_devlab.py run "ls /workspace/dsh/wr/ab" 2>&1) | Out-String
  Say "`n===== remote ls =====`n$ls"

  $need = @()
  foreach ($fx in $FXS) { if ($ls -notmatch ("fx_" + [regex]::Escape($fx))) { $need += $fx } }
  if ($need.Count -gt 0) {
    Say "`n===== ship ($($need -join ',')) ====="
    python -X utf8 -B build\_v549ab\ab2.py ship @need 2>&1 | Tee-Object -FilePath $Log -Append
  }
  if ($ls -notmatch "ab2\.sh") {
    Say "`n===== boot ab2.sh ====="
    python -X utf8 -B build\_v549ab\ab2.py boot 2>&1 | Tee-Object -FilePath $Log -Append
  }
  foreach ($fx in $need) {
    Say "`n===== pack $fx ====="
    python -X utf8 -B build\_v549ab\ab2.py pack $fx 2>&1 | Tee-Object -FilePath $Log -Append
  }
  if ($ls -notmatch "driver3") {
    Say "`n===== compile3 driver3 ====="
    python -X utf8 -B build\_v549ab\ab2.py compile3 2>&1 | Tee-Object -FilePath $Log -Append
  }

  Say "`n===== ub setup ====="
  python -X utf8 -B build\_v549ab\ub.py setup 2>&1 | Tee-Object -FilePath $Log -Append

  Say "`n===== stage B: $B ====="
  python -X utf8 -B build\_v549ab\ub.py stage "ops\radius\$B" q576 2>&1 | Tee-Object -FilePath $Log -Append
  Say "`n===== launch q576 ====="
  python -X utf8 -B build\_v549ab\ub.py launch q576 2>&1 | Tee-Object -FilePath $Log -Append
  Say "`n===== poll q576 ====="
  python -X utf8 -B build\_v549ab\ub.py poll q576 2>&1 | Tee-Object -FilePath $Log -Append

  Say "`n===== stage A: $A ====="
  python -X utf8 -B build\_v549ab\ub.py stage "ops\radius\$A" f511 2>&1 | Tee-Object -FilePath $Log -Append
  Say "`n===== launch f511 ====="
  python -X utf8 -B build\_v549ab\ub.py launch f511 2>&1 | Tee-Object -FilePath $Log -Append
  Say "`n===== poll f511 ====="
  python -X utf8 -B build\_v549ab\ub.py poll f511 2>&1 | Tee-Object -FilePath $Log -Append

  Say "`n===== instinfo ====="
  python -X utf8 -B build\_v549ab\ub.py instinfo 2>&1 | Tee-Object -FilePath $Log -Append
  foreach ($fx in $FXS) {
    Say "`n===== run B(q576) $fx ====="
    python -X utf8 -B build\_v549ab\ub.py run q576 $fx q576 3 2>&1 | Tee-Object -FilePath $Log -Append
    Say "`n===== run A(f511) $fx ====="
    python -X utf8 -B build\_v549ab\ub.py run f511 $fx f511 3 2>&1 | Tee-Object -FilePath $Log -Append
  }
  Say "`n[gate2 done $(Get-Date -Format 'HH:mm:ss')]"
}
finally {
  python -X utf8 -B build\_v549ab\lock.py rel 2>&1 | Tee-Object -FilePath $Log -Append
}
