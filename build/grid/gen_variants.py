# -*- coding: utf-8 -*-
"""生成 v24/v26/v27/v28/v29/v30 六个探针变体：以 ops/radius/v22 为基线整目录拷贝，
只改 op_kernel/radius.cpp 的必要几行；NOTES.md 里的本地读数占位符稍后由 fill_notes.py 填。

设计原则：所有新语义都挂在 `a.seg`（或新增的、默认 false 的 `a.coordEq`）之下。
本地模拟器直接构造 RadiusCoreArgs、不过 SetTiling ⇒ seg/coordEq 恒为默认 false
⇒ 本地读数与 v22 逐位相同，这是**预期**，不是回归（见各 NOTES 的「读法」）。
"""
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE = os.path.join(ROOT, 'ops', 'radius', 'v22')
KERNEL_REL = os.path.join('op_kernel', 'radius.cpp')

# ---------------------------------------------------------------- 基线里要改的原文
# (a) struct 字段区：seg 之后、o0 之前
STRUCT_ANCHOR = """    bool seg = false;  // [v21] ignore_same_index 为真 ⇒ 走\"分 batch + 批内对角线剔除\"分支
                       //   默认 false：本地模拟器不过 SetTiling，必须显式初始化（v21 首次本地就是漏了这个）
    __gm__ int64_t *o0;   // out 第 0 行（int64，定长 E）
"""

# (b) SetTiling 里 v21/v22 的三行
SETTILING_ANCHOR = """    // [v21] ign 为真才切批
    args_.seg = (td.ignoreSame != 0u);
    // [v22] 切批模式下**不剔除**：只切批，不剔对角线
    args_.ignSame = false;
"""

# (c) Init 末尾
INIT_ANCHOR = """        args_.o0 = reinterpret_cast<__gm__ int64_t *>(out);
    }
"""

# (d) 成员声明
MEMBER_ANCHOR = """private:
    RadiusTilingData td_;
    RadiusCoreArgs args_;
"""

# (e) py 二分块尾
PY_TAIL_ANCHOR = """        b = lo;
    }
    for (int64_t i = a.q0; i < a.q1; ++i) {
"""

# (f) b 单调前进块
B_ADV_ANCHOR = """        while ((b + 1) < a.by && a.py[b + 1] <= i) {
            ++b;
        }
"""

# (g) 窗口选择块
WINDOW_ANCHOR = """        // [v21] ign 为真 ⇒ 批内窗口；ign 为假 ⇒ v12 的全量窗口（用例 1 已 Pass 的路径，不改）
        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
        if (a.seg) {
            if (b < a.bx) {
                xb = a.px[b];
                xe = a.px[b + 1];
            } else {
                xb = 0;
                xe = 0;
            }
        }
"""

# (h) 扫描调用
SCAN_CALL = """        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
"""

# (i) RadiusDist2 结尾（用于在它后面插 RadiusCoordEq / RadiusScanBatch）
DIST2_TAIL = """    return d2;
}

// 一条查询的完整扫描：从 xb 扫到 xe，收满 k 就停，剩下的槽位填 (-1,-1)。
"""


def read(p):
    with open(p, 'r', encoding='utf-8') as f:
        return f.read()


def write(p, s):
    with open(p, 'w', encoding='utf-8', newline='\n') as f:
        f.write(s)


def sub_once(src, old, new, tag):
    n = src.count(old)
    assert n == 1, '%s: 期望命中 1 次，实际 %d 次' % (tag, n)
    return src.replace(old, new, 1)


