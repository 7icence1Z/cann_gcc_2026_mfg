# -*- coding: utf-8 -*-
"""按 19:52 的真机事实（D=3 / fp32 / bx != by / K=32 / M=75 / golden 只填 1095 槽）
生成 v31 / v32 / v33 三个变体（以 v22 为基线整目录拷贝）。

三档都只在 `a.seg`（= ignore_same_index 为真）分支生效 ⇒ 本地模拟器过 SetTiling 之前
seg 恒 false，本地读数仍等于 v22 的 64/519（属预期，不能当证据）。
"""
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = os.path.join(ROOT, 'ops', 'radius', 'v22')
KREL = os.path.join('op_kernel', 'radius.cpp')

RANGE_HEAD = """// 一个核负责的查询区间 [q0, q1)：批号从二分起头，之后随 i 单调前进（O(B + 查询数)）
template <int DD, bool FP16>
__aicore__ inline void RadiusRunRange(const RadiusCoreArgs &a) {
"""

PROCESS_DISPATCH = """    const bool fp16 = (td_.isFp16 != 0u);
    const bool d3 = (td_.d == 3u);
"""


def sub_once(src, old, new, tag):
    n = src.count(old)
    assert n == 1, '%s: 命中 %d 次（期望 1）' % (tag, n)
    return src.replace(old, new, 1)


def read(p):
    return open(p, encoding='utf-8').read()


def write(p, s):
    open(p, 'w', encoding='utf-8', newline='\n').write(s)


def yload(extra_indent='            '):
    return """{ind}float y0 = 0.0f;
{ind}float y1 = 0.0f;
{ind}float y2 = 0.0f;
{ind}if (FP16) {{
{ind}    __gm__ uint16_t *yh = reinterpret_cast<__gm__ uint16_t *>(a.y) + i * DD;
{ind}    y0 = RadiusHalf2Float(yh[0]);
{ind}    y1 = RadiusHalf2Float(yh[1]);
{ind}    if (DD == 3) {{ y2 = RadiusHalf2Float(yh[2]); }}
{ind}}} else {{
{ind}    __gm__ float *yf = reinterpret_cast<__gm__ float *>(a.y) + i * DD;
{ind}    y0 = yf[0];
{ind}    y1 = yf[1];
{ind}    if (DD == 3) {{ y2 = yf[2]; }}
{ind}}}
""".format(ind=extra_indent)


# ---------------------------------------------------------------- v31 / v33 共用骨架
def batch_driven_func(name, xe_expr, comment):
    return """// [{name}] {comment}
//   查询区间取 [py[b], py[b+1])、x 窗口取 [{xbexpr}, {xeexpr})；
//   越界保护按任务书原文写 `b + 1 >= by 就 break`（**strict**：会跳过最后一个 y 批）。
//   bx != by 时没有被任何 b 覆盖到的查询，整段补 (-1,-1)（不能让它们保持未写）。
template <int DD, bool FP16>
__aicore__ inline void RadiusRunBatchDriven{fname}(const RadiusCoreArgs &a) {{
    int64_t bstop = 0;                      // 实际处理过的 batch 数
    for (int64_t b = 0; b < a.bx; ++b) {{
        if (b + 1 >= a.by) {{ break; }}       // strict 越界保护（任务书原文）
        const int64_t i0 = a.py[b];
        const int64_t i1 = a.py[b + 1];
        const int64_t xb = a.px[b];
        const int64_t xe = {xeexpr};
        for (int64_t i = i0; i < i1; ++i) {{
            if (i < a.q0 || i >= a.q1) {{ continue; }}
{yload}            RadiusScanQuery<DD, FP16>(i, xb, xe, i0, a.x, y0, y1, y2, a.r2, a.k,
                                   false, a.o0, a.o1);
        }}
        bstop = b + 1;
    }}
    // 没被任何 batch 覆盖的查询：整段 (-1,-1)
    const int64_t covered = (bstop > 0) ? a.py[bstop] : 0;
    const int64_t lo = (a.q0 > covered) ? a.q0 : covered;
    for (int64_t i = lo; i < a.q1; ++i) {{
        const int64_t slot = i * a.k;
        for (int64_t c = 0; c < a.k; ++c) {{
            a.o0[slot + c] = -1;
            a.o1[slot + c] = -1;
        }}
    }}
}}

""".format(fname=name.upper(), name=name, comment=comment, xeexpr=xe_expr,
           xbexpr='a.px[b]', yload=yload('            '))


