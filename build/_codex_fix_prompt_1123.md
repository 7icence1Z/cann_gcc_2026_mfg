交付位置更正（覆盖上一条指令里的目录要求）：

- 所有研究产物（报告、纸面账、证据、转录）一律落在 `D:\cann_gcc_2026_mfg\2_roxy\`，新建文件，文件名自己起（沿用你之前的风格，如 `REPORT_*.md` / `EVIDENCE_*.md`）。
- `2_roxy` 里**既有**文件（BRIEF.md、TRANSCRIPT.md、TASK_H1.md、REPORT_H1.md、EVIDENCE_H1.md、H1_MECHANISM.md、CONTRADICTION_AUDIT_20261123.md、LATEST_TBEST_AND_METHOD_INFERENCE_20261123.md 等）一个字节都不要改。
- 变体包仍然放 `ops/radius/v700-*`（空号），包内 `NOTES.md` 照旧要求：血统包 + md5、唯一变量到文件与行、为什么不是已封方向、预期增益 [UNVERIFIED]、预登记判据。
- 上一条指令里写的 `handoff/gpt/` **作废**。如果你已经往 `handoff/gpt/` 写了任何东西，把它们搬进 `2_roxy/`，并在回复里列出搬了哪些文件。
- 其余纪律不变：本机无 NPU/CANN，不许写「已测/实测」；语义只靠 `python -B build\_suite_vec.py <包名>`（29 用例）；禁止 git add/commit/push/merge/rebase；禁止改 `ops/radius` 既有包、`data/`、`tools/`、`docs/`、`refs/`、`handoff/ours/`、`AGENTS.md`。
