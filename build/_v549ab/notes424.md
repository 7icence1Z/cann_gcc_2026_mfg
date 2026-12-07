
## §4.24 2026-11-22 19:5x —— 「`install rc=0` 全绿但编的是别人的内核」：双端 md5 校验（`ubdeep` 踩坑 + `c3-hunt` 反例）

> 本节由 `ubdeep` 追加（APPEND-ONLY）。本节只讲**仪器**，不讲策略。

### ① 事实：真机 `ab/proj_ub` 被多个代理共用，踩踏时"全绿"

2026-11-22 19:1x，`ubdeep` 的 `v585` 第一次私有构建出现两种表现，**都不报错**：

| 表现 | 日志长相 | 危险性 |
|---|---|---|
| A：构建目录被删 | `ld.lld: cannot open …_mix_aiv_0.o: No such file or directory` ⇒ `build rc=1` | **低**（看得出来） |
| B：源码被别人换掉 | `=== kernel md5 (staged) ===` 打的是**别人的** md5，`install rc=0`、`BUILD DONE` 照打 | **致命**（假绿） |

实测：`v585` 重编那一发 staged md5 = `8BBDE6CE…`，而本包源码 = `1A9C1785…` ⇒ 编的是别人的内核，
`ab/pinstall/v585` 里装的是别人的东西，**`_suite_vec` 也会 PASS**（语义当然对，只是不是我们的包）。

### ② 对策（已落地）：私有构建树

`build/_v549ab/ub2.py` + `build/_v549ab/build_ub2.sh` —— 构建树搬到 **`/workspace/dsh/wr/ab_ubdeep/proj_ub`**（单用），
**安装树仍写共享 `ab/pinstall/<名字>`**（名字唯一 ⇒ 不冲突，`ab2.sh run5` 一行都不用改）。
`ub.py stage/launch` 继续写共享 `proj_ub` ⇒ **多代理在场时不要用**。

### ③ 🔴 判据（两句话，必须同时满足）

1. **自己的包**：构建日志**头** `kernel md5 (staged)` 与**尾** `kernel md5 (end)` 都等于本包 `op_kernel/radius.cpp` 的 md5；
2. **基线树**（`c3-hunt` 的反例，`ubdeep` 补）：`ab/pinstall/<基线名>/kernel_md5.txt` 必须**对着血统包**核一遍。

基线这条是血换来的：`c3-hunt` 曾把 `pinstall/v550nb` 当 `v550` 基线读，实际它的内核是 **`751FE4B7…`**（别人的包）⇒
「+94% 回归」是假读数，白判一轮。
（`ubdeep` 侧同时期是干净的：`_ab585.py` 每次通过 `ab2.sh run5` 打出的 `kernel md5 = 1f13c83e…` 就是 `v550-seghalf`
的血统 md5，所以 `v583` / `v585` 的七格 OUTBIN 表**两端**都可核。）

⇒ **纪律：任何 A/B 报表都要带"两端的 kernel md5 各自等于哪颗血统二进制"**，只写"install rc=0"不算数。

### ④ 旁证：`c3-hunt` 的三份日志是干净的（本轮核对结论）

`v580c3h2` `F8D10F7C…` / `v550true` `1F13C83E…` / `v580c3h` `D3FDB1B2…`，三份都自洽，且两棵安装树
在 c3 形上交替跑出**稳定 10% 差 + 6 个 fixture OUTBIN 全同** —— 别人的内核不会恰好在该 shape 上快 10%。
⇒ 那批 c3 读数**不作废**。