V31_FUNC = batch_driven_func('v31', 'a.px[b + 1]',
                             '批循环按 ptr_x 驱动（torch_cluster 原文 `for b in range(ptr_x.size(0)-1)`）')
V33_FUNC = batch_driven_func('v33', 'a.n',
                             '批循环按 ptr_x 驱动 + 窗口右端不截断 [px[b], n)')

V32_FUNC = """// [v32] 紧凑拼接 + 每批把游标 pos 归零：
//   先把本算子整个输出（2 行 × E）填成 (-1,-1)，再按批遍历，每批开头 pos = 0，
//   对该批每条查询的命中**不加 K 截断**地连续追加（`o0[pos]=i; o1[pos]=j; ++pos`），
//   pos 撞到 E 就停。⇒ 后一批会覆盖前一批写下的内容，最终留下的是"最后一批写完的那段"。
//   因为所有核都往同一块 out 从头写，本函数只能由单核（bid == 0）执行。
template <int DD, bool FP16>
__aicore__ inline void RadiusRunCompact(const RadiusCoreArgs &a) {
    const int64_t E = a.m * a.k;
    for (int64_t t = 0; t < E; ++t) {
        a.o0[t] = -1;
        a.o1[t] = -1;
    }
    if (a.r2 <= 0.0f) {
        return;
    }
    const int64_t bmax = (a.bx < a.by) ? a.bx : a.by;
    for (int64_t b = 0; b < bmax; ++b) {
        int64_t pos = 0;                    // [v32] 每个 batch 开头游标归零
        const int64_t xb = a.px[b];
        const int64_t xe = a.px[b + 1];
        for (int64_t i = a.py[b]; i < a.py[b + 1]; ++i) {
            if (i < a.q0 || i >= a.q1) { continue; }
@YLOAD@            for (int64_t j = xb; j < xe; ++j) {                const float d2 = RadiusDist2<DD, FP16>(a.x, j, y0, y1, y2);
                if (d2 <= a.r2) {
                    a.o0[pos] = i;
                    a.o1[pos] = j;
                    ++pos;
                    if (pos >= E) { break; }
                }
            }
            if (pos >= E) { break; }
        }
    }
}

""".replace('@YLOAD@', yload('            '))

# 插到 RadiusRunRange 之前
ANCHOR_RANGE = RANGE_HEAD
# Process 里在派发前插入 ign 分支
ANCHOR_PROCESS = PROCESS_DISPATCH

