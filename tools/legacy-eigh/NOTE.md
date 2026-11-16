# legacy-eigh/ —— 上一届的工具，当模板用，别直接跑

这 5 个脚本来自电力专场（`eigh` 算子）。**它们的设计是对的，常量是错的。**
直接跑会给出看起来很像结论、实际上不成立的数字——所以每个都标了"哪里必须改"。

| 文件 | 干什么 | 直接跑会错在哪 |
|---|---|---|
| `static_check.py` | 提交前静态体检：UB 字节预算、保护性 `return`、高危词扫描（`getenv`/`PRINTF`/…）、源码 md5 快照 | 里面的 UB 常量（`EIGH_UB_USABLE = 188416`）、shape 表、dtype 表全是 eigh 的。**换成本题的 shape 表之前，它的"UB 超预算"结论无效** |
| `pack_upload.py` | 上机闭环：装配提交目录 → 门禁（文件数/大小/LF）→ 打 `tar.gz`（**强制 LF，避免远端 `bash: $'\r'`**）→ 上云编译 → 把日志与结果拉回来 | 远端主机、目录、目标名都是硬编码的 |
| `analyze_result.py` | 解析上云回传的结果，出逐用例时间表 | 依赖上一届的结果格式与 12 个用例标签 |
| `score_model.py` | 上一届对"分数怎么算"的建模脚本 | **已被实测推翻**：真实口径是 `100/(1+ln(t/tbest)/ln1.5)` 逐用例平均。**用本仓的 `tools/fetch_contest.py` 校验，不要用这个** |
| `templates/remote_run.sh` | 远端编译+运行脚本模板 | 是本机环境的样板，路径要换 |

## 仍然 100% 有效的三条（不看脚本也请记住）

1. **判题机只上传 4 个源文件**，任何自造 `.h` 都不会被上传。上届专门写过 include 检查器来抓这个问题。
2. **`workspace_bytes` 必须是 0**——线上把 `aclrtMalloc` 计入耗时，实测 +920~1020 µs。
3. **打包必须 LF**：`.sh` 用 CRLF 上传，远端报 `bash: $'\r': command not found`。

## 上一届的详细口径

`refs/eigh-project/AGENTS-旧项目交接全文.md` §4 有完整的工具链说明和每个工具的权威用途；
根目录 `tools/legacy-eigh/README.md` 是当时的原始 README（里面的绝对路径已失效，仅作历史留存）。
