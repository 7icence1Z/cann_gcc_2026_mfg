# v181 验证（自写 numpy 参考 + 内核 MD5）
生成：`python build/cellrank/verify181.py`

## 1 自写 numpy 参考先对 v115 的矩阵格验真

参考规则 = v115 内核规则；对照 `radius_ref.golden(case, 'suffix-attrlocal-global-scan')`。

| 用例 | 拓扑 | 参考 vs 矩阵格 |
|---|---|---|
| c1_0 | bx=2 by=1 n=600 m=150 | **全等** (9600/9600) |
| c1_1 | bx=3 by=1 n=900 m=150 | **全等** (9600/9600) |
| c1_2 | bx=4 by=1 n=800 m=150 | **全等** (9600/9600) |
| c1_3 | bx=2 by=1 n=600 m=150 | **全等** (9600/9600) |
| c1_4 | bx=5 by=1 n=1000 m=90 | **全等** (2880/2880) |
| sen_0 | bx=2 by=4 n=40 m=20 | **全等** (160/160) |
| sen_1 | bx=2 by=4 n=600 m=600 | **全等** (9600/9600) |

## 2 v181 内核 vs 自写参考（pxwin=True）

证明「内核确实按 spec 实现了 px 反查」，而不是写坏了。

| 用例 | 内核 vs 参考 | 与 v115 输出 |
|---|---|---|
| c1_0 | **全等** (9600/9600) | IDENTICAL |
| c1_1 | **全等** (9600/9600) | IDENTICAL |
| c1_2 | **全等** (9600/9600) | IDENTICAL |
| c1_3 | **全等** (9600/9600) | IDENTICAL |
| c1_4 | **全等** (2880/2880) | IDENTICAL |
| sen_0 | **全等** (160/160) | DIFFER |
| sen_1 | **全等** (9600/9600) | DIFFER |

## 3 v115 vs v181 的 MD5（用例 1 拓扑必须全等，by>1 必须不等）

| 用例 | 拓扑 | v115 MD5 | v181 MD5 | 判定 |
|---|---|---|---|---|
| c1_0 | bx=2 by=1 m=150 px[1]=300 | `DA4502A362CC7F4770BF0CBDC5A63A2F` | `DA4502A362CC7F4770BF0CBDC5A63A2F` | IDENTICAL ✓ |
| c1_1 | bx=3 by=1 m=150 px[1]=300 | `43853D530DF2BB33DC30151A543814E2` | `43853D530DF2BB33DC30151A543814E2` | IDENTICAL ✓ |
| c1_2 | bx=4 by=1 m=150 px[1]=200 | `5DA2B64F985E5E89CC4AE3D52BE32640` | `5DA2B64F985E5E89CC4AE3D52BE32640` | IDENTICAL ✓ |
| c1_3 | bx=2 by=1 m=150 px[1]=300 | `6D81C84DD5FE73D4CF7C1B383ABCFBED` | `6D81C84DD5FE73D4CF7C1B383ABCFBED` | IDENTICAL ✓ |
| c1_4 | bx=5 by=1 m=90 px[1]=200 | `8D617F5F0A5C41DA75D25B0CF6EDDC14` | `8D617F5F0A5C41DA75D25B0CF6EDDC14` | IDENTICAL ✓ |
| sen_0 | bx=2 by=4 m=20 px[1]=20 | `DE2657B332501BFC7DCF40214C3E30DB` | `64AB368610A22FE47D5D799C3C37DB4B` | DIFFER ✓ |
| sen_1 | bx=2 by=4 m=600 px[1]=300 | `67AF234A758545FEC8BCFBDDED464DEC` | `DCC49E865752AA932AEED74123E878CD` | DIFFER ✓ |

**总判定：全部符合预期**
