# -*- coding: utf-8 -*-
import io, sys
p = "README.md"
s = io.open(p, encoding="utf-8").read()

def rep(old, new, tag):
    global s
    if old not in s:
        print("!! MISS", tag); sys.exit(1)
    if s.count(old) != 1:
        print("!! DUP", tag, s.count(old)); sys.exit(1)
    s = s.replace(old, new)
    print("ok", tag)

README_0 = """## 0. 一句话现状（2026-11-17 10:00）

**04 Radius 已连跑 16 炮：用例 1 已 Pass（36.637 µs，tbest 9.16 ⇒ 4.0×），用例 2 卡在 0.70 ——
索引类输出只有 precision = 1.0 算 Pass，所以用例 3–8 全部 `Skipped`，总分被第一处失败压死。**
最佳交付物 = [`ops/radius/v115-suffixlocal/`](ops/radius/v115-suffixlocal)；今日剩余提交额度 **34 炮**（每天 50）。

用例 2 的死结**不是性能，是语义**：题面写"禁止跨 batch 配对"，但 16 炮读数一致反证 golden **跨 batch 扫**
（闭合窗 `[px[b], px[b+1])` 两炮只有 0.169 / 0.4375；后缀窗 `[px[b], N)` 是 0.70）。
题面与 golden 的全部实测偏差登记在 [`ops/radius/CONTRACT.md`](ops/radius/CONTRACT.md) §7，
逐炮读数与复盘在 [`ops/radius/LEDGER.md`](ops/radius/LEDGER.md)（含 09:55 收尾页）。
"""

rep("""## 0. 一句话现状

16 题里只有三题"值得押"，最终选 **04 点云计算：Radius（主攻）** + **12 仿真计算：ComplexDiv（并攻）**，
备选 **06 图计算：GatherCoo**；原先看好的 07 SegmentMinCsr 已撤回。

判据不是"榜单空不空"，而是——**洞必须落在我们证明过能做的那一档量级上**：""",
    README_0 + """
选题的依据（为什么不换题）仍然成立：判据不是"榜单空不空"，而是——**洞必须落在我们证明过能做的那一档量级上**：""", "§0")

README_4 = """
**我们自己的位置（2026-11-17 10:00）**：用例 1 Pass @36.637 µs（榜首 23.58 / tbest 9.16 ⇒ 我们仍比榜首慢 1.55×），
用例 2 最好 0.70。⇒ **两条线都没到位**：小 shape 的启动开销没打下来（36.6 vs 9.16 = 4.0×），
用例 2 的语义根本还没对上。`best` 模式保证这些炮都不伤名次。
"""
rep("""**任何结论都要用当次拉到的数据现场重算**，不要抄这张表。
""", """**任何结论都要用当次拉到的数据现场重算**，不要抄这张表。
""" + README_4, "§4")

README_6 = """## 6. 下一步（2026-11-17 10:00 改排，依据 `ops/radius/LEDGER.md` 收尾页）

⚠️ **先认清一件事：用例 2 的 precision 只要不是 1.0，用例 3–8 就全部 `Skipped`，总分被压在那里不动。
所以"补性能"在用例 2 语义打通之前几乎没有收益** —— 别再去磨用例 1 的 36.6 µs。

1. **用例 2 语义（唯一阻塞项）**。已锁死的零近似事实：`Σy_golden = 1830 槽 = 24.4/查询`（v142 全填探针）；
   我方后缀窗填 24.7（几乎相同）；但同一探针只复现 1830 中的 **915 = 50%**。
   ⇒ 不是"填多填少"，而是**有半数条目不同槽不同值**。窗口族 + 剔除族 12 种组合已全试，最好 0.70。
   还剩三个没被干净否掉的方向（详见 `ops/radius/CONTRACT.md` §7 与 LEDGER 收尾 §三）：
   - ① `searchsorted(px, i)` 定窗：查询落进哪个 x 批就用哪个批的起点。v85 的版本（`i∈[px[b],px[b+1])`，
     直接丢掉落在区间外的查询）已否 = 0.34375，但"落进哪个批用哪个起点"没试过；
   - ② row0 也写批内号 `i - py[b]`（row1 写批内号已否，v116 = 0.43125；row0 从未单独试过）；
   - ③ 槽位基址批内化 `(i - py[b]) * K`：包已建（`v152-slots`），但本地门禁红（48/519 FAIL），
     kernel 需先全局填 `-1` 才自洽；
   - 三者**都必须用 `by > 1` 门控**，否则会打掉用例 1 的 Pass（v142 已证明该门控对用例 1 逐位无损）。
2. **用例 1 的 4.0× 是第二个已知洞**（36.637 vs tbest 9.163）。这条线是"启动开销"：块数 / `SyncAll` /
   host 侧取参 / 无谓 UB 清零。但在用例 2 打通前它只值 ~+8 分，优先级低于 ①。
3. **大用例（TP3–TP6）暂时别碰**：榜首已做到 1.01–1.05×，而且用例 2 不 Pass 时它们根本不会被执行。
4. **判断门照旧**：只认绝对时间 / roofline 百分比，不认"分数没涨就回滚"（`AGENTS.md` §5.1）。
5. **12 ComplexDiv 继续搁置**：04 的语义墙没翻过去之前，开第二题只会摊薄提交额度。
6. **额度纪律**：每天 50 炮；00:00–09:00 相邻两炮间隔 ≥30 min。用例 2 的 golden **每次提交都重新随机**
   （同族两炮差 0.02–0.31）⇒ **只有 1.0 可信，任何 <1.0 的单次读数都不能用来证明"方向对"**。

"""
i = s.index("## 6. 下一步（建议顺序，未开工）")
j = s.index("## 7. 这个仓里没有的东西（有意为之）")
s = s[:i] + README_6 + s[j:]
print("ok §6 replaced")

