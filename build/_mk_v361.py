# -*- coding: utf-8 -*-
"""生成 v361-fp16grid：把稠密臂（RadiusGridScan）从 fp32 扩到 fp16。

唯一变量：fp16 单批（!seg）输入在 n >= GRID_NB 时也走稠密臂，块载入换成
「半精度 DataCopy(16 half = 32 B 粒度) + Cast(CAST_NONE) 解成 fp32 交错平面」，
其余（d2 累加次序 / CompareScalar / GatherMask 压实 / 自剔除 / 截断 / 空槽 / 写端）逐字不动。

用法：python -B build/_mk_v361.py [基线包名]     默认 v358-gmask
"""
import io
import os
import sys
import shutil
import hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = sys.argv[1] if len(sys.argv) > 1 else 'v358-gmask'
DST = 'v361-fp16grid'

SRC = os.path.join(OPS, BASE)
OUT = os.path.join(OPS, DST)
assert os.path.isdir(SRC), 'base package missing: ' + SRC

FILES = [
    'CMakeLists.txt',
    'op_host/CMakeLists.txt',
    'op_host/radius.cpp',
    'op_kernel/CMakeLists.txt',
    'op_kernel/radius.cpp',
    'op_kernel/radius_tiling.h',
    'op_kernel/tiling_key_radius.h',
]

if os.path.isdir(OUT):
    shutil.rmtree(OUT)
for rel in FILES:
    s = os.path.join(SRC, rel.replace('/', os.sep))
    d = os.path.join(OUT, rel.replace('/', os.sep))
    os.makedirs(os.path.dirname(d), exist_ok=True)
    shutil.copyfile(s, d)
for rel in ('NOTES.md', 'README.md'):
    shutil.copyfile(os.path.join(SRC, rel), os.path.join(OUT, rel))
print('copied %d files from %s' % (len(FILES) + 2, BASE))

KP = os.path.join(OUT, 'op_kernel', 'radius.cpp')
t = io.open(KP, encoding='utf-8', newline='').read()
assert '\r' not in t


def rep(old, new, cnt=1):
    global t
    c = t.count(old)
    assert c == cnt, 'anchor count %d (expect %d): %r' % (c, cnt, old[:70])
    t = t.replace(old, new)


# ---------- A. 模板参数加 FP16 ----------
rep(
    u"template <int DD>\n"
    u"__aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n",
    u"// [v361] `FP16` 是编译期常量：块载入那一段按它二选一，其余逐字同 fp32 版。\n"
    u"template <int DD, bool FP16>\n"
    u"__aicore__ inline bool RadiusGridScan(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,\n")

# ---------- B. UB 布局：新增 fp16 原始交错平面（fp32 实体化长度 0 ⇒ 账不变）----------
rep(
    u"    const uint32_t oRAW = cur; cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (NB * DD * 4)) + 63u) & ~63u);\n",
    u"    const uint32_t oRAW = cur; cur = ((cur + (uint32_t)(NRC_GM_PLANE ? 0 : (NB * DD * 4)) + 63u) & ~63u);\n"
    u"    // [v361] fp16 原始交错平面 NB*DD*2 B。**只在 FP16 实体化里占空间**：\n"
    u"    //   fp32 实体化时 oRAWH = oQY0 且长度 0 ⇒ ubEnd 与基线逐字节相同（c3–c6 的 UB 布局不动）。\n"
    u"    const uint32_t oRAWH = cur; cur = ((cur + (uint32_t)((FP16 && !NRC_GM_PLANE) ? (NB * DD * 2) : 0) + 63u) & ~63u);\n")

# ---------- C. 张量声明 ----------
rep(
    u"#if !NRC_GM_PLANE\n"
    u"    LocalTensor<float>    raw (TPosition::VECCALC, oRAW, (uint32_t)(NB * DD));\n"
    u"#endif\n",
    u"#if !NRC_GM_PLANE\n"
    u"    LocalTensor<float>    raw (TPosition::VECCALC, oRAW, (uint32_t)(NB * DD));\n"
    u"    // [v361] fp16 侧：长度在 fp32 实体化里是 1 且与 oQY0 同址，但那段代码不会被编译进来。\n"
    u"    LocalTensor<half>     rawH(TPosition::VECCALC, oRAWH, (uint32_t)((FP16 && !NRC_GM_PLANE) ? (NB * DD) : 1));\n"
    u"#endif\n")

