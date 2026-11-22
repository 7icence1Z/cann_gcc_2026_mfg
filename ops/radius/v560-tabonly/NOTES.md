# v560-tabonly —— 探针：把「表」和「扫描」从 13.2 µs 真活里切开

**不是发炮候选，是仪器。** 不交付判题，sid = 「未发」。

## 1. 血统

| 项 | 值 |
|---|---|
| 血统包 | `ops/radius/v551-segwide`（内核源码 md5 `FF5774B6ABF4EB3689DA3DED1D16DEA2`） |
| 本包唯一变量 | `RadiusGridScan` 内插入**两条**早退臂，由 `a.n % 4` 在核内选择（见 §2） |
| host 侧 | **一字未改**（`op_host/radius.cpp` 与血统包逐字节相同） |
| 其余一切 | 与血统包逐字节相同（含 `RadiusBucketScan`、`RadiusVecGateScan*`、F2、攒批） |

## 2. 四臂（同一个二进制、同一进程、可交错）

| 臂 | 核内选法 | 位置 | 量的是什么 |
|---|---|---|---|
| **HOLLOW** | `n % 4 == 3` | `radius()` 入口，**连 `REGISTER_TILING_DEFAULT` / `GET_TILING_DATA` / `Init` 都不做**，只一次 8 B 标量 GM 读来选臂 | 核唤醒 + 一次 GM 标量读 = 本二进制内的真·空核 |
| **ENTRY** | `n % 4 == 2` | `RadiusGridScan` 算出 UB 布局、**造表之前** | HOLLOW + tiling DMA + `Init/SetTiling` 壳 + 进函数 + 布局算术 + 各闸 |
| **TABONLY** | `n % 4 == 0` | 造表循环 + `PipeBarrier` **之后**、分块循环之前 | ENTRY + **造表** |
| **FULL** | `n % 4 == 1` | 不放任何早退（= 血统包行为） | ENTRY + 造表 + **全扫描 + 写端** |

⇒ `ENTRY − HOLLOW` = **tiling/Init 壳**（本条是 lead 追加的第四档，用来把 hostacct 说的
「11 µs 每核初启」切成 `Init` 之前 / 之后两段）；
`TABONLY − ENTRY` = **表**；`FULL − TABONLY` = **扫描 + 写端**（同 `n` 差 1，表大小不变）。

**为什么必须这样切**：`c1 = 22.34 µs`、判题机空核 `9.16 µs` ⇒ 真活 `13.2 µs`。旧账把表记成 `+10.04 µs`
（4096 次 `SetValue` 那一版），但表后来被原地打了三刀且都赢过：
- `v373-ntab`（第 161 炮）：`ntab = min(n, NB)`，只造会被读到的项（`radius.cpp:1347`）；
- `v427`（第 177 炮）：一张表顶两张，删掉 `ixs[e]=e` 那一趟 ⇒ `2*ntab → ntab`；
- `v429`（第 192 炮）：64 位并写 ⇒ `ntab → ntab/2`（`radius.cpp:1357-1366`，c3 `92.935 → 85.331`）。

⇒ 今天的表成本应是 `ntab/2` 次标量写，**不是 4096 次**。本探针就是量这个差额。
顺带把 `FULL − TABONLY` 的 `n` 斜率量出来 —— 那是"算法常数"唯一能被量化的入口。

## 3. 为什么不是已封方向

- **`pretable`（`v435-pretable`）已判死，死因是载体**：真机 `capacity = 56 B`（元数据 `/opParaSize = 56`），
  抬高注册容量后**仍读 56** ⇒ tiling 尾部桥不存在；workspace 载体也不行（host 写不了 device 内存；
  `v453_s0b` / `v455_s0e` / `v457_dump` 三发证明工作区指针可标量读、但 **MTE 读它 = `0x800000` invalid GM**）。
  ⇒ 本探针**不做任何搬运**，只是把**现有的**表与扫描量出比例。
- **不在 `oIX` 放任何向量原语**（那一处四连 RE/WA，`v549` 以确定性 `507035` 收场）。
  本包**一个新 API 都没用**，只插了三条 `if` + 一次 GM 标量写。
- **不是 `v556-bdcap`**：没有动 `blockDim`，没有动 host。

## 4. 判据（预先写死，**只看 `device event`**）

