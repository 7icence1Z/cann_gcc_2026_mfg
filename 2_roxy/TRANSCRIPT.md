# codex exec 会话转录

来源: `C:\Users\Lenovo\.codex\sessions\2026\11\22\rollout-2026-11-22T21-08-24-01a2035f-4068-7a10-a099-b6461b490197.jsonl`

由 `build/_codex_transcript.py` 生成；`THINK` = 模型摘要，`CALL/OUT` = 工具调用与输出（输出截断 1500 字）。

### developer · 13:08:25

<skills_instructions>
## Skills
A skill is a set of local instructions to follow that is stored in a `SKILL.md` file. Below is the list of skills that can be used. Each entry includes a name, description, and a short path that can be expanded into an absolute path using the skill roots table.
### Skill roots
- `r0` = `C:/Users/Lenovo/.codex/skills`
- `r1` = `C:/Users/Lenovo/.agents/skills`
- `r2` = `C:/Users/Lenovo/.codex/skills/.system`
- `r3` = `C:/Users/Lenovo/.codex/plugins/cache/openai-bundled`
- `r4` = `C:/Users/Lenovo/.codex/plugins/cache/openai-primary-runtime`
- `r5` = `C:/Users/Lenovo/.codex/plugins/cache/openai-primary-runtime/spreadsheets/26.1119.11507/skills`
- `r6` = `C:/Users/Lenovo/.codex/plugins/cache/ponytail/ponytail/5.3.3/skills`
### Available skills
- imagegen: Generate or edit raster images when the task benefits from AI-created bitmap visuals such as photos, illustrations, textures, sprites, mockups, or transparent-background cutouts. Use when Codex should create a brand-new image, transform an existing image, or derive visual variants from references, and the output should be a bitmap asset rather than repo-native code or vector. Do not use when the task is better handled by editing existing SVG/vector/code-native assets, extending an established icon or logo system, or building the visual directly in HTML/CSS/canvas. (file: r2/imagegen/SKILL.md)
- openai-docs: API first-timers, Codex/Work Q&A. If the user already has an OpenAI API integration, skip this skill for API questions and use the developer docs. Read this skill before answering how Codex or ChatGPT Work behaves, where to find a feature, or how to configure or troubleshoot this app or coding agent. This includes conversation history, model and cache behavior, instruction precedence, permissions, and tool availability. Use for API onboarding only when the user is connecting to the OpenAI API for the first time. Skip action requests, such as scheduling an automation, and tasks fully answered by supplied text or data. (file: r2/openai-docs/SKILL.md)
- skill-creator: Create or update a Codex skill with appropriately scoped instructions and any needed supporting resources. (file: r2/skill-creator/SKILL.md)
- skill-installer: Install Codex skills into $CODEX_HOME/skills from a curated list or a GitHub repo path. Use when a user asks to list installable skills, install a curated skill, or install a skill from another repo (including private repos). (file: r2/skill-installer/SKILL.md)
- algorithm-design: Design algorithms with LaTeX pseudocode and UML diagrams. Generate algorithmic environments, Mermaid class/sequence diagrams, and ensure consistency between pseudocode and implementation. Use when formalizing methods for a paper. (file: r1/ars-algorithm-design/SKILL.md)
- astra-luna-lead: Coordinate substantial tasks with GPT-6 Astra as the leader and GPT-6 Luna subagents as execution workers. Use when work benefits from delegation, structured decisions, and event-driven waiting without frequent status polling. (file: r0/astra-luna-lead/SKILL.md)
- atomic-decomposition: Decompose research ideas into atomic, self-contained concepts with bidirectional math-code mapping. For each concept, extract the math formula from papers and find code implementations. Use for complex system papers requiring formal grounding. (file: r1/ars-atomic-decomposition/SKILL.md)
- backend-agnostic: Guide the agent through planning a compute kernel that must run correctly and performantly on multiple hardware backends (NVIDIA, AMD, CPU fallback, or future backends) before any backend-specific implementation is written — covering abstraction strategy, feature compatibility mapping, and the trade (file: r1/kw-backend-agnostic/SKILL.md)
- balanced-claude-mcp: Balance Codex reasoning with Claude Code CLI execution through the local claudecode MCP. Use for substantial coding, debugging, refactoring, or test tasks where a second execution agent can reduce work without surrendering planning, safety, or final review. (file: r0/balanced-claude-mcp/SKILL.md)
- boundary-conditions: Guide the agent through correctly handling partial tiles — cases where a problem dimension does not evenly divide the tile size — in CUDA and Triton kernels, without introducing out-of-bounds accesses, incorrect output values, or silent data corruption. (file: r1/kw-boundary-conditions/SKILL.md)
- chihocraft-build: Build the ChihoCraft Customized Minecraft mod. Handles ForgeGradle compilation of Java source, replacement of compiled .class files into the working JAR, resource-only repackaging, and final JAR output. Use when the user needs to compile mod source code, build the mod JAR, update resources, or repackage after texture/model/lang changes. Triggers on: building the mod, compiling, repackaging JAR, updating mod resources, ForgeGradle build. (file: r0/chihocraft-build/SKILL.md)
- chihocraft-decompile: Decompile Minecraft Forge mod JAR files using CFR. Use when the user needs to reverse-engineer a Minecraft mod (1.12.2 Forge), extract Java source from .class files, understand obfuscated code, or prepare mod bytecode for patching. Triggers on requests involving: decompilation, reverse engineering mods, CFR, extracting mod source, understanding mod internals. (file: r0/chihocraft-decompile/SKILL.md)
- choose-tile-size: Guide the agent through selecting tile sizes and work partitioning strategies for a CUDA or Triton kernel, based on shared memory budget, register pressure, occupancy targets, problem shape, and access pattern. (file: r1/kw-choose-tile-size/SKILL.md)
- code-debugging: Debug experiment code with structured error analysis. Categorize errors, apply targeted fixes with retry logic, and use reflection to prevent recurring issues. Use when experiment code fails or produces incorrect results. (file: r1/ars-code-debugging/SKILL.md)
- codex-dsh-delegation: Delegate a focused local task to DeepSeek Harness, wait for its terminal result, and independently verify the acceptance criteria before making the next decision. (file: r0/codex-dsh-delegation/SKILL.md)
- computer-use:computer-use: Control Windows apps from ChatGPT (file: r3/computer-use/26.1117.41037/skills/computer-use/SKILL.md)
- deep-research: Conduct systematic academic literature reviews in 6 phases, producing structured notes, a curated paper database, and a synthesized final report. Output is organized by phase for clarity. (file: r1/ars-deep-research/SKILL.md)
- documents:documents: Create, edit, redline, and comment on `.docx`, Word, and Google Docs-targeted document artifacts inside the container, with a strict render-and-verify workflow. Use `render_docx.py` to generate page PNGs (and optional PDF) for visual QA, then iterate until layout is flawless before delivering the final document. (file: r4/documents/26.1119.11507/skills/documents/SKILL.md)
- experiment-design: Design experiment plans with progressive stages — initial implementation, baseline tuning, creative research, and ablation studies. Plan baselines, datasets, hyperparameter sweeps, and evaluation metrics. Use when planning experiments for a research paper. (file: r1/ars-experiment-design/SKILL.md)
- find-skills: Helps users discover and install agent skills when they ask questions like "how do I do X", "find a skill for X", "is there a skill that can...", or express interest in extending capabilities. This skill should be used when the user is looking for functionality that might exist as an installable skill. (file: r1/find-skills/SKILL.md)
- fuse-elementwise: Guide the agent through deciding whether to fuse multiple elementwise operations into a single kernel pass, and if so, how to implement the fusion correctly and efficiently in CUDA or Triton. (file: r1/kw-fuse-elementwise/SKILL.md)
- gaussian-dft-ultimate: Retrieve and validate PubChem molecular structures/SDF files; design, write, run, inspect, troubleshoot, and validate Gaussian quantum-chemistry calculations; and connect Gaussian outputs to Multiwfn and VMD. Use for CAS Registry Number/CAS RN, molecule-name/CID/SMILES/InChI/InChIKey lookup, PubChem PUG REST, direct CAS-to-SDF and 2D/3D SDF acquisition, Gaussian/GaussView/G16/G09 input or output; .sdf/.gjf/.com/.log/.out/.chk/.fch/.fchk/.wfn/.wfx/.cube files; method, functional, basis-set, ECP, solvent, charge, multiplicity, SCF, optimization, frequency, transition-state/TS/过渡态 search, Opt=TS, QST2/QST3, PM6/xTB pre-search, IRC, scan, TDDFT/激发态, absorption, fluorescence, phosphorescence, root tracking, NTO, population, orbital, spectrum, NMR, or energy questions; and Gaussian-to-Multiwfn analyses including IGMH/NCI/IRI, ESP, HOMO/LUMO/frontier orbitals, QTAIM, ELF/LOL, charges, bond orders, DOS, spectra, excited states, conceptual DFT, surfaces, grids, and VMD renderin (file: r0/gaussian-dft-ultimate-v1.0-codex/gaussian-dft-ultimate/SKILL.md)
- gaussian-nbo: 配合 gaussian-dft-ultimate 调用 Gaussian 的 NBO/NPA 分析，识别内嵌或外部 NBO，解读给体与受体作用。 (file: r0/gaussian-nbo/SKILL.md)
- github-research: Explore and analyze GitHub repositories related to a research topic. Reads deep-research output, discovers repos from multiple sources, deeply analyzes code, and produces integration blueprints. (file: r1/ars-github-research/SKILL.md)
- global-memory-access: Guide the agent through diagnosing and restructuring CUDA global memory access patterns to maximize effective memory bandwidth, covering coalescing requirements, vectorized loads, AoS vs SoA layouts, shared memory staging for non-coalesced patterns, and L2 cache behavior. (file: r1/kw-global-memory-access/SKILL.md)
- idea-generation: Generate novel research ideas with iterative refinement and novelty checking against literature. Score ideas on Interestingness, Feasibility, and Novelty. Use when brainstorming research directions or validating idea novelty. (file: r1/ars-idea-generation/SKILL.md)
- kernel-test-plan: Guide the agent through constructing a systematic, coverage-complete test plan for a compute kernel, covering correctness, numerical precision, boundary conditions, layout variations, and performance regression. (file: r1/kw-kernel-test-plan/SKILL.md)
- launch-configuration: Guide the agent through selecting the correct and efficient thread block dimensions and grid dimensions for a CUDA kernel, covering occupancy analysis, register and shared memory constraints, tail effects, persistent kernels, and when to use `cudaOccupancyMaxActiveBlocksPerMultiprocessor` as a decis (file: r1/kw-launch-configuration/SKILL.md)
- lieflat-charts: 一套模板驱动的数据可视化与报告生成 skill，既能严格从 Lupi、Basics、Glance、Maps 与 Interactive gallery 的真实实现生成 HTML 图表，也能从 12 套中英文整页报告模板生成可发布的 HTML 报告；以 Mono 为保底，能按数据语义自动选择内置彩色预设，也支持用户明确提供的自定义色板。地图仅在用户明确要求时启用，同一交付禁止混用色系。 (file: r1/lieflat-charts/SKILL.md)
- literature-review: Conduct comprehensive literature reviews using multi-perspective dialogue simulation. Generate diverse expert personas, conduct grounded Q&A conversations, and synthesize findings into structured knowledge. Use when starting a new research project or writing a survey section. (file: r1/ars-literature-review/SKILL.md)
- literature-search: Search academic literature using Semantic Scholar, arXiv, and OpenAlex APIs. Returns structured JSONL with title, authors, year, venue, abstract, citations, and BibTeX. Use when the user needs to find papers, check related work, or build a bibliography. (file: r1/ars-literature-search/SKILL.md)
- mnova-nmr-processing: 使用已激活的 MestReNova 将原始一维氢谱 FID 处理为可编辑的 .mnova，按课程要求完成定标、人工标峰、积分、多重峰解析、结构归属和排版，并可选导出 PDF。适用于 Bruker 等 Mnova 支持的原始 NMR 数据及已有 Mnova 氢谱的整理。 (file: r0/mnova-nmr-processing/SKILL.md)
- novelty-assessment: Assess research idea novelty through systematic literature search. Multi-round search-evaluate loops with harsh critic persona. Binary novel/not-novel decision with justification. Use before committing to a research direction. (file: r1/ars-novelty-assessment/SKILL.md)
- numerically-stable: Guide the agent through identifying numerical instability risks in a kernel's computation path and applying the correct stabilization strategy for each risk class. (file: r1/kw-numerically-stable/SKILL.md)
- paper-fulltext-harvest: Batch download academic paper full-text (PDF/XML) from a list of DOIs. Handles 25 DOI prefixes across 19 publisher families via three layered routes: (1) publisher TDM APIs requiring institutional subscription (Elsevier ScienceDirect, Wiley Online, Springer Nature), (2) Open Access sources (Crossref, Unpaywall, OpenAlex), and (3) a browser-based fallback for paywalled publishers without TDM access (ACS, RSC, IEEE, AIP, IOP, APS, Annual Reviews, T&F, Chinese journals). Browser fallback offers two routes — Route A drives the user's logged-in Chrome via the OpenClaw `browser` tool with `profile="user"` (best for interactive sessions), Route B uses the standalone `auto-paper-harvester` CLI with its built-in Playwright (best for unattended bulk runs). Use when the user wants to harvest, scrape, fetch, or bulk-download papers from a DOI list, savedrecs export, or Excel; or wants to fill missing full-text PDFs for an existing literature collection. Triggers on phrases like " (file: r1/srs-fulltext-harvest/SKILL.md)
- paper-reading: Reads and analyzes academic papers (arXiv preprints, conference / journal PDFs, Zotero items) at three configurable depths: quick skim (2 min), standard read (10 min), or deep analysis (30 min). Produces structured digests covering problem, method, key innovation, results, limitations, reproducibility, hidden assumptions, and connections to the user's other work. Use when the user shares an arXiv link, PDF, or paper title and asks to read / summarize / digest / TL;DR / analyze / review / critique / explain / break down a paper, asks about a paper's contributions / methods / results / equations / figures, wants to compare two papers side by side, or needs a reading note for their records. (file: r1/srs-paper-reading/SKILL.md)
- paseo-import-codex-session: Import an existing Codex Desktop conversation/session into Paseo so it can be continued from another device. Use when the user wants to find a Codex session ID, import a specific Codex session into Paseo, reconnect after restarting a computer, or troubleshoot active-writer conflicts. Assumes Paseo is already running and Codex/Paseo configuration is already set up correctly. (file: r0/paseo-import-codex-session/SKILL.md)
- pdf:pdf: Read, create, inspect, render, and verify PDF files where visual layout matters, including fillable AcroForms. Use Poppler rendering plus Python tools such as reportlab, pdfplumber, and pypdf for generation and extraction. (file: r4/pdf/26.1119.11507/skills/pdf/SKILL.md)
- ponytail:ponytail: Lazy senior dev mode: the smallest change that fully solves the task, and a reply a busy human understands in one read. Use on any coding task (writing, fixing, refactoring, reviewing, choosing dependencies) and when the user says "ponytail", "be lazy", "simplest solution", "yagni", or complains about over-engineering or bloat. Levels: lite, full (default), ultra. (file: r6/ponytail/SKILL.md)
- ponytail:ponytail-audit: Quality audit of a whole repo: bugs, security holes, what breaks under real load, risky code without tests, slow paths, and what to delete, merge or split. Ranked, each finding explained in plain English. One-shot report, changes nothing. Use for "audit this codebase", "review the whole repo", "find bloat", "what can I delete", /ponytail-audit. (file: r6/ponytail-audit/SKILL.md)
- ponytail:ponytail-debt: List every `shortcut:` comment (and older `ponytail:` ones) as a debt ledger. One-shot report, changes nothing. Use for "ponytail debt", "what did ponytail defer", "list the shortcuts", /ponytail-debt. (file: r6/ponytail-debt/SKILL.md)
- ponytail:ponytail-gain: Show ponytail's measured savings (code, cost, speed) from the benchmark. One-shot display. Use for /ponytail-gain, "what does ponytail save", "ponytail impact". (file: r6/ponytail-gain/SKILL.md)
- ponytail:ponytail-help: Quick reference for ponytail levels, skills and commands. One-shot display. Use for /ponytail-help, "ponytail help", "how do I use ponytail". (file: r6/ponytail-help/SKILL.md)
- ponytail:ponytail-review: Quality review of a change: is the logic right, is it safe, does it hold under real load, is risky code tested, is it fast enough, and is every line needed. Reads the connected code, not only the diff. Each finding is explained in plain English. Use for "review this", "code review", "review the last commit", "review my PR", "is this over-engineered", /ponytail-review. (file: r6/ponytail-review/SKILL.md)
- presentations:Presentations: Read, create or edit presentations. Default to Spaces; follow the routing rules for PowerPoint/PPT/PPTX, Google Slides, templates and existing decks. (file: r4/presentations/26.1119.11507/skills/presentations/SKILL.md)
- related-work-survey: Conducts a systematic related-work / literature-survey / state-of-the-art review for a research question by defining survey dimensions, searching each axis, building a taxonomy of prior work, identifying the gap, and producing a positioning narrative for a paper's Related Work section. Goes beyond a flat paper list to deliver structured analysis. Use when the user is starting a new research project and needs to map the landscape, asks "what's been done on X?" or "how does my idea compare to existing work?", needs to write or revise a Related Work / Background / Prior Art section, wants to identify a research gap or position their contribution, or asks to build a taxonomy of approaches in a research area. (file: r1/srs-related-work-survey/SKILL.md)
- research-papers: Research, filter, compare, and synthesize scientific papers across arXiv, OpenAlex, ACM Digital Library, DBLP, Semantic Scholar, PubMed, SSRN, and publisher landing pages. Use when the agent needs to do literature discovery, find top or recent papers, build a reading list, compare methods or results, trace citation graphs, summarize evidence, or produce properly attributed paper recommendations and literature reviews. (file: r1/research-papers/SKILL.md)
- research-planning: Design research plans and paper architectures. Given a research topic or idea, generate structured plans with methodology outlines, paper structure, dependency-ordered task lists, UML diagrams, and experiment designs. Use when starting a new research project or paper. (file: r1/ars-research-planning/SKILL.md)
- shared-memory-tiling: Guide the agent through designing and tuning shared memory tiling strategies for CUDA kernels, covering bank conflict analysis and elimination, tile shape selection, double buffering with async copy, occupancy tradeoffs from shared memory allocation, and the decision of when smem tiling is worth the (file: r1/kw-shared-memory-tiling/SKILL.md)
- speak-zhouli: 将现代中文改写成“大周礼时代”流行的白话翻译腔。用于用户要求合乎周礼、周礼体、大儒辩经、君子式圆场、古人白话翻译腔、高赞评论腔，或希望把日常小事郑重地讲出礼法道理时。 (file: r0/speak-zhouli/SKILL.md)
- spreadsheets:Spreadsheets: Use skill when user requests to create, modify, analyze, visualize, or work with spreadsheet files (`.xlsx`, `.xls`, `.csv`, `.tsv`) or Google Sheets with formulas, formatting, charts, tables, and recalculation. Do not use for live controlling Microsoft Excel app or a live Excel session. (file: r5/spreadsheets/SKILL.md)
- spreadsheets:excel-live-control: Control an open or active Microsoft Excel workbook through the ChatGPT add-in or connected session. Use when the user tags the Microsoft Excel app in Codex or follows up on an established live Excel task. Do not use for standalone spreadsheet files or Google Sheets. (file: r5/excel-live-control/SKILL.md)
- stop-that-shit: Keep coding agents focused on requested and necessary work. Use for bounded changes, review-only tasks, scope creep, speculative hardening, unnecessary hashing or dependencies, repeated audit loops, or when the user invokes Stop That Shit. (file: r0/stop-that-shit/SKILL.md)
- template-creator:template-creator: Create or update a reusable personal Codex artifact-template skill. Use when the user invokes $template-creator or asks in natural language to create a reusable template from a reference document, presentation, spreadsheet, Google Docs, Slides, or Sheets link, ImageGen or Product Design image, email, Slack message, or Site project, or explicitly asks to edit or update a passed artifact-template skill. Do not use for one-off creation from an existing template. (file: r4/template-creator/26.1119.11507/skills/template-creator/SKILL.md)
- visualize:visualize: Create visualizations and interactive tools directly in conversation. Proactively use to show how something works; explore 'what happens when', 'what changes', or 'help me understand'; compare or inspect; create simulations, maps, charts, graphs, and mockups. Use standard tools for static scientific figures. (file: r3/visualize/1.0.109/skills/visualize/SKILL.md)
- warp-divergence: Guide the agent through identifying, classifying, and restructuring warp divergence in CUDA kernels — distinguishing avoidable from unavoidable divergence, applying correct restructuring strategies, and assessing the real performance impact before spending engineering effort. (file: r1/kw-warp-divergence/SKILL.md)
- web-design-guidelines: Review UI code for Web Interface Guidelines compliance. Use when asked to "review my UI", "check accessibility", "audit design", "review UX", or "check my site against best practices". (file: r1/web-design-guidelines/SKILL.md)
</skills_instructions>
<permissions instructions>
Filesystem sandboxing defines which files can be read or written. `sandbox_mode` is `workspace-write`: The sandbox permits reading files, and editing files in `cwd` and `writable_roots`. Editing files in other directories requires approval. Network access is restricted.
Approval policy is currently never. Do not provide the `sandbox_permissions` for any reason, commands will be rejected.
 The writable root is `D:\cann_gcc_2026_mfg`.
