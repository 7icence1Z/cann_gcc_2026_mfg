# SBOM —— `ops/radius/v328-vecgate-fp16` 与验证物料

生成方式：`python -B build/research/fp16gate/sbom.py`（实时算 md5，输出 `sbom_report.txt` / `sbom.log`，`exit=0`）。
本文件是那份报告的**人读摘要**；一切数字以脚本的实时输出为准（本文件里的 md5 是 2026-11-20 01:5x 的快照）。

---

## 1. 包内 9 个文件（8 个上传文件 + NOTES）

| 文件 | 字节 | md5 | 与 `v327-vecgate3` |
|---|---|---|---|
| `CMakeLists.txt` | 390 | `4B962BF68579A72538511404C5EE7EBF` | **相同** |
| `README.md` | 391 | `3C478C6942438C923034115991C73624` | **相同** |
| `op_host/CMakeLists.txt` | 599 | `8FE847F485347A13C04F6FACA721C014` | **相同**（自带 `CRLF=24`，源件即如此） |
| `op_host/radius.cpp` | 8842 | `8C80F94C845FDD5418C2F08B4BF946E2` | **相同** |
| `op_kernel/CMakeLists.txt` | 293 | `A24F638F4D4A7BCC75A0C6B287D9DC67` | **相同** |
| `op_kernel/radius.cpp` | 72323 | `A386C76D4869CD1289E0D884E90DE92A` | **只插入 191 行**（0 删 / 0 改） |
| `op_kernel/radius_tiling.h` | 1562 | `1036A15004028CF2B3069319C56A7618` | **相同** |
| `op_kernel/tiling_key_radius.h` | 322 | `617ECDA0A215F355F7493123EB2FEFC3` | **相同** |
| `NOTES.md` | —（会被后续编辑改写，不入表） | — | **新增内容** |

**8 个上传文件合计 84722 B**（编译悬崖 390 KB ⇒ 余量 4.6×）。
`op_kernel/radius.cpp` 的 `CRLF = 0`、裸 `CR = 0`、控制字符 = 0；`NOTES.md` 同。
两处插入：v327 `L690` 后 +182 行（`RadiusVecGateScanHalf<DD>`，v328 `L720-872`）、
v327 `L702` 后 +9 行（fp16 分派，v328 `L892-895`）。

### 1.1 不是"改过"的三处（免得被当成回归）

- `op_host/CMakeLists.txt` 的 24 个 CRLF 是**复制件自带**（与 v327 逐字节相同，v327 已过门禁）。
- `radius.cpp` 里 fp32 段的 `[v327-fix2]` 注释块是**从当前 v327 同步来的**（不是我的改动）；
  fp32 函数体 md5 `F6E96C4F9989FF9B49C5A3434B3F21A1` 两侧相同。
- 新函数里的 `#endif // RADIUS_HAVE_VEC` 位置变化是"插入点恰好在该行之前"的副产物，不是删改。

---

## 2. 验证物料（`build/research/fp16gate/`）

### 2.1 脚本（可复算，全部 `exit=0`）

| 脚本 | 字节 | md5 | 作用 | 产出 |
|---|---|---|---|---|
| `sbom.py` | 7675 | `61911A00DDE95C30ECB81268389DEC1E` | 本文件 §1 的差异审计 + 只插入断言 + CRLF/控制字符 | `sbom_report.txt` / `sbom.log` |
| `ab.py` | 13131 | `5423E7B5CEF5C08DD42D3D463AB089D0` | 4 列 × 17 用例 × 4 host 组合 = 68 对拍点逐字节比较 | `ab_report.txt` / `ab.log` / `_out/` |
| `fp32_probe.py` | 7431 | `17C4FD12C3E1ED356A4B8CBC215378CF` | `tt` 跨查询过滤器缺陷的构造性证明（还原该行 ⇒ DIFF） | `fp32_probe_report.txt` |
| `gate_margin.py` | 8190 | `E048BCFD797F3AD5417113440E64E81C` | 门余量的代数判别式 + 65536 位型 δ + 400 万三元组反例搜索 | `gate_margin_report.txt` / `gate_margin.log` |
| `decode65536.py` | 4672 | `C197B8A5091A6D9B76247E875BAD3DD0` | 把**包内** `RadiusHalf2Float` 编进去，穷举 65536 位型比 numpy | `decode65536_report.txt` |

### 2.2 CPU 桩（本地唯一能"看见"向量段的东西）

| 文件 | 字节 | md5 | 说明 |
|---|---|---|---|
| `shim_fp16.h` | 11876 | `2EDB50EE0528699CAF024DFE64D45396` | `build/vec_shim.h` 的私有副本 + 3 处扩写：① `RoundMode`/`half`/`Cast` 双向（受 `FPGATE_FLUSH` 控制是否冲次正规）② 计数形态 `WholeReduceMax` ③ 落点计数与 `FPGATE_LAND`（默认 8，可设 2） |
| `sim_driver.cpp` | 7559 | `F6CE11EF7D23DE01AA42C7F6E9DD1165` | 单列驱动 `sim <case.txt> <out.txt> <col> [bn] [qblk] [probe] [bhead]`；镜像 `radius_hostsim.run_kernel` 的快路参数 |

### 2.3 运行产物（可重建，不入版本控制语义）

- `_tu_*.cpp` / `*.exe`：`ab.py` / `fp32_probe.py` / `decode65536.py` 每次运行都会重编，**不是源**。
- `_out/`：300 个对拍输出文件（4 列 × 17 用例 × 4 组合 + fp32 3 条基线的 `E / row0 / row1`）。
- 日志：`sbom.log`、`ab.log`、`fp32_probe.log`、`gate_margin.log`、`decode65536.log`、`pre_submit.log`。

### 2.4 复算（全部一条命令）

```
cd D:\cann_gcc_2026_mfg ; $env:PYTHONIOENCODING='utf-8'
python -B build/research/fp16gate/sbom.py
python -B build/research/fp16gate/ab.py
python -B build/research/fp16gate/fp32_probe.py
python -B build/research/fp16gate/gate_margin.py
python -B build/research/fp16gate/decode65536.py
python -B tools/pre_submit.py ops/radius/v328-vecgate-fp16 --base ops/radius/v325-multiplex
```

---

## 3. 环境（复算时对齐）

| 项 | 值 |
|---|---|
| 编译器 | `C:\mingw64\bin\g++.exe`，`-O2 -std=c++17 -w`（仓库无 `cl`/`clang`） |
| Python | `python -B`，`PYTHONIOENCODING=utf-8`（控制台默认 GBK，会炸 `⇒`） |
| 文本 | UTF-8 + LF（`newline='\n'`）；写完必须数 `\r\n == 0` |
| 桩语义 | 3 种（落点 `2r` / 落点 `8r` / 冲次正规），**输出逐字节相同** |

---

## 4. 与既有的同名物料的区别（别拿错文件）

- `build/vec_shim.h`：本包 `shim_fp16.h` 的**上游**，没有 `half`/`Cast`/计数形态 `WholeReduceMax`（只读源）。
- `build/research/halfdecode/decode65536.py`：既有脚本，验的是"fp16 位型库"；本包 `decode65536.py` 验的是
  **本包 CORE 段里的 `RadiusHalf2Float` 本体**（结论：位级不一致 0/65536）。
- `build/research/vecseg/xcheck.py`：同类对拍脚本的模板来源（`REF.dump_case` + `SIM.extract_core` + `g++ -O2`），
  本包 `ab.py` 复用了它的骨架。