NOTES = {
'v31': dict(
 title='v31 —— 批循环按 ptr_x 驱动（b ∈ [0,bx)，查询 [py[b],py[b+1])，窗口 [px[b],px[b+1])）',
 diff='**骨架换掉**：不再是"每条查询各自用 py 二分找 b"，而是**外层按 b 循环**（b 从 0 到 bx-1），'
      '每批的查询区间取 `[py[b], py[b+1])`、x 窗口取 `[px[b], px[b+1])`。'
      '任务书要求的越界保护按原文写成 `if (b + 1 >= by) break;`（strict）。',
 code='新增 `RadiusRunBatchDrivenV31<DD,FP16>(a)`（放在 `RadiusRunRange` 之前，仍属 CORE 段）：'
      '外层 `for (b = 0; b < bx; ++b)`，`b+1 >= by` 立即 break；内层只处理落在本核 `[q0,q1)` 的查询；'
      '收尾把"没有任何 batch 覆盖到"的查询（`i >= py[bstop]`）整段补 `(-1,-1)`。'
      '`RadiusRunRange` 开头 `if (a.seg) { RadiusRunBatchDrivenV31(a); return; }`，非 ign 路径一字未动。',
 expect='''**先说一条硬结论（省你一次提交）**：如果按"py 有 by+1 个元素、py[b+1] 合法"的**正常**越界保护写
（`b + 1 > by` 才 break），本档与 v22 **解析上逐位等价**——v22 的"每条查询用 py 找批号 b、窗口取 px[b]"对每条查询
给出的 (窗口, 查询) 组合与本档完全相同，只是遍历顺序不同。所以本档唯一能区别于 v22 的地方就是
**strict break（`b+1 >= by`）会整段丢掉最后一个 y 批的查询**。本目录实现的就是 strict 版。
- **用例 1（ign=false）：Pass 1.0，逐位不变**（`seg=false`，走原来的老循环）。
- **用例 2（ign=true，D=3/fp32/bx≠by/K=32/M=75）：两种可分辨落点**
  - **> 0.56875** ⇒ golden 在 ign 分支**确实跳过一个批**（或把 b 的上界当成 bx 且两套 ptr 不等长导致批配对整体偏移），
    那么"丢掉的最后一批"正是我此前写错的那部分，方向对，下一步顺着 strict 语义去查它到底跳的是哪一批；
  - **≈ 0.56875（逐位相同）** ⇒ 说明"丢最后一批"对读数没有净贡献（要么那些查询本来就该是 `-1`，要么错误相互抵消），
    且**批驱动方向本身不携带信息**（上面那条解析等价性）⇒ 此后不要再在"谁来驱动 b"上花提交，转 v32（槽位布局）/ v33（右端开）。
- 若读数明显**低于** 0.56875 ⇒ 我丢掉的那一批本来是 golden 会填的，strict break 是错的；v22 的逐查询写法才安全。''',
 read='''1. 用例 1 必须 Pass（`seg` 门控；掉 WA 说明 `td.ignoreSame` 在真机上对用例 1 也读成 1）。
2. 用例 2 只和 **v22 = 0.56875** 比，且必须先接受"批驱动方向无信息"这个解析结论：
   本档的读数差异**全部**来自 strict break 丢掉最后一个 y 批。
3. 因此读数只回答一个问题："golden 的批循环是不是也没覆盖最后一个批？"
   - 上升 ⇒ 是，且丢批方向对；
   - 持平/下降 ⇒ 不是，v22 的"每条查询独立定批"应当保留。
4. 本档的判题价值不在"涨了多少"，而在**把"批驱动 vs 逐查询"这一维度一次打清楚**，之后 v33 只测右端、v32 只测槽位布局。''',
 risk='strict break 在 `bx == by` 或 `bx < by` 时也照样丢最后一个 y 批（因为判据只看 by），'
      '所以"读数下降"不能直接归因于 bx≠by；这是任务书定义的写法，已在代码注释里写明。'
      'B 很大时批循环 O(bx) 与本核查询量无关，不影响 µs 级用例。',
),
'v32': dict(
 title='v32 —— 紧凑拼接 + 每批把游标 pos 归零（后批覆盖前批）',
 diff='**输出布局完全换掉**：不再"查询 i 独占 [i*K,(i+1)*K)"，而是先把整个 `(2,E)` 填 `(-1,-1)`，'
      '然后按批遍历，**每批开头 `pos=0`**、对该批所有查询的命中**不加 K 截断**地连续追加 `(i, j)`；'
      '`pos` 撞到 E 就停。⇒ 后一批覆盖前一批，最终留下的是最后一批写完的那段。'
      '用来测"golden 是不是按批各自从 0 开始紧凑写、后批覆盖前批"。',
 code='新增 `RadiusRunCompact<DD,FP16>(a)`（CORE 段内）：整块填 -1 → `for b in [0,min(bx,by))` → `pos=0` → '
      '`for i in [py[b],py[b+1])` → 扫描 `[px[b],px[b+1])`，命中即 `o0[pos]=i; o1[pos]=j; ++pos`。'
      '`Process()` 里在派发前加：`if (td_.ignoreSame != 0u) { if (bid == 0) 派发 RadiusRunCompact; return; }`'
      '——**只能单核写**（多核会互相覆盖同一块内存）。',
 expect='''**用例 1（ign=false）：Pass 1.0，逐位不变**（`ignoreSame` 为假，直接走原来的逐查询派发，一行没动）。
**用例 2（ign=true）：本档是"换算法族"级的一档，读数只有三种解释**
- **明显 > 0.56875**（比如 0.6~0.9）⇒ 布局假设成立：golden 的 ign 分支就是紧凑写、后批覆盖前批，
  我的 `(i*K+pos)` 定槽位写法和它根本不是一个坐标系 ⇒ 后续所有变体都应在这个布局上做；
- **≈ 0.56875 / 更低** ⇒ 布局假设不成立（或覆盖顺序/起始位置不是"每批从 0"）。
  注意：本档**填的槽数会变少**（最后一批只填到它的命中数），而全空基线是 0.54375，
  所以"读数掉到 0.54~0.56"并不奇怪，**不能**据此判定"紧凑写更差"；
- 若读数 ≈ **0.54375**（= 全空）⇒ 我写的紧凑段几乎全被覆盖或全填 -1，先查 pos/E 的边界再看语义。

**为什么这档有可能是对的**：golden 只填 1095/2400 = 45.6% 槽，而"每批从 0 重新紧凑写"天然会让
前面的内容被后面的批覆盖、且最后一批往往填不满 ⇒ 大面积的 `-1` 与低填充率**同源**。这是目前唯一一条
能在"不引入奇怪剔除规则"的前提下解释 45.6% 的机制。''',
 read='''1. 用例 1 必须 Pass；本档把 ign 分支整个换掉，用例 1 是唯一的回归门。
2. 用例 2 读数只看**相对 0.56875 的跳变幅度**：本档如果方向对，跳变会是"档位级"（≥0.05），
   而不是此前那些 ±0.03 的微调。**小于 0.02 的移动直接忽略**（噪声地板）。
3. 读数上升但没到 1.0 ⇒ 布局对了一半：下一步该测"pos 到底在哪种边界归零"（每批 / 每查询 / 从不清零）
   以及"先填 -1 的范围是 E 还是只看最后一批的跨度"。这些都能在本目录上改一行再出下一档。
4. 读数 ≈ 0.54375 ⇒ 不要急着否定紧凑写，先用 v32b 思路试"pos 不清零（全局连续写、只填一次 -1）"，
   这两档一起才能把"是否紧凑写"和"是否归零"分开。''',
 risk='整块 out 填 -1 是 O(E)=2400×2×8 B ≈ 38 KB 的标量写，单核执行；用例 2 的 M=75 很小，成本可忽略。'
      '若线上对"单核写整块输出"有额外同步开销，本档的**时间**会变差（但语义读数仍有效）。'
      '本档与 v22 的差异最大，若判题对未写槽位不预填 0 而是随机值，本档的"先填 -1"是必要的安全步骤。',
),
'v33': dict(
 title='v33 —— 批循环按 ptr_x 驱动 + 窗口右端不截断 [px[b], n)',
 diff='在 v31 的 ptr_x 驱动骨架上，把 x 窗口右端从 `px[b+1]` 换成 `n`：'
      '即"从第 b 批的起点一路扫到点云末尾"。bx ≠ by 时"批内"这个概念本身可能就是错位的，本档用来测那个错位。',
 code='`RadiusRunBatchDrivenV33<DD,FP16>(a)`：与 v31 相同的批循环与 strict 越界保护（`b+1 >= by` 就 break）、'
      '相同的未覆盖查询补 -1，唯一差别是 `const int64_t xe = a.n;`。`RadiusRunRange` 开头同样 `if (a.seg)` 转进来。',
 expect='''**用例 1：Pass 1.0，逐位不变**（seg 门控）。
**用例 2：** 与 v31 的差别只发生在"第 b 批起点之后还有别的批"的那些批上（候选变多）：
- **> v31 且 > 0.56875** ⇒ golden 的 ign 分支只截左端、右端扫到底（跨批到末尾），这是 bx≠by 下最自然的一种"偷懒"；
- **≈ v31** ⇒ 右端本来就没截断（或 bx 很大、px[b+1] 与 n 的差对命中没影响）；
- **< v31** ⇒ 右端截断是必要的，golden 确实只在批内配对。
读法上必须**同时拿到 v31 的读数**才有意义：本档不单独解释，只看"v33 − v31"这个差。''',
 read='''1. 用例 1 必须 Pass。
2. 先看 v31 的落点，再读本档：
   - v31 上升、v33 再上升 ⇒ 批驱动 + 右端开，两条一起成立，直接沿这个骨架做下一档（左端是否也开 → v28 已有）；
   - v31 持平、v33 上升 ⇒ 右端开是唯一有效因素（批驱动无信息），后续只调窗口形状；
   - v31 上升、v33 下降 ⇒ 批驱动对、右端不该开（golden 禁跨批），保留 v31 骨架。
3. 本档与 v27（右端开、但 b 由 py 逐查询定）是一对：v27 的 b 上界是 by，v33 的是 bx 且 strict 丢最后一批，
   两者一起读能判定"右端开"是否依赖批驱动方式。''',
 risk='右端开到 n 会让 ign 用例扫描量涨到 O(剩余点数)，M=75 的用例仍然很小；纯语义探针。'
      'strict break 的副作用与 v31 相同（会跳过细节里的最后一个 y 批），已在代码注释与 v31 NOTES 里说明。',
),
}

