# build/v1963_anyk —— `ops/radius/v1963-us4-anyk` 的自建第七门（**非常设门禁**）

> 本目录**不在 `build/` 的常设门禁里**，也**不是**判题/台账的一部分。它只回答一个问题：
> 「`RadiusSmallDirect` 放开 `k % 8 != 0` 之后，在 **`Process()` 的错位窗口**下，输出是否与标量链**逐字节等价**、
> 机制是否**真跑**」—— 这是四道常设门 + `prefire` **完全没有覆盖**的那条路（`AGENTS.md` §9 ⑳）。
> 状态：`RESULT: PASS`（P1/P2/P4/P5/P6/P8/P9 全 0），**1541 次真跑**；本机无 NPU ⇒ 一切 µs 一律 `[UNVERIFIED]`。

## 0 文件

| 文件 | 作用 |
|---|---|
| `drv_win.cpp` | 窗口化驱动：**逐核复刻** `KernelRadius::Process()`（L2510–2621）的分段与 64 B 缓存行窗口，然后只调 `RadiusRunSegs<DD,FP16,true>(a, s0, s1)` |
| `test_v1963.py` | 门本体：22 用例 × 20 组 `(bn, ofs, mode)` × 4 列（`REF/B/T/PAR`）+ `NEG` 列，**子进程真跑** |
| `test_v1963.log` | 最近一次全跑读数（UTF-8 / LF） |

## 1 驱动契约（`drv_win.cpp`）

```
drv_win.exe sim <case.txt> <out.txt> <col> <bn> <ofs> <mode>
```

- `case.txt` = `REF._mk_case` 的落盘格式；`col` 决定编译期形态：`REF`（标量链）/ `B`（`SMALL_US=false`）/
  `T`（本包）/ `PAR`（父包 `v1952`，用同一驱动编译）/ `NEG`（把行步长 `q*kk8u` 改回 `q*kk`）。
- **`bn` 是核数**，`a.q0 = m*bid/bn`、`a.q1 = m*(bid+1)/bn`（与 host 的 `blockDim` 分区同构）；
  `ofs ∈ [0,8)` ⇒ `off = 8*ofs` 是 `out` 相对 64 B 缓存行的相位（`out = base + PAD + ofs`，`base` 64 B 对齐）。
- `s0/s1` 的两行窗口 = 驱动内联的 `process_windows(m, kk, bid, bn, off)`，与 kernel 的 `Process()` **逐行同构**
  （含 `ph0 = ((64-off)&63)>>3`、`lo0 = qs0*kk + ((ph0 - qs0*kk) & 7)`、`qa0/qa1` 外包）。
- `mode 0` = 真窗口；`mode 1` = 全窗 `s0={0,m,0,E,0,E}`（不走 `Process()`，用于隔离窗口逻辑）；
  `mode 2` = 真窗口 + **故意越界写** `a.o0[2*E] = -12345`（金丝雀自测，必须 `rc=1`）。
- **金丝雀**：`out` 两侧各 8 槽 `424242`（`PAD = 64` 槽），任一被改 ⇒ 打印 `CANARY 左/右越界写` 并 `return 1`。
  ⇒ 它专门抓「窗口裁剪写越界」这类本地 shim **不会**报错的写错形态（本包真抓到过一条，见 §4）。
- 自报：`WIN bid=… s0=6 元组 s1=6 元组`、`GATE …`、`STAT …`、`ST2/ST3 cmp/gmsk/cvi`、`V1963 hit=… decl=…`
  （最后一行是 Python 侧解析 `hit/decl` 的唯一来源，缺了它就是 `-1/-1`）。

## 2 门的判别式（P1–P9）