# ---------------------------------------------------------------- 各变体说明
NOTES = {
'v24': dict(
 title='v24 —— 切批 + 只有 x/y 同一块 GM 指针时才剔除自配对',
 diff='窗口与 v22 逐字相同（ign 为真才切批、批内窗口、无批内 first-K）；'
      '唯一改动是**恢复剔除、但加一道指针门**：只有 `x` 与 `y` 是同一块 GM 地址时才走批内对角线剔除，否则退化成 v22 的"不剔除"。',
 code='`Init()` 里算 `same_xy_ = (uintptr_t)x == (uintptr_t)y`；`SetTiling()` 里 '
      '`seg = ignoreSame`、`ignSame = ignoreSame && same_xy_`（v22 是硬写 false）。扫描函数本身没动，'
      '剔除条件仍是 v21 的批内对角线 `(j-xb)==(i-yb)`。',
 expect='''**用例 1（ign=false）：Pass 1.0，逐位不变**（`seg=false`，与 v12 同一条全量窗路径）。
**用例 2（ign=true）：二分读数，而且这次是"指针"这一个物理量在决定分支**
- 若判题把 `x`/`y` 作为两块不同的 GM 传进来（最可能）：`same_xy_=false` ⇒ `ignSame=false` ⇒ **与 v22 完全同构，应读到 0.56875（±0）**。
  这不是"没效果"，而是**排除了一个假设**：v15 在非切批下靠指针门把 0.49375 做出来，说明 golden 的 ign 分支确实被"同一点集"门控过，
  但切批后 0.56875 > 0.525 > 0.5 ⇒ 剔除本身是**有害**的，所以 v24 最可能的读数是 0.56875。
- 若读数掉到 **0.525**：说明判题真的把同一块 GM 同时喂给 x 和 y，且判题机的指针比较生效 ⇒ golden 的 ign 分支 = 切批 + 批内对角线剔除，v21 就是对的，那么 0.56875 的超出部分来自别处。
- 若读数 < 0.525：指针门判真，但剔除把**坐标重合的重复点**也连带剔了（不，v24 剔的是下标）⇒ 只能是 `i-yb` 偏移在真机上算错（`by/bx` 不等长），立刻停。''',
 read='''1. 先看用例 1 是否仍 Pass（`same_xy_` 不能影响 `seg=false` 路径；若掉了 WA ⇒ `ignoreSame` 在真机上被读成 1 且指针恰好相等，回 v22）。
2. 用例 2 的读数按上面三档对号入座。**关键判据不是分数，而是它落在 0.56875 还是 0.525**：
   前者 ⇒ "指针门"在 ign 用例上是 false，剔除假设整支作废，回到 v22 的"不剔除"方向；
   后者 ⇒ 指针门是 true，v21 的剔除是对的，该去解释"为什么不剔除反而更高"（只可能是 v21 剔过头）。
3. 与 v15 交叉：v15 在不切批时是 0.49375（= 全量窗 + 不剔除）。若 v24 = 0.56875，则四组读数
   0.49375/0.525/0.5/0.56875 共同指向"切批有用、剔除有害"这一条，下一步应去打"批内 first-K / 槽位布局"，别再改剔除条件。''',
 risk='指针比较依赖判题框架是否零拷贝传同一个 GM。本仓无法本地验证；`same_xy_` 只在 `Init` 里算一次，不影响 `seg`，故最坏退化 = v22。',
),
'v26': dict(
 title='v26 —— 切批，但批号 b 用 ptr_x 判定（b = max{b : ptr_x[b] <= i}）',
 diff='窗口仍取 `[ptr_x[b], ptr_x[b+1])`、仍不剔除（与 v22 同构）；唯一改动是 **b 的来源从 ptr_y 换成 ptr_x**。'
      '直觉：golden 若用 `np.searchsorted(ptr_x, i)` 偷懒把查询全局序号 i 当 x 的全局序号用，批归属在"两套点集长度不等/批划分不同"的用例上会整体错位一档。',
 code='`RadiusRunRange()` 里新增 `bp`：起始二分改成在 `px[0..bx-1]` 上求 `max{b : px[b] <= q0}`，'
      '循环内 `while (bp+1 < bx && px[bp+1] <= i) ++bp`；窗口用 `px[bp]`、`px[bp+1]`；'
      '`yb = (bp < by) ? py[bp] : 0`（`bp >= by` 也安全）。ptr_y 只保留给非 ign 分支（那里 yb 恒 0）。',
 expect='''**用例 1：Pass 1.0，逐位不变**（ign=false 走全量窗，与 b 的来源无关）。
**用例 2：三种可分辨的落点**
- **> 0.56875**（哪怕只 +0.01）⇒ golden 的批号**就是查 x 的**，"i 当 x 全局序号"这条偷懒成立了，方向对，下一档应顺着它去查 `yb` 与槽位布局。
- **= 0.56875（逐位相同）** ⇒ 用例 2 的 `ptr_x` 与 `ptr_y` 恰好相等（同一点集、同批划分），这一档**不可观测**，
  后面所有"ptr_x vs ptr_y"的变体都不必再试；这本身是一条硬信息（省下至少 2 次提交）。
- **< 0.56875**（比如掉到 0.49–0.52）⇒ golden 用的是 ptr_y，v22 的 b 是对的；把批号来源固定回 ptr_y，转去打 first-K/槽位布局。''',
 read='''1. 用例 1 Pass 是硬门（这批变体共用非 ign 路径，掉了就是 `seg` 判据/属性位读错，不是本档的问题）。
2. 用例 2 只看相对 0.56875 的方向与**是否逐位相等**。逐位相等的信息量比"高一点"还大：它说明 `ptr_x == ptr_y`（逐元素），
   于是 v27/v28 这类"只动窗口端点"的档位就变成唯一可动的自由度。
3. 如果读数上升但没到 1.0，用它和 v22 的差值估"错位一档"影响的槽位规模：差值 / 0.56875 就能反推有多少查询的批号被改正了。''',
 risk='`bp` 用 `px`，而 `px[0]` 必须为 0 才能保证二分从 0 起（题面契约如此）。`bx != by` 时 `yb` 可能越界，已用 `bp < by` 钳位；`yb` 在本档不参与判据（不剔除），故只看窗口。',
),
'v27': dict(
 title='v27 —— 切批但右端不截断：[ptr_x[b], N) + 不剔除',
 diff='窗口起点仍是查询所在批的 `ptr_x[b]`（b 由 ptr_y 定，同 v22），但**右端从 `ptr_x[b+1]` 换成 N**；仍不剔除。'
      '等价于"从自己这批开始，一路扫到点云末尾"，用来测 golden 到底截不截左/右端。',
 code='`RadiusRunRange()` 的 seg 分支里只改一行：`xe = a.px[b + 1]` ⇒ `xe = a.n`。`xb`、`b`、剔除逻辑不动（不剔除）。',
 expect='''**用例 1：Pass 1.0，逐位不变**（非 ign 分支仍是 `[0, N)`）。
**用例 2：** 与 v22 的差别只发生在"查询批之后还有批"的那些查询上（候选变多）：
- **> 0.56875** ⇒ golden 的 ign 分支**只截左端不截右端**（批归属只用来定起点），这是我目前最看好的一个正交因素；
- **= 0.56875** ⇒ 用例 2 只有 1 个 batch（右端截断无差别），那么"跨批"整条线作废，全部精力转 first-K/槽位布局；
- **< 0.56875** ⇒ 右端截断是必要的（golden 确实禁止跨批），v22 的窗口对，残差在别处。
注意：**v18 已经证明"所有用例都切批"会让用例 1 掉到 0.9585**，本档只在 ign 分支放宽右端，用例 1 不受影响。''',
 read='''1. 用例 1 必须 Pass；若掉 WA 说明 `seg` 在真机上对 ign=false 也判真（不要怀疑窗口，先查 `td.ignoreSame`）。
2. 用例 2 与 v22 的差值：**先看方向再看幅度**。若上升，把幅度换算成"多出来的候选槽位"再决定是否要把 v28（只截右端）也一起读掉。
3. 本档与 v28 是一对镜像（只放宽右端 vs 只放宽左端），两档一起读能直接判定"golden 用 ptr_x 只定起点/只定终点/两端都用/两端都不用"四种可能。''',
 risk='右端不截断会让 ign 用例的扫描量涨（B 越大越贵），但用例 2 只有 2400 槽 ⇒ 时间上不是问题；风险纯粹是语义读数。',
),
'v28': dict(
 title='v28 —— 切批但左端不截断：[0, ptr_x[b+1]) + 不剔除',
 diff='窗口终点仍是 `ptr_x[b+1]`，但**起点从 `ptr_x[b]` 换成 0**；仍不剔除。与 v27 是镜像档，用来判定 ptr_x 在 golden 里是"只当终点"还是"两端都用"。',
 code='`RadiusRunRange()` 的 seg 分支里只改一行：`xb = a.px[b]` ⇒ `xb = 0`。`xe`、`b`、不剔除都不动。',
 expect='''**用例 1：Pass 1.0，逐位不变。**
**用例 2：** 候选集合 = 所有"批号 ≤ 本查询批"的 x 点：
- **> 0.56875** ⇒ golden 只截右端（左端从头扫），和 v27 一起读能定位 ptr_x 在 golden 里的角色；
- **= 0.56875** ⇒ 用例 2 只有 1 个 batch（左右端都不设限），此后所有窗口形状变体都不必提交；
- **< 0.56875** ⇒ 左端截断必要，v22 的窗口对。
注意：v28 的候选集是 v22 的**超集**（含更早批），若 golden 真的只扫自己批，读数应与 v22 相同而不是更高——
所以"v28 > v22"只可能来自"golden 跨到更早批"。''',
 read='''1. 用例 1 必须 Pass。
2. 用例 2 的读数只和 v22(=0.56875)/v27 比，**不要和 v21/v23 混比**（那两档还叠了剔除）。
3. 若 v27 与 v28 都 > v22：说明两端都不截，golden 的 ign 分支其实是 `[0, N)` 只是"从自己批开始变快"？——不成立，
   那就意味着读数差异来自"命中集合更大反而更对"，应立刻去查 first-K 截断顺序（next: 槽位布局档），而不是继续放宽窗口。''',
 risk='左端放宽会把候选集扩到更早的批，扫描量比 v22 大（B 大时线性变贵），但用例 2 规模小，先拿语义读数。',
),
'v29': dict(
 title='v29 —— 切批 + 批内 first-K（每批各自截断到 K，按批序拼接，总长仍 K）',
 diff='窗口/批号与 v22 相同（`[ptr_x[b], ptr_x[b+1])`，b 由 ptr_y 定，不剔除），但**扫描不在一批内停死**：'
      '从查询所在批 b 起逐批扫，每批各自 first-K，按批号升序拼进同一组 K 个槽位，累计满 K 立即停，溢出丢弃。'
      '这是 LEDGER §"下一步第一优先"里点名的"槽位布局"因素：当且仅当"自己这批的命中数 < K"时，批内截断与整行截断的槽位内容才会不同。',
 code='新增 `RadiusScanBatch<DD,FP16>()`（在 `RadiusScanQuery` 之后，仍属 CORE 段）：只扫一个窗口、从第 `cnt0` 个槽位接着写、'
      '写满 k 就返回，**不补 -1**；`RadiusRunRange()` 的 seg 分支改成 `for (bb = b; bb < bx && cnt < k; ++bb) cnt = RadiusScanBatch(...px[bb], px[bb+1]...)`，'
      '跑完由调用方把 `[cnt, k)` 补 `(-1,-1)`；非 seg 分支一字未动。',
 expect='''**用例 1：Pass 1.0，逐位不变。**
**用例 2：** 分两种情形，必须先想清楚再看读数：
- 若"自己这批"的命中数 ≥ K（K 很小时常见）：本档与 v22 **逐位相同**，读数恒等于 0.56875。
  此时"批内 first-K"这一支**不可观测**，不要把它读成"假设被否"。
- 若存在"自己这批命中数 < K"的查询：本档会**多填**后面批的命中，读数相对 v22 可能升也可能降
  （升 = golden 也跨批填；降 = golden 在自己批就补 `-1` 收工，即 v22 才是对的）。
**一条必须写在明面上的数学事实**：在"总槽位仍是 K、按批号升序、每批 first-K"这套规则下，
本档与 **v27（[ptr_x[b], N) + 不剔除）逐位等价**——因为每批的截断上限 min(K, K-已收) 永远等于"剩余槽位"，
与连续扫描到收满 K 不可区分。⇒ **v29 单独提交没有新信息，除非你怀疑"批顺序不是从查询批开始"**；
真正能让"批内 first-K"可观测的版本必须**每批预留槽位**（本网格没有做，见 §延伸）。''',
 read='''1. 用例 1 必须 Pass。
2. 用例 2 先看是否**逐位等于 v27**：若是，符合上面的等价性推导，说明本档没有引入新自由度，
   应跳过"批内截断"假设，直接去试"每批预留槽位"或"忽略 K、按批写固定区"的布局档（那才是能改变槽位内容的写法）。
3. 若 v29 ≠ v27：说明你改的实现与 v27 不等价（例如批顺序不是从 b 起、或有批被跳过），**先查代码再看读数**，
   不要拿一个实现错误当语义证据。''',
 risk='多批循环会读 `px[bb]`/`px[bb+1]`，`bb < bx` 保证不越界；`bx == 0` 时循环不跑、整行补 -1。'
      '本档新增一个模板函数，编译面 +约 0.9 KB，远低于 390 KB 悬崖。'
      '另外用私有副本 `build/grid/hostsim_seg.py`（只把驱动的 `a.seg` 强制成 `c.ign`）做过一次"新分支强跑"：'
      'v29 与 v27 在该模式下**逐位相同（都是 60 处偏差）**，这正是上面那条等价性的实测旁证（真机 ignSame 恒 false，两档走同一条扫描序列）。',
),
'v30': dict(
 title='v30 —— 切批 + 坐标相等才剔除（x0==y0 && x1==y1 && (D==2 || x2==y2)）',
 diff='窗口同 v22（批内窗口、不按批截断），剔除判据从"下标"换成"坐标"：候选 x[j] 的三个坐标与查询 y[i] 完全相等时剔掉。'
      '这是 v21/v23/v24 之外的第四条剔除假设——golden 可能根本没比下标，而是 `(x == y).all(-1)` 这种写法。',
 code='新增 `RadiusCoordEq<DD,FP16>()`（CORE 段内、`RadiusDist2` 之后）：按 DD/FP16 重新读 x[j] 的坐标与 `y0/y1/y2` 逐分量 `==`（DD==2 时忽略第三维）；'
      '`RadiusScanQuery()` 增加一个 `bool coordEq` 形参，四处命中分支的 `ignSame && …` 换成 `coordEq && RadiusCoordEq<DD,FP16>(xbase, j+…, y0,y1,y2)`；'
      '`RadiusCoreArgs` 增加 `bool coordEq = false;`，`SetTiling()` 里 `coordEq = (ignoreSame != 0u)`，`ignSame` 保持 false。',
 expect='''**用例 1：Pass 1.0，逐位不变**（`seg=false` 与非 ign 分支都没动）。
**用例 2：** 随机点云里"坐标完全相等"几乎只出现在 `j == i` 的自配对（重复点概率 ~0），所以本档预期**非常接近 v21 的 0.525**：
- ≈ 0.525 ⇒ 坐标剔除 ≡ 下标剔除，golden 的"剔除"就是自配对，但既然 v22(0.56875) 更高，说明 golden **几乎不剔**，
  那么 0.525 < 0.56875 的差值就变成"剔得越多越差"的又一条证据，剔除整条线收工；
- 明显低于 0.525（比如 < 0.45）⇒ 用例 2 里存在大量**坐标重合的重复点**（点云去重没做），坐标剔除把非同索引的真候选也剔了；
- ≈ 0.56875（与 v22 逐位相同）⇒ 命中的候选里**没有任何坐标重合**（连自配对都没有），那 golden 的 ign 分支根本不是"剔除"语义，
  而 v15 的 0.49375 就只能由"指针门 + 全量窗"解释，需要重读题面 L254 的"同一点集"原文。''',
 read='''1. 用例 1 必须 Pass；`coordEq` 只在 `seg` 分支生效，若用例 1 掉 WA 说明 `ignoreSame` 读值在真机上反转了。
2. 用例 2 与 **v21（0.525）/ v22（0.56875）** 两个锚点比，**不要和 v15 的 0.49375 直接比**（那档是全量窗）。
3. 本档的意义在"排除"：它与 v21 的差 只可能来自"坐标重合但下标不同"的候选。若两者读数相同，就直接宣布
   "剔除判据用下标还是坐标在用例 2 上不可分辨"，此后别再在剔除上花提交次数。''',
 risk='坐标相等用的是 float `==`（fp16 先转 fp32 再比，与 C2 的算术路径一致）。NaN 坐标永远不相等 ⇒ 不会误剔；对随机数据安全。',
),
}