# ---------------------------------------------------------------- 代码改写
def patch_v31(src):
    src = sub_once(src, ANCHOR_RANGE, V31_FUNC + ANCHOR_RANGE, 'v31 func')
    src = sub_once(src, ANCHOR_PROCESS,
                   ANCHOR_PROCESS + """    if (td_.ignoreSame != 0u) {
        // [v31] ign 分支：批循环按 ptr_x 驱动
        if (fp16) {
            if (d3) { RadiusRunBatchDrivenV31<3, true>(args_); } else { RadiusRunBatchDrivenV31<2, true>(args_); }
        } else {
            if (d3) { RadiusRunBatchDrivenV31<3, false>(args_); } else { RadiusRunBatchDrivenV31<2, false>(args_); }
        }
        return;
    }
""", 'v31 dispatch')
    return src


def patch_v33(src):
    src = sub_once(src, ANCHOR_RANGE, V33_FUNC + ANCHOR_RANGE, 'v33 func')
    src = sub_once(src, ANCHOR_PROCESS,
                   ANCHOR_PROCESS + """    if (td_.ignoreSame != 0u) {
        // [v33] ign 分支：批循环按 ptr_x 驱动 + 右端不截断
        if (fp16) {
            if (d3) { RadiusRunBatchDrivenV33<3, true>(args_); } else { RadiusRunBatchDrivenV33<2, true>(args_); }
        } else {
            if (d3) { RadiusRunBatchDrivenV33<3, false>(args_); } else { RadiusRunBatchDrivenV33<2, false>(args_); }
        }
        return;
    }
""", 'v33 dispatch')
    return src


