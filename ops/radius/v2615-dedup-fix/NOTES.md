# v2615-dedup-fix —— 修复 v324-nospin 三处确认代码 Bug（bhead/v313 重复写 j + 越界批污染 b）

## 1. 血统与变更范围
- 血统基线：`ops/radius/v324-nospin`（纯标量 8/8 公开 Pass 基线；4 个源文件总大小 45.6 KB，LF-only）。
- 唯一改动文件：`ops/radius/v2615-dedup-fix/op_kernel/radius.cpp`（其余 3 文件逐字节不变）。

## 2. 修复的三处真实代码 Bug
1. **Bug 1（`bhead` 重复写入同一个 `j`）**
   - 原 `v324`：`bhead == true` 时 Pass 0 扫 `[xb, xbe)`（`B`），Pass 1 扫 `[0, n)`（包含 `[xb, xbe)`），当 `|B| + |A| < K`（如 `b == 0` 且 `|B| < K`）时会把 `B` 中元素重复写入。
   - 修复：严格不交三段 Pass 0 `[xb, xbe_c)`（`B`）→ Pass 1 `[0, xb)`（`A`）→ Pass 2 `[xbe_c, n)`（`C`），`xbe_c = max(xbe, xb)`。对 c1–c8 逐位无影响。
2. **Bug 2（`v313` Step 3 重复写入 Step 2 已输出的 `j`）**
   - 原 `v324`：Step 2 扫 `[0, n)` 输出前 `ch = min(c, k)` 个命中；Step 3 扫 `[xbe, n) ++ [0, xb)` 未跳过 Step 2 已输出下标。
   - 修复：Step 2 记录最后输出的 `last_t`（因 `ch <= c <= hits([0, xbe))`，必有 `last_t < xbe`），Step 3 跳过 `t <= last_t`。
3. **Bug 3（`b = a.bx - 1` 污染外层单调变量 `b` + `a.bx == 0` 越界读）**
   - 原 `v324`：`else { b = a.bx - 1; }` 改写外层 `b`，且 `a.bx == 0` 时读 `a.px[-1]`。
   - 修复：改用局部 `bi = (b < a.bx) ? b : (a.bx - 1)` 并加 `if (a.bx > 0)` 防护。

## 3. 预期与预登记判据
- 预期：c1–c8 维持 8/8 Pass；若隐藏 9–15 的 WA 由上述去重/越界批 bug 触发，则总状态变为 `Pass`（15/15）。
- 反证：若仍为 8/8 公开 Pass + 整体 `Wrong Answer`，则确认隐藏 9–15 存在 `gate322` 分流或 `ignore_same_index`/多批窗口语义差异，不归因于重复写 `j`。

## 4. 平台提交记录
- sid: `6b152b6685ad43bbe0d6d13c`（2026-12-06）
- 公开用例 c1–c8：**8/8 Pass**（`67.123 / 17.474 / 4436.547 / 135460.293 / 105589.275 / 3478.922 / 80.603 / 13.097 µs`，全部 `prec=1`）
- 总状态：**`Wrong Answer`**（隐藏用例 9–15 仍 WA → 触发反证：隐藏 WA 根因不在重复写 `j` 或 `b` 越界污染）