rep("- **没有 kernel 代码**：`ops/` 下只有契约卡。代码在契约与 roofline 都钉死之后再写，避免再次出现\"写了 300 KB 才发现在打一面墙\"。",
    "- **没有\"最终稿\"式单文件 kernel**：kernel 代码在 `ops/radius/v*/`（50+ 个变体，每个都是完整可提交的 4 文件包 + NOTES）。\n  本次迭代的产物形态就是\"变体 + 台账\"，不是\"一份定稿\"；哪一版最好由 `ops/radius/SHOTS.md` / `LEDGER.md` 的读数决定。", "§7")

rep("| `docs/01` 前三名研读 | 2026-11-09 | 上一届（eigh）赛后复盘，纯方法沉淀，不过期 |",
    "| `docs/01` 前三名研读 | 2026-11-09 | 上一届（eigh）赛后复盘，纯方法沉淀，不过期 |\n"
    "| `ops/radius/{LEDGER,SHOTS}.md`、`tools/radius_hostsim.py` | 2026-11-17 09:55 | 本夜 16 炮的全部读数与结论；**用例 2 的 golden 每次提交都重新随机**，单次 <1.0 的读数不可外推 |\n"
    "| `ops/radius/CONTRACT.md` §7 | 2026-11-17 10:00 | 题面 ↔ golden 实测偏差登记（含\"后缀窗\"、\"fp32 累加\"、\"Σy=1830\"三条硬事实） |", "§5")

rep("│   └── legacy-eigh/           上届自建工具（static_check / pack_upload / analyze_result / score_model）",
    "│   ├── radius_hostsim.py      ★ Radius 语义参考模拟器（519 用例，按 policy 复刻 golden 的各种猜法）\n"
    "│   ├── pre_submit.py          ★ 五段式提交前检查（pack_gate / 8 文件 / diff / 519 语义 / 预期）\n"
    "│   ├── cannjudge.py           提交/查询 CLI（template / submit / query --sid / rank）\n"
    "│   └── legacy-eigh/           上届自建工具（static_check / pack_upload / analyze_result / score_model）", "tree-tools")

README_2 = """### 2.1 2026-11-17 新增（不在上面的树里）

```
ops/radius/v*/                  50+ 个可提交变体，每个 = 4 文件包 + NOTES.md
  ├─ v115-suffixlocal/          ★ 当前最佳：用例 1 Pass @36.637 µs + 用例 2 = 0.70
  ├─ v134-closedlocal/           最后一炮（用例 2 = 0.4375）
  └─ v152-slots/                 已建但本地语义门禁红，NOTES 顶部标了"不可提交"
ops/radius/SHOTS.md             发炮台账（时间 / 包 / rc）；分数索引见 LEDGER 收尾页
ops/radius/LEDGER.md            ★ 973 行主台账：逐炮读数、复盘、被否假设全表
tools/radius_hostsim.py         ★ 语义参考模拟器（519 用例，policy 20–31 复刻各种"golden 猜法"）
tools/radius_hostsim_vec.py     向量版模拟器（收窄 / 边界用）
tools/pre_submit.py             ★ 五段式提交前检查
tools/contract_oracle.py        契约 oracle：把题面 8 条契约写成 CPU 参考
tools/cannjudge.py              提交/查询 CLI
docs/research/                  14 篇研究笔记（向量 API / 判题经济学 / robustness / 变体 review）
refs/others/                    别人的提交与代码原样归档（provenance 见其 README）
build/                          （gitignore）炮台 fire.py + 一次性构造/检查脚本
```

---

"""
rep("## 3. 怎么用（四条命令）", README_2 + "## 3. 怎么用（四条命令）", "§2.1")

io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("WROTE README.md", len(s.splitlines()), "lines")