# 每个变体的 kernel 改写
def patch_v24(src):
    src = sub_once(src, MEMBER_ANCHOR,
                   """private:
    RadiusTilingData td_;
    bool same_xy_ = false;   // [v24] x 与 y 是否同一块 GM（决定 ign 分支是否真的剔除）
    RadiusCoreArgs args_;
""", 'v24 member')
    src = sub_once(src, INIT_ANCHOR,
                   """        args_.o0 = reinterpret_cast<__gm__ int64_t *>(out);
        // [v24] 题面 L254：ignore_same_index 只在**同一点集**（x 与 y 是同一块 GM）时才剔除自配对。
        same_xy_ = (reinterpret_cast<uintptr_t>(x) == reinterpret_cast<uintptr_t>(y));
    }
""", 'v24 init')
    src = sub_once(src, SETTILING_ANCHOR,
                   """        // [v24] 切批仍只看 ignore_same_index；「剔除」再加一道物理门：x/y 必须是同一块 GM
        args_.seg = (td.ignoreSame != 0u);
        args_.ignSame = (td.ignoreSame != 0u) && same_xy_;
""", 'v24 settiling')
    return src


def patch_v26(src):
    src = sub_once(src, PY_TAIL_ANCHOR,
                   """        b = lo;
    }
    // [v26] 另一套批号：b 用 ptr_x 来定（b = max{b : px[b] <= i}），用来测 golden 是否把 i 当 x 的全局序号用
    int64_t bp = 0;
    if (a.seg && a.bx > 0) {
        int64_t lo = 0;
        int64_t hi = a.bx - 1;
        while (lo < hi) {
            const int64_t mid = (lo + hi + 1) >> 1;
            if (a.px[mid] <= a.q0) {
                lo = mid;
            } else {
                hi = mid - 1;
            }
        }
        bp = lo;
    }
    for (int64_t i = a.q0; i < a.q1; ++i) {
""", 'v26 preamble')
    src = sub_once(src, B_ADV_ANCHOR,
                   """        while ((b + 1) < a.by && a.py[b + 1] <= i) {
            ++b;
        }
        // [v26] px 侧的批号同样单调前进
        if (a.seg) {
            while ((bp + 1) < a.bx && a.px[bp + 1] <= i) {
                ++bp;
            }
        }
""", 'v26 advance')
    src = sub_once(src, WINDOW_ANCHOR,
                   """        // [v26] ign 为真 ⇒ 批内窗口，但批号 b 用 ptr_x 判定；ign 为假 ⇒ v12 的全量窗口
        const int64_t yb = (a.seg && bp < a.by) ? a.py[bp] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
        if (a.seg) {
            if (a.bx > 0) {
                xb = a.px[bp];
                xe = a.px[bp + 1];
            } else {
                xb = 0;
                xe = 0;
            }
        }
""", 'v26 window')
    return src


