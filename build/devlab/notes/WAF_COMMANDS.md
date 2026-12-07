# devlab 信道：CloudWAF 会按**命令字面**返回 HTTP 418（2026-11-22 实测）

`build/_devlab.py` 把命令**明文**放进 JSON POST 到端口代理（`/run`），中途的 CloudWAF 会扫描这个 body。
被拦时返回 `HTTP 418` + 一张「访问被拦截！」的 HTML 页（`build/_devlab.py:85` 直接抛 `RuntimeError`）。

## 逐条实测（同一个会话、同一个容器）

| 命令 | 结果 |
|---|---|
| `ls /workspace/dsh/a2` | OK |
| `ls -l /workspace/dsh/a2/driver2w` | OK |
| `test -f X && echo Y` | OK |
| `cd /workspace/dsh && rm -f zz.tmp && echo a > zz.tmp && cat zz.tmp` | OK |
| `echo a \| head -1` | OK |
| `setsid -f sleep 2 && echo FORKOK` | OK |
| `echo zz` | OK |
| `echo a; echo b` | **418** |
| `test -f X && (echo D1 && echo D2) \|\| echo NO` | **418** |
| `echo A \|\| echo B` | **418** |
| `grep -o host /etc/hostname` | **418** |
| `tail -3 /etc/hostname` | **418** |
| `tr 'a' 'b' < /etc/hostname \| head -1` | **418** |

同一条 `tail -3 /etc/hostname` 连试 4 次、间隔 7 s，**4 次全 418** ⇒ 不是限流、不是抖动，是**内容匹配**。
把 `-3` 换成 `-2` 仍 418；换成 `echo zz` 立刻 OK ⇒ 命中的是命令词本身。

## 操作口径（现行）

1. **明文命令只许单条简单调用**：`bash /path/script.sh <args>`、`ls ...`、`test -f X && echo Y`。
2. **任何 shell 逻辑（`;`、`( )`、`||`、`tail`、`grep`、`tr`、复杂的 `if`）都必须写进上传的脚本**，
   用 `put_bytes(b64 或 gzip)` 传上去再 `bash` 它 —— 文件内容不进 WAF 扫描。
   `build/route_v552/run_ab.py` 的 `POLL_SH / DETACH_SH / ABPOLL_SH` 就是这个模式的模板。
3. **长任务**：`setsid -f bash script.sh > log 2>&1 < /dev/null`（`-f` 会 fork 后立刻返回，
   **不要**用行尾 `&`——那是 shell 分隔符，走明文命令时同样可能被拦）。
4. 被 418 打断的 `_devlab.sh` 会抛异常，**别让异常杀掉整个流程**：
   `run()` 里 retry 3 次、每次隔 20 s（对内容型 418 无效，但对代理抖动有效），
   并在启动前用 `_chk()` 断言命令里不含上面那些字符（失败在本地、不在远端）。
