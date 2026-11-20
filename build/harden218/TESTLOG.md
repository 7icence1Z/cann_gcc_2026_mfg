# v218 健壮性最小复现（kernel = D:\cann_gcc_2026_mfg\ops\radius\v218-wrapscan\op_kernel\radius.cpp）
# md5 = b2b1d4f8aa337bfdfd45e0f6627f824a

## A. 基线（应 0 差，用来证明 harness 本身没歪）
A1-d3-single               N=40    M=13    D=3  K=6     BX=1  BY=1  r=0.8        ign=0 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean
A2-d2-single               N=40    M=13    D=2  K=6     BX=1  BY=1  r=0.8        ign=0 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean
A3-d3-multi                N=40    M=13    D=3  K=6     BX=3  BY=3  r=0.8        ign=1 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean
A4-d2-multi                N=40    M=13    D=2  K=6     BX=2  BY=2  r=0.8        ign=1 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean
A5-d3-f16                  N=40    M=13    D=3  K=6     BX=3  BY=3  r=0.8        ign=1 f16=1
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean
A6-d2-f16-multi            N=40    M=13    D=2  K=6     BX=4  BY=4  r=0.8        ign=0 f16=1
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean

## B. d=4：分派是 `d==3 ? DD=3 : DD=2`，d=4 静默走 DD=2
B1-d4-random               N=40    M=13    D=4  K=6     BX=2  BY=2  r=0.8        ign=0 f16=0
   vs wrap-attrlocal-global-scan       bn1 53/53  bn3 53/53  bn7 53/53  bn40 53/53
   x-past-end read: clean
B2-d4-random               N=40    M=13    D=4  K=6     BX=2  BY=2  r=0.8        ign=0 f16=0
   vs wrap-attrlocal-global-scan       bn1 66/66  bn3 66/66  bn7 66/66  bn40 66/66
   x-past-end read: clean
B3-d4-confined             N=6     M=3     D=4  K=8     BX=2  BY=2  r=0.5        ign=0 f16=0
   vs wrap-attrlocal-global-scan       bn1 6/12  bn3 6/12  bn7 6/12  bn40 6/12
   x-past-end read: clean
   got row1(bn=1) = [0, 2, 4, -1, -1, -1, -1, -1, 1, -1, -1, -1, -1, -1, -1, -1, 4, 0, 2, -1, -1, -1, -1, -1]
   want(CELL_OWN) = [0, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1]

## C. d=1：host 把 d 取成 1（`GetDimNum()<=1 ⇒ d=1`，op_host/radius.cpp:34），kernel 仍走 DD=2
C1-d1                      N=12    M=4     D=1  K=6     BX=1  BY=1  r=0.8        ign=0 f16=0
   vs wrap-attrlocal-global-scan       bn1 18/27  bn3 18/27  bn7 18/21  bn40 18/21
   x-past-end read: READ-OOB
C2-d1-multi                N=40    M=13    D=1  K=6     BX=2  BY=2  r=0.8        ign=1 f16=0
   vs wrap-attrlocal-global-scan       bn1 38/49  bn3 38/49  bn7 44/64  bn40 44/67
   x-past-end read: READ-OOB

## D. r 极小：host 只存 r2（op_host/radius.cpp:68），kernel 门控是 `r2 > 0`（radius.cpp:125）
D-r1e-25                   N=5     M=2     D=3  K=4     BX=1  BY=1  r=1e-25      ign=0 f16=0
   vs wrap-attrlocal-global-scan       bn1 1/2  bn3 1/2  bn7 1/2  bn40 1/2
   x-past-end read: clean
   float32(r) = 1e-25  ⇒ r2 = 0.0  (r2>0 ? False)
   got  row1 = [-1, -1, -1, -1, -1, -1, -1, -1]
   want row1 = [0, -1, -1, -1, -1, -1, -1, -1]
D-r1e-30                   N=5     M=2     D=3  K=4     BX=1  BY=1  r=1e-30      ign=0 f16=0
   vs wrap-attrlocal-global-scan       bn1 1/2  bn3 1/2  bn7 1/2  bn40 1/2
   x-past-end read: clean
   float32(r) = 1e-30  ⇒ r2 = 0.0  (r2>0 ? False)
   got  row1 = [-1, -1, -1, -1, -1, -1, -1, -1]
   want row1 = [0, -1, -1, -1, -1, -1, -1, -1]
D-r1e-22                   N=5     M=2     D=3  K=4     BX=1  BY=1  r=1e-22      ign=0 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean
   float32(r) = 1e-22  ⇒ r2 = 9.80908925027372e-45  (r2>0 ? True)
   got  row1 = [0, -1, -1, -1, -1, -1, -1, -1]
   want row1 = [0, -1, -1, -1, -1, -1, -1, -1]