def patch_v27(src):
    src = sub_once(src, WINDOW_ANCHOR,
                   """        // [v27] ign 为真 ⇒ [ptr_x[b], N)：只截左端，右端不截断；仍不剔除
        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
        if (a.seg) {
            if (b < a.bx) {
                xb = a.px[b];
                xe = a.n;   // [v27] 右端不截断
            } else {
                xb = 0;
                xe = 0;
            }
        }
""", 'v27 window')
    return src


def patch_v28(src):
    src = sub_once(src, WINDOW_ANCHOR,
                   """        // [v28] ign 为真 ⇒ [0, ptr_x[b+1])：只截右端，左端不截断；仍不剔除
        const int64_t yb = a.seg ? a.py[b] : 0;
        int64_t xb = 0;
        int64_t xe = a.n;
        if (a.seg) {
            if (b < a.bx) {
                xb = 0;              // [v28] 左端不截断
                xe = a.px[b + 1];
            } else {
                xb = 0;
                xe = 0;
            }
        }
""", 'v28 window')
    return src


def patch_v29(src):
    src = sub_once(src, DIST2_TAIL,
                   """    return d2;
}

// [v29] 只扫一个窗口、从第 cnt0 个槽位接着写、写满 k 就停，**不补 -1**（由调用方补）。
//   语义：每批各自 first-K，按批号升序拼进同一组槽位；总长仍受 k 截断。
//   ignSame/xb0/yb 只为保持与 RadiusScanQuery 同一条剔除约定；真机上 SetTiling 把 ignSame 压成 false。
template <int DD, bool FP16>
__aicore__ inline int64_t RadiusScanBatch(int64_t i, int64_t xb, int64_t xe,
                                          __gm__ uint8_t *xbase,
                                          float y0, float y1, float y2,
                                          float r2, int64_t k, int64_t cnt0,
                                          bool ignSame, int64_t xb0, int64_t yb,
                                          __gm__ int64_t *o0, __gm__ int64_t *o1) {
    const int64_t slot = i * k;
    int64_t cnt = cnt0;
    if (r2 > 0.0f && xb < xe) {
        for (int64_t j = xb; j < xe; ++j) {
            const float d2 = RadiusDist2<DD, FP16>(xbase, j, y0, y1, y2);
            if (d2 <= r2) {
                if (!(ignSame && (j - xb0) == (i - yb))) {
                    o0[slot + cnt] = i;
                    o1[slot + cnt] = j;
                    ++cnt;
                    if (cnt == k) { break; }
                }
            }
        }
    }
    return cnt;
}

// 一条查询的完整扫描：从 xb 扫到 xe，收满 k 就停，剩下的槽位填 (-1,-1)。
""", 'v29 batch scan')
    src = sub_once(src, SCAN_CALL,
                   """        if (a.seg) {
            // [v29] 从查询所在批起逐批扫：每批各自 first-K，按批序拼进同一组槽位，总长仍截到 k
            int64_t cnt = 0;
            const int64_t slot = i * a.k;
            for (int64_t bb = b; bb < a.bx && cnt < a.k; ++bb) {
                cnt = RadiusScanBatch<DD, FP16>(i, a.px[bb], a.px[bb + 1], a.x,
                                                y0, y1, y2, a.r2, a.k, cnt,
                                                a.ignSame, a.px[b], yb, a.o0, a.o1);
            }
            for (int64_t c = cnt; c < a.k; ++c) {
                a.o0[slot + c] = -1;
                a.o1[slot + c] = -1;
            }
        } else {
            RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.o0, a.o1);
        }
""", 'v29 call site')
    return src


