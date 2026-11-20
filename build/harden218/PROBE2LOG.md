## P1  r2 下溢边界（v218；x[0] 与 y[0] 完全重合 ⇒ 真值有 1 个命中）
P1-r1em30                      N=3    M=1    D=3  K=4    BX=1  BY=1  r=1e-30     ign=0 f16=0
   vs wrap-attrlocal-global-scan         bn1 1/2  bn3 1/2  bn7 1/2  bn40 1/2
   r=1e-30      float32(r*r)=0             r2>0 ? False  kernel row1=[-1, -1, -1, -1]
P1-r1em25                      N=3    M=1    D=3  K=4    BX=1  BY=1  r=1e-25     ign=0 f16=0
   vs wrap-attrlocal-global-scan         bn1 1/2  bn3 1/2  bn7 1/2  bn40 1/2
   r=1e-25      float32(r*r)=0             r2>0 ? False  kernel row1=[-1, -1, -1, -1]
P1-r1em23                      N=3    M=1    D=3  K=4    BX=1  BY=1  r=1e-23     ign=0 f16=0
   vs wrap-attrlocal-global-scan         bn1 1/2  bn3 1/2  bn7 1/2  bn40 1/2
   r=1e-23      float32(r*r)=0             r2>0 ? False  kernel row1=[-1, -1, -1, -1]
P1-r2em23                      N=3    M=1    D=3  K=4    BX=1  BY=1  r=2e-23     ign=0 f16=0
   vs wrap-attrlocal-global-scan         bn1 1/2  bn3 1/2  bn7 1/2  bn40 1/2
   r=2e-23      float32(r*r)=0             r2>0 ? False  kernel row1=[-1, -1, -1, -1]
P1-r2p6em23                    N=3    M=1    D=3  K=4    BX=1  BY=1  r=2.6e-23   ign=0 f16=0
   vs wrap-attrlocal-global-scan         bn1 1/2  bn3 1/2  bn7 1/2  bn40 1/2
   r=2.6e-23    float32(r*r)=0             r2>0 ? False  kernel row1=[-1, -1, -1, -1]
P1-r2p65em23                   N=3    M=1    D=3  K=4    BX=1  BY=1  r=2.65e-23  ign=0 f16=0
   vs wrap-attrlocal-global-scan         bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   r=2.65e-23   float32(r*r)=1.4013e-45    r2>0 ? True   kernel row1=[0, -1, -1, -1]
P1-r2p7em23                    N=3    M=1    D=3  K=4    BX=1  BY=1  r=2.7e-23   ign=0 f16=0
   vs wrap-attrlocal-global-scan         bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   r=2.7e-23    float32(r*r)=1.4013e-45    r2>0 ? True   kernel row1=[0, -1, -1, -1]
P1-r3em23                      N=3    M=1    D=3  K=4    BX=1  BY=1  r=3e-23     ign=0 f16=0
   vs wrap-attrlocal-global-scan         bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   r=3e-23      float32(r*r)=1.4013e-45    r2>0 ? True   kernel row1=[0, -1, -1, -1]
P1-r1em22                      N=3    M=1    D=3  K=4    BX=1  BY=1  r=1e-22     ign=0 f16=0
   vs wrap-attrlocal-global-scan         bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   r=1e-22      float32(r*r)=9.80909e-45   r2>0 ? True   kernel row1=[0, -1, -1, -1]

## P2  v222 `float bd[128]; int64_t bj[128];`（radius.cpp 里 `kRadiusDistCap = 128`）
P2-v222-K8                     N=200  M=6    D=3  K=8    BX=2  BY=2  r=5         ign=1 f16=0
   vs STATEMENT-LITERAL(wrap,excl=global) bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
P2-v222-K128                   N=200  M=6    D=3  K=128  BX=2  BY=2  r=5         ign=1 f16=0
   vs STATEMENT-LITERAL(wrap,excl=global) bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
P2-v222-K129                   N=200  M=6    D=3  K=129  BX=2  BY=2  r=5         ign=1 f16=0
   vs STATEMENT-LITERAL(wrap,excl=global) bn1 768/768  bn3 768/768  bn7 768/768  bn40 768/768
P2-v222-K4096                  N=200  M=6    D=3  K=4096 BX=2  BY=2  r=5         ign=1 f16=0
   vs STATEMENT-LITERAL(wrap,excl=global) bn1 597/597  bn3 597/597  bn7 597/597  bn40 597/597
   ⇒ k<=128 与本包声称的 distidx 格逐元素相同；k>=129 静默退化为"扫描序前 K"

## P3  同一份 x/y/ptr_y，只改 ptr_x 划批 ⇒ 自配对从"被剔除"变"被保留"
P3a-bx1-px[0,20]               N=20   M=20   D=2  K=2    BX=1  BY=2  r=0.01      ign=1 f16=0
   vs wrap-attrlocal-global-scan         bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   vs STATEMENT-LITERAL(wrap,excl=global) bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   bn=1 填充槽=0  其中 (row0==row1) 自配对槽=0 []
P3b-bx2-px[0,5,20]             N=20   M=20   D=2  K=2    BX=2  BY=2  r=0.01      ign=1 f16=0
   vs wrap-attrlocal-global-scan         bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   vs STATEMENT-LITERAL(wrap,excl=global) bn1 10/20  bn3 10/20  bn7 10/20  bn40 10/20
   bn=1 填充槽=10  其中 (row0==row1) 自配对槽=10 [(10, 10), (11, 11), (12, 12), (13, 13), (14, 14), (15, 15), (16, 16), (17, 17), (18, 18), (19, 19)]
P3c-bx2-px[0,20,20]-emptyX1    N=20   M=20   D=2  K=2    BX=2  BY=2  r=0.01      ign=1 f16=0
   vs wrap-attrlocal-global-scan         bn1 0/0  bn3 0/0  bn7 0/0  bn40 0/0
   vs STATEMENT-LITERAL(wrap,excl=global) bn1 10/20  bn3 10/20  bn7 10/20  bn40 10/20
   bn=1 填充槽=10  其中 (row0==row1) 自配对槽=10 [(10, 10), (11, 11), (12, 12), (13, 13), (14, 14), (15, 15), (16, 16), (17, 17), (18, 18), (19, 19)]

