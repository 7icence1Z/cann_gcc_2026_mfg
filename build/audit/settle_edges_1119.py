# -*- coding: utf-8 -*-
"""SETTLE_1119.md：补 §3.5 边界、§7.1 外部复核、§7.2 仓库状态、§7.3 复现脚本。"""
import io

P = 'build/overnight/SETTLE_1119.md'
t = io.open(P, encoding='utf-8', newline='').read()
assert '\r' not in t

# ---- 1) §3.5 边界（外部只读复核指出的两处口径，必须照此写）
anchor = '⇒ **"把用例做大"换不来分辨率。**\n'
assert anchor in t
add35 = anchor + '''
### 3.5 这一节的边界（只读复核指出，写清楚免得被误引）

1. **`1/m` 是"固定槽布局"下的单查询上界**，不是普适常数：换布局（`slot = i*k` 改成别的映射）、
   换批划分、让一条查询占的槽数 `k` 变化，这个权重都会变。⇒ 它只否掉"**同一布局下**逐查询的差别"，
   不否 "我们的布局被误读" —— 后者属于 §4 的出口 A，正是**唯一还没被否掉**的那支。
2. **`±0.2` 是观测到的最大同字节分差**（`v218` 两发 `0.7125`/`0.53125`、`v236` Δ`0.225`、`v247` vs `v268` Δ`0.2`），
   它给的是噪声的**下界**而不是上界 ⇒ 真实噪声可能更大 ⇒ §3.2 的结论只会更悲观（分辨率更差），
   **不会被推翻**；但反过来也**不许**拿"观测到的最大分差"当噪声上界去断言"某个 0.2 以内的差是真的"。
3. ⇒ 合规的引用方式：**"在本仪器上，剩下的候选全在可裁决粒度以下"，不要写成"已证明 golden 的语义不由批结构决定"。**

'''
t = t.replace(anchor, add35, 1)

# ---- 2) §7.1 加第 5 条：外部只读复核
old71 = '''3. [`build/overnight/FIRE_1119.md`](FIRE_1119.md) §4.73–§4.80（本轮 19 炮逐炮台账）；
4. [`build/shotlog.tsv`](../shotlog.tsv)（唯一台账，111 行）。'''
new71 = '''3. [`build/overnight/FIRE_1119.md`](FIRE_1119.md) §4.73–§4.80（本轮 19 炮逐炮台账）；
4. [`build/shotlog.tsv`](../shotlog.tsv)（唯一台账，111 行）；
5. [`refs/radius-research/tp2-stop-review-1119.md`](../../refs/radius-research/tp2-stop-review-1119.md)
   —— **停炮决定的只读复核**（不复述结论，只划边界：尾项比较仍是线索、残量不许跨炮拼、
   §3.5 那两条口径，以及"下一步该做真机 Host→tiling→kernel 全链"的具体做法）。'''
assert old71 in t
t = t.replace(old71, new71, 1)

# ---- 3) §7.2 仓库状态：已入库
old72 = '''- **未提交**：`ops/radius/v279…v298`（20 个包）与 `build/` 下的本轮文档 —— **需用户明确许可才 commit**；'''
new72 = '''- **已入库**（用户 2026-11-19 16:0x 明确授权 commit + push）：`ops/radius/v280…v298`（17 个包）、
  `build/shotlog.tsv`（111 行）、以及本轮全部文档（含本文件与 `build/ut218/REPORT.md`，`build/` 在 `.gitignore` 里，用 `git add -f`）；
- ⚠️ **仍未入库**：`ops/radius/v279-halfsplit` 之前的包早已在库内；`build/` 里其余一次性分析产物
  （`build/audit/` 的 `patch_*`/`fix_*`/`make_*` 生成器）按惯例**不入库**；'''
assert old72 in t
t = t.replace(old72, new72, 1)

# ---- 4) §7.3 加复现脚本一行
old73 = '''| `build/remote/cdp.mjs` | 远程实例通道（`paste` / `raw` / `pushb64` / `shot` / `eval`） |'''
new73 = '''| `refs/radius-research/reproduce_ptr_tail_1119.py` | `v295`/`v296` 的**指针尾项故障注入**复现（40 个入口配置，独立构造 x 尾/ y 尾 / tiling 点数 / 等长交换四种坏法） |
| `build/remote/cdp.mjs` | 远程实例通道（`paste` / `raw` / `pushb64` / `shot` / `eval`） |'''
assert old73 in t
t = t.replace(old73, new73, 1)

io.open(P, 'w', encoding='utf-8', newline='\n').write(t)
print('SETTLE updated:', len(t.encode('utf-8')), 'B', t.count('\n') + 1, 'lines')