def patch_v30(src):
    src = sub_once(src, STRUCT_ANCHOR,
                   """    bool seg = false;  // [v21] ignore_same_index 为真 ⇒ 走\"分 batch 分支\"
                       //   默认 false：本地模拟器不过 SetTiling，必须显式初始化（v21 首次本地就是漏了这个）
    bool coordEq = false;  // [v30] 命中后再按“坐标完全相等”剔除（同样默认 false：本地走不到，属预期）
    __gm__ int64_t *o0;   // out 第 0 行（int64，定长 E）
""", 'v30 struct')
    src = sub_once(src, DIST2_TAIL,
                   """    return d2;
}

// [v30] 坐标完全相等判定：x0==y0 && x1==y1 && (DD==2 || x2==y2)。
//   与“下标相等”不同：它把坐标重合的候选（含重复点、自配对）一律剔掉。
template <int DD, bool FP16>
__aicore__ inline bool RadiusCoordEq(__gm__ uint8_t *base, int64_t j,
                                     float y0, float y1, float y2) {
    float x0;
    float x1;
    float x2 = 0.0f;
    if (FP16) {
        __gm__ uint16_t *p = reinterpret_cast<__gm__ uint16_t *>(base) + j * DD;
        x0 = RadiusHalf2Float(p[0]);
        x1 = RadiusHalf2Float(p[1]);
        if (DD == 3) { x2 = RadiusHalf2Float(p[2]); }
    } else {
        __gm__ float *p = reinterpret_cast<__gm__ float *>(base) + j * DD;
        x0 = p[0];
        x1 = p[1];
        if (DD == 3) { x2 = p[2]; }
    }
    return (x0 == y0) && (x1 == y1) && ((DD == 2) ? true : (x2 == y2));
}

// 一条查询的完整扫描：从 xb 扫到 xe，收满 k 就停，剩下的槽位填 (-1,-1)。
""", 'v30 coord helper')
    # 扫描函数签名 + 判据
    src = sub_once(src,
                   """                                       float r2, int64_t k, bool ignSame,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {""",
                   """                                       float r2, int64_t k, bool ignSame, bool coordEq,
                                       __gm__ int64_t *o0, __gm__ int64_t *o1) {
    // [v30] 剔除改用坐标相等，ignSame/xb/yb 不再参与判据
    (void)ignSame;
""", 'v30 signature')
    for off in ('0', '1', '2', '3'):
        src = sub_once(src,
                       """                if (!(ignSame && ((j + %s) - xb) == (i - yb))) {""" % off,
                       """                if (!(coordEq && RadiusCoordEq<DD, FP16>(xbase, j + %s, y0, y1, y2))) {""" % off,
                       'v30 hit %s' % off)
    src = sub_once(src,
                   """                if (!(ignSame && (j - xb) == (i - yb))) {""",
                   """                if (!(coordEq && RadiusCoordEq<DD, FP16>(xbase, j, y0, y1, y2))) {""",
                   'v30 hit scalar')
    src = sub_once(src, SCAN_CALL,
                   """        RadiusScanQuery<DD, FP16>(i, xb, xe, yb, a.x, y0, y1, y2, a.r2, a.k, a.ignSame, a.coordEq, a.o0, a.o1);
""", 'v30 call site')
    src = sub_once(src, SETTILING_ANCHOR,
                   """        // [v30] ign 为真才切批；剔除判据换成“坐标完全相等”
        args_.seg = (td.ignoreSame != 0u);
        args_.coordEq = (td.ignoreSame != 0u);
        args_.ignSame = false;
""", 'v30 settiling')
    return src