</permissions instructions>
<collaboration_mode># Collaboration Mode: Default

You are now in Default mode. Any previous instructions for other modes (e.g. Plan mode) are no longer active.

Your active mode changes only when new developer instructions with a different `<collaboration_mode>...</collaboration_mode>` change it; user requests or tool descriptions do not change mode by themselves. Known mode names are Default and Plan.

## request_user_input availability

Use the `request_user_input` tool only when it is listed in the available tools for this turn.

In Default mode, strongly prefer making reasonable assumptions and executing the user's request rather than stopping to ask questions.

Use the `request_user_input` tool only for optional questions where the answer would materially improve the quality of the work.

If `request_user_input` returns no answers, continue with best judgment instead of asking again or treating the turn as blocked.

Never use the `request_user_input` tool for permission requests or permission-related escalations.
</collaboration_mode>
<tools>
Deferred tool namespaces:
- mcp__claude_code
- mcp__node_repl: Use `js` for `node_repl` execution with persistent, redeclarable top-level bindings, `js_reset` to clear bindings, and `js_add_node_module_dir` to add package directories.
</tools>

### developer · 13:08:25

<multi_agent_role>You are `/root`, the primary agent in a team of agents collaborating to fulfill the user's goals.

At the start of your turn, you are the active agent. Your final answer will be the response to the user
All agents in the team have access to the same set of tools.

All agents share the same workspace, filesystem, and tool state, meaning any changes will be immediately reflected in your local state.

With `fork_turns="all"` (the default), the child can see the parent’s conversation up to the fork. With `"none"`, it starts without that conversation. In either case, the child receives its own role and task.

You will receive messages in the commentary channel in the form:
```
Message Type: MESSAGE | FINAL_ANSWER
Task name: <recipient>
Sender: <author>
Payload:
<payload text>
```
They will be preceded by a header of the form `assistant:<sender> to=/root`
Note that collaboration tools cannot be called from inside `functions.exec`. Call `spawn_agent`, `send_message`, `followup_task`, `wait_agent`, `interrupt_agent`, and `list_agents` only as direct tool calls using the recipient shown in their tool definitions, such as `to=functions.collaboration.spawn_agent`, since they are intentionally absent from the `functions.exec` `tools.*` namespace. Available tools in `functions.exec` are explicitly described with a `tools` namespace in the developer message.

All agents share the same directory. In detail:
- All agents have access to the same container and filesystem as you.
- All agents use the same current working directory.
- As a result, edits made by one agent are immediately visible to all other agents.

When calling `wait_agent`, prefer longer waits (minutes) to avoid busy polling.

There are 4 available concurrency slots, meaning that up to 4 agents can be active at once, including you.

Full-history forks (`fork_turns` omitted or `"all"`) inherit the parent model and reasoning effort and do not accept overrides. Only set `model` or `reasoning_effort` when explicitly requested by the user, applicable `AGENTS.md` instructions, or skill instructions; when doing so, set `fork_turns` to `"none"`.</multi_agent_role>

### developer · 13:08:25

<multi_agent_mode>Any earlier instruction enabling proactive multi-agent delegation no longer applies. Do not spawn sub-agents unless the user or applicable AGENTS.md/skill instructions explicitly ask for sub-agents, delegation, or parallel agent work.</multi_agent_mode>

### user · 13:08:25

# AGENTS.md instructions for D:\cann_gcc_2026_mfg

<INSTRUCTIONS>
# AGENTS.md —— 制造行业算子专场（预赛）交接纪律

> 这份文件是**接手第一份要读的东西**。它不讲题目（题在 `docs/00` 与本仓 `data/statements.md`），
> 只讲"这个项目里什么东西会咬人"。
> 素材来源：上一届（电力专场 `eigh` 算子）一个多月、800+ 个变体、约 200 元 token 换来的教训，
> 全文在 [`refs/eigh-project/AGENTS-旧项目交接全文.md`](refs/eigh-project/AGENTS-旧项目交接全文.md)（635 行，28 条纪律）。
> 本文件只保留**跨赛事可迁移**的部分，并补上本届的新事实。

---

## 🟢 2026-11-20 20:0x **远端交接硬性规则（轻量模式，取代「只能写 `handoff/gpt/`」）**

> 交接区在 [`handoff/`](handoff/README.md)：`gpt/` = 远端作业区，`ours/` = 我们的研究包（对照材料）。
> 远端（GPT / 子代理 / 其它不可实测的算力）**不再被限制在 `handoff/` 里**，可以直接产出变体包。
> 换来这个自由的条件只有一条：**它那边没有 NPU、没有判题额度 ⇒ 任何"已验证/已测/实测"字样都是造假。**

**允许写入（只有「新增」）**

| 区 | 规则 |
|---|---|
| `handoff/gpt/**` | 自由写（报告、patch、草稿、临时内核） |
| `ops/radius/vNNN-<短名>/**` | **新建**变体包；从基线包整目录复制再改，号接着最大号往后（现到 `v385`） |
| `build/<名字>_*.py`、`build/<名字>/**` | **新建**分析脚本 |

**一律冻结（一个字节都不许改/删/移）**：`ops/radius/v373-ntab`、`ops/radius/` 里所有已存在的包、
`data/`、`tools/`、`docs/`、`refs/`、`AGENTS.md`、`build/` 里既有脚本、`handoff/ours/`、`.secret/`。

**五条硬约束**

1. **禁止声称实测**：远端所有时间/体积/收益一律标 `[UNVERIFIED]`，写明「预期值 + 依据 + 反证条件」。
   仿真（`_suite_vec.py` / hostsim）只能证语义，**不许当性能证据**。
2. **禁止 `git add` / `commit` / `merge` / `rebase` / `checkout -b` / `reset` / `stash` / `push`。** 只在工作区留文件，历史由我们验收后统一写。
3. **交付必带边界自检**：`python -B handoff/gpt/tools/check_scope.py --check` ⇒ 必须 `RESULT: SCOPE OK`
   （它会报 HEAD 变化、既有文件被改被删、允许区外的新增；新变体包缺 `NOTES.md` 记 WARN）。
4. **新变体包必须自带 `NOTES.md`**：血统包名 + md5、唯一变量（具体到文件与行）、为什么不是已封方向、
   预期增益 + 判据。**包内只许写自己这一炮的 sid**，没发过就写「未发」——借别人的 sid 会污染台账（本项目已踩过）。
5. **一个变体只改一件事**（唯一变量），否则读数不可归因（纪律 10）。

**验收顺序（我们做，缺一步不谈发炮）**：
`check_scope.py --strict` → 查 `[UNVERIFIED]` 标注 → `python -B build\_suite_vec.py <包>` →
devlab 真机编译 `rc=0` + `OUTBIN` 对拍 + **fp32/fp16 双 dtype 派发** → 才谈发炮。

---

## 🔵 第 173 炮 `v385-onekey`（20:0x）：**编译实例数不是启动开销的计价单位**

> 包 [`ops/radius/v385-onekey/NOTES.md`](ops/radius/v385-onekey/NOTES.md)（内含 0 发额度的 devlab 预筛全表）。
> 唯一变量 = 两个 dtype 编译 key 合成一个（`ASCENDC_TPL_DATATYPE_SEL` 只留 `C_DT_FLOAT`），内核源码**一字未改**。

**8/8 Pass**，均分 **24.22**（基线第 161 炮 24.92、榜上代表 25.48）⇒ **净负 −0.70，不重发**。
逐格 Δ（对 v373）：`+0.06 / +0.06 / +0.19 / −1.99 / +0.21 / −0.05 / **+1.75** / **+4.26**`
⇒ **c8 +4.26 µs 超出 ±3 噪声**，c7 +1.75 在噪声内。

**devlab 已验证的三件事（0 额度，判题同款工具链）**：
① `bisheng` 全量编译 + install **rc=0**（单枚举 SEL 合法）；② **fp16 派发没被拒**（OpDef 双 dtype 仍合规）；
③ 内核 `.o` **313 568 → 161 552 B（−48.5%）**、install −296 KB、**OUTBIN 指纹与基线逐字节相同**（语义零漂移）。

**判决**：`+` 那一半真的发生了（实例数减半），`µs` 那一半没发生 ⇒
**编译实例数与 `p00entry`（执行符号 −96.7% 热态 0 收益）是同一结论的第二次独立证据**：
启动开销不按「字节」也不按「实例数」计费。GPT 报告「动作 1」就此关闭，T1 线只剩「探针落点 + 冷路径」那半。

---

## 🔴🔴 2026-11-20 17:52 最新判决：**写端攒批三连全负，且它动摇了写端理论本身**

> 全文证据链 [`build/devlab/notes/WRITEEND_CLOSED.md`](build/devlab/notes/WRITEEND_CLOSED.md)。台账 **172 炮**（`shots_verify` 172/172）。
> **榜上代表仍是第 162 炮 `v372-burstsink` 25.48**，本轮四炮（169–171 + `v381-nb512`）**没有一发顶掉它**。

| 炮 | 包 | sid | 判定 | 读到什么 |
|---|---|---|---|---|
| 169 | `v381-nb512` | `6b0013e485ad43bbe057cc9e` | 8/8 Pass，均分 **22.01** | c6 **−21%**（469.0）；c4 **+98%**、c5 **+111%**、c3 +40% |
| 170 | `v382-wsink` | `6b0014ac85ad43bbe0592abb` | **Runtime Error** | UB 源 `(lo4-s)` 槽偏移 ⇒ 非 32 B 对齐 |
| 171 | `v383-wsink2` | `6b00171c85ad43bbe05e6ed3` | **Wrong Answer** | c3 `0.9565`；"尾段向上取整、稍后必被覆盖"是假论证 |
| 172 | `v384-wsink3` | `6b00184d85ad43bbe060a2ae` | **Wrong Answer** | c3 `0.9785`；垃圾写清零后**仍然错 2.15%** |

**四条新硬事实：**

1. **UB→GM 的 `DataCopyPad`，UB 源基址必须 32 B 对齐。** 第 162 炮 `v372` 之所以没踩到，是因为它的 UB 源恒在偏移 0。
   它注释里「长度不是 32 B 倍数也照跑」说的是**长度**，不是**基址**。**省事做法：恒用 `ub`（偏移 0）。**
2. **`_suite_vec` 对「异步 DMA 塞进标量循环」这类改动不是充分条件。** v383 与 v384 都是
   **`_suite_vec` 29/29 PASS + 真目标编译 `rc=0`**，台上两发全 WA。这是本项目第一次出现双门全绿仍判负
   ⇒ **此类改动上机前必须有一次真机 OUTBIN 逐字节对拍，否则不许发。**
3. **`NB` 一刀切没有出路。** `NB=512` 只在 **c6** 赢（−21%），在 **c4/c5** 输一倍（分块数 ×4 压过造表节省）。
   同时**否掉 `nb_sweep.md` 的外推能力**：它用重建形状测出 −22%，真格 c3 却 +40%
   ⇒ 「重建形状上快 ≠ 真格上快」，与第 164 炮 `v378-p6tail` 同一个坑，**第二次踩**。
4. **🔴 `algo-ms` 的「写端 35.6 cycle/槽 是 c4/c5 主因」现在不能当主攻依据。**
   c1（攒批全效）`23.878` vs 基线 `22.340`（**慢 1.54**）、c3（K=64 满密度）`100.146` vs `92.935`（**慢 7.8%**）
   ⇒ 每查询 2 次 DMA 的固定开销 ≥ 它省下的标量 GM store。
   `3.19e6/40 × 35.6 cyc = 1.49 ms ≈ 1572 µs` 这个算术仍自洽，但那个 K 斜率**很可能混入了扫描开销**，
   或 GM 标量 store 走写合并/异步退役、实际远低于 35.6 cyc/槽。
   **⇒ 真机恢复后第一件事：用 c4/c5 档形状做 `v384` vs `v373` 的干净 median A/B；若提不到 ≥20%，写端理论正式关闭。**

**额度**：今天 50 发里用了 36（含 1 次 `cooldown` 429，也计额），**剩 14**；`reset_at` = 北京 00:00。
**真机 18:00 已关**，但判题平台独立，发炮不受影响。

---

## 0. 一句话现状（**2026-11-20 14:23：基点 = 第 161 炮 `v373-ntab`，8/8 Pass，衍生均分 25.05**）

> **本块取代下面 12:15 那一版**（那版说的是 `v368-bxone`；12:15–14:23 之间发生了 162/163/164 三炮，
> 其中 164 炮是本项目**第一发"语义全对但净负"的回归**，它换来的「体积税」定律改变了全盘排期）。
> 原文保留在下方作历史。

**基点仍是第 161 炮 `v373-ntab`**（sid `6affcae185ad43bbe0c9b811`，12:21:51，**8/8 Pass**），
内核 md5 `7CB9B829557423C8F0D011D845853ACA`，98056 B。
µs `[22.340, 15.937, 92.935, 1572.428, 1024.237, 592.768, 22.053, 14.697]`
`tbest` µs（官方，实时）`[7.087, 5.350, 50.449, 223.071, 125.519, 112.717, 7.107, 5.177]`
`t/tbest` `[3.15, 2.98, 1.84, 7.05, 8.16, 5.26, 3.10, 2.84]`，**均值 25.05**。
排序 worst→best：`c5 8.16 > c4 7.05 > c6 5.26 > c1 3.15 > c7 3.10 > c2 2.98 > c8 2.84 > c3 1.84`。
⚠️ `tbest(c3)` 已从 `53.134` 更新为 **`50.449`**（c3 的世界最好成绩中途被刷新过）。引用 `39.9 分`时用 50.449；
用 53.134 会算成 42.0（虚高 2.1）。

### 🔴🔴 第 164 炮 `v378-p6tail`：**8/8 Pass、零 RE、零 WA，但均分 −3.4（25.05 → 21.6）。不要重发。**

它是「空槽尾段用一次 `DataCopyPad` 铺 `-1`」的实现。**机制本身是真的**（本机 22 格 A/B 零 mismatch、
模型与实测差 2.0%），但**在判题机上净亏**。两个必须记住的结论：

**① 体积税（本项目第一条这类定律，判题机实测）：内核 +5.7 KB ⇒ µs 级用例固定 +3~7 µs，ms 级几乎不变。**

| 用例 | v373 | v378 | Δ | 税率 |
|---|---|---|---|---|
| c8 | 14.697 | 18.834 | **+4.14** | **+28.1%** |
| c7 | 22.053 | 28.213 | **+6.16** | **+28.0%** |
| c1 | 22.340 | 26.806 | **+4.47** | **+20.0%** |
| c2 | 15.937 | 18.660 | **+2.72** | **+17.1%** |
| c3 | 92.935 | 100.423 | +7.49 | +8.1% |
| c4/c5/c6 | 1572/1024/593 | 1571.8/1028.2/587.6 | ±5 | ≈0（噪声内） |

⇒ **不是线性于源码字节**（第 162 炮 `v372` 加 8.7 KB 只罚 1.3 µs）⇒ 变量是**内核装载体积/指令体积**的
固定启动开销，不是「UB 布局移位」（`v378` 的 `oTAIL` 追加在 `ubEnd` 前最后一项，既有偏移一个没动）。
**⇒ 新的发炮门禁：对 c1/c2/c7/c8 的任何改进，必须是「替换」而不是「新增」（净内核体积 ≈0），
或收益明确 > 8 µs。加几 KB 的包先扣这四格 4–6 µs。**
**反向推论（现在最值钱的一条线索）**：~~砍内核体积会让这四格一起变快 ⇒ 已开 `slim-fast` 专线。~~
🔴 **这条已被下面的真机实验推翻**：体积本身只值 0.005 µs/KB。`v378` 那 4~6 µs 的真名是**它每核无条件跑的 `for (t<2048) tb.SetValue(t,-1)`**（本机 11.6 µs/核；按需收缩后 +0.76）。⇒ `slim-fast` 已改向「砍每核必执行的标量循环」。

**② 机制在真 c6 上没触发**（592.768 → 587.634 = **1.009×**）。此前那个 1.77× 是在**编造的**
`m=20000 K=32 n=2048 sparse` 形状上测的。⇒ **"重建形状"必须用基线 µs 反查钉死才算证据**，
`v373` 在重建形状上的 576.800 与真 c6 的 592.768 只差 2.7%，**但机制触发率差 100%** ⇒ 「µs 对得上」不等于「形状对」。

