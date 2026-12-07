# `v2281-c3-runsort` —— 世界 B 破局：逐查询 **256-lane** 硬件排序

**sid：未发**（未提交平台）。母包：`ops/radius/v2265-c5-postS-ign`（整目录复制）。
配套：`v2281b-probe-nospok`、`v2281c-probe-all256` = **本地探针包，永不提交**。

---

## 1. T90 判别结论，以及由此**作废我自己 Blueprint 的一条**

T90（`v2280`，sid `6b1087e585ad43bbe0cdc297`）读回：c3 = **66.949 µs**、c2 = 6.787（新纪录）、
c1/c7 = 7.553/7.743（D=3 24 字 `GatherMask` **不兑现**，已退役、本包不继承）。

⇒ `postS` 对 c3 是 no-op（66.949 ≈ 66.1 母档），c3 62 µs 级的差异**在 `spOK` 臂根本没进**：
`spNmax < al64 = 576`。

**Blueprint §5 里"逐 run 排池 ⇒ `al64 = 192 ≤ 256` ⇒ 激活 `spOK`/`Sort32`"这一条，本包明确放弃 —— 它在语义上不可能成立**：
c3 一条查询的邻域是 **9 格**（DD=2：`dy ∈ {-1,0,1}` × 3 个 x 相邻格，`csr` 池装填约 L4941-4959），
`real ≈ 9 × 64 = 576` ⇒ **`al64 = 576` 是"一条查询需要多少 lane"的真值**，不是可压缩常数。拆成 3 个 run（192/run）后，
每个 run 内部只对**本 run 的 j** 有序，而契约要的是**全局 j 升序前 K** ⇒ 批量臂"一次 `GatherMask` 直接出升序"失效，
还得逐查询归并 3 条有序串 ⇒ 比现状更贵。**请以本节为准，作废 Blueprint §5 的那条。**

---

## 2. 唯一性能变量（`op_kernel/radius.cpp`，新增 L5356-5399 分支 + L5288/5289 两行）

`!spOK` 的逐查询臂里，命中后排序的上限从 **96 lane** 抬到 **256 lane**：

```cpp
// 母包 v2265 L5298 的 96-lane 向量排序之后新增：
} else if (spCal && (!a.ignSame) && (nhx > 96) && (nhx <= 256) &&
           ((nhx + 31) / 32) * 32 - nhx + (((nhx < (int32_t)kk) ? nhx : (int32_t)kk) + 7) / 8 * 8 <= 256) {
    RadiusSort256<DD>(u, qkf, qpl.ReinterpretCast<uint32_t>());      // Sort32(8 组) + 3×MrgSort
    Gather(rw, u.spA.ReinterpretCast<int32_t>(), u.off8…, spPbase + 8 * g0q, nc8);
}
```

- 键 = `-j`、payload = `j`、幽灵 = `+1.0f`（`-1.0f` 预填后 `Muls(-1)`）、毒值 = `-1e30f`
  ⇒ 降序后 `[g0q, g0q + nhx) = j 升序前 nhx 个`，与 96-lane 分支**同一套代数**（`g0q = pad32 - nhx`，`Gather` 基址 `8*g0q`）。
- 选址：`qsArm` 臂里 `u.dd` / `u.spA` / `u.spB` 全空闲（`postS`、整池排序只属于 `spOK` 臂）⇒
  键 `u.dd[0,256)`、payload = `u.dd` 的 int32 视图 `[256,512)`、排序输出 `u.spA[0,512)`（`RadiusSort256` 内定）。
- 另两行：`Duplicate(u.hits…, -1.0f, 96u)` → **`256u`**（幽灵键窗口必须盖住 256 排序窗口）；
  该预填的守卫从 `if (qsArm)` → **`if (spCal)`**（理由见下）。

### 2.1 为什么门是 `spCal` 而不是 `qsArm`（本包最关键的一个决定）

`RadiusSortCalib` 的执行顺序是：**先**做 `RadiusSort256` 全量自检（256 对逐对校验）→ 再跑 96 腿 → 再跑 1024 腿
（`radius.cpp` L3866-3901）。于是判题机上只有两种世界分不清：

| 世界 | 256 自检 | 96 腿 | `spCal` | `spNmax` | `qsArm` | c3 现状 |
|---|---|---|---|---|---|---|
| ① | 过 | 过 | true | **256**（1024 腿挂） | **true** | 96-lane / 标量 |
| ② | 过 | **挂** | true | 256（96 腿挂即返回） | **false** | **全部标量** |

T90 只能告诉我们 `spNmax < 576`（⇒ `{0, 256}`），**分不清 ① 与 ②**。
- 门写 `qsArm`：落到 ② 就又是 no-op（v2280 的覆辙，白烧一发）。
- 门写 `spCal`：两种世界都覆盖；**安全性不变**，因为 `spCal == true` 的定义就是"这台机器上 `RadiusSort256` 全量自检通过"。
- 若 256 自检本身挂（`spCal = false`，`spNmax = 0`）⇒ 新分支不执行、与现状逐字节同 ⇒ 仍是 no-op，但那种机器上母包的
  `spOK` 也已经全灭，是另一个世界 C，本包不赌。
