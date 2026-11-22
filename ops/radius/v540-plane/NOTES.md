# v540-plane —— 平面臂（跳过索引表 + Gather）按 n 门控 · **封存，不发**

- 血统：`ops/radius/v511-f2cast`，内核 md5 `578A5F72D1078AB46483E2DB7076E1DA`
  ⇒ 本包 md5 **`9DE951D8F1E7FC216708DC418C0D41E8`**（2258 → 2267 行）
- sid：**未发**（本包不进判题；结论全部来自真机 devlab 与 `_suite_vec`，**0 发额度**）
- 生成脚本：`build/_mk_v540.py`；真机 A/B 记录：`build/devlab/wr/wr511_v540plane_1152.txt`，
  对比脚本 `build/_ab_v540.py`，孪生目录 `build/devlab/wr/_pkg511p`（`WR_PKG=_pkg511p`）

## §1 唯一变量

`radius.cpp` 里 `#define NRC_GM_PLANE 0` 关着的那条**平面臂**（L1189–L1230）——它用
`DataCopyPad(blockCount=nvu, blockLen=4, srcStride=(DD-1)*4)` 把三个坐标平面**直接按步长 DMA 出来**，
因此既不需要 `ix` 字节偏移表（`ntab/2` 次 64 位标量 `SetValue`），也不需要每块 3 条 `Gather`。

本包把三处**编译期门**改成同一个运行时 `planeG`：

| 位置 | 改动 |
|---|---|
| 造表（原 `#if !NRC_GM_PLANE`） | `if (!planeG) { …建表… }` |
| 装载·平面臂（原 `#if NRC_GM_PLANE`） | `if (planeG) { …strided DMA… }` |
| 装载·老路（原 `#else`） | `} else { …DMA + 3×Duplicate + 3×Gather… }` |

`const bool planeG = (!FP16) && (n >= 8) && (n <= 4096);`
⇒ **fp16 格与 n>4096 的 fp32 格（含全部 ms 格）走原路，逐字节不变**；`NRC_GM_PLANE` 常量仍是 0
⇒ `UNIT` / UB 偏移 / 表容量一个字节没动（不动布局是刻意的）。
平面臂里补了一段尾段 `Duplicate(c0[nvu], GRID_FAR, NB-nvu)`：老路是"整段铺底再 Gather 覆盖"，
平面臂没有铺底，不补的话 `[nvu, NB)` 会是**上一块的坐标**。

## §2 判决：**不发**。两条独立证据都说它没有赢面，其中第二条推翻了「造表很贵」这个模型

### ① 语义：`_suite_vec.py` 29 个用例里 7 个不一致（封存前没修好）

`n256-d2-k8 / n1025-d2-k8 / n2048-d2-k8 / n2049-d2-k16 / dense-d3-n1025 / fullk64-d3-n1025 / ign-d2-n1025`。
全部落在 `n ≤ 4096` 的 fp32 列（= 唯一走平面臂的那一列），`n=4097/16385` 全对。
补尾段 `Duplicate` 后**失败集合一字不变** ⇒ 不是尾段问题，而是平面臂本身与老路不等价
（`shim2dt.h` L446–L459 的 strided `DataCopyPad` 是按 CANN 口径逐块实现的，不是空实现）。
**这条没有归因完 ⇒ 就算性能好也不许发**（纪律：双门全绿才谈发炮）。

### ② 性能：真机 A/B，12 个小 n fp32 格合计 **+2.74 µs（略负）**

同一具孪生、同一 driver、同一 seed，`diag=0`：

| 格（fp16/n/m/K/fills） | v511 | v540 | Δ |
|---|---|---|---|
| 0/256/20/120/228 | 8.38 | 8.36 | −0.02 |
| 0/512/20/120/224 | 9.90 | 9.32 | −0.58 |
| 0/1024/20/120/235 | 10.22 | **13.10** | **+2.88** |
| 0/1024/75/32/248 | 13.02 | 13.04 | +0.02 |
| 0/1792/20/120/233 | 12.78 | 13.02 | +0.24 |
| 0/2048/20/32/65 | 11.16 | 11.00 | −0.16 |
| 0/2048/200/64/1555 | 18.76 | 17.66 | −1.10 |
| 小 n fp32 合计（12 格） | **271.62** | **274.36** | **+2.74** |
| 0/20000/4096/64（对照） | 553.64 | 553.44 | −0.20 |
| 0/60000/4096/64（对照） | 1287.32 | 1288.72 | +1.40 |

**机制读法**：`n=1024` 那格把整张表（512 次 64 位标量写）**全删掉**、换成 3 条 2048 块 × 4 B 的
strided DMA，结果**慢了 2.88 µs** ⇒
- 2048 个 4 B 小块的 DMA 描述符开销**大于**一次连续 DMA + 3 条 `Gather`；
- **`ix` 造表根本不是那 10 µs 的主人。** 真机 ENTRY_DECOMP 里「造表后即 return 的增量 +10.3 µs @ n=1025」
  不能按「表项数 × 20 ns」外推 —— v540 把表整张删掉只换来 ±0，说明那 +10.3 µs 是**探针自造的布局/体积税**，
  不是造表本身。参见 `PORTAL_STATE.md` §4.9。

## §3 由此得到的两条硬事实（可引用的那部分）

1. **`ix` 索引表成本 ≪ 10 µs**（n=1024 整表删除 ⇒ 时间不变）。造表这条线从「贵」降级为「不贵」，
   与「造表向量化 4 发 0 成功」一起，正式关闭。
2. **小 n 格的平面 DMA 不是免费的**：2048 块 4 B ≈ +2.9 µs（相对 1 条连续 DMA + 3 Gather）。
   ⇒ 榜首在 c1/c8 上省下的 5–6 µs **不可能**来自「换掉造表」这条路，只能在**启动/装载/写端**里找。

## §4 复现

```
python -X utf8 -B build/_mk_v540.py
python -X utf8 -B build/_suite_vec.py v540-plane          # 7/29 不一致（见 §2①）
python -X utf8 -B build/devlab/wr/wr511_mk.py build/devlab/wr/_pkg511p v540-plane
$env:WR_PKG='_pkg511p'
python -X utf8 -B build/devlab/wr/wr511_stage.py up
python -X utf8 -B build/devlab/wr/wr511_stage.py build    # rc=0, SUCCESS
python -X utf8 -B build/devlab/wr/wr511_stage.py run 20 0 # 记录见 §2②
python -X utf8 -B build/_ab_v540.py
```
