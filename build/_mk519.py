# -*- coding: utf-8 -*-
"""生成 v519-ubref：稠密向量臂的"门内复核"改用**块内已在 UB 的原始坐标**，不再回 GM 逐点重读。

唯一变量：复核坐标的来源 GM → UB。算术、阈值、遍历次序、落槽、判据逐字不变。
"""
import io
import os
import shutil

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "ops", "radius", "v511-f2cast")
DST = os.path.join(REPO, "ops", "radius", "v519-ubref")
KER = os.path.join(DST, "op_kernel", "radius.cpp")

if os.path.isdir(DST):
    shutil.rmtree(DST)
shutil.copytree(SRC, DST)

s = io.open(KER, encoding="utf-8").read()
n0 = len(s)

anchor = "    if (DD == 3) {\n        float a2 = p[2] - y2;\n        d2 = d2 + a2 * a2;\n    }\n    return d2;\n}"
assert s.count(anchor) == 1, "RadiusDist2 anchor"

helpers = anchor + """

// [v519-ubref] 门内复核的坐标来源：GM → **块内已经在 UB 里的原始坐标**。
//   旧写法（v511 及以前）在稠密向量臂里这样复核：
//       RadiusDist2<DD,false>(a.x, g, ...)      // 每条查询、每个点、每维一次 **GM 标量读**
//   而这一块的原始坐标刚刚被 DataCopy(raw, gx[base*DD]) 搬进 UB 供向量门使用
//   ⇒ 同一批字节走了两遍（一遍向量搬入、一遍标量从 GM 再读）。
//   稠密格上门几乎全开，等于每条查询多付 2048 点 x DD 次 GM 标量读。
//   下面两个函数只把"读哪里"从 GM 换成 UB：派生顺序、结合顺序、阈值全都逐字不变。
//   - fp32 臂：raw 就是 gx[base*DD] 的逐字节拷贝 ⇒ 位等价。
//   - fp16 臂：rawF 是 Cast(rawH, CAST_NONE) 的 fp32 解，CAST_NONE 是 fp16->fp32 的无损加宽
//     ⇒ 与 RadiusHalf2Float 手写解码逐位一致；且门控向量路径本来就用同一个 rawF 算 d2。
template <int64_t DD>
__aicore__ inline float RadiusDist2Ub32(LocalTensor<float> raw, int64_t jj,
                                        float y0, float y1, float y2) {
    const int64_t o = jj * DD;
    const float a0 = raw.GetValue((uint32_t)(o + 0)) - y0;
    const float a1 = raw.GetValue((uint32_t)(o + 1)) - y1;
    float d2 = a0 * a0 + a1 * a1;
    if (DD == 3) {
        const float a2 = raw.GetValue((uint32_t)(o + 2)) - y2;
        d2 = d2 + a2 * a2;
    }
    return d2;
}

template <int64_t DD>
__aicore__ inline float RadiusDist2UbF(LocalTensor<float> rawF, int64_t jj,
                                       float y0, float y1, float y2) {
    const int64_t o = jj * DD;
    const float a0 = rawF.GetValue((uint32_t)(o + 0)) - y0;
    const float a1 = rawF.GetValue((uint32_t)(o + 1)) - y1;
    float d2 = a0 * a0 + a1 * a1;
    if (DD == 3) {
        const float a2 = rawF.GetValue((uint32_t)(o + 2)) - y2;
        d2 = d2 + a2 * a2;
    }
    return d2;
}"""
s = s.replace(anchor, helpers, 1)

old = "                        if (!(RadiusDist2<DD, false>(a.x, g, y0[q], y1[q], y2[q]) <= a.r2)) { continue; }"
new = ("                        // [v519] 复核坐标改从块内 UB 平面读（原来是回 GM 逐点标量重读）\n"
       "                        if (!(RadiusDist2Ub32<DD>(raw, jj, y0[q], y1[q], y2[q]) <= a.r2)) { continue; }")
assert s.count(old) == 1, "fp32 recheck anchor"
s = s.replace(old, new, 1)

old = "                        if (!(RadiusDist2<DD, true>(a.x, g, y0[q], y1[q], y2[q]) <= a.r2)) { continue; }"
new = ("                        // [v519] 复核坐标改从块内 UB 平面 rawF 读（fp16 已 CAST_NONE 无损解成 fp32）\n"
       "                        if (!(RadiusDist2UbF<DD>(rawF, jj, y0[q], y1[q], y2[q]) <= a.r2)) { continue; }")
assert s.count(old) == 1, "fp16 recheck anchor"
s = s.replace(old, new, 1)

for anchor2, tag in (("            DataCopy(raw, gx[(uint32_t)(base * DD)], nf8);", "fp32"),
                     ("            DataCopy(rawH, gxh[(uint32_t)(base * DD)], nf16);", "fp16")):
    assert s.count(anchor2) == 1, "DataCopy anchor " + tag
    guard = ("            // [v519] WAR：块内原始坐标的最后读者现在是**标量复核** ⇒ 覆写前先把管道排空\n"
             "            PipeBarrier<PIPE_ALL>();\n")
    s = s.replace(anchor2, guard + anchor2, 1)

io.open(KER, "w", encoding="utf-8", newline="").write(s)
print("kernel written: %d -> %d bytes" % (n0, len(s)))

io.open(os.path.join(DST, "README.md"), "w", encoding="utf-8", newline="").write(
    "# v519-ubref —— 稠密向量臂的门内复核：坐标来源 GM -> 块内 UB\n\n"
    "血统 v511-f2cast（纪录包，均分 24.867）。唯一变量：RadiusVecGateScan / RadiusVecGateScanHalf\n"
    "标量复核段读坐标的位置。旧版每点 DD 次 GM 标量读；新版读本块已经搬进 UB 的那一份。\n"
    "算术、阈值、遍历次序、落槽、空槽填法全部逐字不变。详见 NOTES.md。\n")

io.open(os.path.join(DST, "NOTES.md"), "w", encoding="utf-8", newline="").write(
    """# v519-ubref —— 门内复核不再回 GM：同一批字节不再走两遍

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
""")
print("package written:", DST)