- **报表形态**：四档 + 三个差，全部在同一进程同一 shape 家族内相减（零漂移）。
- `TABONLY − ENTRY ≤ 2 µs` ⇒ **表这条线连同 pretable 永久关闭**，转「不建表也能算对」。
- `TABONLY − ENTRY ≥ 4 µs` 且 `ntab` 确实打满（D=3 ⇒ 2048；D=2 且 k<64 ⇒ NB=512 ⇒ 512）
  ⇒ 才值得做 `DataCopyPad` 跨步拆平面（同时干掉 `Gather` + 表，`v372-burstsink` 真机证过字节级 `blockLen`/`stride`）。
- 对 hostacct 的「每核初启 ≈0.275 µs（40 核 ⇒ 11 µs）」追加三档（lead 加，替换原来那一句）：
  - `表 ≈5 µs` ⇒ 11 µs 里表占一半，剩下 ~6 µs 的每核初启是新的头号目标（查 `Init()`/`InitBuffer`/无条件预铺）；
  - `表 ≥8 µs` ⇒ 表几乎就是全部，直接转「不建表」；
  - `表 ≤2 µs` ⇒ 那 11 µs 全是框架级（核唤醒 / UB 分配 / `GET_TILING_DATA` 核内页表），入口线到此结束，转算法常数。
- `ENTRY − HOLLOW` 单独报：它是"tiling DMA + 成员赋值 + `Init/SetTiling` 壳"的总价，
  用来判 hostacct 那 11 µs 落在 `Init` **之前**（框架）还是**之后**（我们自己的代码）。

## 5. fixture（`build/_entrysplit/genfx2.py`，全部 K=32 < 64）

| 名字 | m | n | D | 臂 | 备注 |
|---|---|---|---|---|---|
| `h3_4099` | 20 | 4099 | 3 | HOLLOW | 只读 tiling 头 8 B 就 return |
| `gh_4103` | 75 | 4103 | 3 | HOLLOW | c1-like `m=75` |
| `e2_4098` | 20 | 4098 | 2 | ENTRY | `NB=512` 支线 |
| `e3_4098` | 20 | 4098 | 3 | ENTRY | `NB=2048` 支线 |
| `t2_4096` | 20 | 4096 | 2 | TABONLY | `ntab = min(4096, 512) = 512` |
| `t3_4096` | 20 | 4096 | 3 | TABONLY | `ntab = min(4096, 2048) = 2048` |
| `t3_8192` | 20 | 8192 | 3 | TABONLY | 对照：`n` 变大但 `ntab` 已封顶 ⇒ 应与 `t3_4096` 持平 |
| `f2_4097` | 20 | 4097 | 2 | FULL | |
| `f3_4097` | 20 | 4097 | 3 | FULL | |
| `f3_8193` | 20 | 8193 | 3 | FULL | 与 `f3_4097` 差 4096 点 ⇒ 扫描斜率 |
| `g3_4098` | 75 | 4098 | 3 | ENTRY | c1-like `m=75` |
| `gt_4096` | 75 | 4096 | 3 | TABONLY | c1-like `m=75` |
| `gf_4097` | 75 | 4097 | 3 | FULL | c1-like `m=75` |

**关键前提（已核代码）**：路由 L2130 的 `RadiusBucketScan` **先于** `RadiusGridScan` 被试，
它的闸 L1694 是 `if (a.k < 64) return false` ⇒ **K=32 保证它必退**，探针臂一定被执行。
`NB` 由模板决定：`(DD==2) && (!FP16) && (k<64)` ⇒ `NB=512`；否则 `NB=2048`（`radius.cpp:1230`）。
注意 `RadiusVecGateScan` / `RadiusVecGateScanHalf` 是**全域死代码**（`RadiusGridScan` 只在 `ubEnd > 188 KB` 时
`return false`，实测五个实例最大 104 768 B ⇒ 恒 `true`），本探针因此只量 GridScan 这一条真路。

## 6. 判读注意

- 探针臂**语义故意错**（往 `out[0]` 写印记）⇒ `verify` 必然 FAIL，这是设计，不是缺陷。
- `n = 4097 / 8193` 命中已知的「n=4097 只写到 j≤1262」家族 ⇒ **只用时间，不看语义**。
- `m = 20` ⇒ `blockDim = 20`；`m = 75` ⇒ `blockDim = 48`（被核数封顶）⇒ 两组之间不可直接比绝对 µs，只在组内比。