# ---------- D. GM 视图 ----------
rep(
    u"    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);\n"
    u"    GlobalTensor<float> gx;\n"
    u"    gx.SetGlobalBuffer(xgp);\n",
    u"    __gm__ float *xgp = reinterpret_cast<__gm__ float *>(a.x);\n"
    u"    GlobalTensor<float> gx;\n"
    u"    gx.SetGlobalBuffer(xgp);\n"
    u"    // [v361] fp16 侧的 GM 视图（每次调用只有一次指针赋值，无搬运）\n"
    u"    GlobalTensor<half> gxh;\n"
    u"    gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));\n")

# ---------- E. 查询行 y 解码 ----------
rep(
    u"            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (qbase + q) * DD;\n"
    u"            qy0.SetValue((uint32_t)q, yf[0]);\n"
    u"            qy1.SetValue((uint32_t)q, yf[1]);\n"
    u"            if (DD == 3) { qy2.SetValue((uint32_t)q, yf[2]); }\n",
    u"            if (FP16) {\n"
    u"                // [v361] 走**原标量函数** RadiusHalf2Float（全 65536 输入与 numpy 逐位对拍过）\n"
    u"                //   ⇒ y0/y1/y2 与标量基线逐位相同，也与 Cast(CAST_NONE) 逐位相同（fp16→fp32 无损）。\n"
    u"                __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + (qbase + q) * DD;\n"
    u"                qy0.SetValue((uint32_t)q, RadiusHalf2Float(yh[0]));\n"
    u"                qy1.SetValue((uint32_t)q, RadiusHalf2Float(yh[1]));\n"
    u"                if (DD == 3) { qy2.SetValue((uint32_t)q, RadiusHalf2Float(yh[2])); }\n"
    u"            } else {\n"
    u"                __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + (qbase + q) * DD;\n"
    u"                qy0.SetValue((uint32_t)q, yf[0]);\n"
    u"                qy1.SetValue((uint32_t)q, yf[1]);\n"
    u"                if (DD == 3) { qy2.SetValue((uint32_t)q, yf[2]); }\n"
    u"            }\n")

# ---------- F. 块载入 ----------
rep(
    u"            const uint32_t nf8 = (uint32_t)(((valid * DD) + 7) & ~((int64_t)7));\n"
    u"            DataCopy(raw, gx[(uint32_t)(nbase * DD)], nf8);\n"
    u"            SetFlag<HardEvent::MTE2_V>(0);\n"
    u"            WaitFlag<HardEvent::MTE2_V>(0);\n",
    u"            const uint32_t nf8 = (uint32_t)(((valid * DD) + 7) & ~((int64_t)7));\n"
    u"            if (FP16) {\n"
    u"                // [v361] fp16 的 32 B 粒度 = 16 个 half ⇒ 向上补到 16 的倍数（与 fp16 门控臂 L786 同形态）。\n"
    u"                //   Cast 长度取 al*DD（al <= NB ⇒ al*DD <= NB*DD = rawH 容量）：\n"
    u"                //   [valid, al) 的残留通道解出什么无所谓 —— c0/c1/c2 随即被 Duplicate(VEC_FAR) 整段覆盖，\n"
    u"                //   Gather 只覆盖 [0,nvu)，CompareScalar 的掩码又按 maskCount=nvu 截断（官方 265 行同形态）。\n"
    u"                const uint32_t nfh = (uint32_t)(((valid * DD) + 15) & ~((int64_t)15));\n"
    u"                DataCopy(rawH, gxh[(uint32_t)(nbase * DD)], nfh);\n"
    u"                SetFlag<HardEvent::MTE2_V>(0);\n"
    u"                WaitFlag<HardEvent::MTE2_V>(0);\n"
    u"                Cast(raw, rawH, RoundMode::CAST_NONE, (int)(al * DD));\n"
    u"            } else {\n"
    u"                DataCopy(raw, gx[(uint32_t)(nbase * DD)], nf8);\n"
    u"                SetFlag<HardEvent::MTE2_V>(0);\n"
    u"                WaitFlag<HardEvent::MTE2_V>(0);\n"
    u"            }\n")

# ---------- G. 两处调用点 ----------
rep(
    u"            if (RadiusGridScan<DD>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n",
    u"            if (RadiusGridScan<DD, false>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n")