| # | 判据 |
|---|---|
| P1 | `REF == B == T == PAR` **逐字节**（`binascii.crc32` + 全量比对；每列都是同一个驱动的不同编译形态） |
| P2 | `hit/decl` 等于预登记值（含 `n=200/2048/2049`、`r=0`、`bx>1` 等反例的 `decline` 预期） |
| P3 | 源码结构防回退（25 项）：去掉 `//` 注释后按字符串找锚点（**注释里引用旧闸会假红，故必须先 `codelines()`**） |
| P4 | 运行期：每核每段的 `hit/decl` 与 Python 复刻 `expect()` 逐个比对（含 `WIN` 六元组 vs `windows()`） |
| P5 | 父包对照：`k%8!=0` ⇒ 父包 `hit` **恒 0**、但 `decl > 0`（证明它**尝试过**而不是没进函数） |
| P6 | 负向对照 `NEG`：`k%8!=0` 且行内有非 `-1` 槽时必须 `NEG != REF`（17 `DIFF` / 5 `SAME`，5 条都打印原因） |
| P7 | 窗口自证：两行窗口**恰好覆盖** `[0,e)` 且两两不交；`Σnq == m`（快路）/ `Σnq > m`（慢路，设计如此） |
| P8 | `GatherMask` 计数 = `Σnq`（每查询恰好 1 次 ⇒ 「零 V→S」机制真跑）；`decl > 0` 的段不参与 |
| P9 | 金丝雀自测（`mode 2`）必须 `rc=1` 并打印 `CANARY 右越界写` ⇒ 证明 P1 的越界检查不是空转 |

运行计划（每用例 20 组）：`bn=40` × `ofs 0..7` × `mode 0` + `bn∈{1,20}` × `ofs∈{0,1,7}` × `mode 0` +
`bn∈{1,20}` × `ofs∈{0,4}` × `mode 1` + `bn=40` × `ofs∈{0,4}` × `mode 1`。
`bn=40` = 判题拓扑（`AGENTS.md` §9 ⑳ 的硬要求）；`bn=20` = µs 四格真机核数（`wide_axis` 钳位后）。

## 3 复跑

```bat
python -X utf8 -B build/v1963_anyk/test_v1963.py
```

编译在脚本内用 `cl`（MSVC）+ `build/research/2dtile/shim2dt.h` 完成，5 个 exe 落在 `build/v1963_anyk/bin/`。
单次全跑 ≈ 1541 次 exe（22 用例 × ~70 次）。日志 UTF-8 / LF。

## 4 这道门真抓到的 bug（留档，防回退）

1. **越界写**：`loH` 在「窗口比 4 槽还窄」时被推到 `hi` 之外，头部标量循环写到窗口外
   （`a-k2-d2-m50-n200-f16 bn=40 ofs=1 mode=0`，`s0 = 0,4,0,7,3,3`）。修法 `if (loH > hi) { loH = hi; }`。
   —— 这是本地 shim 环境下**唯一**还能被抓到的写错形态 ⇒ P9 的金丝雀自测是必需的，不是装饰。
2. **`hit/decl` 恒 `-1/-1`**：驱动没打印 `V1963 hit=… decl=…`（走的是 stderr）。修法：补打印。
3. **P5 假绿**：父包对照最初只在 `bn=1` 跑，而 `bn=1` 时容量闸让新旧两路**都** decline ⇒「父包 hit=0」是同义反复。
   修法：父包对照固定在 `bn=40`，并要求 `decl > 0`。
4. **P6 假红**：`NEG` 在 `bn=1` 被容量闸 decline ⇒ 输出与 `T` 相同（假 `SAME`）。修法：`NEG` 只在 `bn=40` 跑。
5. **P8 假红**：`gmsk != Σnq` 在「某段 decline」时必然成立（重臂也发 `GatherMask`）。修法：只查 `decl == 0` 的组。

## 5 缺口（**本门证不了什么**）

`build/research/2dtile/shim2dt.h` **不实现**：① 32 B 向量写粒度；② `PaddingMode::Normal` 的逐块补齐；
③ DMA 引擎的任何对齐/越界规则；④ AICore 的「禁 `unsigned↔浮点` 强转」（这条由 `_prefire_check` 静态拦）。
⇒ 本门只证**值语义**：`k % 8 != 0` 在**错位窗口**下与标量链逐字节等价、机制真跑、每个槽写且只写一次。
**真机对齐语义（`DataCopyPad` 的 `Normal` 补齐、GM 基址相位）一条都没证** —— 那两条只有平台能证，
风险与回退方式写在 `ops/radius/v1963-us4-anyk/NOTES.md` §7.1/§7.2。