D-r1e-20                   N=5     M=2     D=3  K=4     BX=1  BY=1  r=1e-20      ign=0 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean
   float32(r) = 1e-20  ⇒ r2 = 9.99994610111476e-41  (r2>0 ? True)
   got  row1 = [0, -1, -1, -1, -1, -1, -1, -1]
   want row1 = [0, -1, -1, -1, -1, -1, -1, -1]

## E. ignore_same：剔除式 `(j-xb)==(i-yb)`（radius.cpp:142/150/158/166/177）
   pass 1 里 j < xb ⇒ 左式恒 < 0，右式 `i-yb >= 0` ⇒ **第二段永不剔除**
E1-ign-wrap                N=10    M=6     D=2  K=4     BX=2  BY=2  r=2          ign=1 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   vs STATEMENT-LITERAL(wrap,excl=global) bn1 4/4  bn3 4/4  bn7 4/4  bn40 4/4
   x-past-end read: clean
   got 里 (row0==row1) 的自配对槽: [(2, 2), (3, 3), (4, 4), (5, 5)]
   got  row1 = [1, 2, 3, 4, 2, 3, 4, 5, 2, 3, 4, 5, 6, 3, 4, 5, 6, 7, 4, 5, 6, 7, 8, 5]
   want row1 (CELL_OWN) = [1, 2, 3, 4, 2, 3, 4, 5, 2, 3, 4, 5, 6, 3, 4, 5, 6, 7, 4, 5, 6, 7, 8, 5]
   want row1 (CELL_STMT)= [1, 2, 3, 4, 2, 3, 4, 5, 6, 3, 4, 5, 6, 7, 4, 5, 6, 7, 8, 5, 6, 7, 8, 9]

## F. bx != by：`bx < by` 时 b>=bx 的查询整段 (-1,-1)（radius.cpp:232-238）
F1-bx2-by3                 N=45    M=18    D=3  K=6     BX=2  BY=3  r=1.2        ign=1 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean
   bn=1 全空查询数 = 6 / 18
   ref beyond=empty 口径下 CELL_OWN 自身也是同样的空段 ⇒ 见报告 §2 的"语义未定"标注
F2-bx3-by2                 N=45    M=18    D=3  K=6     BX=3  BY=2  r=1.2        ign=1 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean
   bn=1 全空查询数 = 0 / 18
   ref beyond=empty 口径下 CELL_OWN 自身也是同样的空段 ⇒ 见报告 §2 的"语义未定"标注
F3-bx1-by3                 N=45    M=18    D=3  K=6     BX=1  BY=3  r=1.2        ign=1 f16=0
   vs wrap-attrlocal-global-scan       bn1 72/144  bn3 72/144  bn7 72/144  bn40 72/144
   x-past-end read: clean
   bn=1 全空查询数 = 0 / 18
   ref beyond=empty 口径下 CELL_OWN 自身也是同样的空段 ⇒ 见报告 §2 的"语义未定"标注

## G. 退化：N=0 / M=0 / K=0 / r=0 / r=1e30 / 空批
G1-N0                      N=0     M=5     D=3  K=4     BX=1  BY=1  r=1          ign=0 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: n/a
G2-M0                      N=5     M=0     D=3  K=4     BX=1  BY=1  r=1          ign=0 f16=0
   x-past-end read: n/a
G3-K0                      N=5     M=3     D=3  K=0     BX=1  BY=1  r=1          ign=0 f16=0
   x-past-end read: n/a
G4-r0                      N=20    M=5     D=3  K=4     BX=2  BY=2  r=0          ign=0 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean
G5-r1e30                   N=20    M=5     D=3  K=4     BX=2  BY=2  r=1e+30      ign=0 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean
G6-emptyx                  N=20    M=6     D=3  K=4     BX=3  BY=3  r=1          ign=0 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean
G7-emptyy                  N=20    M=6     D=3  K=4     BX=3  BY=3  r=1          ign=0 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean

## H. K 边界：K=1 / 127 / 128 / 129 / 4096（v218 无定长栈数组）
H1-K1                      N=60    M=8     D=3  K=1     BX=2  BY=2  r=1.5        ign=1 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean
H1-K127                    N=60    M=8     D=3  K=127   BX=2  BY=2  r=1.5        ign=1 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean
H1-K128                    N=60    M=8     D=3  K=128   BX=2  BY=2  r=1.5        ign=1 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean
H1-K129                    N=60    M=8     D=3  K=129   BX=2  BY=2  r=1.5        ign=1 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean
H1-K4096                   N=60    M=8     D=3  K=4096  BX=2  BY=2  r=1.5        ign=1 f16=0
   vs wrap-attrlocal-global-scan       bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   x-past-end read: clean