rep(
    u"    if (FP16 && !a.seg && a.n >= 256) {\n"
    u"        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);\n"
    u"        return;\n"
    u"    }\n",
    u"    if (FP16 && !a.seg && a.n >= 256) {\n"
    u"        // [v361] **本发唯一变量**：fp16 也先试稠密臂（等价性同 fp32 版，另加一条：\n"
    u"        //   y 解码与 d2 都用 fp32，且 fp16→fp32 无损 ⇒ 与门控臂的 RadiusDist2 复核逐位同判）。\n"
    u"        //   稠密臂自判 UB 超预算会 return false ⇒ 自动退回 fp16 门控臂，行为与基线一致。\n"
    u"        //   门限取 256 = **fp16 门控臂自己的进臂条件**（不引入新阈值，也不想让 c7 因为\n"
    u"        //   n 落在 [256,2048) 而变成 no-op）：c7 的 µs 量级（~61 µs）足以吸收一次性造表的固定开销。\n"
    u"        if (a.n >= 256) {\n"
    u"            if (RadiusGridScan<DD, true>(a, qs0, qs1, a0, b0, a1, b1)) { return; }\n"
    u"        }\n"
    u"        RadiusVecGateScanHalf<DD>(a, qs0, qs1, a0, b0, a1, b1);\n"
    u"        return;\n"
    u"    }\n")

