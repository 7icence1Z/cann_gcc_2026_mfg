# v519-ubref —— 门内复核不再回 GM：同一批字节不再走两遍

血统：`v511-f2cast`（现任纪录包，均分 **24.867**，内核 md5 `578A5F72D1078AB46483E2DB7076E1DA`）。
本包只改 `op_kernel/radius.cpp` 里**两处**复核判据的**坐标来源**。

## 1. 唯一变量

稠密向量臂是"边搬边扫"：每 1024 点一块，先 `DataCopy` 把原始坐标搬进 UB（`raw` / `rawH`），
向量单元据此算 d2、做 64 点块门；块门打开后再用**标量**逐点精确复核。旧版复核长这样：

```cpp
// v511（两处，fp32 臂与 fp16 臂各一）
if (!(RadiusDist2<DD, false>(a.x, g, y0[q], y1[q], y2[q]) <= a.r2)) { continue; }
//                          ^^^ a.x 是 __gm__ 基址，g 是全局点号 ⇒ 每点 DD 次 GM 标量读
```

而这一块的原始坐标**刚刚才被搬进 UB** ⇒ 同一批字节走两遍：一遍向量搬入、一遍标量从 GM 再读。
稠密格（c4/c5/c6）上门几乎全开 ⇒ 等于**每条查询白付 2048 点 x DD 次 GM 标量读**。

本包改成读块内已有的那一份：

```cpp
// v519
if (!(RadiusDist2Ub32<DD>(raw,  jj, y0[q], y1[q], y2[q]) <= a.r2)) { continue; }   // fp32 臂
if (!(RadiusDist2UbF <DD>(rawF, jj, y0[q], y1[q], y2[q]) <= a.r2)) { continue; }   // fp16 臂
```

`jj` 是块内局部点号（`g = base + jj`，`jj < valid`），`raw` / `rawF` 的布局是 `jj*DD + d`，
与 `gx[base*DD]` 逐元素对应。

## 2. 为什么是位等价（不是近似）

- **fp32 臂**：`raw` 是 `DataCopy(raw, gx[base*DD], nf8)` 的产物，逐字节拷贝 ⇒ 取出的 float 与 GM 完全相同。
- **fp16 臂**：`rawF` 是 `Cast(rawH, RoundMode::CAST_NONE)` 的结果。fp16 -> fp32 是无损加宽，`CAST_NONE`
  不引入任何舍入 ⇒ 与手写解码 `RadiusHalf2Float` 逐位一致（该函数已对 0...65535 全部输入与 numpy 对拍）。
  且门控向量路径本来就用同一个 `rawF` 算 d2 ⇒ 两个读者共用一份解码。
- 派生顺序保持一致：`a0*a0 + a1*a1`，DD=3 时再 `d2 = d2 + a2*a2`，阈值仍是 `<= a.r2`。

## 3. 顺带必须动的一处：WAR 归属

块缓冲的最后读者从**向量**（`Gather`）变成了**标量**（复核）。原来靠 `SetFlag<HardEvent::V_MTE2>`
挡住下一块的 `DataCopy`，现在这项职责要交给标量侧 ⇒ 两处块首 `DataCopy` 之前各加一对：

```cpp
PipeBarrier<PIPE_ALL>();
```

语义：等此前所有管道（含标量复核）排空，再允许 DMA 覆写块缓冲。用 `PIPE_ALL` 而不是
`SetFlag<HardEvent::S_MTE2>` 的原因：本仓 `_suite_vec` 的 shim 里 `HardEvent` 没有 `S_MTE2`
（实测编译报 `'S_MTE2' is not a member of 'AscendC::HardEvent'`），而 `PipeBarrier<PIPE_ALL>`
在 shim 与真机都存在、强度更高。代价是每块一次全屏障，相对该块 1024 点的向量活可忽略。
fp16 臂的 `rawF` 由 `Cast`（V 侧）写，而 `Cast` 排在这次 `DataCopy` 之后 ⇒ 该守卫传递性地也护住了它。

## 4. 预期与判据（发炮前登记）

- **收益**：c4/c5/c6 三条稠密格**共同**受益（c3 同臂）。
  若 GM 重读占 c4 的三成，`1331.7 -> ~930`（12.8x -> 8.9x，分 13.7 -> 17.9）；
  保守一半也有 `1331.7 -> 1130`（10.9x ⇒ 分 15.1，均分 +0.17）。
- **判据**：`c4 <= 1200` ⇒ 机制成立，继续沿"去掉重复字节流"；
  `1200 < c4 <= 1290` ⇒ 份额小，另找；
  `c4 > 1290` ⇒ GM 标量读本来就是流水线化的、不构成瓶颈 ⇒ 本条闭合。
- **风险**：`c1/c2/c7/c8` 是入场固定开销格，本改动理论上 no-op（+-3 µs 噪声）；
  `c3` 与之同臂，若它明显变慢则说明 UB 标量读比 GM 标量读更贵（那就整条翻转）。

## 5. 读数

sid `未发`。
