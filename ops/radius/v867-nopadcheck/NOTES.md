# v867-nopadcheck

- **血统**：`v848-clamp-gridpair`（134 104 B，md5 `1E7E00167D5DD706CEC44EC74213F31D`）
  本包 135 790 B，md5 `E8EE8404370ACC0FBF8B624023CCAFE9`，CRLF 0。
- **唯一变量**：`op_kernel/radius.cpp` 的 `RadiusCellExact` 快路径把「64 次标量干跑校验」降到 7 次。
  配套一处**使其成立**的填充改动（同一件事的两半，不可拆，拆了就不成立）：

  1. `RadiusCellGroup` 填充槽（原只 `packed(3) = -1.0f`）改为**同时把坐标填 FAR `1e30f`**。
     原版坐标是上一 packet 的残留 ⇒ 距离可能 ≤ `r2` 而蒙过掩码 ⇒ 所以下行必须逐个判 `id >= 0`。
     填 FAR 后距离 ≈ 1e60 → `+INF` > `r2` ⇒ **结构上进不了掩码**。
  2. 快路径校验：`kk` 次逐读（`k=64` ⇒ 64 × 7.4 ≈ **474 cycle/查询**）→
     ① 只读**末位** `ids[kk-1]` 判非负（升序 ⇒ 前 kk 个全非负）；
     ② `ignSame` 时 `id == i` 在升序表里至多出现一次 ⇒ **二分 ≤ 8 次**代替 kk 次。

- **为什么不是已闭方向**：不在 §0.5 任何一条内。这是**每查询定长串行块**的削减，不是滤波/格数/写端整族。
  实测依据（本机真语义 shim 计数器，`build/_count_cells.py` + `build/_count_path867.py`）：
  - 每查询只属 **1 格**（`rows == m`），每核 **2 遍全量扫描**（`nc=80`）；
  - 判题密度下首包 `used` 被 `u.packet(2048)` 顶满 ⇒ 每次 exact 都走**快路径**（`fast=6000/6000`）；
  - 快路径里 `ok` 的校验开销与 `nh` 无关、恒为 `kk` 次 ⇒ 正是 v848 每查询 `F ≈ 1968 cycle` 里的一项。

- **预期增益**（预登记）：`F` 减 ≈ 460 cycle/查询 ⇒ c4 `639.6 → ~490 µs`、c5 `302.6 → ~232`、c6 `395 → ~303`，
  折算均分 **+0.8 ~ +1.0**；µs 四格不进 cells 臂（`armWorth` 判据）⇒ 预期不动。
- **反证条件**：若 c4/c5/c6 与 v848 同窗口比**劣于 −2%**，则「快路径逐读校验是真实成本项」被否，
  该项从 `F` 分解里划掉（需回头改测 `Cast`/`DMA`/`PipeBarrier` 三项）。

- **等价性**：`build/_suite_cells.py` **8/8 A==B PASS**（含 `ign` 开/关、`k=16/64/128`、D=2/3、fp16）；
  `build/_suite_vec.py` **29/29 PASS**；`build/_prefire_check.py --parent=v848` ⇒ `[OK] 0 err / 0 warn`。
  快路径与二分**被执行过**（`ign-dense`：`fast=20000 ok=19810 bis=20000`，190 条由二分正确拒绝）。
- **sid**：`6b06457085ad43bbe06ba30d`（见 `build/shotlog.tsv`）。