- `(!a.ignSame)` 必须显式写：标量路会跳 `j == qi`，256-lane 排序不会（母包 `qsWant` 里原本含 `!ignSame`，换成 `spCal` 后要自己带上）。

字节：kernel **347 445 B** / md5 `870a8d346782a6a4d1d1835df361cdb6`；4 文件合计 **375 238 B**（上限 389 000）。

---

## 3. 为什么这条 256-lane 排序不是"没上过机器的发明"

`RadiusSortCalib` **第一步**就是调 `RadiusSort256`（8 组 `Sort32` + 3 次 `MrgSort`）并对 256 对逐对校验，
**任一不通过就 `return 0`** ⇒ `spCal = false` ⇒ 所有 `spOK` 全灭。而判题机上 c4/c5 的整池排序（`spOK` 臂）
是**在跑**的（c5 的 `postS` 收益、c4 的 13.81× 档都是这条臂的产物）⇒ **`spCal = true` 在判题机上被间接证实**
⇒ 我在逐查询臂里调用的 `RadiusSort256` 就是**判题机已经通过自检的同一个函数**，不是新发明的排序。
（这一条是推理链，不是直接读数 —— 若 T91 出现 c3 之外的格回归，先怀疑它。）

---

## 4. 本地门禁（`build/v2202_suite/run_suite.py`，34 用例，golden 逐字节）

| 包 | 用途 | 结果 | c3（b40） | 其它 |
|---|---|---|---|---|
| `v2281-c3-runsort` | **交付** | **34/34 PASS** | `sort32=120 mrg=600 poolG=0`（= 纯 calib ⇒ 新分支本地**未执行**） | — |
| `v2281b-probe-nospok` | 强制 `spOK=false`（判题世界 B 的臂） | **34/34 PASS** | `sort32=507 mrg=987`（+387/+387 = 387 条查询走 96-lane） | — |
| `v2281c-probe-all256` | 再把 96-lane 停用、256 分支全接 ⇒ **每条查询都走 256-lane** | **34/34 PASS** | `sort32=627 mrg=2121`（+507 / +1521 = **507×3** ⇒ 每条查询一次三级归并） | c4 `562/1926`、c6 `3909/11955` 也走 256-lane 且 golden 通过 |

⇒ ① 新分支**语义**被 golden 逐字节证实（探针 c 上 c3 **507/507 条查询**、c4/c6 也过）；
② 覆盖到的 `pad32 ∈ {32,…,128}`（本地 `nh ≤ 96`）；`nhx ∈ (96,256]`（`pad32 = 160…256`）**本地无 fixture 能造**，
   靠 §3 的"判题机已验证同一函数"兜底 —— **这是本包唯一的未验面，必须披露**；
③ 交付包本地计数与母包逐格相同是**预期**（本机 `RadiusSortCalib` 四条腿全过 ⇒ `spOK = true` ⇒ c3 走批量臂），
   不是"改动没生效"：探针 b/c 就是专门破这个盲点（AGENTS.md §9-⑳ 的盲区）。

---

## 5. 预期与判据（`[UNVERIFIED]`）

- 机制：c3 上 `nhx > 96` 的查询从「标量插入排序（逐命中 `hits.GetValue` + 最多 `kk = 64` 次移位，每次 UB 标量 7.4 cyc）」
  变成「1×Sort32(8 组) + 3×MrgSort + 1×Gather」⇒ 单查询从 `O(nh·kk)` 标量级降到几百 cycle 向量级。
- **主判据：c3 ≤ 63.0 µs**（T90 = 66.949；`tbest = 31.851`；+0.5 均分需 ≤ 54.8）。
- 副判据：8/8 Pass；c1/c2/c7/c8、c4/c5/c6 逐格退化 ≤ 1 %（本分支只在 `!spOK ∧ !ignSame ∧ 96 < nhx ≤ 256` 触发：
  c4/c5 在 `spOK` 臂、c6 `al64` 小且 `spOK`、c1/c2/c7/c8 无 CSR ⇒ 都不该进来）。
- **反证/回滚**：任一格 WA/RE；或 c3 ≥ 66.0（⇒ `nh ≤ 96` 是判题真相，机制空转）；或 c3 恰好不动而其它格全不动
  （⇒ `spCal = false`，世界 C）。

## 6. 边界

未改任何既有包；未动 `tools/`、`data/`、`frozen build/`；新增 `build/v2281_patch.py`、`build/v2281_harden.py`、
`build/v2281b_probe.py`。两个探针包各自带 NOTES 标明**勿提交**。**未提交平台**。
