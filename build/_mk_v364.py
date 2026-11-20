# -*- coding: utf-8 -*-
"""生成 v364-wrapvec-half：把 v363 的多批向量臂从 fp32 扩到 fp16。

唯一变量：`RadiusWrapScanVec` 加 `bool FP16`，块载入换成
「半精度 DataCopy(16 half = 32 B 粒度) + Cast(CAST_NONE) 解成 fp32 交错平面」，
y 行解码走 `RadiusHalf2Float`（与标量路径同一个函数 ⇒ 逐位相同），
路由条件去掉 `!FP16`（fp32/fp16 多批都进臂）。其余逐字不动。

c2 与 c8 是**同 shape、只差 dtype** 的一对（v343 NOTES §3.2）；c2 = fp32、c8 = fp16
⇒ v363 只吃到 c2，本包吃 c8。fp16 的 Cast 载入形态已在第 155 炮（v361）真机 8/8 证过。

用法：python -B build/_mk_v364.py [基线包名]     默认 v363-wrapvec
"""
import io
import os
import sys
import shutil
import hashlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OPS = os.path.join(ROOT, 'ops', 'radius')
BASE = sys.argv[1] if len(sys.argv) > 1 else 'v363-wrapvec'
DST = 'v364-wrapvec-half'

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


# ---------------- A. 模板参数加 FP16 ----------------
rep(u"template <int DD>\n__aicore__ inline void RadiusWrapScanVec(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,",
    u"template <int DD, bool FP16>\n__aicore__ inline void RadiusWrapScanVec(const RadiusCoreArgs &a, int64_t qs0, int64_t qs1,")

# ---------------- B. UB 多一个 half 块 ----------------
rep(u"    const uint32_t oRAW = cur; cur = ((cur + (uint32_t)(NB * DD * 4) + 63u) & ~63u);\n",
    u"    const uint32_t oRAW = cur; cur = ((cur + (uint32_t)(NB * DD * 4) + 63u) & ~63u);\n"
    u"    const uint32_t oRAWH = cur; cur = ((cur + (uint32_t)(FP16 ? (NB * DD * 2) : 0u) + 63u) & ~63u);\n")

rep(u"    LocalTensor<float>    raw (TPosition::VECCALC, oRAW, (uint32_t)(NB * DD));\n\n    // 字节偏移表",
    u"    LocalTensor<float>    raw (TPosition::VECCALC, oRAW, (uint32_t)(NB * DD));\n"
    u"    LocalTensor<half>     rawH(TPosition::VECCALC, oRAWH, (uint32_t)(FP16 ? (NB * DD) : 1));\n\n    // 字节偏移表")

rep(u"    GlobalTensor<float> gx;\n    gx.SetGlobalBuffer(xgp);\n\n    int64_t b = 0;\n",
    u"    GlobalTensor<float> gx;\n    gx.SetGlobalBuffer(xgp);\n"
    u"    GlobalTensor<half> gxh;\n"
    u"    gxh.SetGlobalBuffer(reinterpret_cast<__gm__ half *>(a.x));\n\n    int64_t b = 0;\n")

# ---------------- C. y 行解码 ----------------
rep(u"""        __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
        const float yy0 = yf[0];
        const float yy1 = yf[1];
        const float yy2 = (DD == 3) ? yf[2] : 0.0f;
""",
    u"""        float yy0 = 0.0f;
        float yy1 = 0.0f;
        float yy2 = 0.0f;
        if (FP16) {
            // [v364] 与标量路径**同一个** RadiusHalf2Float ⇒ y0/y1/y2 逐位相同
            //   （指针类型必须 `__gm__ uint16_t *`，与 v361 真机 8/8 的写法逐字相同）
            __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
            yy0 = RadiusHalf2Float(yh[0]);
            yy1 = RadiusHalf2Float(yh[1]);
            if (DD == 3) { yy2 = RadiusHalf2Float(yh[2]); }
        } else {
            __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
            yy0 = yf[0];
            yy1 = yf[1];
            if (DD == 3) { yy2 = yf[2]; }
        }
""")