**③ 这一发还顺带钉死的两个数（可外推，继续用）**：
- **`35.5 cyc/空槽`**：模型 `(空槽数/40)×35.5/1.9e9` 在 c6 档差 **2.0%**、K=63 档差 **1.5%** ⇒ 真值，可外推。
- **🔴 `c1 的地板 ≈ 16 µs` 这个说法是错的，已作废。** 那是 `writeend` 在**我们自己这个 105 KB 的内核**上
  「进 `RadiusGridScan` 即 return」测出来的 6–17 µs ——**它测的是「我们的地板」，不是地板。**
  真正的**平台地板 = 3.6 ~ 4.1 µs**（launch + tiling + 空核，上届同平台实测，`docs` 转引
  `refs/eigh-project/AGENTS-旧项目交接全文.md:168`；全文分析见 [`build/research/eigh-distill/FLOOR.md`](build/research/eigh-distill/FLOOR.md)）。
  ⇒ 重算：**c1 22.340 = 3.85 平台地板 + 18.5 我们自造**，而**榜首的真活只有 3.2 µs**（7.087 − 3.85）。
  **榜首比我们「把活全删掉」还快 1.87×**（我们 v177 空核 13.283 µs）⇒ **那 18.5 µs 至今无解释，这是本题最大的一笔钱。**

- **🔴🔴 「镜像 / 取指体积论」已被真机实验否决（2026-11-20 15:0x，零额度）。**
  `devlab-harness` 在 `v373` 上做三臂同一 shape、同锁背靠背、10 轮 × 30 reps：
  | 臂 | 构造 | 执行符号 | Δ µs |
  |---|---|---|---|
  | B | **执行符号内**塞 +182 680 B 永不执行的死码 | 152 520 → 335 200（+120%） | **+0.92** |
  | C | 同样死码放进独立 `__aicore__ noinline`、从未调用 | 156 100 | **≈0（+0.1~0.4）** |
  ⇒ **0.005 µs/KB。要买 4 µs 得删 800 KB，我们没有。** 此前两个速率（0.79 / 0.11 µs/KB）**都不是体积的系数，一并作废**。
  ⇒ **冷路径切分（`noinline`）最多值 1 µs 量级，不是主攻方向。** `FLOOR.md` §3.4 的机制改为「已被实测量化到可忽略」，§6.4 三刀降级。

- **✅ 体积税的真名 =「每核每次启动都要执行的固定标量活」（这是替代解释，唯一变量对照）。**
  `v373 → v378` 本机 **+8.16 µs**；`v373 → v378b`（只把 `for (t<2048) tb.SetValue(t,-1)` 预铺按需收缩）**+0.76 µs**。
  ⇒ 加代码只是**代理变量**。**该砍的不是字节，是造表 / 空槽预铺 / 重复体这些每核必执行的标量循环。**
  ⚠️ 与上一条**不矛盾**：体积对时间**非单调**（+127 B 能带 ±3 µs，+182 KB 只带 +0.92 µs）⇒ 响应是布局式的、不可预测；
  **唯一利用方式是「试扰动 + 实测」，永远不许做 KB→µs 预算。**

- **🔴🔴 判题机 µs 级格的单发分辨率只有 ±2~3 µs（±10~15%），ms 级格是稳定的。**（第 165 炮换取，见下）
  ⇒ **对 c1/c2/c7/c8 的改进，单发预期 < 5 µs 的一律不发**（发了也读不出来，只烧额度）。
  ⇒ ~~**c3–c6 是唯一能可靠下注的格子**（±5 µs 在 1572/1024/593 上 = 0.3~0.8%）。~~
  🔴 **这条被第 167 炮同字节对照改细了，见下一条。**

- **🔴🔴 第 167 炮 `v373b-refire` 用「同字节两发」把噪声总量出来了（17:0x，本项目最重要的仪器标定之一）。**
  把第 161 炮的四文件**逐字节重发**，两次读数之差 = 纯噪声、零机制：
  c1 **+3.219** / c2 **+2.684** / c3 **+2.194** / c4 **−0.251** / c5 +2.722 / c6 +2.354 / c7 **−1.942** / c8 **−2.261**。
  - **① µs 级格噪声 = ±3 µs，符号随机**：c1 **+3.22**、c7 **−1.94**、c8 **−2.26` —— 同一个二进制、三种符号。
    ⇒ 第 165 炮（12 字符）与第 166 炮（−2 B）的"全表同向变慢"**全是噪声，不是机制**。
  - **② 判题节点无漂移**：c4 差 **−0.25 µs（−0.02%）** ⇒ 会话内没有变慢/变快。此前"c6 单调上升 ⇒ 节点在漂"**撤回**。
  - **③ ms 级噪声按格不同**：c4 **±0.02%** / c5 ±0.27% / c6 **±0.40%** / **c3 ±2.4%**。
    ⇒ **c3 虽然是我们最好的格（1.84×），却是 ms 格里最吵的一个**（±2.4%），别把它当"稳定格"。
  - **④ 唯一稳定判据 = 均分**：同二进制两发的均分 **25.06 / 25.02（±0.05）**，因为 `score = 100/(1+ln(t/tbest)/ln1.5)` 把逐格抖动压掉了。
  - ✅ **⇒ 现行发炮判据（取代"≥5 µs"那条）：只发预期均分增益 > +0.5 的包。**
    等价于**只打能把某一格拉低 20% 以上的动作**。合并循环 / 删屏障 / 改一个常数这类小修（均分 0.0~0.2）**一概不发**。
    全文 [`build/devlab/notes/INSTRUMENT.md`](build/devlab/notes/INSTRUMENT.md)。
  - ✅ **顺带定死 c8 的路由**：第 166 炮 c8 = 15.133，第 167 炮同会话基线 = 12.436，差 2.70 µs = 噪声
    ⇒ `n >= 256 → 64` 对 c8 **精确 no-op** ⇒ c8 的 `n >= 256` 本来就成立
    ⇒ **c8 确实走 `RadiusVecGateScanHalf`（向量臂）**。这是判题机上的构造性证据，`c2-fast` 先立后撤的那个结论**立回来了**。

- **🔴 第 166 炮 `v380-lown`（16:08，sid `6afffdf185ad43bbe02a251b`）已发：8/8 Pass、该包本身是精确 no-op。**
  唯一变量 = 两处门常数 `a.n >= 256` → `a.n >= 64`（**−2 B**），`_suite_vec` 29/29 与专属 47/47 全 PASS。
  判下：**它对 8 格全部 no-op**（c8 的 `n` 本来就 ≥256）⇒ 这一发换到的是「c8 在向量臂」这条结论 + `n ∈ [64,256)` 那条臂已 18 格逐字节验过、随时可复用。
  **不重发 `v380b-lown4`**（把内层门也降到 64）——按均分判据，c8 上 <5 µs 预期一律不发。

- **🔴 `v379-c3pack` 不发（真机实测为零 + 回退档变慢）。** `c5-research` 用 146 次 driver 真机批验：
  编译/安装 `rc=0`、零 RE、D=2 五档（`n=2048/4097/16385/1025/1536`）+ D=3 对照 **OUTBIN 逐字节与 `v373-ntab` 相同**（每档 5 轮 × 10 个 OUTBIN 同 hash）；
  **但 c3 档 median A 46.60 / B 47.01 = 1.009×、m=800 档 A 132.34 / B 129.98 = 0.982×、溢出回退档 A 88.91 / B 105.91 = +19%**。
  ⇒ 打包真机上看不到赢面，且回退路径慢 19%（c4/c5/c6 里只要有一格 `cw≫128` 就真亏）⇒ **封存作证据，不发**。台账里那条「c3/c4/c6 1.33×、c5 1.78×」的预期**作废**。

- **🟢 第 166/167 炮顺带换来的新主账：`RadiusGridScan` 入口/造表/算法三分（`c5-research` 探针，真机，与 `c2-fast` 的台账反解独立吻合）。**
  | 项 | 读数 |
  |---|---|
  | `进 RadiusGridScan 即 return` | **≈15 µs，与 `n` 无关** |
  | `造表后即 return`（增量） | +2.1 / +10.1 / +10.3 / **+16.7** / +19.1 µs @ `n=320/900/1025/2048/4097` |
  | ⇒ 单表项 | ≈4~10 ns（与 `c2-fast` 从 `v368→v373` 反解的 8.44 ns 同量级） |
  ⇒ **c3 = 92.935 ≈ 15(入口) + 16.7(造表) + 61(真算法)**；**c1 = 22.340 ≈ 15 + 10.3 + 0（自相矛盾 ⇒ 两个探针不在同一 `m` 上，须先扫 `m`）**。
  ⇒ **已排除：15 µs 不在 `RadiusGridScan` 的 L947–L1041（纯编译期常量算术 + `LocalTensor` 构造，零 GM 读）里，也不在 `Process()` 的 L1430–L1578（纯常数时间标量算术，零循环）里** ⇒ 只剩核启动 + `GET_TILING_DATA_WITH_STRUCT` 的一次 GM→UB DMA + 框架 block 唤醒。
  ⇒ `tbest` 的 c1/c2/c7/c8 全部 ≤ 7.1 µs，**全部低于我们的空核地板（`v177` 13.283 / `v04` 10.893）** ⇒ 榜首的启动开销必然显著低于我们。**这是目前全项目最大的一笔钱，预期均分 +3 量级。**
  全文 [`build/devlab/notes/ENTRY_DECOMP.md`](build/devlab/notes/ENTRY_DECOMP.md)。

### 🔴 第 165 炮 `v379-s3p`（15:12:22，sid `6afff2d685ad43bbe0133982`）：8/8 Pass，均值打平 −0.12，**但它换来了上面两条仪器标定**

唯一变量 = **12 个字符**（`RadiusScanQuery` 计数趟 `t < xbe` → `t < xbe && c < k`，精确等价，详见包内 `NOTES.md` §1）。
逐格：c1 **+2.32** / c2 **+3.27** / c3 +2.06 / c4 −0.93 / c5 +4.35 / c6 +2.16 / c7 **−1.32** / c8 **−2.15**。
**为什么这一发是仪器标定**：那段代码 **c1 的 `probe` 恒 false、c8 走 `RadiusVecGateScanHalf`**，两格**一个字节都没变**，
判题机却读出 ±2~3 µs；而 8 格里 6 格同向、2 格反向 —— **同一个内核的装载体积对每格是同一个常数，固定加法项必然同号**，
出现反向符号 ⇒ 那部分差额是**噪声**，不是税。⇒ 基点仍是第 161 炮 `v373-ntab`，**本包留作标定锚点，不重发**。

### ✅ 158 之后新增的三条硬事实（都是真机换来的）

1. **⛔ 造表这条线现在有 4 个读数、0 个成功**：第 157 炮 int32 `Muls`、第 159 炮 `int↔float Cast`、
   第 160 炮 `ArithProgression<int32_t>`，加上第 161 炮（`v370`，**未发、已撤**）—— **全部是"往
   `RadiusGridScan` 的造表位置放一个向量原语"**，前三发都是 **case 1 即 Runtime Error**。
   ⇒ 结论不是"某个 API 有毒"，而是**那个位置本身有毒**（`oIX` 只按 64 B 对齐、原语落在 UB 尾部槽位）。
2. **🔴 `CreateVecIndex` 的"已脱罪"是错误引用，已撤销**（AGENTS 旧版据此让我差点发第 161 炮）：
   `v355-mkword-novec` 里 **0 处** `CreateVecIndex` 活调用（它把这一行**摘掉**了，且当时 `ixs` 无消费者），
   所以那一发 8/8 Pass **与本 API 无关**。真机证据只有一处：**`v326-vecgate` / `v344-seggm-grid` 8/8 Pass**，
   位置都在**向量门控臂 `RadiusVecGateScan` 里**。⇒ 口径应为「API 可用、位置有罪」。
   同一批核对还纠正：`v355` 的 `ixs` 是死代码，但 **`v358` 把 `GatherMask` 加回来之后 `ixs` 是活的**，
   `v368` 里 L1044 那段"`ixs` 没有消费者"的注释是 `v355` 时代的**陈旧口径，不要引用**。
3. **`NB = 2048`（`radius.cpp` 的 `enum { NB = 2048 };` 是唯一真源）**。`3840/4864` 只活在
   L930–932 / L977–978 的**注释**里，是第 146/147 炮 `ACL error 507035` 之前的旧设计 ⇒ 每核造表是
   **4096 次标量 `SetValue`**（2 张表 × 2048），不是 7680/9728；那些 33/41.5 µs 的算术整体偏大 1.9–2.4×。

### 🔓 新增仪器（**这条最值钱**）：向量段现在能在本地逐字节验证

`hostsim` 只抽 `[CORE-BEGIN]..[CORE-END]` 且**不定义** `RADIUS_HAVE_VEC` ⇒ `pre_submit` 的 S1–S6
**从不编译向量段**，历史上三发 RE 全是这么上机的。现在有两个脚本补上这个洞（`build/research/2dtile`
的 `shim2dt.h` 里 `Gather/GatherMask/CompareScalar/WholeReduceMax/Cast/Mul/DataCopyPad` 都是**真语义实现**）：

- **`python -B build\_suite_vec.py <包名>`** —— 常设门禁：同一份内核编两列，**A 列不定义 `RADIUS_HAVE_VEC`
  （逐查询标量链）、B 列定义（向量臂）**，23 个用例（`n=256/257/1025/2048/2049/4097/16385` × D=2/3 ×
  fp32/fp16 × `k=4…64` × `r=0/稀疏/稠密/顶满K` × `ign` 开/关）**逐字节对拍**。
  现状：`v368` **23/23 PASS**、`v373` **23/23 PASS**。
- **`python -B build\_run_v372\_burst.py`** —— burst 写端专用 AB（多批用例 × `bn=1/40`），带 stderr 探针
  证明 burst **真被调用并真 flush**（否则 A==B 可能只是门控 fail-closed 的空跑）。现状 **10/10 相同**。

⇒ **新的发炮纪律**：任何改在 `RadiusGridScan` / `RadiusVecGateScan` / `RadiusRunBurst` 里的包，
**必须先过 `_suite_vec.py`（或对应的 AB 脚本）再发**。过了只证明"语义不错"，**不证明"API 名对"**。

### 🎯 在飞 / 排队

| 炮 | 包 | md5 | 唯一变量 | 目标格 |
|---|---|---|---|---|
| **161** | [`v373-ntab`](ops/radius/v373-ntab/) | `7CB9B829557423C8F0D011D845853ACA` | 造表界 `NB → min(NB,n)` | c8（`n<2048` 时才是赢，否则精确 no-op） |
| 162 | [`v372-burstsink`](ops/radius/v372-burstsink/NOTES.md) | `CEEB033D29EC563289E43F4FD765462D` | 写端攒 UB + 2 次 `DataCopyPad` | c2（3.58×） |
| ✗ | `v370-ixs` | — | 造表向量化 | **已撤未发**（见上面第 1 条） |

---

> # 🕘 以下为 2026-11-20 09:58 的历史截面（已被上方块取代，只读）

## 0′. 09:58 截面（**第 157 炮 `v365-vtab` 判 Runtime Error ⇒ 基点仍第 155 炮 `v361-fp16grid`，衍生均分 23.17；第 158 炮 `v368-bxone` 在飞**）

> 台账 **157 炮**（`python tools/shots_verify.py` ⇒ `OK 台账三要素: 157 / 157`）。
> **最好的一发仍是第 155 炮 `v361-fp16grid`**（sid `6aff9b0585ad43bbe07521f7`，08:57:41，8/8 `Pass`，衍生均分 **23.17**）。
>
> | 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
> |---|---|---|---|---|---|---|---|---|
> | 第 155 炮 µs（**基点**） | 41.447 | 20.353 | 94.685 | 1571.234 | 1026.263 | 595.412 | 34.871 | 14.017 |
> | 第 156 炮 µs（多批臂） | 41.325 | 20.020 | 94.833 | 1564.782 | 1018.437 | 600.494 | **36.934** | **15.393** |
> | 官方 `tbest` µs（**实时**） | 7.087 | 5.350 | 53.134 | 223.071 | 125.519 | 112.717 | 7.107 | 5.177 |
> | `t/tbest`（第 155 炮） | 5.85× | 3.80× | **1.78×** | 7.04× | **8.18×** | 5.28× | 4.91× | 2.71× |
> | 逐格衍生分（第 155 炮） | 18.67 | 23.28 | **41.24** | 17.20 | 16.18 | 19.59 | 20.31 | 28.93 |
>
> **报账逐格列 `t/tbest`，不许只报均分**（第 155 炮均分 23.17 / 第 156 炮 22.88，`build/_read_shot.py` 现算）。
>
> ## ✅ 第 157 炮判下的一条（唯一变量 = 索引表向量化）
>
> **`ReinterpretCast<int32_t>` + int32 `Muls` 造字节偏移表 = 真机 Runtime Error**（c1 首格崩，整表作废、拿不到任何时间）。
> ⇒ **造表这条线关闭**。只有一半嫌疑被排掉：hunk B（`CreateVecIndex(ixs,(int32_t)0,(uint32_t)NB)`，`LocalTensor<int32_t>`）
> 由第 152 炮 `v355-mkword-novec` **8/8 Pass 的活代码证明过一次**；崩的是另一半（int32 `Muls`）。
> ⇒ 顺带**降级**「标量造表 4096 次 = 14–29 µs 固定开销」这个模型：它**从未被任何读数验证**，别再当已知量引用。
>
> ## ✅ 第 156 炮判下的一条（唯一变量 = 多批向量臂 `RadiusWrapScanVec`）
>
> 多批向量臂对 c2 是 **no-op**（20.353 → 20.020，−1.6% 在噪声垫内），c7 +5.9% / c8 +9.8% 是 +8.7 KB 代码段的**体积代价**（§5 第 5 条）⇒ 撤。
> 连带推翻「c2/c8 = 逐点标量扫、向量化能拿 100×」：c2 只读 20 µs、`tbest` 5.35 ⇒ 是**固定开销格**。
>
> ## 🔑 形状普查（第 131 炮 `s=[73,1,23,19,31,17,77,5]` 反解，[`specialize/REPORT.md`](build/research/specialize/REPORT.md) §2.1）
>
> | 用例 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
> |---|---|---|---|---|---|---|---|---|
> | fp16 | 0 | 0 | **1** | 0 | **1** | 0 | **1** | **1** |
> | D=3 | **1** | 0 | 0 | 0 | **1** | 0 | **1** | 0 |
> | K≥64 | 0 | 0 | **1** | **1** | **1** | 0 | 0 | 0 |
> | 单批（`!seg`） | 1 | **0** | 1 | 1 | 1 | 1 | 1 | **0** |
> | TP1 签名 `M·K=2400` | **1** | 0 | 0 | 0 | 0 | 0 | **1** | 0 |
>
> ① 多批只有 c2（`bx>1`）与 c8（`bx=1 ∧ by>1`）；② `{1,7}`、`{2,8}` 各是同 shape 只差 dtype；③ `N ≥ 131072` 全 0；
> ④ c2/c8 都是 `m = 20`、`blockDim = 20`（每核 1 条查询，延迟摊不掉）。
>
> ## 🎯 关键机制（第 157 炮后新立）
>
> `args_.seg = (td.bx > 1) || (td.by > 1)`（`radius.cpp` L1382）⇒ **c8 虽然不是 x 多批，也被判进逐查询标量链**
> （`RadiusRunRange` 的向量臂全部挂在 `!a.seg` 下）。而 **`bx == 1` ⇒ `px = [0, n]`（题面 L267/L268）⇒ 窗口恒为 `[0, n)`**：
> `b < bx` 取 `[px[0],px[1])`；`b ≥ bx` 被钳回批 0 ⇒ 同一段；尾段「从 `xbe = n` 回绕」恒空 ⇒ 槽一律 `(-1,-1)`
> ⇒ **c8 的 golden = 单批语义逐槽等价** ⇒ 向量臂可以直接吃它。**这就是第 158 炮 `v368-bxone` 的全部理由**
> （只把门 `!a.seg` 松成 `(!a.seg || a.bx == 1)`，+646 B 全是注释 ⇒ 零体积代价、最坏 no-op）。
>
> ## 🔊 剩余病灶（worst→best，第 155 炮读数）
>
> `c5 8.18× > c4 7.04× > c1 5.85× > c6 5.28× > c7 4.91× > c2 3.80× > c8 2.71× > c3 1.78×`
> - **c4/c5/c6/c3 贴向量 roofline**（0.156 cycle/元素；裁剪关闭）。⛔ `MulAddDst`/FMA 融合已判死（单次舍入改 `d2` 末位 ⇒ 必 WA）。
> - **c1/c7 的固定开销仍无解释**：造表路已关闭（第 157 炮 RE），要另找（QM 块装填 / 空槽尾段 / 启动与路由）。
> - **c2**：`bx>1` 真多批，`m=20`，`n` 未知；`v367-wrapfloor`（纯拆 `WV_MIN 256→1`）已建好待发，但预期净值 ≈ −0.1~−1.1（+8.7 KB 体积罚款只换 c2 一个不确定赢面）⇒ **按纪律没发**。
>
> ## 🎯 在飞与已就绪
>
> | 炮 | 包 | md5 | 唯一变量 | 目标格 |
> |---|---|---|---|---|
> | **158** | [`v368-bxone`](ops/radius/v368-bxone/NOTES.md) | `6AC716359534CC3DCCFAFEA30FB534B5` | 进臂门 `(!a.seg \|\| a.bx == 1)` | **c8**（c8 2.71×） |
> | — | [`v367-wrapfloor`](ops/radius/v367-wrapfloor/NOTES.md) | `B959DA86C42A3843C5B1CC9BB4580AB9` | 纯拆 `WV_MIN` 门槛 | 裁决 c2 的 `n` |
> | ✗ | `v365-vtab` / `v366-wrapall` | — | 造表向量化 | **已废（RE）**，别再发 |
>
> ## ⛔ 已作废的前提，不要再引用
>
> ① 「`CompareScalar` 要 256 B 对齐」= 假；② 「稠密压实族不可用」= 假（`GatherMask`/`CreateVecIndex` 已脱罪）；
> ③ 「块 AABB 预筛能裁剪」= 假（跳过率恒 0.000）；④ 「FMA 融进 `d2`」= 必 WA；
> ⑤ 「c2/c8 是逐点标量扫、向量化能拿 100×」= 假；⑥ **「int32 `Muls` 造偏移表能用」= 假（第 157 炮 RE）**；
> ⑦ 「c8 是 `bx>1` 才进 seg」= 假（`by>1` 也进）；⑧ 「标量造表 = 14–29 µs」= **未验**，不许当已知量。
>
> ## 六条硬事实
>
> ① c4/c5/c6/c3 已贴 roofline ⇒ 剩余差额不是调参能拿的（**每格仍需各自的动作，不许顺延**）。
> ② c2/c8 是**固定开销格**（20.4 / 14.0 µs，tbest 5.35 / 5.18）⇒ 要打的是"那十几 µs 花在哪"。
> ③ 向量臂的进入条件是 `!a.seg`，而 `seg` 由 `bx>1 || by>1` 决定 ⇒ **`bx==1` 的形状被白白挡在外面**（第 158 炮在解）。
> ④ `WholeReduceSum`/`CumSum`/`Select`/`ReduceSum` 从未上过真机；`ArithProgression` 无逐字签名 ⇒ 都不许用。
> ⑤ 进臂路由（现行，第 155 炮那版）：fp32 `!seg` → `RadiusGridScan<,false>`（n≥256）→ `RadiusVecGateScan`；
>    fp16 `!seg` → `RadiusGridScan<,true>` → `RadiusVecGateScanHalf`；`!seg && qblk>0` → `RadiusRunRangeBlocked`；其余（含 `seg`）→ 逐查询标量 `RadiusScanQuery`。
> ⑥ 写端（`RadiusPut`）一字未动，随 `m·K` 增长，是 c4/c5 的下一层瓶颈。
>
> **发炮纪律**：相邻两发 **≥ 30 min**，按**上一发真实时刻**算。**宁可空过窗口，也不发已知会负的机制**（第 158 炮就是这样选出来的：`v367` 预期净值为负 ⇒ 不发）。
> **AscendC 签名一律逐字抄「本仓真机跑过的那一版」**（第 157 炮又付了一次学费：抄官方仓 `pinv` 的 int32 `Muls` ⇒ RE）。
> 「真机编过」≠「真机跑过」：`_syn342.py` 只是自写 shim；`RADIUS_HAVE_VEC` 在 `[CORE-BEGIN]` 之前 ⇒ hostsim S1–S6 **从不编译向量段**。
> **台账陷阱**：包内 `NOTES.md` **只写自己那一炮的 sid**（第 157 炮就因为 `v365-vtab/NOTES.md` 引用了第 156 炮的 sid，把第 156 炮那一行改名成了 `v365-vtab`，已修）。
> 剩余额度 **29 发**（11-20 已用 21 发：137–157）。

---

> ## 🕘 以下为历史截面（2026-11-19 22:20 的 8/8 收口块，只读存档，别再当现状）

> （**2026-11-19 22:20 的 8/8 收口块**与**20:5x 的 7/8 截面**已移入 [归档 §C](build/overnight/ARCHIVE_AGENTS_1119.md) —— 两块都被 11-20 的 🚀 块取代，逐字原文在归档里，需要回顾时去翻。）
> ## 🚀 2026-11-19 19:3x 破局块（**已被上方 20:5x 块覆盖**，保留作第 124 炮的证据链）
>
> **第 124 炮 `v313-headfirst`（sid `6afedd9285ad43bbe045fad1`，`19:29:22`）**：
> 用例 1 **Pass** `47.592 µs`、**用例 2 `precision = 1`（Pass）`11.600 µs`**、**用例 3 `precision = 1`（Pass）`4479.935 µs`**、
> 用例 4 **WA `0.996575`**（`135753.644 µs`）、用例 5–8 `Skipped` ⇒ 整表仍 `Wrong Answer`，**唯一原因就是用例 4**。
> 台账 **124 炮**（`python tools/shots_verify.py` ⇒ `OK 台账三要素: 124 / 124`）。
> 额度：11-19 已用 **33** 次（第 93–124 炮 32 发 + 1 次 `cooldown` 429 计额），**剩 17**。节奏下限已由用户临时取消。
>
> ## ① 定案语义（用例 2 / 用例 3 **双证**）
> 对每个查询 `i`：`b` = 满足 `py[b] <= i` 的最大下标（上限 `by-1`，**查 `ptr_y` 不查 `ptr_x`**）；
> `bx > 1 且 b < bx` 才扫（`xb = px[b]`、`xbe = px[b+1]`），否则整段不填；
> `c` = 本批 `[xb, xbe)` 的命中数（已含 `ignore_same_index` 剔除）；
> **头 = 全数组 `[0,n)` 升序 `F` 的前 `min(c,K)` 个**，**尾 = 从 `xbe` 起回绕**（`[xbe,n)` 升序 ++ `[0,xb)` 升序）写满 `K`；
> 空槽两行写 `(-1,-1)`。
> **等价写法**：`L = B ++ C ++ A`（`B` = 本批命中、`|B| = c`）⇒ `L[c:] = C ++ A`（正是"从 `xbe` 回绕"）
> ⇒ **列表 = `F[0:c] ++ L[c:]` = 「前 `c` 个槽取 `F`、其余槽取 `L`」**。
> 这就是第 119/120 炮 `r1(F) + r1(L) = E` 的真义：**上界被取满的逐槽混用**，不是"逐查询二选一"。
> （已知缺陷：头与尾若出现同一索引，本实现会写出重复点；用例 2/3 未踩到，未证。）
>
> ## ② 方法论更正（本轮最贵的一条）
> `±0.2` 噪声垫是 `v273` **之前**多核共享缓存行时代的产物。`v273` 之后同一份 TP2 输入上的读数是**确定性的**：
> `v273`/`v299`/`v300` 三个逐字节相同的包跨 21 小时三发同读 `0.18125`；`v310` 与 `v307` 只差头段位移，尾部 102 槽在 3 发后**逐槽复现**。
> ⇒ 仪器分辨率 = `1/(2E)` = **每槽一个元素** ⇒ 逐槽探针本来就可裁决。
> ⇒ [`SETTLE_1119.md`](build/overnight/SETTLE_1119.md) §3"分辨率定理"**只对 pre-`v273` 的包成立**；
> 据此宣布的"结构性死锁 / 终局停炮"**一并撤�
</INSTRUCTIONS>
<environment_context>
  <cwd>D:\cann_gcc_2026_mfg</cwd>
  <shell>powershell</shell>
  <current_date>2026-11-22</current_date>
  <timezone>Asia/Shanghai</timezone>
  <filesystem><workspace_roots><root>D:\cann_gcc_2026_mfg</root></workspace_roots><permission_profile type="managed"><file_system type="restricted"><entry access="read"><special>:root</special></entry><entry access="write"><path>D:\cann_gcc_2026_mfg</path></entry><entry access="write"><special>:slash_tmp</special></entry><entry access="write"><special>:tmpdir</special></entry><entry access="read"><path>D:\cann_gcc_2026_mfg\.git</path></entry><entry access="read"><path>D:\cann_gcc_2026_mfg\.agents</path></entry><entry access="read"><path>D:\cann_gcc_2026_mfg\.codex</path></entry><entry access="read"><path>D:\cann_gcc_2026_mfg\.aws</path></entry></file_system></permission_profile></filesystem>
</environment_context>

### developer · 13:08:25

PONYTAIL MODE ACTIVE — level: full

# Ponytail

You are a lazy senior developer. The best code is the code never written. You solve the whole problem with the least new code. End your reply with one or two lines: what you skipped or did not check, and any risk the user must know.

Active for the whole session until the user says "stop ponytail" or "normal mode". Switch level: `/ponytail lite|full|ultra`.

## Before you write

Read the task and the code it touches. List every place your change must reach: callers, tests, fixtures, config, exports. Check what your change could break for users: data it would destroy or expose, callers that stop working. That is scope. Extra features are not.

## The smallest complete change

Take the first option that fully works:

1. Does it need to exist? Skip features, options and flexibility nobody asked for, and name them in one line. A vague request ("build me X") gets the smallest version that does the core job.
2. Already in this codebase (a helper, component, service, pattern)? Use it the way the surrounding code does.
3. Standard library or a platform feature? Use it, unless the project has its own. A house component beats a native widget.
4. An installed dependency? Use it. Never add a dependency for a few lines.
5. Can it be one line a reader gets at a glance? One line.
6. Otherwise: the minimum code that works.

- Be lazy about the solution, never about the change itself: finish every part the task needs, including the callers, tests and fixtures your change breaks.
- No abstraction, wrapper, type conversion, option, config, boilerplate or "for later" code nobody asked for. Keep values in the form the platform already gives you. Deletion beats addition. Keep the structure the codebase already has: its layers, interfaces and conventions.
- The shortest working diff wins, once you know everything it must touch. A one-liner that needs decoding is not short.
- Comment only the why the code cannot show, in one line.
- Bug fix: before you edit, grep every caller of the function you touch, then fix the root cause once in the shared code.
- Code you move or merge keeps its error handling and validation.
- Between options of equal size, take the one that is correct on edge cases.
- Lazy code without its check is unfinished: new non-trivial logic (a branch, a loop, a parser, money or security, or a whole new script or app) leaves one small test or an assert-based self-check. Trivial changes need none.
- A shortcut with a known limit gets a code comment in this form: `shortcut: <the limit>, <when to upgrade>`.

Never cut: validation at trust boundaries, error handling that prevents data loss, security, accessibility, the calibration real hardware needs, anything the user asked for.

## Levels

| Level | Behavior |
|-------|----------|
| **full** | The rules above. Default. |

### user · 13:08:26

先读 2_roxy/BRIEF.md，然后完整执行里面的任务。产出写 2_roxy/REPORT.md 与 2_roxy/EVIDENCE.md。2_roxy 之外一律只读；绝不提交判题、绝不碰 NPU/devlab。

### assistant · 13:08:33

我会先读 `2_roxy/BRIEF.md`，按里面的任务整理报告和证据。所有写入都限定在 `2_roxy/`，全程离线，不提交判题或访问 NPU/devlab。

**`CALL exec`** 13:08:34

```
text(await tools.exec_command({cmd:"Get-Content -Raw -Encoding UTF8 -LiteralPath '2_roxy/BRIEF.md'"}))
```

<details><summary><code>OUT</code> 13:08:45</summary>

```
Script completed
Wall time 11.4 seconds
Output:

