# -*- coding: utf-8 -*-
"""AGENTS.md：压缩 §0.5 的 Arange 段（已归档 FACTS §19.1），腾出空间写 §0.8 六条新硬事实。
守卫：字节 <= 65140、CRLF == 0、ctrl 空、总字节必须比原来小或持平以外的方向受控。"""
import io, hashlib

P = 'AGENTS.md'
CAP = 65140
t = io.open(P, encoding='utf-8', newline='').read()
n0 = len(t.encode('utf-8'))
assert n0 == 64908, n0
assert '\r' not in t
assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']

# ---- ① 压缩 Arange 段（L155–L163）为一行 ----
OLD_ARANGE = (
    "   附带：`ArithProgression` 在 910beta3 接口参考里**已下架**（`07_0856` 现在是 `Arange`），\n"
    "   这也解释了 `v370/v371` 为什么是 **RE 而不是编译错**（兼容符号能编过、运行时不保证）。\n"
    "   `docs/research/vector_api.md` L157「A2 支持 int32」**方向是对的**，只欠\"逐形态\"这三个字。\n"
    "   详见 [`FACTS.md`](FACTS.md) §19.1。\n"
    "   **🔴 补第 5 条：`Arange` 不是第五条逃路。** 官方 `Arange`（`07_0856`）支持 `int32_t`、`dst` 只要 `count*sizeof(T)`、无对齐/长度约束；\n"
    "   但同页「实现原理」自述**「使用 SetValue 实现等差数列扩充，扩充长度最大为 8」「再用 `Adds` 进行扩充，最大循环 7 次扩充至 64」**\n"
    "   ⇒ 它内部就是\"8 个 `SetValue` 种子 + 倍长 `Adds`\"（`v365`/`v640` 的 int32 RE 现场）⇒ **同一条路、风险更高、无收益证据**。\n"
    "   ⇒ **别再为造表换形态花额度**：倍长/向量化/换域整族收益 ≈0 或未分离（`FACTS.md` §22.5、§22.9）。\n"
    "   出处：<https://www.hiascend.com/doc_center/source/zh/CANNCommunityEdition/910beta3/API/ascendcopapi/atlasascendc_api_07_0856.html>\n"
)
NEW_ARANGE = (
    "   附带：`ArithProgression` 已下架（`07_0856` 现名 `Arange`，内部就是 8 个 `SetValue` + 倍长 `Adds` ⇒ **不是第五条逃路**）；\n"
    "   倍长/向量化/换域整族收益 ≈0 或未分离 ⇒ **别再为造表换形态花额度**。详见 [`FACTS.md`](FACTS.md) §19.1、§22.5、§22.9。\n"
)
assert t.count(OLD_ARANGE) == 1, t.count(OLD_ARANGE)
t = t.replace(OLD_ARANGE, NEW_ARANGE)

# ---- ①b 压缩 v719-tabdouble 的四行读数罗列（八格读数在 FACTS §19.1）----
OLD_719 = (
    "   反例是 `v719-tabdouble` 判题 **8/8 Pass、八格全有读数**（`8.987 / 7.190 / 68.621 / 1309.503 / 911.398 /\n"
    "   415.675 / 9.350 / 8.290`），它的内核 L1050 `LocalTensor<int32_t> ixi (...)` + L1151\n"
    "   `Adds(ixi[L], ixi[0], (int32_t)(L * st), m8)`，`ntab=448` 下 `while (L < ntab)` 至少跑 3 轮\n"
    "   ⇒ **每一格都真的执行了 `Adds<int32_t>`**。\n"
)
NEW_719 = (
    "   反例是 `v719-tabdouble` 判题 **8/8 Pass、八格全有读数**，L1151 `Adds(ixi[L], ixi[0], (int32_t)(L*st), m8)`\n"
    "   在 `ntab=448` 下至少跑 3 轮 ⇒ **每一格都真的执行了 `Adds<int32_t>`**（八格读数见 `FACTS.md` §19.1）。\n"
)
assert t.count(OLD_719) == 1, t.count(OLD_719)
t = t.replace(OLD_719, NEW_719)

# ---- ② 在 §0 末尾（§0.7 之后、"远端交接硬性规则" 之前）插入 §0.8 ----
ANCHOR = "\n---\n\n## 🟢 远端交接硬性规则"
assert t.count(ANCHOR) == 1, t.count(ANCHOR)
S08 = """
### 0.8 闭门块六条新硬事实（细节见 `FACTS.md` §63）

1. **`Cast(int64←int32)` 可用、`Duplicate<int64_t>` 不可用**（`v809` 判题 8/8 Pass；L1450 明写后者不支持）⇒ 加宽写走 `Duplicate`(int32)+`Cast`+`DataCopyPad(blockCount=1)`。**§0.1 末句「竞品那条路不适用我们」作废。**
2. **判题 golden 是朴素全量扫，不读 `ptr_x`/`ptr_y`**（L1888–1896：右端改 `N` ⇒ 199→13）⇒ **必须扫全部 `n` 点；按 `ptr_x` 收窄点窗是语义错的。**
3. **`B` 是机身的因变量**：`t=t0(B)+prep+⌈m/B⌉·机身`，`t0=3.466+0.0812B`。⇒ **机身改写后重标定 `B`；「省了 X cycle」不许直接减进实测 `t`。**
4. **`t0(20)=5.090` 就超过 c2/c8 的 `tbest`（4.527/4.660）** ⇒ 其地板是 `t0+prep=6.471`，不是机身。
5. **三密度在本仓没梯度**：`ab2dt.cloud` 是 0.5 格点 ⇒ `r=0.1` 与 `0.126` 命中集逐点相同，**两档都绿不算两条证据**。
6. **盲点第 15 类：上游文档常数互相打架** —— 设计包必须把 `r/L↔h↔C↔重复率↔排序↔UB` 写成自洽方程；写不出的就是没设计完（`v1542-c6csr` 作废）。
"""
t = t.replace(ANCHOR, S08 + ANCHOR)

n1 = len(t.encode('utf-8'))
assert '\r' not in t
assert not [c for c in t if ord(c) < 0x20 and c not in '\n\t']
assert n1 <= CAP, (n1, CAP)
io.open(P, 'w', encoding='utf-8', newline='').write(t)
b = io.open(P, 'rb').read()
print('AGENTS %d -> %d B  (cap %d, headroom %d)' % (n0, len(b), CAP, CAP - len(b)))
print('md5', hashlib.md5(b).hexdigest().upper())
print('CRLF', b.count(b'\r\n'))