# ---------------- D. 块载入（fp16 走 v361 真机形态） ----------------
rep(u"""                    DataCopy(raw, gx[(uint32_t)(nbase * DD)], nf8);
                    SetFlag<HardEvent::MTE2_V>(0);
                    WaitFlag<HardEvent::MTE2_V>(0);
""",
    u"""                    if (FP16) {
                        // [v364] fp16 的 32 B 粒度 = 16 个 half（与 v361 真机 8/8 的形态逐字相同）；
                        //   Cast 长度取 al*DD（al <= NB ⇒ al*DD <= NB*DD = rawH/raw 容量）。
                        //   [valid, al) 的残留解出什么无所谓：c0/c1/c2 随即被 Duplicate(GRID_FAR) 覆盖，
                        //   Gather 只写 [0,nvu)，CompareScalar 的掩码按 maskCount=nvu 截断。
                        const uint32_t nfh = (uint32_t)(((valid * DD) + 15) & ~((int64_t)15));
                        DataCopy(rawH, gxh[(uint32_t)(nbase * DD)], nfh);
                        SetFlag<HardEvent::MTE2_V>(0);
                        WaitFlag<HardEvent::MTE2_V>(0);
                        Cast(raw, rawH, RoundMode::CAST_NONE, (int)(al * DD));
                    } else {
                        DataCopy(raw, gx[(uint32_t)(nbase * DD)], nf8);
                        SetFlag<HardEvent::MTE2_V>(0);
                        WaitFlag<HardEvent::MTE2_V>(0);
                    }
""")

# ---------------- E. 路由去掉 !FP16 ----------------
rep(u"""    // [v363] fp32 **多批**（a.seg）⇒ 逐查询向量臂。c2/c8 的 t/tbest 3.58/3.39 是全场最烂，
    //   它们一直走纯标量逐点路径（~15–40 cycle/点），而向量路径是 0.156 cycle/元素。
    //   等价性前提：① 两段上界与标量路径逐字相同（p0end/p1end）；② 段内写序 = 块升序 ++ 掩码字升序，
    //   段外命中由 `g ∈ [lo,hi)` 剔除；③ yi/ignSame/截断/空槽全部原样。
    if (!FP16 && a.seg && a.n >= WV_MIN) {   // [v363] 多批向量臂
        RadiusWrapScanVec<DD>(a, qs0, qs1, a0, b0, a1, b1);
        return;
    }
""",
    u"""    // [v363/v364] **多批**（a.seg）⇒ 逐查询向量臂（fp32 与 fp16 同一份代码，块载入分叉）。
    //   c2/c8 是同 shape 只差 dtype 的一对（v343 NOTES §3.2），一直是全场最烂的两格，
    //   它们从第 137 炮起一直走纯标量逐点路径（~15–40 cycle/点），而向量路径是 0.156 cycle/元素。
    //   等价性前提：① 两段上界与标量路径逐字相同（p0end/p1end）；② 段内写序 = 块升序 ++ 掩码字升序，
    //   段外命中由 `g ∈ [lo,hi)` 剔除；③ yi/ignSame/截断/空槽全部原样；④ fp16 的 y 解码与
    //   d2 都用 fp32，且 fp16→fp32 无损 ⇒ 与标量复核逐位同判。
    if (a.seg && a.n >= WV_MIN) {   // [v364] 多批向量臂（fp32 + fp16）
        RadiusWrapScanVec<DD, FP16>(a, qs0, qs1, a0, b0, a1, b1);
        return;
    }
""")

# ---------------- 体检 ----------------
bad = [(i + 1, c) for i, c in enumerate(t) if ord(c) < 0x20 and c not in '\n\t']
assert not bad, 'control chars: %r' % bad[:5]
for w in ('PRINTF', 'getenv'):
    assert w not in t, 'banned word: ' + w
assert t.count('RadiusWrapScanVec') == 2, t.count('RadiusWrapScanVec')

data = t.encode('utf-8')
io.open(KP, 'wb').write(data)
print('kernel %d B  %d lines  md5 %s' % (len(data), t.count('\n'), hashlib.md5(data).hexdigest().upper()))

