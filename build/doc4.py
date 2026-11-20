# -*- coding: utf-8 -*-
import io, sys

def rw(p, pairs):
    s = io.open(p, encoding="utf-8").read()
    for old, new, tag in pairs:
        if s.count(old) != 1:
            print("!! %s count=%d" % (tag, s.count(old))); sys.exit(1)
        s = s.replace(old, new); print("ok", tag)
    io.open(p, "w", encoding="utf-8", newline="\n").write(s)
    print("WROTE", p, len(s.splitlines()), "lines")

# ---------- tools/README.md ----------
rw("tools/README.md", [
 ("| `pack_gate_selftest.py` | 本地（合成假包） | `build/gate_selftest/` | 门禁自己的自测：13 个假包断言 77 条，证明门禁该报错时真的报错 |",
  "| `pack_gate_selftest.py` | 本地（合成假包） | `build/gate_selftest/` | 门禁自己的自测：13 个假包断言 77 条，证明门禁该报错时真的报错 |\n"
  "| `radius_hostsim.py` | 本地 | 终端 519 用例报告 | ★ **Radius 语义参考模拟器**：把\"golden 可能的语义\"做成 policy 20–31，逐位对拍 kernel |\n"
  "| `radius_hostsim_vec.py` | 本地 | 同上 | 向量化版，跑得快，判定口径与上面一致（收窄/边界用） |\n"
  "| `pre_submit.py` | 本地 | 五段报告 | ★ **提交前五段检查**：S1 pack_gate / S2 8 文件清单 / S3 与基线 diff / S4 519 语义 / S5 预期读数 |\n"
  "| `cannjudge.py` | `cannjudge.cn` API | 终端 | 提交/查询 CLI：`template` / `submit` / `query --sid` / `rank` |\n"
  "| `contract_oracle.py` | 本地 | 终端 | 把题面 8 条契约写成 CPU 参考（含空 batch / r=0 / 首 K 截断），给 kernel 对拍 |", "table"),
 ("---\n\n## legacy-eigh/ —— 上一届的自建工具（留着当模板，别直接跑）",
  """---

## radius_hostsim.py + pre_submit.py —— 语义闭环（Radius 的主力工具）

**为什么需要它**：判题只回一个 `precision` 比值，**8 个用例里只有第 1 个被执行到**（用例 2 不 Pass ⇒ 3–8 全 `Skipped`），
所以"语义对不对"在本地只能靠**自造用例 + 语义假设的枚举**来验证。做法是把"golden 可能怎么扫"写成 policy：

| policy | 语义 | policy | 语义 |
|---|---|---|---|
| 7 | 用 `ptr_x` 同时定窗与查询区间（v85） | 21 | 闭合窗 + 全局剔除 |
| 14 | `px` 窗口 | 23 | 闭合窗 + 批内剔除 |
| 16 | 后缀窗 + 批内剔除（v115） | 26 / 27 | 前缀窗（全局 / 无剔除） |
| 20 | v126 结构 | 28 | py 切片窗 |
| 29 | fp16 逐步舍入 | 30 | 闭合窗 + `by` 门控（v151） |
| 31 | 批内槽位基址（v152） | — | — |

```bash
# 语义对拍（环境变量决定 policy，必须与 kernel 变体的设计一致）
RADIUS_SEG=1 RADIUS_BXMODE=1 RADIUS_POLICY=suffixlocal python tools/radius_hostsim.py ops/radius/v115-suffixlocal

# 提交前五段检查（**同一条命令**里带上同样的环境变量）
RADIUS_SEG=1 RADIUS_BXMODE=1 RADIUS_POLICY=suffixlocal python tools/pre_submit.py ops/radius/v115-suffixlocal
```

⚠️ **铁律**：S4 必须与 kernel 的 `RADIUS_SEG` / `RADIUS_*MODE` / `RADIUS_POLICY` **写在同一行**。
分两条命令跑会按旧 policy 复刻，给出"看起来绿"的假读数（本夜踩过一次）。
⚠️ 探针类变体（`v144-padprobe` / `v147-cntprobe`）**过不了 S4**：hostsim 会替换 `SetTiling`，探针字段未初始化。
⚠️ 门禁跑 hostsim 时**永远不要**设 `RADIUS_FULLSKIP=1`（会整段跳过）。

## cannjudge.py —— 提交与查询

```bash
python tools/cannjudge.py template                 # 取平台当前 custom_template（核对算子名）
python tools/cannjudge.py submit ops/radius/v115-suffixlocal   # 实际提交走 build/fire.py，不直接调这里
python tools/cannjudge.py query --sid <sid>        # 查单次提交的逐用例读数
python tools/cannjudge.py rank --problem 6af1ca066bd0f9be379a6c84
```

真正的发炮入口是 **`build/fire.py`**（gitignored）：它负责"睡到上一炮 + 30 min + 20 s"、写
`build/shot_<tag>.log`、往 `ops/radius/SHOTS.md` 追加一行。**只在最前台发炮**（后台任务会被搬走，炮就丢了）。

---

## legacy-eigh/ —— 上一届的自建工具（留着当模板，别直接跑）""", "sections"),
])