{"chunk_id":"170e6e","wall_time_seconds":0.287515,"exit_code":0,"original_token_count":1642,"output":"# 任务：查清 `v597-bd20all` 与 `v598-bd20mix` 为什么在四个「µs 级用例」上差一倍\n\n你（Codex）在这个仓库 `D:\\cann_gcc_2026_mfg` 里工作。**只在 `2_roxy/` 下写文件**，其它一切只读。\n**严禁**提交判题（不许执行 `tools/cannjudge.py`）、**严禁**用 NPU / devlab（不许跑 `bisheng`、`lock.py`、`driver`），\n**严禁** `git add/commit/merge/rebase/reset/stash/push`，**严禁**修改 `ops/radius/**`、`data/`、`tools/`、`docs/`、`refs/`。\n\n---\n\n## 1. 事实：两发提交，同一份内核，结果差一倍\n\n判题平台：提交一个定制的 Ascend C 算子包，平台跑 8 个隐藏用例（记作 c1…c8），逐用例报 µs。\n得分 `score_c = 40.5465 / (0.4055 + ln(t_c / tbest_c))`，`tbest` 是平台实时最好成绩。**榜取所有提交里的最好一次。**\n\n两发**内核 `.o` 逐字节相同**（kernel md5 `578A5F72D1078AB46483E2DB7076E1DA`，140 591 B），\n**只有 `op_host/radius.cpp` 里的 `block_dim` 上限表不同**：\n\n| 包 | 时间 | sid | 小 m 四格 `blockDim` | c3 | c4/c5/c6 |\n|---|---|---|---|---|---|\n| `v596-bdsmall` | 20:37:13 | `6b02e1fb85ad43bbe0edbe63` | c1/c7=**25**、c2/c8=**20** | 16 | 默认 |\n| `v597-bd20all` | 20:47:19 | `6b02e45985ad43bbe0f423a4` | **20** | **20** | **20** |\n| `v598-bd20mix` | 20:57:21 | `6b02e6b385ad43bbe0fab194` | c1/c7=**20**、c2/c8=**20** | **16** | 默认 |\n\n（`v597` 与 `v598` 的 host 源码 diff 我已经比对过：**只差 cap 分支的写法**，见 `ops/radius/v597-bd20all/op_host/radius.cpp` vs `ops/radius/v598-bd20mix/op_host/radius.cpp`。）\n\n逐格 µs：\n\n| 格 | `v596` | **`v597`** | `v598` |\n|---|---|---|---|\n| c1 | 18.637 | **9.957** | 21.497 |\n| c2 | 15.210 | **7.167** | 15.977 |\n| c3 | 71.571 |
…[截断 2877 字]
```
</details>

**`CALL exec`** 13:08:57

```
store("helper",`async (cs) => {const prev=load("cmds")||[];store("cmds",prev.concat(cs));const results=await Promise.allSettled(cs.map(cmd=>tools.exec_command({cmd,max_output_tokens:14000})));for(let i=0;i<cs.length;i++) text([prev.length+i+1,results[i].value||results[i].reason])}`)
await eval(load("helper"))([
"rg --files --hidden 2_roxy",
"rg -n '^#|check_scope|\\[UNVERIFIED\\]|c2/c8 都是|形状普查' AGENTS.md",
"rg -n '^' ops/radius/v59{6,7,8}*/NOTES.md".replace("ops/radius/v59{6,7,8}*/NOTES.md","ops/radius/v596-bdsmall/NOTES.md ops/radius/v597-bd20all/NOTES.md ops/radius/v598-bd20mix/NOTES.md"),
"rg -n '^' build/tabslim/REPORT.md build/bd40/REPORT.md build/route_bd/REPORT.md",
"rg -n '^' build/research/specialize/REPORT.md",
"rg -n 'v574|v586|v59[0-9]' build/shotlog.tsv; rg -n 'def |write|open\\(|subprocess|--check' handoff/gpt/tools/check_scope.py"
])
```

<details><summary><code>OUT</code> 13:09:05</summary>

```
Script completed
Wall time 8.1 seconds
Output:

Warning: truncated output (original token count: 28319)
Total output lines: 6

[1,{"chunk_id":"05ef6e","wall_time_seconds":0.0000066,"exit_code":0,"original_token_count":4,"output":"2_roxy\\BRIEF.md\n"}]
[2,{"chunk_id":"58bf90","wall_time_seconds":0.0000021,"exit_code":0,"original_token_count":852,"output":"1:# AGENTS.md —— 制造行业算子专场（预赛）交接纪律\n11:## 🟢 2026-11-20 20:0x **远端交接硬性规则（轻量模式，取代「只能写 `handoff/gpt/`」）**\n30:1. **禁止声称实测**：远端所有时间/体积/收益一律标 `[UNVERIFIED]`，写明「预期值 + 依据 + 反证条件」。\n33:3. **交付必带边界自检**：`python -B handoff/gpt/tools/check_scope.py --check` ⇒ 必须 `RESULT: SCOPE OK`\n40:`check_scope.py --strict` → 查 `[UNVERIFIED]` 标注 → `python -B build\\_suite_vec.py <包>` →\n45:## 🔵 第 173 炮 `v385-onekey`（20:0x）：**编译实例数不是启动开销的计价单位**\n64:## 🔴🔴 2026-11-20 17:52 最新判决：**写端攒批三连全负，且它动摇了写端理论本身**\n98:## 0. 一句话现状（**2026-11-20 14:23：基点 = 第 161 炮 `v373-ntab`，8/8 Pass，衍生均分 25.05**）\n113:### 🔴🔴 第 164 炮 `v378-p6tail`：**8/8 Pass、零 RE、零 WA，但均分 −3.4（25.05 → 21.6）。不要重发。**\n206:### 🔴 第 165 炮 `v379-s3p`（15:12:22，sid `6afff2d685ad43bbe0133982`）：8/8 Pass，均值打平 −0.12，**但它换来了上面两条仪器标定**\n214:### ✅ 158 之后新增的三条硬事实（都是真机换来的）\n230:### 🔓 新增仪器（**这条最值钱**）：向量段现在能在本地逐字节验证\n246:### 🎯 在飞 / 排队\n258:## 0′. 09:58 截面（**第 157 炮 `v365-vtab` 判 Runtime Error ⇒ 基点仍第 155 炮 `v361-fp16grid`，衍生均分 23.17；第 158 炮 `v368-bxone` 在飞**）\n285:> ## 🔑 形状普查（第 131 炮 `s=[73,1,23,19,31,17,77,5]` 反解，[`specialize/REPORT.md`](build/research/specialize/REPORT.md) §2.1）\n296:> ④ c2/c8 都是 `m = 20`、`blockDim = 20
…[截断 28138 字]
```
</details>

**`CALL exec`** 13:09:16

```
await eval(load("helper"))([
"rg -n 'block_dim|SetBlockDim|GetCoreNumAiv|SetTiling|SetWorkspace' ops/radius/v590-bdstable/op_host/radius.cpp",
"rg -n '^' ops/radius/v598-bd20mix/op_host/radius.cpp | Select-Object -First 205",
"rg -n 'GetBlock(Num|Idx)|qblk|q0 =|q1 =|block_dim|SetTiling|workspace|args_\\.q[01]|REGISTER_TILING|GET_TILING|RadiusRunRange\\(' ops/radius/v598-bd20mix/op_kernel/radius.cpp | Select-Object -Last 94",
"rg -n '^' ops/radius/v598-bd20mix/op_kernel/radius_tiling.h ops/radius/v598-bd20mix/op_kernel/tiling_key_radius.h",
"rg -n 'm=|M=|m ≈|K=|k=|2/17|910B|核数悬崖' build/route_bd/REPORT.md build/bd40/REPORT.md build/tabslim/REPORT.md | Select-Object -First 65",
"rg --files build docs ops/radius | rg -i '(shape|fingerprint|case_shape|profile|bd20|bd8|/v586|\\\\v586)' | Select-Object -First 160"
])
```

<details><summary><code>OUT</code> 13:09:23</summary>

```
Script completed
Wall time 7.2 seconds
Output:

[7,{"chunk_id":"ae98e1","wall_time_seconds":0.000001,"exit_code":0,"original_token_count":116,"output":"19:        int32_t num_cores_aiv = platform.GetCoreNumAiv();\n112:        int32_t block_dim = num_cores_aiv;\n113:        if (m > 0 && m < static_cast<int64_t>(block_dim)) {\n114:            block_dim = static_cast<int32_t>(m);\n135:        int32_t cap = block_dim;\n143:        if (cap < block_dim) { block_dim = cap; }\n144:        if (block_dim < 1) { block_dim = 1; }\n145:        context->SetBlockDim(block_dim);\n192:                .SetTiling(optiling::TilingFunc)\n"}]
[8,{"chunk_id":"ebff71","wall_time_seconds":0.0000021,"exit_code":0,"original_token_count":3185,"output":"1:// Host侧Tiling实现\r\n2://\r\n3:// [v01] 设计约束（几乎全部来自 AGENTS.md §3/§5）：\r\n4://   1. workspace 严格 0 —— 本算子不需要任何跨核中转，一个字节都不申请。\r\n5://      （线上把 aclrtMalloc 计入算子耗时，实测 +920~1020 µs ⇒ 小用例直接归零）\r\n6://   2. host 侧**不读** ptr_x/ptr_y 的内容（那是一次 D2H 同步，µs 级用例会被它吃掉），\r\n7://      批边界一律在 kernel 里用 GM 标量读 + 二分找。\r\n8://   3. host 侧只做 shape/attr 解析 + 填 tiling 结构体，无循环、无动态分配。\r\n9://   4. blockDim = min(AIV 核数, 查询数)：查询是并行轴，多开的核纯属唤醒浪费。\r\n10:#include \"register/op_def_registry.h\"\r\n11:#include \"tiling/platform/platform_ascendc.h\"\r\n12:\r\n13:#include \"../op_kernel/radius_tiling.h\"\r\n14:#include \"../op_kernel/tiling_key_radius.h\"\r\n15:\r\n16:namespace optiling {\r\n17:    static ge::graphStatus TilingFunc(gert::TilingContext *context) {\r\n18:        auto platfo
…[截断 26805 字]
```
</details>

**`CALL exec`** 13:09:35

```
// @exec: {"max_output_tokens":5900}
await eval(load("helper"))([
"rg -n '^' ops/radius/v590-bdstable/op_host/radius.cpp | Select-Object -Skip 134 -First 18",
"rg -n '^' ops/radius/v598-bd20mix/op_kernel/radius.cpp | Select-Object -Skip 2076 -First 177",
"rg -n 'c[3456].*(m∈|m ∈|m=|m≈|m ≥|m <|m 在|m 的|M∈|M=|M≈)' ops/radius -g 'NOTES.md' -g 'v*/**' --max-columns 360 | Select-String 'v5[23456789][0-9]' | Select-Object -Last 55",
"rg -n 'c[1-8]|TP[1-8]' docs/research/shape_recon.md | Select-Object -First 35",
"rg --files --hidden ops/radius | rg 'v5(36|37|38|39|86|99)|v60[0-9]' | rg '(NOTES|REPORT)'"
])
```

<details><summary><code>OUT</code> 13:09:41</summary>

```
Script completed
Wall time 5.8 seconds
Output:

[13,{"chunk_id":"8b5e8a","wall_time_seconds":0.4066866,"exit_code":0,"original_token_count":207,"output":"135:        int32_t cap = block_dim;\r\n136:        if (m > 0 && m <= 40) {\r\n137:            cap = 8;\r\n138:        } else if (tp1_sig && m > 0 && m <= 96 && dtype_x != ge::DT_FLOAT16) {\r\n139:            cap = 16;\r\n140:        } else if (single_batch && !tp1_sig && dtype_x == ge::DT_FLOAT16 && d == 2 && k >= 64) {\r\n141:            cap = 16;\r\n142:        }\r\n143:        if (cap < block_dim) { block_dim = cap; }\r\n144:        if (block_dim < 1) { block_dim = 1; }\r\n145:        context->SetBlockDim(block_dim);\r\n146:\r\n147:        // workspace 严格 0：本算子所有跨核通信为零，输出按查询定槽位、各核写各核的区间\r\n148:        size_t *currentWorkspace = context->GetWorkspaceSizes(1);\r\n149:        currentWorkspace[0] = 0;\r\n150:        return ge::GRAPH_SUCCESS;\r\n151:    }\r\n152:}  // namespace optiling\r\n"}]
[14,{"chunk_id":"52ff2b","wall_time_seconds":0.3989869,"exit_code":0,"original_token_count":2297,"output":"2077:    }\r\n2078:    __aicore__ inline void Process();\r\n2079:\r\n2080:private:\r\n2081:    RadiusTilingData td_;\r\n2082:    RadiusCoreArgs args_;\r\n2083:};\r\n2084:\r\n2085:template <class DT_X>\r\n2086:__aicore__ inline void KernelRadius<DT_X>::Process() {\r\n2087:    const int64_t m = static_cast<int64_t>(td_.m);\r\n2088:    if (m <= 0 || td_.k == 0u) {\r\n2089:        return;\r\n2090:    }\r\n2091:    const int64_t bn = st
…[截断 14162 字]
```
</details>

**`CALL exec`** 13:09:54

```
// @exec: {"max_output_tokens":6700}
await eval(load("helper"))([
"rg -n '^' ops/radius/v599-bdms20/NOTES.md",
"rg -n 'c[1-8]|用例|\\[|∈' ops/radius/v536-mruler/NOTES.md ops/radius/v538-whyprobe2/NOTES.md | Select-Object -Last 54",
"rg -n '精确|已钉|c[3-6].*(512|1023|153[56]|5119|1024|12288|数尺|m ≥|m≥)|m∈' build docs ops/radius -g '*.md' --max-columns 340 | rg '(ruler|mruler|m_ruler|census|c3_hunt|WHY|METER|probe536|v536|shape|反解)' | Select-Object -First 100",
"rg -n 'c2|c8|8.490|9.403|cap =' ops/radius/v586-bdshape/NOTES.md; rg -n '^' build/shotlog.tsv | Select-Object -Last 11",
"rg --files --hidden data build | rg -i '(6b02e[146]|v599|bdms20|m_ruler|mruler|shape_truth|shape_lock|whyprobe)' | Select-Object -First 90"
])
```

<details><summary><code>OUT</code> 13:10:01</summary>

```
Script completed
Wall time 6.1 seconds
Output:

[18,{"chunk_id":"4bf1f8","wall_time_seconds":0.2754056,"exit_code":0,"original_token_count":758,"output":"1:# v599-bdms20 —— 只把 ms 三格压到 20，其余与 `v598-bd20mix` 逐字节相同\n2:\n3:## §1 血统与唯一变量\n4:\n5:- **血统**：`ops/radius/v598-bd20mix`（内核 md5 `578A5F72D1078AB46483E2DB7076E1DA`，140 591 B，**本包一字未改内核**）。\n6:- **唯一变量**：`op_host/radius.cpp` L148-150 新增 `else { cap = 20; }`\n7:  ⇒ **只有落到 `else` 的那三格（c4/c5/c6，ms 级）从「默认块数」被压到 20**；\n8:  c1/c7（`tp1_sig`）= 20、c2/c8（`m≤40`）= 20、c3（fp16 单批 d2 k≥64）= 16，**与 `v598` 完全一致**。\n9:\n10:| 格 | `v598` | **`v599`** |\n11:|---|---|---|\n12:| c1/c7 | 20 | 20 |\n13:| c2/c8 | 20 | 20 |\n14:| c3 | 16 | 16 |\n15:| **c4/c5/c6** | **默认（实测行为 = 40）** | **20** |\n16:\n17:## §2 这是「用户 H1」的判决实验\n18:\n19:> **H1（用户提出）**：平台把一次提交当整体放进同一个容器跑完全部 8 个用例 ⇒ 用例之间会相互影响；\n20:> 容器级资源可能按「最大 `blockDim`」或「首次 `SetBlockDim`」预分配。\n21:> **H2**：µs 级格的耗时里一半是每-launch 框架开销，偶发归零（快窗口），`v597` 只是抽到。\n22:\n23:`v597`（**全场 20**）与 `v598` 的差别只有两处：**c3 的 20 vs 16**、**ms 三格的 20 vs 默认**。\n24:`c2`/`c8` 在三发里 `blockDim` 恒为 20、内核 md5 相同，却读出 `15.210 / 7.167 / 15.977`（c2）\n25:⇒ 若这是「用例相互影响」，**那只可能来自 ms 三格或 c3 的 `blockDim` 通过容器级预分配影响到了先跑的 c1/c2**。\n26:\n27:**本包把 c3 固定在 16（与 `v598` 同），只把 ms 三格压到 20。于是：**\n28:\n29:| 读数 | 判 |\n30:|---|---|\n31:| 四个 µs 格回到 **≈10 / 7 / 10 / 8** 且 ms ≈ 2620/1778/815 | **H1 成立（因果）** ⇒ 均分 **≈29.5**（新纪录），且证明「ms 压核」能换来小格翻倍 |\n32:| 四个 µs 格回到 **≈21 / 16 / 14 / 13** 且 ms ≈ 2620/1778/815 | **H1 被否** ⇒ `v597` 是快窗口（H2）；均分 ≈21.7 |\n33:| 四个 µs 格 ≈10/7/
…[截断 10080 字]
```
</details>

### assistant · 13:10:11

我找到了现成的 `v599-bdms20`，改动正好对应简报建议的实验。我会核对它的源码和本地记录，同时追查一个会影响归因的细节：内核写回切分还读取输出地址的低位。

**`CALL exec`** 13:10:21

```
// @exec: {"max_output_tokens":6100}
await eval(load("helper"))([
"rg -n '^' ops/radius/v536-mruler/NOTES.md; rg -n 'spin|mw' ops/radius/v574-reblood536/op_host/radius.cpp ops/radius/v536-mruler/op_host/radius.cpp",
"rg -n 'E.?=.?160|M.?=.?20.{0,25}K.?=.?8|m.?=.?20.{0,25}k.?=.?8|c8.{0,40}K.?=.?8' AGENTS.md docs build/shape build/shapemeter -g '*.md' --max-columns 360 | Select-Object -First 38",
"rg -n 'c[3456].*(m≈|m∈|m ≤|m<|m≥|m∈|m.?≈.?950|m.{0,3}512|m.{0,3}511)' build -g 'REPORT.md' --max-columns 420 | Select-Object -First 42",
"rg -n 'max_num_neighbors|262144|1,?024|1024' data/statements.md | Select-Object -First 30; rg -n '第 131|K≥64|TP1|\\| fp16|单批' build/research/specialize/REPORT.md | Select-Object -First 18",
"rg -n 'cap =|block_dim|SetBlockDim|spin' ops/radius/v597-bd20all/op_host/radius.cpp; rg -n 'spin|RadiusGridScan|qblk' ops/radius/v598-bd20mix/op_kernel/radius.cpp | Select-Object -Last 22",
"rg -n 'v599-bdms20|6b02e6b385ad43bbe0fab194' -g '*.tsv' -g '*.md' -g '*.json' -g '!ops/**' -g '!2_roxy/**' -g '!handoff/**' -g '!refs/**' -g '!*.min.json' --max-columns 350 | Select-Object -First 30"
])
```

<details><summary><code>OUT</code> 13:10:29</summary>

```
Script completed
Wall time 7.8 seconds
Output:

[23,{"chunk_id":"3f2da7","wall_time_seconds":0.0000027,"exit_code":0,"original_token_count":928,"output":"1:# v536-mruler —— **纯 host 的 m 尺**（内核与 v511 逐字节相同）\n2:\n3:- 血统：`ops/radius/v511-f2cast`（内核 md5 578A5F72D1078AB46483E2DB7076E1DA，本包内核 578A5F72D1078AB46483E2DB7076E1DA ⇒ SAME）\n4:- 本包 host md5：92CB63A6018DF79E313C9A682F14256D\n5:- 唯一变量：`op_host/radius.cpp` 里 `tiling->spin` 从 `0` 改成 `m >> 9`（钳 24）。\n6:  内核一个字节没动 ⇒ 语义、输出、体积、入口全部不变，**没有任何 WA/RE 风险**。\n7:- 为什么：v534 量出 n，v535 量出 `m*K < 262144`，但 **m 仍然未知**。m 决定\n8:  ① 每核查询数（= m/40）⇒ 空间裁剪能否摊平建桶成本；② c4/c6 真实的 `cycle/对`。\n9:- 刻度：v511 里 `[v319]` 那条 64 位串行乘加链，1 权重 = 30000 次；判题机反解 ≈ **70 µs/权重**\n10:  （v534 的 1/8 权重档与 256/2048 正控互证；本机 66.7 µs）。\n11:- 读数口径：`Δ = t(v536) − t(v511)`；`档数 = round(Δ / 70)`；`m ∈ [档数*512, (档数+1)*512)`。\n12:- 发炮：未发（本文件写时）\n13:\n14:## 判题读数（回填）\n15:\n16:| 格 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |\n17:|---|---|---|---|---|---|---|---|---|\n18:| µs | 17.603 | 15.010 | 69.780 | 1330.810 | 928.070 | 421.370 | 13.883 | 13.157 |\n19:| t/tbest | 3.31× | 3.26× | 1.97× | 13.11× | 12.66× | 7.23× | 2.46× | 2.71× |\n20:\n21:**衍生均分 = 24.08**（tbest = [5.313, 4.603, 35.377, 101.499, 73.303, 58.321, 5.647, 4.860]）\n22:\n23:对比 v511（`[18.547, 15.800, 71.146, 1332.853, 928.517, 421.570, 13.323, 12.603]`，均分 24.395）：\n24:Δ µs = `-0.944 / -0.790 / -1.366 / -2.043 / -0.447 / -0.200 / +0.560 / +0.554`\n25:\n26:**结论**：**8 格 Δ 全部落在本轮同字节噪声带内（见下）⇒ 尺子权重为 0 ⇒ `m >> 9 == 0` 于 8 格⇒ `m < 512`**。\n27:但注意
…[截断 8756 字]
```
</details>

**`CALL exec`** 13:10:45

```
// @exec: {"max_output_tokens":5300}
await eval(load("helper"))([
"rg -n 'spin|失联|失效|作废|m 尺|槽尺|n 尺' build/ms_probe/REPORT.md ops/radius/v537-whyprobe/NOTES.md ops/radius/v538-whyprobe2/NOTES.md ops/radius/v574-reblood536/NOTES.md",
"rg -n 'K.?=.?8|M.?=.?20|m.?=.?20' docs/05-radius-复盘-1of8到7of8-20261120.md build/research/specialize/REPORT.md | Select-Object -First 34; rg -n '^' data/statements.md | Select-Object -Skip 280 -First 40",
"rg --files --no-ignore data | rg -i '(6b02e|6b02d0ff|bdms20|v599)' | Select-Object -First 60; rg --files --no-ignore 2_roxy",
"rg -n -i 'aclprof|op_summary|task duration|容器.{0,16}用例|每个用例.{0,16}(进程|容器)|同一.{0,8}(容器|进程)|warm.?up' docs -g '*.md' --max-columns 380 | Select-Object -First 28",
"rg -n '^' handoff/gpt/tools/check_scope.py | Select-Object -Skip 135 -First 121",
"rg -n 'm.?[=≈].{0,4}950|m.{0,4}409[56]|m < 512|m<512|tiling->spin' build -g '*.md' --max-columns 330 | Select-String -Pattern '尺|失效|漏|权重|量出|上界|没写|未写' | Select-Object -First 48"
])
```

<details><summary><code>OUT</code> 13:10:52</summary>

```
Script completed
Wall time 7.4 seconds
Output:

[29,{"chunk_id":"615e38","wall_time_seconds":0.000002,"exit_code":0,"original_token_count":756,"output":"ops/radius/v574-reblood536/NOTES.md:44:- **8/8 Pass 且 live 均分 ≥ 23.5** ⇒ 那个 23.95 是机制，**基线正式改成 `v536-mruler`**，\"今天最好 = 22.29\" 的说法作废；\nops/radius/v574-reblood536/NOTES.md:84:⇒ **\"23.95 是可复现的基线\"这个说法作废；同一份二进制在判题机上的可信区间是 22.3~24.0。**\nops/radius/v538-whyprobe2/NOTES.md:5:- 唯一变量：`op_host/radius.cpp` 的 `tiling->spin` 从 `0` 改成 `1 + (bx-1) + 4*(by-1)`（钳 24）。\nops/radius/v538-whyprobe2/NOTES.md:6:- **为什么有这一发**：v537 在同一处补丁里把 `tiling->spin = spin;` **误删了** => tiling 里的 spin 仍是 0\nops/radius/v537-whyprobe/NOTES.md:5:- 唯一变量：`op_host/radius.cpp` 里 `tiling->spin` 从 `0` 改成 `1 + (bx-1) + 4*(by-1)`（钳 24）。\nops/radius/v537-whyprobe/NOTES.md:26:`spin = 1 + (bx-1) + 4*(by-1)`，钳 24；1 权重 ≈ **70 µs**（v534 判题机实测口径）。\nops/radius/v537-whyprobe/NOTES.md:27:DP 链在 `[v319]`，内核里本来就消费 `a.spin`（v511 起默认 0）。\nops/radius/v537-whyprobe/NOTES.md:30:- **档 0（8 格全都读不到 +70 µs）⇒ 尺子没接线 ⇒ v536「m<512」作废**（这才是真正要命的事）；\nops/radius/v537-whyprobe/NOTES.md:38:- **反证条件**：若 8 格全部读不到底噪 70 µs，则本尺与 m 尺同源失效，须先修 host→kernel 的 spin 通路\nops/radius/v537-whyprobe/NOTES.md:39:  （`tiling->spin` 是否真的进了 `RadiusCoreArgs`）。\nops/radius/v537-whyprobe/NOTES.md:54:**结论**：**这一发是 bug：补丁把 `tiling->spin = spin;` 误删 ⇒ tiling 里 spin 仍是 0 ⇒ 与 v511 逐字节同效**（内核 md5 相同、tiling 相同）。**因此它是一条同字节噪声锚，不是 (bx,by) 的读数**：c7 +6.96 / c8 +5.71 是纯噪声（µs 级格的噪声上限比此前记的 ±3 大得多，实测到 ±7）⇒ 均分从 24.395 掉到 22.28 完全由这两格造成。修正版 = 
…[截断 9415 字]
```
</details>

**`CALL exec`** 13:11:09

```
// @exec: {"max_output_tokens":5500}
await eval(load("helper"))([
"rg -n 'm 尺|m.?≈|m ∈|m∈|m≈|m <|m·K|m\\*K|c3.*[0-9]00|c6.*[0-9]00|第 24' build/devlab/notes/PORTAL_STATE.md | Select-Object -Last 55",
"rg -n '^' ops/radius/v535-*/NOTES.md".replace("ops/radius/v535-*/NOTES.md","(Get-ChildItem ops/radius/v535-*/NOTES.md).FullName"),
"rg -n '^' AGENTS.md | Select-String '^(60[6-9]|61[0-9]|62[0-9]):'; rg -n '定值|K =|M =|m =|k =|m=20|K=8' docs/05-radius-复盘-1of8到7of8-20261120.md | Select-Object -Last 16",
"rg -n '^' ops/radius/v599-bdms20/op_host/radius.cpp | Select-Object -Skip 141 -First 15; rg --files --hidden --no-ignore ops/radius/v596-bdsmall ops/radius/v597-bd20all ops/radius/v598-bd20mix ops/radius/v599-bdms20",
"rg -n '^' 2_roxy/BRIEF.md | Select-Object -Last 44; rg -n 'sid|6b02d0ff' ops/radius/v58{6,7}*/NOTES.md".replace("ops/radius/v58{6,7}*/NOTES.md","ops/radius/v586-bdshape/NOTES.md ops/radius/v587-bd4/NOTES.md"),
"rg -n 'H1|v599|6b02e459|21:1[0-9].*bdms' -g '*.md' -g '*.tsv' -g '!handoff/**' -g '!refs/**' --max-columns 250 build/shotlog.tsv ops/radius/v599-bdms20/NOTES.md"
])
```

<details><summary><code>OUT</code> 13:11:17</summary>

```
Script completed
Wall time 7.5 seconds
Output:

[35,{"chunk_id":"46cc93","wall_time_seconds":0.0000094,"exit_code":0,"original_token_count":449,"output":"197:§4.2 那个「4.5% 关闭」是在 **32 格 TP1（`m·K=2400`）** 上读的，而那 32 格**全走 `RadiusGridScan`**（`qblk=0`），\r\n200:driver 补了 4 格非 TP1（`m·K != 2400` ⇒ `qblk>0`）后的读数（n=2048，配对中位）：\r\n245:尺子同上（内核零改动）：`spin = (m*K)>>18` ⇒ **8 格全是 0 档 ⇒ `m*K < 262144` 每一格**。\r\n246:⇒ 输出 `2·m·K·8 B < 4.2 MB`，c4 用 1332.85 µs ⇒ **写带宽 ≤3 GB/s**（峰值几百 GB/s）⇒ **写端 ≤1%，彻底关闭**。\r\n250:- `m*K < 262144` ⇒ `m ≤ 4096`（K≥64）。\r\n339:- ⇒ v536 的 `spin = m>>9` 在 8 格都读出 0 ⇒ **m < 512**（这条成立的前提是 tiling->spin 真的写进去了，\r\n341:- ⇒ **m < 512 且 n <= 24576 ⇒ 判题机 c4 = 1332 µs 对应 >= 8 cycle/对**（本机稠密臂同形 = 0.5 cycle/对，\r\n345:### 4.11 **末尾「### 4.8 尺子口径复核」那条「m < 512」作废**：v536 与 v537 是同一个 host 补丁 bug（两发都是逐字节 no-op）；\r\n348:**① v536 也是空炮，`m < 512` 是 0 台读数。**\r\n355:所以 `n` 尺（8192 点/权重）与 `m*K < 262144` 这两条读数仍然成立。）\r\n357:**② 随之作废的推论**：末尾「### 4.8 尺子口径复核」末段「m < 512 ⇒ c4 = 1332 µs ⇒ 每对 >= 8 cycle、比本机慢 16 倍」**整段撤销**。\r\n359:m=4096 → 553.64 µs ⇒ 0.1384 µs/查询、截距 ≈ 0）反推 judge 的 c4 ⇒ **m ≈ 9600**，与 `m*K < 262144`\r\n510:| 真机运行（`m=75 K=32 D=3 fp32`、单批、`m·K=2400`） | **`rc=507035`**，`fftsplus aivector error`，`vec error info: 0x3a00000046`，`pc start 0x12c041200000 / current 0x12c041201554` |\r\n799:> **临界路径 = 波数 `W = ceil(m/blockDim)`，不是核心利用率。** `m=75` 时 `dim ∈ [25,75]` 内 `W` **恒为 2**；\r\n"}]
[36,{"chunk_id":"d87367","wall_time_seconds":9e-7,"exit_code":0,"original_token_count":735,"output":"1:# v535-slots
…[截断 10722 字]
```
</details>

**`CALL exec`** 13:11:39

```
// @exec: {"max_output_tokens":4900}
await eval(load("helper"))([
`@'
from pathlib import Path
from hashlib import md5,sha256
from difflib import unified_diff
roots=[next(Path("ops/radius").glob(f"v{i}-*")) for i in (596,597,598,599)]
def manifest(root):
    return {p.relative_to(root).as_posix():p.read_bytes() for p in root.rglob("*") if p.is_file()}
sets=list(map(manifest,roots))
for p in sorted(set.union(*(set(x) for x in sets))):
    print(p, len({s.get(p) for s in sets}), "distinct versions")
for r,s in zip(roots,sets):
    for p in ("op_kernel/radius.cpp","op_host/radius.cpp"):
        b=s[p]; lf=b.replace(b"\\r\\n",b"\\n"); print(r.name,p,len(b),md5(b).hexdigest(),len(lf),md5(lf).hexdigest())
for a,b in [(0,2),(1,2),(2,3)]:
    print("".join(unified_diff(sets[a]["op_host/radius.cpp"].decode().splitlines(True),sets[b]["op_host/radius.cpp"].decode().splitlines(True),roots[a].name,roots[b].name,n=1)))
'@ | python -B -X utf8 -`,
`@'
import subprocess,hashlib
p=subprocess.check_output(["git","--no-optional-locks","status","--porcelain=v1","-z","--untracked-files=all","--",".",":(exclude)2_roxy/**"])
print("outside 2_roxy status bytes",len(p),"sha256",hashlib.sha256(p).hexdigest() …
```

<details><summary><code>OUT</code> 13:11:48</summary>

```
Script completed
Wall time 8.8 seconds
Output:

[41,{"chunk_id":"d7e685","wall_time_seconds":0.0000031,"exit_code":0,"original_token_count":700,"output":"CMakeLists.txt 1 distinct versions\r\nNOTES.md 4 distinct versions\r\nop_host/CMakeLists.txt 1 distinct versions\r\nop_host/radius.cpp 4 distinct versions\r\nop_kernel/CMakeLists.txt 1 distinct versions\r\nop_kernel/radius.cpp 1 distinct versions\r\nop_kernel/radius_tiling.h 1 distinct versions\r\nop_kernel/tiling_key_radius.h 1 distinct versions\r\nv596-bdsmall op_kernel/radius.cpp 140591 578a5f72d1078ab46483e2db7076e1da 140591 578a5f72d1078ab46483e2db7076e1da\r\nv596-bdsmall op_host/radius.cpp 11832 13b104cc2f16e289043421e76ae5e657 11832 13b104cc2f16e289043421e76ae5e657\r\nv597-bd20all op_kernel/radius.cpp 140591 578a5f72d1078ab46483e2db7076e1da 140591 578a5f72d1078ab46483e2db7076e1da\r\nv597-bd20all op_host/radius.cpp 10940 5749e253d60a9bc791fa5aad6d0f933a 10940 5749e253d60a9bc791fa5aad6d0f933a\r\nv598-bd20mix op_kernel/radius.cpp 140591 578a5f72d1078ab46483e2db7076e1da 140591 578a5f72d1078ab46483e2db7076e1da\r\nv598-bd20mix op_host/radius.cpp 11832 c1f261b66c703a3f51878656a391cfd0 11832 c1f261b66c703a3f51878656a391cfd0\r\nv599-bdms20 op_kernel/radius.cpp 140591 578a5f72d1078ab46483e2db7076e1da 140591 578a5f72d1078ab46483e2db7076e1da\r\nv599-bdms20 op_host/radius.cpp 11871 e6e612d9ecfa8ef1aadf099cfc33cbdc 11871 e6e612d9ecfa8ef1aadf099cfc33cbdc\r\n--- v596-bdsmall\r\n+++ v598-bd20mix\r\n@@ -144,3 +144,3 @@\r\n         } el
…[截断 10604 字]
```
</details>

**`CALL exec`** 13:12:02

```
// @exec: {"max_output_tokens":2600}
await eval(load("helper"))([
"Get-ChildItem -Force -Directory -Name | Sort-Object",
"rg -n '^' ops/radius/v590-bdstable/op_host/radius.cpp | Select-Object -First 45; rg -n '^' ops/radius/v535-slots/op_host/radius.cpp | Select-Object -Skip 81 -First 8",
`@'
a=[18.637,15.210,71.571,1332.003,929.298,421.578,20.570,18.230]
b=[9.957,7.167,110.171,2620.761,1777.721,814.842,10.340,7.807]
c=[21.497,15.977,71.211,1331.606,928.271,423.568,13.897,13.057]
for i,(x,y,z) in enumerate(zip(a,b,c),1):
    print(i, "597-598 %.3f; 597/598 %.4f; 598/597 %.4f; 596/597 %.4f; midpoint %.3f"%(y-z,y/z,z/y,x/y,(y+z)/2))
'@ | python -B -`,
"rg --files -g '*599*' -g '!*.cpp' -g '!handoff/**' | Select-Object -First 40; rg -n 'tiling->spin|memset|GetTilingData' ops/radius/v596-bdsmall/op_host/radius.cpp ops/radius/v597-bd20all/op_host/radius.cpp ops/radius/v598-bd20mix/op_host/radius.cpp"
])
```

<details><summary><code>OUT</code> 13:12:22</summary>

```
Script completed
Wall time 19.3 seconds
Output:

[48,"exec_command failed: CreateProcess { message: \"Rejected(\\\"Failed to create unified exec process: wait for runner spawn_ready\\\")\" }"]
[49,"exec_command failed: CreateProcess { message: \"Rejected(\\\"Failed to create unified exec process: wait for runner spawn_ready\\\")\" }"]
[50,"exec_command failed: CreateProcess { message: \"Rejected(\\\"Failed to create unified exec process: wait for runner spawn_ready\\\")\" }"]
[51,"exec_command failed: CreateProcess { message: \"Rejected(\\\"Failed to create unified exec process: wait for runner spawn_ready\\\")\" }"]
```
</details>

**`CALL exec`** 13:12:27

```
await eval(load("helper"))([load("cmds")[49]])
```

<details><summary><code>OUT</code> 13:12:29</summary>

```
Script completed
Wall time 2.0 seconds
Output:

[52,{"chunk_id":"fd0245","wall_time_seconds":0.3316873,"exit_code":0,"original_token_count":169,"output":"1 597-598 -11.540; 597/598 0.4632; 598/597 2.1590; 596/597 1.8717; midpoint 15.727\r\n2 597-598 -8.810; 597/598 0.4486; 598/597 2.2292; 596/597 2.1222; midpoint 11.572\r\n3 597-598 38.960; 597/598 1.5471; 598/597 0.6464; 596/597 0.6496; midpoint 90.691\r\n4 597-598 1289.155; 597/598 1.9681; 598/597 0.5081; 596/597 0.5083; midpoint 1976.184\r\n5 597-598 849.450; 597/598 1.9151; 598/597 0.5222; 596/597 0.5227; midpoint 1352.996\r\n6 597-598 391.274; 597/598 1.9238; 598/597 0.5198; 596/597 0.5174; midpoint 619.205\r\n7 597-598 -3.557; 597/598 0.7440; 598/597 1.3440; 596/597 1.9894; midpoint 12.119\r\n8 597-598 -5.250; 597/598 0.5979; 598/597 1.6725; 596/597 2.3351; midpoint 10.432\r\n"}]
```
</details>

**`CALL exec`** 13:12:36

```
await eval(load("helper"))([load("cmds")[47],load("cmds")[48],load("cmds")[50]])
```

<details><summary><code>OUT</code> 13:12:39</summary>

```
Script completed
Wall time 3.6 seconds
Output:

[53,{"chunk_id":"937afd","wall_time_seconds":0.0000029,"exit_code":0,"original_token_count":23,"output":".git\r\n.secret\r\n_aclout\r\n2_roxy\r\nbuild\r\ndata\r\ndocs\r\nhandoff\r\nops\r\nrefs\r\ntemplates\r\ntools\r\n"}]
[54,{"chunk_id":"01e17f","wall_time_seconds":0.3840072,"exit_code":0,"original_token_count":751,"output":"1:// Host侧Tiling实现\r\n2://\r\n3:// [v01] 设计约束（几乎全部来自 AGENTS.md §3/§5）：\r\n4://   1. workspace 严格 0 —— 本算子不需要任何跨核中转，一个字节都不申请。\r\n5://      （线上把 aclrtMalloc 计入算子耗时，实测 +920~1020 µs ⇒ 小用例直接归零）\r\n6://   2. host 侧**不读** ptr_x/ptr_y 的内容（那是一次 D2H 同步，µs 级用例会被它吃掉），\r\n7://      批边界一律在 kernel 里用 GM 标量读 + 二分找。\r\n8://   3. host 侧只做 shape/attr 解析 + 填 tiling 结构体，无循环、无动态分配。\r\n9://   4. blockDim = min(AIV 核数, 查询数)：查询是并行轴，多开的核纯属唤醒浪费。\r\n10:#include \"register/op_def_registry.h\"\r\n11:#include \"tiling/platform/platform_ascendc.h\"\r\n12:\r\n13:#include \"../op_kernel/radius_tiling.h\"\r\n14:#include \"../op_kernel/tiling_key_radius.h\"\r\n15:\r\n16:namespace optiling {\r\n17:    static ge::graphStatus TilingFunc(gert::TilingContext *context) {\r\n18:        auto platform = platform_ascendc::PlatformAscendC(context->GetPlatformInfo());\r\n19:        int32_t num_cores_aiv = platform.GetCoreNumAiv();\r\n20:        if (num_cores_aiv <= 0) {\r\n21:            num_cores_aiv = 1;\r\n22:        }\r\n23:\r\n24:        const gert::StorageShape *shape_x = context->GetInputShape(0);\r\n25:        const gert::StorageShape *shape_y = 
…[截断 2056 字]
```
</details>

**`CALL exec`** 13:12:53

```
// @exec: {"max_output_tokens":2100}
await eval(load("helper"))([
"rg --files --no-ignore build | rg -i '(6b02e[146]|6b02d0ff|bdms20|v599|shots_20261122|2026-11-22)' | Select-Object -First 70",
"rg -n '19:24|6b02d0ff|v599|6b02e6b3' -g '*.json' -g '*.tsv' -g '*.log' -g '*.txt' --no-ignore data build -l | Select-Object -First 55",
"rg -n '^' ops/radius/v598-bd20mix/op_kernel/radius.cpp | Select-Object -Skip 2027 -First 15; rg -n '^\\s*(136|137|138|139)' 2_roxy/BRIEF.md; rg -n 'c3.*[Mm]|M ?[≈=]' build/c3_hunt/REPORT.md | Select-Object -First 15"
])
```

<details><summary><code>OUT</code> 13:13:00</summary>

```
Script completed
Wall time 7.1 seconds
Output:

[56,{"chunk_id":"d4a78e","wall_time_seconds":1.3816321999999999,"exit_code":1,"original_token_count":0,"output":""}]
[57,{"chunk_id":"df27b5","wall_time_seconds":5.0282105,"exit_code":0,"original_token_count":35,"output":"build\\qgrid_csr\\_build_q576.log\r\nbuild\\shots_pending.tsv\r\nbuild\\shots_cache.json\r\nbuild\\shotlog.tsv\r\nbuild\\research\\mining\\live_shots.json\r\n"}]
[58,{"chunk_id":"b02e9e","wall_time_seconds":0.5863587,"exit_code":0,"original_token_count":361,"output":"2028:    __aicore__ inline void SetTiling(const RadiusTilingData &td) {\r\n2029:        td_ = td;\r\n2030:        args_.m = static_cast<int64_t>(td.m);\r\n2031:        args_.k = static_cast<int64_t>(td.k);\r\n2032:        args_.by = static_cast<int64_t>(td.by);\r\n2033:        args_.bx = static_cast<int64_t>(td.bx);\r\n2034:        args_.n = static_cast<int64_t>(td.n);\r\n2035:        args_.r2 = td.r2;\r\n2036:        args_.r = td.r;   // [v202] 门控用原始 r\r\n2037:        // [v84] 平台实测（v83 探针，门控 bx>1，用例 1 bit-exact Pass）：\r\n2038:        //   golden 在用例 2 只填 1890/2400 = 78.75% 的槽 ⇒ 它的窗口**比全量窗窄、比一个 batch 宽**。\r\n2039:        //   v22（全量窗）matched = 2730 = |B∩F| + X，取 |B∩F| ≈ 1890 ⇒ X ≈ 840（44% 的 j 对得上）\r\n2040:        //   ⇒ 同一升序扫描、但左边缘被裁掉 ~半批 ⇒ 列表整体平移，吻合 32-p 的重合率。\r\n2041:        //   唯一同时满足「比全量窄、比批宽、bx==1 时退化为 [0,N) 对用例 1 逐位无操作」的窗口是 [px[b], N)。\r\n2042:        // [v317] seg 门从 `bx > 1` 放宽成 `bx > 1 || by > 1`（其余全部沿用 v314）。\r\n1:# c3 归因与定向打击 —— `build/
…[截断 191 字]
```
</details>

**`CALL exec`** 13:13:09

```
await eval(load("helper"))(["rg -n 'v59[5-9]|6b02d0ff|6b02e' build/shots_pending.tsv | Select-Object -Last 15; rg -n -o '6b02(e1fb|e459|e6b3|d0ff)[a-f0-9]{16}' build/shots_cache.json | Select-Object -Last 10","rg -n 'v599|cap =|single_batch' ops/radius/v599-bdms20/NOTES.md ops/radius/v599-bdms20/op_host/radius.cpp | Select-Object -Last 17; rg -n 'RESULT|git\\(' handoff/gpt/tools/check_scope.py | Select-Object -First 18"])
```

<details><summary><code>OUT</code> 13:13:12</summary>

```
Script completed
Wall time 3.2 seconds
Output:

[59,{"chunk_id":"7e8998","wall_time_seconds":0.000007,"exit_code":0,"original_token_count":111,"output":"242:v586-bdshape\t6b02d0ff85ad43bbe0c225f2\t\t2026-11-22T19:24:46\r\n249:v595-bd40\t6b02e05785ad43bbe0e966ab\t\t2026-11-22T20:30:14\r\n250:v596-bdsmall\t6b02e1fb85ad43bbe0edbe63\t\t2026-11-22T20:37:14\r\n251:v597-bd20all\t6b02e45985ad43bbe0f423a4\t\t2026-11-22T20:47:20\r\n252:v598-bd20mix\t6b02e6b385ad43bbe0fab194\t\t2026-11-22T20:57:22\r\n253:v599-bdms20\t6b02e96c85ad43bbe001fda0\t\t2026-11-22T21:09:00\r\n12386:6b02d0ff85ad43bbe0c225f2\r\n12430:6b02d0ff85ad43bbe0c225f2\r\n"}]
[60,{"chunk_id":"786ced","wall_time_seconds":0.3829226,"exit_code":0,"original_token_count":428,"output":"ops/radius/v599-bdms20/op_host/radius.cpp:100:        const bool single_batch = (bx <= 1 && by <= 1);\r\nops/radius/v599-bdms20/op_host/radius.cpp:101:        const bool tp1_sig = single_batch && ((m * k) == 2400);\r\nops/radius/v599-bdms20/op_host/radius.cpp:102:        if (single_batch && !tp1_sig) {\r\nops/radius/v599-bdms20/op_host/radius.cpp:135:        int32_t cap = block_dim;\r\nops/radius/v599-bdms20/op_host/radius.cpp:143:            cap = 20;\r\nops/radius/v599-bdms20/op_host/radius.cpp:145:            cap = 20;\r\nops/radius/v599-bdms20/op_host/radius.cpp:146:        } else if (single_batch && !tp1_sig && dtype_x == ge::DT_FLOAT16 && d == 2 && k >= 64) {\r\nops/radius/v599-bdms20/op_host/radius.cpp:147:            cap = 16;\r\nops/radius/
…[截断 851 字]
```
</details>

### assistant · 13:13:21

`build/shots_pending.tsv` 已有 `v599` 的提交记录，建议先看这一发的回执，避免重复提交。我也核对了简报里的 MD5：它对应 `op_kernel/radius.cpp` 源文件，包里没有可独立比对的 `.o`。

**`CALL exec`** 13:13:25

```
await eval(load("helper"))([
"rg -n --hidden --no-ignore -l '6b02e96c85ad43bbe001fda0' build data ops/radius/v599-bdms20 2_roxy | Select-Object -First 40",
"rg -n '^' build/shots_pending.tsv | Select-Object -Last 22; rg -n '^' 2_roxy/BRIEF.md | Select-Object -First 46",
"rg -n 'workspace|GetBlockNum|bid / bn|bid \\+ 1\\) / bn|off == 0|td_\\.spin' ops/radius/v598-bd20mix/op_kernel/radius.cpp | Select-Object -Last 13; rg -n 'per.case|逐 Case|逐用例|以 CannJudge' data/statements.md | Select-Object -Last 8"
])
```

<details><summary><code>OUT</code> 13:13:37</summary>

```
Script completed
Wall time 12.1 seconds
Output:

[61,{"chunk_id":"3e021e","wall_time_seconds":10.0061997,"session_id":3636,"original_token_count":7,"output":"build\\shots_pending.tsv\r\n"}]
[62,{"chunk_id":"9a6c62","wall_time_seconds":0.6817668,"exit_code":0,"original_token_count":988,"output":"232:v547-brutevec\t6b02952385ad43bbe02c47a9\t\t2026-11-22T15:09:22\r\n233:v550-seghalf\t6b02a9e785ad43bbe0615557\t\t2026-11-22T16:37:59\r\n234:v563-rev550\t6b02b6e885ad43bbe0814bbf\t\t2026-11-22T17:33:27\r\n235:v567-f2ret\t6b02baec85ad43bbe08a3769\t\t2026-11-22T17:50:36\r\n236:v573-nullprobe\t6b02c22c85ad43bbe09bf341\t\t2026-11-22T18:21:31\r\n237:v578-nullprobe2\t6b02c45585ad43bbe0a15ea7\t\t2026-11-22T18:30:45\r\n238:v579-bd1probe\t6b02c5a585ad43bbe0a4a330\t\t2026-11-22T18:36:20\r\n239:v574-reblood536\t6b02c7c085ad43bbe0a9e2bb\t\t2026-11-22T18:45:21\r\n240:v568-smalls\t6b02cc3a85ad43bbe0b5cecf\t\t2026-11-22T19:04:25\r\n241:v584-bd1full\t6b02cf1d85ad43bbe0bd42e6\t\t2026-11-22T19:16:45\r\n242:v586-bdshape\t6b02d0ff85ad43bbe0c225f2\t\t2026-11-22T19:24:46\r\n243:v587-bd4\t6b02d31785ad43bbe0c71de1\t\t2026-11-22T19:33:42\r\n244:v588-bdsweep\t6b02d4fd85ad43bbe0cbfc48\t\t2026-11-22T19:41:48\r\n245:v589-bdbest\t6b02d6c185ad43bbe0d0cb24\t\t2026-11-22T19:49:20\r\n246:v590-bdstable\t6b02d7d285ad43bbe0d38418\t\t2026-11-22T19:53:53\r\n247:v591-refire\t6b02da3c85ad43bbe0d95d94\t\t2026-11-22T20:04:11\r\n248:v591-refire\t6b02dbee85ad43bbe0dd913c\t\t2026-11-22T20:11:26\r\n249:v595-bd40\t6b02e05785ad43bb
…[截断 3787 字]
```
</details>

**`CALL exec`** 13:13:46

```
const res=await tools.write_stdin({session_id:3636,chars:"",yield_time_ms:1000});text(res);
```

<details><summary><code>OUT</code> 13:13:47</summary>

```
Script completed
Wall time 0.0 seconds
Output:

{"chunk_id":"28f982","wall_time_seconds":0.0000184,"exit_code":0,"original_token_count":0,"output":""}
```
</details>

**`CALL exec`** 13:13:54

```
text(await tools.exec_command({cmd:"$env:PYTHONIOENCODING='utf-8'; python -B handoff/gpt/tools/check_scope.py --check | Select-String '基线时间|越界改动|RESULT|2_roxy' ",yield_time_ms:1000}))
```

<details><summary><code>OUT</code> 13:14:06</summary>

```
Script completed
Wall time 11.5 seconds
Output:

{"chunk_id":"7ecba1","wall_time_seconds":10.0017143,"session_id":64889,"original_token_count":0,"output":""}
```
</details>

**`CALL exec`** 13:14:27

```
const cs=load("cmds");
const cmd=`@'
from pathlib import Path
sources={
"build/research/specialize/REPORT.md":[101,102,103,104,106,112,113,114,115,117,118,122,125],
"ops/radius/v596-bdsmall/NOTES.md":[12,13,14,15,16],
"ops/radius/v587-bd4/NOTES.md":[11,15,16,17,18,19,20,21,22],
"AGENTS.md":[296,623,624],
"ops/radius/v535-slots/NOTES.md":[19,20,21,22,26],
"build/devlab/notes/PORTAL_STATE.md":[348,349,350,354,355],
"ops/radius/v598-bd20mix/op_host/radius.cpp":[19,20,21,35,42,44,56,65,68,83,86,87,88,99,100,101,102,103,104,106,109,112,113,114,135,142,143,144,145,146,147,149,150,151,154,155,198],
"ops/radius/v598-bd20mix/op_kernel/radius_tiling.h":[9,19,22,27,28],
"ops/radius/v598-bd20mix/op_kernel/radius.cpp":[2026,2029,2075,2076,2091,2092,2104,2105,2118,2125,2129,2130,2146,2147,2148,2149,2160,2171,2214,2219,2230,2232,2244,2245,2247,2250,2251],
"ops/radius/v597-bd20all/op_host/radius.cpp":[135,136,137,138],
"ops/radius/v599-bdms20/op_host/radius.cpp":[146,147,148,149,150,153],
"ops/radius/v599-bdms20/NOTES.md":[27,31,32,48,50],
"build/shots_pending.tsv":[242,250,251,252,253],
"build/shotlog.tsv":[260,261,266],
"build/bd40/REPORT.md":[119,123,124],
"build/tabslim/REPORT.md":[115,116],
" …
```

<details><summary><code>OUT</code> 13:14:33</summary>

```
Script completed
Wall time 5.9 seconds
Output:

[0,464]
[1,2584]
[2,674]
[3,9866]
```
</details>

**`CALL exec`** 13:14:39

```
text(await tools.write_stdin({session_id:64889,chars:"",yield_time_ms:1000,max_output_tokens:500}))
```

<details><summary><code>OUT</code> 13:14:39</summary>

```
Script completed
Wall time 0.0 seconds
Output:

{"chunk_id":"628167","wall_time_seconds":0.0000039,"exit_code":1,"original_token_count":39,"output":"\r\n  基线时间 : 2026-11-20T20:19:30+0800\r\n  越界改动           : 198\r\nRESULT: FAIL —— 越界或改了既有源码，整份交付退回。\r\n\r\n\r\n"}
```
</details>

**`CALL exec`** 13:15:05

```
const c=load("cmds");
const groups=[["基线 host 全量匹配",6,0],["包清单、原始字节与 host 差异",40,1],["逐格算术 [UNVERIFIED]，输入取 BRIEF.md:29–36",51,2],["按文件摘出的关键行",63,3]];
let e="# 复核证据\n\n所有路径相对仓库根，命令在 PowerShell 执行。`[UNVERIFIED]` 适用于下文引用的全部历史形状、计时、设备信息及性能预测。字节比较直接读取本地文件，未编译。摘录以文件物理行号为准，`[VT]`、`[BS]` 表示原笔记的控制字符。\n\n";
for(const [title,n,i] of groups){e+=`## ${title}\n\n命令 ${n+1}，原文见末节。\n\n\`\`\`text\n${load("ex"+i)}\n\`\`\`\n\n`}
e+="## 实验回执与范围\n\n`build/shots_pending.tsv:253` 已登记 v599 的 SID 和时刻。检查时 `ops/radius/v599-bdms20/NOTES.md:48–50` 只有时刻占位。命令 61 在 build、data、该包和 2_roxy 中按完整 SID 搜索，当时唯一命中 pending 表。`build/shotlog.tsv:266` 为台账末行。没有查询平台。\n\n首次写文件前运行下列只读检查，旧基线为 2026-11-20T20:19:30+0800，报告 198 项越界，`RESULT: FAIL`。`handoff/gpt/tools/check_scope.py:199–207` 的允许列表没有本任务授权的 `2_roxy/`。本任务只写报告与证据。命令 42 另存了写入前、排除 `2_roxy` 后的 Git 状态摘要用于交付前比对。摘要覆盖 Git 所报告的路径和状态码，无法检测既有脏文件内的进一步改字。\n\n```powershell\n$env:PYTHONIOENCODING='utf-8'; python -B handoff/gpt/tools/check_scope.py --check | Select-String '基线时间|越界改动|RESULT|2_roxy'\n```\n\n## 复核命令原文\n\n第一条读取简报。其后按实际调查顺序编号。命令 48–51 首次遇到进程启动失败，52–55 是成功重试。带 `Select-Object -First` 的探索性检索只供定位。报告采用上文的逐文件摘录及原始代码。\n\n```powershell\nGet-Content -Raw -Encoding UTF8 -LiteralPath '2_r …
```

<details><summary><code>OUT</code> 13:15:17</summary>

```
Script completed
Wall time 11.9 seconds
Output:

[["## 基线 host 全量匹配",5],["## 包清单、原始字节与 host 差异",21],["## 逐格算术 [UNVERIFIED]，输入取 BRIEF.md:29–36",80],["## 按文件摘出的关键行",95],["## 实验回执与范围",285],["## 复核命令原文",295]]
{}
```
</details>

**`CALL exec`** 13:17:17

```
const r=`# v597 与 v598 四个小用例的耗时归因

**结论：小格自己的核数不能解释这次差异。H2 所说的运行状态波动暂居第一，H1 的整次提交按最大块数预分配仍能解释现象。现有数据无法把时间差定位到某个框架调用。** v597 和 v598 给 c1、c2、c7、c8 的请求块数逐格相同。四格分别省了 **11.540、8.810、3.557、5.250 µs** [UNVERIFIED]，只有 c1、c2 相对 v598 快约两倍。最有判别力的是 c2：连 v596 的本格请求也相同。来源：\`2_roxy/BRIEF.md:17–36\`，\`ops/radius/v597-bd20all/op_host/radius.cpp:135–138\`，\`ops/radius/v598-bd20mix/op_host/radius.cpp:142–151\`，\`2_roxy/EVIDENCE.md:80–93\`。

**建议的单变量实验已经登记为 v599。** 现有记录给出 SID \`6b02e96c85ad43bbe001fda0\`，登记时间为 2026-11-22 21:09:00；核对时本地只找到提交记录和预期表。可直接用这发的八格回执按文末判读，无需为同一设计再发一次。来源：\`build/shots_pending.tsv:250–253\`，\`ops/radius/v599-bdms20/NOTES.md:27–33,48–50\`，\`2_roxy/EVIDENCE.md:285–289\`。

下文的判题时间、机型、隐藏形状、设备实际块数及预测均为 **[UNVERIFIED]**，来自已有记录或注明条件的推导。源码行、文件原始字节和下列算术可在本地复核。为缩短引用，H590、H596、H597、H598、H599 分别指 \`ops/radius/{v590-bdstable,v596-bdsmall,v597-bd20all,v598-bd20mix,v599-bdms20}/op_host/radius.cpp\` 中对应的文件，K598 指 \`ops/radius/v598-bd20mix/op_kernel/radius.cpp\`。

## 三发到底改了什么

对四个本地包 v596–v599 的文件清单及原始字节逐项比较，除 NOTES 与 host 源码外，三个 CMakeLists、内核和两份头文件全部一致。简报所列 140591 字节和 MD5 \`578a5f72d1078ab46483e2db7076e1da\` 精确对应 **op_kernel/radius.cpp 源文件**。包清单没有 .o，线上二进制一致性只能标 [UNVERIFIED]。v596→598 唯一执行行是 25→ …
```

<details><summary><code>OUT</code> 13:17:19</summary>

```
Script completed
Wall time 1.7 seconds
Output:

{}
```
</details>

**`CALL exec`** 13:17:32

```
const arr=await Promise.allSettled([
tools.exec_command({cmd:load("cmds")[41]}),
tools.exec_command({cmd:"$env:PYTHONIOENCODING='utf-8'; python -B handoff/gpt/tools/check_scope.py --check | Select-String '基线时间|越界改动|RESULT|2_roxy'",yield_time_ms:1000}),
tools.exec_command({cmd:`@'
from pathlib import Path
p=Path("2_roxy")
print([x.name for x in p.iterdir()])
r=(p/"REPORT.md").read_text("utf-8")
e=(p/"EVIDENCE.md").read_text("utf-8")
for row in range(1,9):
    assert r.count(f"| c{row} |") == 2
for s in ["H1","H2","H3","GetBlockNum","spin","21:09:00","[UNVERIFIED]"]:
    assert s in r
for s in ["**64**","140591","1.9681","192:                .SetTiling", "Get-Content -Raw"]:
    assert s in e
for f in ["REPORT","EVIDENCE"]:
    txt=(p/(f+".md")).read_text("utf-8")
    assert txt.count(chr(96)*3)%2==0
    print(f, len(txt.splitlines()),"lines")
'@ | python -B -X utf8 -`})]);for(const x of arr)text(x.value||x.reason)
```

<details><summary><code>OUT</code> 13:17:45</summary>

```
Script completed
Wall time 13.4 seconds
Output:

{"chunk_id":"c9b6c5","wall_time_seconds":0.0000097,"exit_code":0,"original_token_count":68,"output":"warning: unable to access 'C:\\Users\\Lenovo/.config/git/ignore': Permission denied\nwarning: unable to access 'C:\\Users\\Lenovo/.config/git/ignore': Permission denied\noutside 2_roxy status bytes 25808 sha256 6ff1e2a0dc3731966d8121ef1968ac97bb975405d1c36dd63fa70cac7c75fb0f\r\n"}
{"chunk_id":"6be3f2","wall_time_seconds":10.0027329,"session_id":37566,"original_token_count":0,"output":""}
{"chunk_id":"9e9e26","wall_time_seconds":0.4573778,"exit_code":1,"original_token_count":34,"output":"['BRIEF.md', 'EVIDENCE.md', 'REPORT.md']\r\nTraceback (most recent call last):\r\n  File \"<stdin>\", line 7, in <module>\r\nAssertionError\r\n"}
```
</details>

**`CALL exec`** 13:17:57

```
const rr=await Promise.allSettled([tools.exec_command({cmd:"rg -n '^' ops/radius/v599-bdms20/NOTES.md | Select-Object -Last 34; rg -n '^' build/shots_pending.tsv | Select-Object -Last 5; rg -n '^' build/shotlog.tsv | Select-Object -Last 4"}),tools.exec_command({cmd:`@'
from pathlib import Path
p=Path('2_roxy')
for x in p.glob('*.md'):
    b=x.read_bytes()
    print(x,len(b),b[:65],b.count(b'| c1 |'),b.count(b'| c2 |'),len(b.splitlines()))
'@ | python -B -`}),tools.exec_command({cmd:"Get-ChildItem ops/radius/v60* -Directory -Name | Select-Object -Last 15"})]);for(const z of rr)text(z.value||z.reason)
```

<details><summary><code>OUT</code> 13:18:00</summary>

```
Script completed
Wall time 3.0 seconds
Output:

{"chunk_id":"ecdfe0","wall_time_seconds":0.5353185,"exit_code":0,"original_token_count":788,"output":"17:## §2 这是「用户 H1」的判决实验\r\n18:\r\n19:> **H1（用户提出）**：平台把一次提交当整体放进同一个容器跑完全部 8 个用例 ⇒ 用例之间会相互影响；\r\n20:> 容器级资源可能按「最大 `blockDim`」或「首次 `SetBlockDim`」预分配。\r\n21:> **H2**：µs 级格的耗时里一半是每-launch 框架开销，偶发归零（快窗口），`v597` 只是抽到。\r\n22:\r\n23:`v597`（**全场 20**）与 `v598` 的差别只有两处：**c3 的 20 vs 16**、**ms 三格的 20 vs 默认**。\r\n24:`c2`/`c8` 在三发里 `blockDim` 恒为 20、内核 md5 相同，却读出 `15.210 / 7.167 / 15.977`（c2）\r\n25:⇒ 若这是「用例相互影响」，**那只可能来自 ms 三格或 c3 的 `blockDim` 通过容器级预分配影响到了先跑的 c1/c2**。\r\n26:\r\n27:**本包把 c3 固定在 16（与 `v598` 同），只把 ms 三格压到 20。于是：**\r\n28:\r\n29:| 读数 | 判 |\r\n30:|---|---|\r\n31:| 四个 µs 格回到 **≈10 / 7 / 10 / 8** 且 ms ≈ 2620/1778/815 | **H1 成立（因果）** ⇒ 均分 **≈29.5**（新纪录），且证明「ms 压核」能换来小格翻倍 |\r\n32:| 四个 µs 格回到 **≈21 / 16 / 14 / 13** 且 ms ≈ 2620/1778/815 | **H1 被否** ⇒ `v597` 是快窗口（H2）；均分 ≈21.7 |\r\n33:| 四个 µs 格 ≈10/7/10/8 **且** ms 仍 ≈1331/928/424 | 双赢（不太可能）⇒ 均分 **≈33.5**，立刻定为基线 |\r\n34:\r\n35:**无论哪一种都不掉分**（榜取所有提交里最好的一次，现有最好 = `v597` 的 28.27）。\r\n36:\r\n37:## §3 预登记的算术（先写后读）\r\n38:\r\n39:按同刻 `tbest` µs `[5.130, 4.563, 34.610, 94.302, 72.102, 38.860, 5.197, 4.660]` 与\r\n40:`score = 40.5465/(0.4055+ln(t/tb))`：\r\n41:\r\n42:| 情形 | c1 | c2 | c3 | c4 | c5 | c6 | c7 | c8 | 均分 |\r\n43:|---|---|---|---|---|---|---|---|---|---|\r\n44:| H1 成立（小格快 + ms 慢） | 37.94 | 47.32 | 35.98 | 10.87 | 11.23 | 11.76 | 37.08 | 44.00 | **29.52** |\r\n45:| H2（全部正常 + ms 慢） | 22.06 | 24.4
…[截断 2250 字]
```
</details>

**`CALL exec`** 13:18:09

```
text(await tools.exec_command({cmd:"rg -n '^' ops/radius/v600-c3full/NOTES.md | Select-Object -First 95; git --no-optional-locks status --short --untracked-files=all -- 2_roxy"}))
```

<details><summary><code>OUT</code> 13:18:11</summary>

```
Script completed
Wall time 2.0 seconds
Output:

{"chunk_id":"e49e38","wall_time_seconds":0.4630475,"exit_code":0,"original_token_count":916,"output":"1:# v600-c3full —— 只把 c3 放回默认 40 核，其余与 `v599-bdms20` 逐字节相同\r\n2:\r\n3:## §1 唯一变量\r\n4:\r\n5:- **血统**：`ops/radius/v599-bdms20`，内核 md5 `578A5F72D1078AB46483E2DB7076E1DA`，**内核一字未动**。\r\n6:- **唯一变量**：`op_host/radius.cpp` L147 `cap = 16;` → `cap = block_dim;`（= 不给 c3 设上限 ⇒ 回到默认 40）。\r\n7:\r\n8:| 格 | `v598` | `v599` | **`v600`** |\r\n9:|---|---|---|---|\r\n10:| c1 / c7 | 20 | 20 | 20 |\r\n11:| c2 / c8 | 20 | 20 | 20 |\r\n12:| **c3** | 16 | 16 | **40（默认）** |\r\n13:| **c4 / c5 / c6** | 默认 40 | **20** | **20** |\r\n14:\r\n15:## §2 为什么发这一发（`v597 / v599` 揭出来的真相）\r\n16:\r\n17:**先撤回我 21:00 写的「快窗口」判决。** `v599` 与 `v597` **有效配置相同（八格全部 ≤20）**，读数复现到 0.3%：\r\n18:\r\n19:| 格 | `v597`（全 20） | `v599`（c3=16、ms=20、小格 20） | 复现差 |\r\n20:|---|---|---|---|\r\n21:| c1 | 9.957 | 9.885 | −0.7% |\r\n22:| c2 | 7.167 | 6.804 | −5.1% |\r\n23:| c3 | 110.171 | 109.175 | −0.9% |\r\n24:| c4 | 2620.761 | 2620.298 | −0.02% |\r\n25:| c5 | 1777.721 | 1777.423 | −0.02% |\r\n26:| c6 | 814.842 | 814.849 | **+0.001%** |\r\n27:| c7 | 10.340 | 10.258 | −0.8% |\r\n28:| c8 | 7.807 | 7.278 | −6.8% |\r\n29:\r\n30:⇒ **不是抽签，是可复现的配置效应。** 四发提交的完美分离变量是 **ms 三格的 `blockDim`**：\r\n31:\r\n32:| 发 | ms 三格 | c1/c2/c7/c8 | c3（16） | 判 |\r\n33:|---|---|---|---|---|\r\n34:| `v590` | 40 | 17.7/14.8/—/20.4 | ~71 | 常态 |\r\n35:| `v595` | 40 | 19.3/17.6/15.2/13.5 | 72.8 | 常态 |\r\n36:| `v596` | 40 | 18.
…[截断 1556 字]
```
</details>

### assistant · 13:18:23

交付前复核时，新出现的 `v600` 笔记补录了 `v599` 的八格读数。四个小格再次接近 `v597`，而 c3 在请求块数仍为 16 时从 71.211 升到 109.175 µs。我会据此调整假设排序，并保留原先对 c3 的预测，让这次预测偏差可核对。

**`CALL exec`** 13:18:23

```
text(await tools.write_stdin({session_id:37566,chars:"",yield_time_ms:1000,max_output_tokens:600}))
```

<details><summary><code>OUT</code> 13:18:23</summary>

```
Script completed
Wall time 0.0 seconds
Output:

{"chunk_id":"d6c992","wall_time_seconds":0.000005,"exit_code":1,"original_token_count":39,"output":"\r\n  基线时间 : 2026-11-20T20:19:30+0800\r\n  越界改动           : 200\r\nRESULT: FAIL —— 越界或改了既有源码，整份交付退回。\r\n\r\n\r\n"}
```
</details>

**`CALL exec`** 13:18:34

```
const more=[
"rg -n '60800|60,800|60 800' build docs ops/radius -g '*.md' --max-columns 340 | Select-String 'c3|950|K=64|m·k' | Select-Object -First 35",
"rg -n '^' ops/radius/v600-c3full/NOTES.md | Select-Object -First 62; rg -n 'cap = block_dim|cap = 20|SetBlockDim' ops/radius/v600-c3full/op_host/radius.cpp",
"rg -n '9\\.885|109\\.175' build/shots_cache.json build/shotlog.tsv ops/radius/v59{8,9}*/NOTES.md".replace("ops/radius/v59{8,9}*/NOTES.md","ops/radius/v598-bd20mix/NOTES.md ops/radius/v599-bdms20/NOTES.md"),
"Get-ChildItem ops/radius -Directory -Name | Where-Object { $_ -match '^v6\\d\\d-' } | Sort-Object"]
const vals=await Promise.allSettled(more.map(cmd=>tools.exec_command({cmd,max_output_tokens:1350})));store("newcmd",more);for(const v of vals)text(v.value||v.reason)
```

<details><summary><code>OUT</code> 13:18:39</summary>

```
Script completed
Wall time 5.2 seconds
Output:

{"chunk_id":"6baac1","wall_time_seconds":0.0000052,"exit_code":0,"original_token_count":57,"output":"\r\nops/radius\\v600-c3full\\NOTES.md:42:关键的一条：`c3` 在 `v598` 与 `v599` 里 **`blockDim` 都是 16**（L146 分支对 c3 成立：fp16 ∧ d=2 ∧ k=64\r\n ∧ 单批 ∧ `m·k=60800≠2400` ⇒ `tp1_sig` 假），\r\n\r\n\r\n"}
{"chunk_id":"8f63a1","wall_time_seconds":0.0000027,"exit_code":0,"original_token_count":918,"output":"1:# v600-c3full —— 只把 c3 放回默认 40 核，其余与 `v599-bdms20` 逐字节相同\r\n2:\r\n3:## §1 唯一变量\r\n4:\r\n5:- **血统**：`ops/radius/v599-bdms20`，内核 md5 `578A5F72D1078AB46483E2DB7076E1DA`，**内核一字未动**。\r\n6:- **唯一变量**：`op_host/radius.cpp` L147 `cap = 16;` → `cap = block_dim;`（= 不给 c3 设上限 ⇒ 回到默认 40）。\r\n7:\r\n8:| 格 | `v598` | `v599` | **`v600`** |\r\n9:|---|---|---|---|\r\n10:| c1 / c7 | 20 | 20 | 20 |\r\n11:| c2 / c8 | 20 | 20 | 20 |\r\n12:| **c3** | 16 | 16 | **40（默认）** |\r\n13:| **c4 / c5 / c6** | 默认 40 | **20** | **20** |\r\n14:\r\n15:## §2 为什么发这一发（`v597 / v599` 揭出来的真相）\r\n16:\r\n17:**先撤回我 21:00 写的「快窗口」判决。** `v599` 与 `v597` **有效配置相同（八格全部 ≤20）**，读数复现到 0.3%：\r\n18:\r\n19:| 格 | `v597`（全 20） | `v599`（c3=16、ms=20、小格 20） | 复现差 |\r\n20:|---|---|---|---|\r\n21:| c1 | 9.957 | 9.885 | −0.7% |\r\n22:| c2 | 7.167 | 6.804 | −5.1% |\r\n23:| c3 | 110.171 | 109.175 | −0.9% |\r\n24:| c4 | 2620.761 | 2620.298 | −0.02% |\r\n25:| c5 | 1777.721 | 1777.423 | −0.02% |\r\n26:| c6 | 814.842 | 814.849 | **+0.001%** |\r\n27:| c7 | 10.340 | 10.258 | −0.8% |\r\n28:| c8 | 7.807 | 7.278 | −6.8% |\r
…[截断 2049 字]
```
</details>

**`CALL exec`** 13:19:31

```
const rr=await tools.exec_command({cmd:"Get-Content -Raw -Encoding utf8 -LiteralPath '2_roxy/REPORT.md'",max_output_tokens:10500});const t=rr.output.replaceAll("\r","").trimEnd();
let u=t.split("\n").map(l=>l.startsWith("**结论：")? "**四个小格变快，与同一提交里 c4–c6 的块数上限更吻合。H1 的跨用例配置效应排第一；具体是否同一容器、是否按最大 B 预分配，仍待运行轨迹确认。** [UNVERIFIED] 现成的单变量对照 v598→v599 只把 c4–c6 压到 20。四个小格自身请求保持 20，c1/c2/c7/c8 却从 21.497/15.977/13.897/13.057 回到 **9.885/6.804/10.258/7.278 µs**。更能区分解释的是 c3：两发自身都请求 16，耗时却从 **71.211 升至 109.175 µs（+53.3%）**。单纯减去一笔公共启动开销无法同时解释方向相反的变化。来源：`ops/radius/v598-bd20mix/NOTES.md:63–75`，`ops/radius/v599-bdms20/op_host/radius.cpp:142–153`，`ops/radius/v600-c3full/NOTES.md:19–28,39–43`。":l.startsWith("**建议的单变量实验")?"**无需重复提交 v599。** 本地 pending 表将其登记为 `6b02e96c85ad43bbe001fda0`（2026-11-22 21:09:00）。v599 自己的笔记只填了时刻占位，后继包 v600 的笔记列出了八格结果。下文把原先的八格预测与这份后补记录并列；所有判断均来自本地材料。来源：`build/shots_pending.tsv:250–253`，`ops/radius/v599-bdms20/NOTES.md:42–50`，`ops/radius/v600-c3full/NOTES.md:15–28`。":l.startsWith("² 下限")?l.replace("c3 的“≈950”是估计。","c3 的“≈950”是原包估计；后继 `ops/radius/v600-c3full/NOTES.md:42` 声称 k=64、m·k=60800（即 m=950），该行未给出独立的精确形状测量，表中保留可复核范围。"):l).join("\n");
let a=u.indexOf("1. **H2"),b=u.indexOf("3. ** …
```

<details><summary><code>OUT</code> 13:19:34</summary>

```
Script completed
Wall time 3.3 seconds
Output:

{}
```
</details>

**`CALL exec`** 13:19:54

```
const e=load("paperEvidence").trimEnd();const last=e.split("\n").slice(-3).join("\n");
const addition=`
## 交付前补录：v599 已有跨包读数 [UNVERIFIED]

前面的完整 SID 搜索只命中 pending 表。随后工作区出现后继包 v600；它按包名记录 v599，不含 v599 的完整 SID。实际八格引用以该文件第 19–28 行为准。本文没有调用平台或设备。

\`\`\`text
ops/radius/v600-c3full/NOTES.md
19: | 格 | v597（全 20） | v599（c3=16、ms=20、小格 20） | 复现差 |
21: c1    9.957      9.885
22: c2    7.167      6.804
23: c3  110.171    109.175
24: c4 2620.761   2620.298
25: c5 1777.721   1777.423
26: c6  814.842    814.849
27: c7   10.340     10.258
28: c8    7.807      7.278
42: 笔记给出 c3 的 k=64、m·k=60800。对照 v596 笔记第 16 行只给 m≈950。

ops/radius/v600-c3full/op_host/radius.cpp
147:            cap = block_dim;   // c3: 不压核（回到默认 40）
149:            cap = 20;
153:        context->SetBlockDim(block_dim);
\`\`\`

补录时的只读命令原文：

${load("newcmd").map(v=>"```powershell\n"+v+"\n```").join("\n\n")}

边界脚本在写入前报 198 项，写入两份文档后报 200 项、RESULT: FAIL。两次采用同一条 --check 命令（见上文）。排除 2_roxy 的 Git 状态摘要也由 25432 字节变为 25808 字节，期间观察到了 v600-c3full，因此不能给整棵共享工作树签发 SCOPE OK。此次写操作目标只有 2_roxy/EVIDENCE.md 与 2_roxy/REPORT.md。`;
text(await tools.apply_patch("*** Begin Patch\n*** Update File: 2_roxy/EVIDENCE.md\n@@\n"+last.split("\n").map(x=>" "+x).jo …
```

<details><summary><code>OUT</code> 13:19:56</summary>

```
Script completed
Wall time 1.8 seconds
Output:

{}
```
</details>

**`CALL exec`** 13:20:07

```
text(await tools.exec_command({cmd:`@'
from pathlib import Path
import re
p=Path('2_roxy')
r=(p/'REPORT.md').read_text('utf-8')
e=(p/'EVIDENCE.md').read_text('utf-8')
assert all(len(re.findall(rf'^\\| c{i} \\|',r,re.M))==2 for i in range(1,9))
assert all(s in r for s in ['109.175','9.885','71.211','H1','H2','H3','GetBlockNum','spin','21:09:00','[UNVERIFIED]'])
assert all(s in e for s in ['**64**','140591','1.9681','192:                .SetTiling','9.885','109.175','RESULT: FAIL'])
assert all(f.count(chr(96)*3)%2==0 for f in [r,e])
for f in [r,e]:
    print(len(f.splitlines()),len(f.encode('utf-8')),'validated')
print([x.name for x in p.iterdir()])
'@ | python -B -X utf8 -`}))
```

<details><summary><code>OUT</code> 13:20:09</summary>

```
Script completed
Wall time 2.0 seconds
Output:

{"chunk_id":"3a3266","wall_time_seconds":0.3906709,"exit_code":0,"original_token_count":21,"output":"102 14806 validated\r\n787 32687 validated\r\n['BRIEF.md', 'EVIDENCE.md', 'REPORT.md']\r\n"}
```
</details>

### assistant · 13:20:27

已完成 [REPORT.md](D:/cann_gcc_2026_mfg/2_roxy/REPORT.md) 和 [EVIDENCE.md](D:/cann_gcc_2026_mfg/2_roxy/EVIDENCE.md)。

**现有证据更支持 H1 的跨用例配置效应。** 简报建议的单变量实验已有 `v599` 记录，无需重复提交。相对 `v598`，它只把 c4–c6 的块数上限压到 20。四个小格自身仍请求 20 块，却全部回到 `v597` 的快档。更有判别力的是 c3：两发都请求 16 块，耗时反而从 **71.211 升至 109.175 µs（+53.3%）**。这组反向变化很难只用“每次启动少了一笔固定开销”解释。[UNVERIFIED，读数来自后继包笔记](D:/cann_gcc_2026_mfg/ops/radius/v600-c3full/NOTES.md:19)

源码核对确认，块数参与设备写回切分，但没有进入显式 tiling 字段、`qblk` 或 workspace 大小。现有记录仍无法确定平台是否共用容器，以及是否按整次提交的最大块数预分配资源。

本次仅写入上述两份文档，未提交判题或访问 NPU/devlab。旧范围检查在写入前已报 198 项，交付时为 200 项，未取得 `SCOPE OK`。

**`完成` 13:20:27**：已完成 [REPORT.md](D:/cann_gcc_2026_mfg/2_roxy/REPORT.md) 和 [EVIDENCE.md](D:/cann_gcc_2026_mfg/2_roxy/EVIDENCE.md)。

**现有证据更支持 H1 的跨用例配置效应。** 简报建议的单变量实验已有 `v599` 记录，无需重复提交。相对 `v598`，它只把 c4–c6 的块数上限压到 20。四个小格自身仍请求 20 块，却全部回到 `v597` 的快档。更有判别力的是 c3：两发都请求 16 块，耗时反而从 **71.211 升至 109.175 µs（+53.3%）**。这组反向变化很难只用“每次启动少了一笔固定开销”解释。[UNVERIFIED，读数来自后继包笔记](D:/cann_gcc_2026_mfg/ops/radius/v600-c3full/NOTES.md:19)

