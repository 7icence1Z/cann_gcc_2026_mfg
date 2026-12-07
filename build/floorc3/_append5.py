import io

SEC = """
---

## 5. 边界自检（`check_scope.py --check` 的 FAIL 是环境假阳性，**不是本批造成的**）

* 本批**只新增**：`ops/radius/v878-entryfloor{,-slimhost,-bigblock}/`（各 5 文件：4 个上传文件 + `NOTES.md`）、
  `build/_mk878.py`、`build/floorc3/**`（本报告 + 4 个 `_tu_*.cpp` + `_scope.log`）。
  `v880-block40` 目录**已经删除**（生成后又删掉，平台从未见过它）。
* `python -B handoff/gpt/tools/check_scope.py --check` 现在打印 `RESULT: FAIL`，但读它的**头部**可知原因是环境状态：
  1. `[FAIL] 分支变了：overnight/radius-overnight-1121 -> main` —— 基线是在 dot 分支上抓的，当前工作树在 `main`
     ⇒ 后面 3 940 条"越界改动"、12 842 条"handoff 内改动"、12 800+ 条"新增"全是分支差异的连带假阳性
     （名单里是 `2_roxy/TRANSCRIPT.md`、`AGENTS.md`、`build/devlab/*`、`build/_facts*.py` 等，本批从未触碰）。
  2. 另有一条**既存**异常，需要 lead 处置：`git status` 报 `D data/STATEMENT_MAP.md`、`D ops/radius/CONTRACT.md`
     —— 这两个受控文件在 HEAD 里有、**磁盘上不存在**。不是本批删的（本批的工具只写上面那三处）。
* 本批**能自证**的部分：三个包的 `op_kernel/*.cpp`、`op_kernel/*_tiling.h`、`op_host/*.cpp` 全部由
  `build/_mk878.py` 从 `v870-slim-mech` **逐字切片 + 局部替换**生成（不是手抄），
  CRLF = 0、控制字符 = 0、`workspace` 仍写 0（host L155-156 原样未动）、
  父包四文件 md5 每次运行重算并打印（kernel `04D9720C...` / host `0EF3BB2B...`，与基线一致）。
"""

p = 'build/floorc3/REPORT.md'
t = io.open(p, encoding='utf-8', newline='').read()
assert '## 5. ' not in t, 'already appended'
io.open(p, 'w', encoding='utf-8', newline='\n').write(t.rstrip('\n') + '\n' + SEC)
raw = io.open(p, 'rb').read()
print('bytes', len(raw), 'CRLF', raw.count(b'\r\n'))
bad = [c for c in raw.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t']
print('ctrl', bad)