NOTES = u'''# v364-wrapvec-half —— 第 157 炮：多批向量臂扩到 **fp16**（吃 c8）

## §1 血统与唯一变量

* 血统：`@BASE@`。
* **唯一变量**：`RadiusWrapScanVec` 加 `bool FP16`；
  fp16 的块载入换成「半精度 `DataCopy`（16 half = 32 B 粒度）+ `Cast(CAST_NONE)`」，
  y 行解码走 `RadiusHalf2Float`，路由条件去掉 `!FP16`。其余逐字不动。

## §2 为什么这一发（结构，不是调参）

* c2 与 c8 是**同 shape、只差 dtype** 的一对（[`v343-tinypro/NOTES.md`](../v343-tinypro/NOTES.md) §3.2）：
  **c2 = fp32、c8 = fp16**。两者都走 `RadiusScanQuery` 的纯标量逐点路径。
* v363 只把 **fp32** 那条换成向量臂（`!FP16` 门控）⇒ **c8 吃不到**。本包就是把同一份臂扩到 fp16。
* fp16 的 Cast 载入形态**不是新的**：第 155 炮 `v361-fp16grid` 真机 **8/8 Pass**、
  c7 **62.245 → 34.871 µs（1.79×）** 跑的就是这一形态（`DataCopy(rawH) → Cast(raw, rawH, CAST_NONE, al*DD)`）。
* 等价性：fp16→fp32 转换无损，`RadiusHalf2Float` 与标量路径是**同一个函数** ⇒ y 与 d2 的判据逐位相同。

## §3 预期

| 用例 | 第 155 炮 µs | 本发预期 | 依据 |
|---|---|---|---|
| 8（fp16 多批） | 14.017 | **7–10** | 标量 `m·n` 换成 0.156 cycle/元素；固定项 L≈5–10 µs 留底 |
| 2（fp32 多批） | 20.353 | v363 的读数 | 本包对 fp32 分支**逐字节 no-op** |
| 1/3/4/5/6/7 | 41.447 / 94.685 / 1571 / 1026 / 595 / 34.871 | **不动 ±10%** | 构造性不进新臂 |

## §4 判决表

| 读数 | 判决 | 下一步 |
|---|---|---|
| 8/8 Pass 且 c8 降 ≥1.6× | fp16 多批也是"逐点标量"的病 | 多批这条线收口，转 c4/c5/c6（仪器） |
| 8/8 Pass 但 c8 不动 | c8 的 `seg` 没打开或 n < 256 | 查 `seg`/n；必要时降 `WV_MIN` |
| c8 变慢 ≤1.3× | 造表 + 每块同步吃掉收益 | `WV_NB` 提到 2048 / 砍造表 |
| 任一格 WA | 段序、过滤或 fp16 解码有漏 | 回退，`build/_wv_equiv.py` 逐槽对拍 |
| RE/507035 | 新臂 fp16 的 UB 形态真机不成立 | 退休 fp16 多批臂，c8 归标量族 |

## §5 附注

`_syn342.py` 只证语法（`RADIUS_HAVE_VEC` 在 `[CORE-BEGIN]` 之外）⇒ **真机跑过才算**。
'''.replace(u'@BASE@', BASE)

dataN = NOTES.replace('\r\n', '\n').encode('utf-8')
io.open(os.path.join(OUT, 'NOTES.md'), 'wb').write(dataN)
print('NOTES %d B' % len(dataN))

RDP = os.path.join(OUT, 'README.md')
rd = io.open(RDP, encoding='utf-8', newline='').read()
banner = (u'> **第 157 炮候选 `v364-wrapvec-half`**（血统 `' + BASE + u'`）：把 v363 的多批向量臂扩到 **fp16**\n'
          u'> （半精度 `DataCopy` + `Cast`，第 155 炮真机 8/8 证过的形态），路由去掉 `!FP16` ⇒ 目标 c8。详见 `NOTES.md`。\n\n')
rd = banner + rd
dataR = rd.replace('\r\n', '\n').encode('utf-8')
io.open(RDP, 'wb').write(dataR)
print('README %d B' % len(dataR))
print('OK 产出: ' + OUT)