## 7. 实测（2026-11-22 17:0x，devlab 真机，**已跑完**）

内核 md5 `37D092F8ECA3314DB19917CF38D99E20`，160 963 B；13 个 fixture、30 reps × 2 轮、**device event median**。
机器：`build/devlab/wr/wr511_stage.py`（install `/workspace/dsh/wr/diag/install`）；
驱动 `build/_entrysplit/ship.py runb v560 <names> 30 2 60`；分析 `build/_entrysplit/an3.py`；原始输出 `build/_entrysplit/out560u.txt`。

| 臂 | fixture | EVT med | EVT min |
|---|---|---|---|
| HOLLOW | `h3_4099` m=20 D=3 | **16.41** | 10.62 |
| HOLLOW | `gh_4103` m=75 D=3 | **19.16** | 11.22 |
| ENTRY | `e3_4098` m=20 D=3 | 16.99 | 13.41 |
| ENTRY | `e2_4098` m=20 D=2 | 17.45 | 13.73 |
| ENTRY | `g3_4098` m=75 D=3 | 21.16 | 12.39 |
| TABONLY | `t3_4096` m=20 D=3 | 20.30 | 13.04 |
| TABONLY | `t2_4096` m=20 D=2 | 18.63 | 13.42 |
| TABONLY | `t3_8192` m=20 D=3 | 20.21 | 12.41 |
| TABONLY | `gt_4096` m=75 D=3 | 24.20 | 14.45 |
| FULL | `f3_4097` m=20 D=3 | 23.35 | 13.02 |
| FULL | `f2_4097` m=20 D=2 | 20.27 | 12.17 |
| FULL | `f3_8193` m=20 D=3 | 25.76 | 16.31 |
| FULL | `gf_4097` m=75 D=3 | 28.54 | 21.82 |

**三个交付数**

1. **表成本 = +3.31 µs**（D=3，1024 次 64 位写）/ **+1.18 µs**（D=2，`NB=512` ⇒ 256 次）/ **+3.04 µs**（c1 形 m=75）。
2. **每次 64 位写 = 2.77 ns**（`(3.310−1.180)/768`）⇒ 旧 4.9 ns 模型把 c1 的表高估 1.8×，`ntab/2 × 2.77 ns` 才是今天的口径（c1 表 = 2.8 µs）。
3. **每点扫描 = 0.588 ns/点**（`(25.76−23.35)/4096`）；**控制格干净**：`t3_8192 − t3_4096 = −0.09 µs`（`n` 翻倍而 `ntab` 封顶 ⇒ 应≈0）。

**第四档（lead 追加）**：`ENTRY − HOLLOW = +0.58`（m=20）/ **`+2.00`**（m=75）⇒ `GET_TILING_DATA` 的 GM→UB DMA
与 `Init`/`SetTiling` 壳**几乎免费**，那 ~11 µs 每核初启**全部在 `Init()` 之前**（框架的核唤醒/单发启动），
**不在我们的源码里** ⇒ **入口线到此为止**（`build/devlab/notes/PORTAL_STATE.md` §E 有定稿句与口径校正）。

**由此关闭**：表线 + `pretable`（拆表最好情况只值均分 **+0.38 < +0.5 门禁**）；
体积税（`v562-hollow545` 小 5 001 B 反而慢 +1.99/+1.31 µs，`enq` 同步涨 0.60 µs ⇒ 会话漂移）。

**两条踩坑**（已写进 `PORTAL_STATE.md` §E.1）：
① 插 helper 时挤掉了 `RadiusGridScan` 的 `template` 头，**`_suite_vec` A 列(不定义 `RADIUS_HAVE_VEC`)照样编过**，
只有 B 列报错 ⇒ **改 `RadiusGridScan` 的包必须 A/B 双列都编**；
② 上传器不清旧分块（`/workspace/dsh/wr/up/*.pNNN`），大文件换小文件会拼上残块
⇒ `up` 前先 `rm -f` 该文件的分块，且 `up` 后必须 `wc -c` + `md5sum` 核对远端与本地一致。

## 8. 未发

**未发**（探针包，不交付判题；`v551-segwide` 已在 `FIRE_QUEUE`，与本包无关）。