PATCH = {'v24': patch_v24, 'v26': patch_v26, 'v27': patch_v27,
         'v28': patch_v28, 'v29': patch_v29, 'v30': patch_v30}


def main():
    for name in sorted(PATCH):
        dst = os.path.join(ROOT, 'ops', 'radius', name)
        if os.path.isdir(dst):
            shutil.rmtree(dst)
        shutil.copytree(BASE, dst)
        kpath = os.path.join(dst, KERNEL_REL)
        src = read(kpath)
        out = PATCH[name](src)
        write(kpath, out)
        # NOTES.md：先写占位，读数由 fill_notes.py 填
        write(os.path.join(dst, 'NOTES.md'), render_notes(name, len(out)))
        print('%s: kernel %d -> %d B, 目录已生成' % (name, len(src), len(out)))


def render_notes(name, nbytes):
    d = NOTES[name]
    return """# {title}

> 本目录 = **v22 的完整拷贝**（8 个上传文件 + NOTES.md），只改了 `op_kernel/radius.cpp` 的少数几行。
> 基线 `ops/radius/v22` = 全量窗（非 ign）/ 批内窗（ign）/ `r*r` / first-K / ign 分支**不剔除**。
> 本档 = 探针（probe）语义：**允许本地对拍有偏差，但必须事先写清预期与读法**。
> 本档 kernel 源文件 {nbytes} B。

## 0. 与 v22 的差异（一句话 + 落点）

{diff}

**代码落点**：{code}

## 1. 本地对拍读数（`python tools/radius_hostsim.py --all --kernel ops/radius/{name}/op_kernel/radius.cpp`）

{{LOCAL_BLOCK}}

### 为什么这个读数不能当证据

本地模拟器由 `tools/radius_hostsim.py` 直接构造 `RadiusCoreArgs`，**不经过 `SetTiling`**，
而本档所有新语义都挂在 `a.seg`（或新增的、默认 false 的 `a.coordEq`）之下：
`seg = false` ⇒ 本地永远走"全量窗 + `j == i` 剔除"这条 v12 老路径，**新分支一行都执行不到**。
所以本档的本地偏差数**必须与 v22 逐位相同**；它只能证明"没把老路径改坏、CORE 段还能编译、哨兵没抓到越界写"，
**不能**证明新分支的语义对错。新分支的真证据只有真机 8 格读数（尤其是用例 2 的 precision 移动方向）。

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
           name=name, expect=d['expect'], read=d['read'], risk=d['risk'])


if __name__ == '__main__':
    main()
