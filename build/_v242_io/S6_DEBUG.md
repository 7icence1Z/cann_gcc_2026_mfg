# S6 分歧定位（build/_v242_io/dbg_s6.py）

- v242 kernel：`ops/radius/v242-robust/op_kernel/radius.cpp`
- scratch：`build/_v242_io/scratch_nofix3_radius.cpp`（只把两处 [v235] 兜底换回 v218 的 `xe = 0`，其余逐字节不动）

v242 里 `xe = a.n;` 命中 6 处（两处 v235 兜底 + 其它原有代码），scratch 替换命中 2 处。

## v242（cell_diff rc=0）

```
  case00 bx=1 by=1 D=2 k=8 n=60 m=20  best=full-none-global-scan              mism=0
  case01 bx=1 by=1 D=3 k=8 n=60 m=20  best=full-global-global-scan            mism=0
  case02 bx=2 by=2 D=2 k=4 n=80 m=24  best=suffix-none-global-scan            mism=0
  case03 bx=3 by=3 D=2 k=4 n=80 m=24  best=suffix-local-global-scan           mism=0
  case04 bx=2 by=3 D=2 k=4 n=50 m=18  best=beyond-clamp-last                  mism=24
  case05 bx=3 by=2 D=2 k=4 n=50 m=18  best=suffix-none-global-scan            mism=0
  case06 bx=4 by=4 D=2 k=2 n=3 m=5  best=wrap-attrlocal-global-scan         mism=0
  case07 bx=2 by=2 D=2 k=32 n=12 m=6  best=wrap-attrlocal-global-scan         mism=0
  case08 bx=2 by=2 D=2 k=6 n=40 m=10  best=full-none-global-scan              mism=0
  case09 bx=2 by=2 D=3 k=4 n=64 m=16  best=suffix-local-global-scan           mism=0
  case10 bx=5 by=5 D=2 k=3 n=100 m=8  best=suffix-none-global-scan            mism=0
  case11 bx=1 by=1 D=2 k=1 n=7 m=1  best=full-none-global-scan              mism=0

语义格比对（全 12 个用例的错元素总数，升序）
  cell                                     mismatch
  wrap-attrlocal-global-scan                     48
  wrap-attrlocal-global-scan-lt                  48
  wrap-attr-global-scan                          79

没有任何一格逐元素全等；最接近的是 wrap-attrlocal-global-scan（错 48 个元素）
```

## scratch_nofix3（cell_diff rc=0）

```
  case00 bx=1 by=1 D=2 k=8 n=60 m=20  best=full-none-global-scan              mism=0
  case01 bx=1 by=1 D=3 k=8 n=60 m=20  best=full-global-global-scan            mism=0
  case02 bx=2 by=2 D=2 k=4 n=80 m=24  best=suffix-none-global-scan            mism=0
  case03 bx=3 by=3 D=2 k=4 n=80 m=24  best=suffix-local-global-scan           mism=0
  case04 bx=2 by=3 D=2 k=4 n=50 m=18  best=suffix-none-global-scan            mism=0
  case05 bx=3 by=2 D=2 k=4 n=50 m=18  best=suffix-none-global-scan            mism=0
  case06 bx=4 by=4 D=2 k=2 n=3 m=5  best=wrap-attrlocal-global-scan         mism=0
  case07 bx=2 by=2 D=2 k=32 n=12 m=6  best=wrap-attrlocal-global-scan         mism=0
  case08 bx=2 by=2 D=2 k=6 n=40 m=10  best=full-none-global-scan              mism=0
  case09 bx=2 by=2 D=3 k=4 n=64 m=16  best=suffix-local-global-scan           mism=0
  case10 bx=5 by=5 D=2 k=3 n=100 m=8  best=suffix-none-global-scan            mism=0
  case11 bx=1 by=1 D=2 k=1 n=7 m=1  best=full-none-global-scan              mism=0

语义格比对（全 12 个用例的错元素总数，升序）
  cell                                     mismatch
  wrap-attrlocal-global-scan                      0
  wrap-attrlocal-global-scan-lt                   0
  wrap-attr-global-scan                          31

实现语义 = wrap-attrlocal-global-scan、wrap-attrlocal-global-scan-lt（多格等价，语义不足以区分）
```

## 结论要点

- v242 在 case04（bx=2 by=3，全矩阵唯一的 `by > bx` 用例）：`case04 bx=2 by=3 D=2 k=4 n=50 m=18  best=beyond-clamp-last                  mism=24`
- scratch（去掉第三处修复）在 case04：`case04 bx=2 by=3 D=2 k=4 n=50 m=18  best=suffix-none-global-scan            mism=0`