# ---------- 体检 ----------
assert '\r' not in t
bad = [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert not bad, 'ctrl chars: %r' % bad[:5]
assert 'PRINTF' not in t
assert 'getenv' not in t
assert t.count('RadiusGridScan<DD, true>') == 1
assert t.count('RadiusGridScan<DD, false>') == 1
assert t.count('template <int DD, bool FP16>\n__aicore__ inline bool RadiusGridScan') == 1
Va = t.count('SetFlag<HardEvent::MTE2_V>(0)')
Vb = io.open(os.path.join(SRC, 'op_kernel', 'radius.cpp'), encoding='utf-8', newline='').read().count('SetFlag<HardEvent::MTE2_V>(0)')
assert Va == Vb + 1, 'MTE2_V flag count %d vs base %d' % (Va, Vb)

io.open(KP, 'w', encoding='utf-8', newline='\n').write(t)
md5 = hashlib.md5(t.encode('utf-8')).hexdigest().upper()
print('kernel %d B  %d lines  md5 %s' % (len(t.encode('utf-8')), t.count('\n') + 1, md5))

NOTES = u"""# v361-fp16grid —— 第 155 炮（fp16 单批也走稠密臂）

## 1. 血统与唯一变量

血统 = `{base}`（第 153 炮 `v358-gmask`，真机 8/8 Pass，衍生均分 22.48）。

**唯一变量**：`RadiusGridScan` 加一个编译期模板参数 `FP16`，块载入那一段二选一：

| | fp32（基线，一字不动） | fp16（本发新增） |
|---|---|---|
| GM 视图 | `GlobalTensor<float>` | `GlobalTensor<half>` |
| 块搬入 | `DataCopy(raw, gx[..], nf8)`，`nf8 = ceil(valid·DD/8)·8` | `DataCopy(rawH, gxh[..], nfh)`，`nfh = ceil(valid·DD/16)·16`（32 B 粒度） |
| 解成 fp32 | 不需要（本来就是） | `Cast(raw, rawH, RoundMode::CAST_NONE, al·DD)` |
| 之后 | `Duplicate(VEC_FAR)` → `Gather` 拆平面 → `d2` → `CompareScalar` → `GatherMask` → 取出时自剔除 → `RadiusPut` | **逐字相同** |

路由上多一行：`if (FP16 && !a.seg && a.n >= 256)` 里先 `if (a.n >= GRID_NB) { if (RadiusGridScan<DD,true>(...)) return; }`，
失败（UB 超预算自闸）才落回 `RadiusVecGateScanHalf`。fp32 侧只是把调用点写成 `<DD, false>`。

## 2. 为什么这一发在算法上是对的（不是"试一下"）

1. **fp16→fp32 无损**：`Cast(CAST_NONE)` 与手写 `RadiusHalf2Float`（全 65536 输入与 numpy 逐位对拍过）给同一组 fp32 值。
2. **判据逐位同**：稠密臂的 `d2` 累加次序（`(x0−y0)² + (x1−y1)² [+ (x2−y2)²]`，`Adds`→`Mul`→`Add`）与
   `RadiusDist2<DD,true>` 完全一致 ⇒ 同一组点判 `d2 <= a.r2` 的结果**逐位相同** ⇒ 输出逐槽相同。
3. **等价性前提与 fp32 版共用**：`!a.seg` ⇒ 一条升序全长扫描；`probe` 是死开关；门是超集（这里不需要门，
   因为稠密臂对 64 点块是**精确**判定，不是近似门）；`ignSame`/`cnt` 早退/空槽 `(-1,-1)`/32 B 行归属全部原样。
4. **尾块安全**：`[valid, al)` 的残留通道由 `Duplicate(VEC_FAR)` 兜住（`1e30` 平方溢出成 `inf`），
   `GatherMask` 又按 `maskCount = nvu` 截断 —— 与官方 265 行 L152–L157 的**不对称形态**一致。

## 3. 预期（预登记）

c7 是当前最烂的一格（`t/tbest = 8.58×`，60.981 µs），它的臂 `RadiusVecGateScanHalf` 与 c1 同病：
**64 点块内逐点标量复核**（GM 重读 3 分量 + `RadiusPut` 4 次范围判断 + 2 次 int64 GM 写 ≈ 每点 40 cycle）。
稠密臂每元素 ≈ 0.156 cycle（第 153 炮校准）⇒ 只要命中率不是低到 0.4% 以下，稠密臂就该快一个量级。

| 读数 | 判决 | 下一步 |
|---|---|---|
| 8/8 Pass 且 c7 降 ≥2× | fp16 稠密臂成立 | 把 `n >= GRID_NB` 也降到 256（fp16 侧），再谈写端 |
| 8/8 Pass 但 c7 不动 | c7 不在 `n >= GRID_NB` 或 `FP16` 假 | 加探针读 `n₇`/`FP16`，别瞎改 |
| c7 变慢 ≤1.3× | `Cast` 的固定开销占主导 | 换 plane 路（3 次 `DataCopyPad` 直取半字） |
| c7 变慢 >1.3× | `Cast` + `Gather` 两次过平面 | 同上 |
| 任一格 WA | fp16 判据与 golden 不同（fp16 算术？） | 加门 + 复核（退回 `RadiusVecGateScanHalf` 的 1.02 上界形态） |
| 任一格 507035 / RE | `LocalTensor<half>`/`Cast` 在该形态上不可用 | 永久退回 fp16 门控臂 |

c3–c6 走 fp32 实体化，UB 布局与基线**逐字节相同**（`oRAWH` 长度 0）⇒ 必须留在
94.7 / 1569 / 1022 / 602 µs 附近；c1/c2/c8 同理必须不动。

## 4. 风险

- **UB**：fp16 侧新增 `NB*DD*2` B（DD=3 ⇒ 12288 B）。手算 DD=3 `ubEnd ≈ 104768 B`（无 fp16 时 92480 B），
  远低于静态闸 `188*1024` ⇒ 不会因为超预算而静默退回（退回也不影响正确性，只让本发变 no-op）。
- **`Cast` 长度**：`al*DD`（al 是 64 的倍数 ⇒ 长度是 64 的倍数，满足向量单元对齐）。
- **`DataCopy` 尾部**：`nfh` 向上补到 16 half = 32 B，落点仍在 GM 张量最后一个 32 B 块内（与 fp16 门控臂 L784–786 同口径）。
- **kernel 体积**：`RadiusGridScan` 现在有 4 个实体化（2 个 DD × 2 个 FP16），源码 92876 B → 本发 ~96 KB，远低于 390 KB。

## 5. 判决表（真机读数后回填）

（待第 155 炮）

## 6. 附注

- 本包 NOTS 只写自己那一炮的 sid（台账纪律）。
- 改完向量段必须另跑 `build/_syn342.py`（hostsim 不编译 `[CORE-BEGIN]` 之前的 `RADIUS_HAVE_VEC` 段）。
""".replace(u'{base}', BASE)

io.open(os.path.join(OUT, 'NOTES.md'), 'w', encoding='utf-8', newline='\n').write(NOTES)
print('NOTES %d B' % len(NOTES.encode('utf-8')))

RP = os.path.join(OUT, 'README.md')
rt = io.open(RP, encoding='utf-8', newline='').read()
banner = (u"> **v361-fp16grid（第 155 炮）**：血统 = `" + BASE + u"`。唯一变量 = `RadiusGridScan` 增加编译期 "
          u"`FP16` 参数，fp16 单批也走稠密臂（块载入换「半精度 DataCopy + Cast」，其余逐字不动）。\n\n")
if 'v361-fp16grid' not in rt:
    rt = banner + rt
io.open(RP, 'w', encoding='utf-8', newline='\n').write(rt)
print('README %d B' % len(rt.encode('utf-8')))
print('OK 产出: ' + OUT)