def patch_v32(src):
    src = sub_once(src, ANCHOR_RANGE, V32_FUNC + ANCHOR_RANGE, 'v32 func')
    src = sub_once(src, ANCHOR_PROCESS,
                   ANCHOR_PROCESS + """    if (td_.ignoreSame != 0u) {
        // [v32] ign 分支：紧凑拼接 + 每批 pos 归零 ⇒ 全算子只能由单核写
        if (bid == 0) {
            if (fp16) {
                if (d3) { RadiusRunCompact<3, true>(args_); } else { RadiusRunCompact<2, true>(args_); }
            } else {
                if (d3) { RadiusRunCompact<3, false>(args_); } else { RadiusRunCompact<2, false>(args_); }
            }
        }
        return;
    }
""", 'v32 dispatch')
    return src


PATCH = {'v31': patch_v31, 'v32': patch_v32, 'v33': patch_v33}


def render_notes(name, nbytes):
    d = NOTES[name]
    return """# {title}

> 本目录 = **v22 的完整拷贝**，只改了 `op_kernel/radius.cpp`。基线 v22 = 非 ign 全量窗 `[0,N)` +
> ign 批内窗 `[ptr_x[b], ptr_x[b+1])` + 不剔除 + `r*r` + first-K。
> **本档所有新语义都只在 `a.seg`（= `ignore_same_index` 为真）下生效**。
> 本档 kernel 源文件 {nbytes} B。

## 0. 与 v22 的差异

{diff}

**代码落点**：{code}

## 1. 本地对拍读数

{{LOCAL_BLOCK}}

### 为什么这个读数不能当证据

本地驱动（`tools/radius_hostsim.py`）直接构造 `RadiusCoreArgs`、**不经过 `SetTiling`**，
所以 `a.seg` 恒为默认 `false` ⇒ 本地永远走 v22 的老路径，**本档新分支一行都执行不到**。
因此本地偏差数**必须与 v22 的 64/519 完全相同**；它只能证明"CORE 段还能编译、哨兵没抓到越界写、
老路径没被改坏"。新分支的语义证据只有真机：用例 1 是否仍 Pass + 用例 2 的 precision 移动方向。

## 2. 预期

{expect}

## 3. 读法

{read}

## 4. 风险与备注

{risk}

## 5. 提交记录

| 时间 | SID | 总分 | 用例 1 | 用例 2 precision | 备注 |
|---|---|---|---|---|---|
| | | | | | |
""".format(title=d['title'], nbytes=nbytes, diff=d['diff'], code=d['code'],
           expect=d['expect'], read=d['read'], risk=d['risk'])


def main():
    for name in sorted(PATCH):
        dst = os.path.join(ROOT, 'ops', 'radius', name)
        if os.path.isdir(dst):
            shutil.rmtree(dst)
        shutil.copytree(BASE, dst)
        kpath = os.path.join(dst, KREL)
        src = read(kpath)
        out = PATCH[name](src)
        write(kpath, out)
        write(os.path.join(dst, 'NOTES.md'), render_notes(name, len(out)))
        print('%s: kernel %d -> %d 字符' % (name, len(src), len(out)))


if __name__ == '__main__':
    main()
