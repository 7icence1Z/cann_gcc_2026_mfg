# v445-aicexport —— AIC 只做 DMA + cube，标量 GM 访问全部搬到 AIV

> 血统：`ops/radius/v441-mixprobe`（v441/v443/v444 三发全 **Runtime Error**；v442 = 8/8 Pass）。
> 本包 sid：**未发**（发完回填）。

## 1. 为什么是这一发（已排除的清单）

| 已排除 | 证据 |
|---|---|
| 「MIX 形态本身不通」 | `v442-mixonly` 两侧都空 ⇒ **8/8 Pass** |
| 「AIV 侧自旋 / volatile 裸指针」 | `v443-probe2` 去自旋去 volatile ⇒ 仍 RE |
| 「workspace 45 KB 太小」 | `v443` 放大到 1 MiB ⇒ 仍 RE |
| **「AIC 侧的标量 GM 访问」**←本包要证 | `v444-aiconly`：AIC 只剩 **2 句** `__gm__` 标量写 ⇒ RE。而 v441 的 AIC 臂里有 **4 处**标量 GM 访问：A/B 各 2048 次写 `1.0f`、16384 次读 `q[i]`、3 次写 flag |

⇒ **本包的 AIC 臂里，`__gm__` 标量读/写一处不剩**（A/B 的 `1.0f` 由 AIV 用 `Duplicate` + `DataCopy` 铺），
AIC 只保留 `DataCopy(nd2nz)` → `LoadData` → `LoadDataWithTranspose` → `Mmad` → `Fixpipe<int8>`。
`grep` 可核：内核里 `wsF[` / `wsI[` / `__gm__ int32_t *` 全部 **0 次命中**。

## 2. 判定链

1. AIV 核 0，**进入 `Process()` 之前**：`Duplicate(ub, 1.0f, 4096)` + 两次 `DataCopy` 把 `wsA`/`wsB` 各 16 KB 铺成 1.0f；
2. AIC 核 0：nd2nz 搬 A（64×16）/ B（16×64）→ L0A/L0B → `Mmad` 64×64×16 → **C 恒 16.0**
   → `Fixpipe<int8_t,float,CFG_ROW_MAJOR>` + `QF322B8_PRE`（`deqScalar = 1.0f`）→ `wsI8` 前 4096 B；
3. AIV 核 0，**`Process()` 之后**：数 `wsI8` 前 4096 B 里 `0x10` 的 512 个采样点。

| 台面 | 结论 |
|---|---|
| **8/8 Pass** | **AIC 的 DMA + Mmad + int8 Fixpipe 这条链在这台机器上真的执行** ⇒ cube 三态方案（`build/research/cube3/DESIGN.md`，c4 3.4×）可以开工 |
| **Wrong Answer** | 数不到 `0x10` ⇒ 链没跑完 / 码不是 16（A/B 没铺到或转换没发生）。**但要注意这一支有假阴性风险**：AIV 的 `1.0f` 铺垫与 AIC 的读取是一场比赛（见 §4），输了就会得到「A/B 是垃圾 ⇒ 码不是 16」的 WA |
| **Runtime Error** | 标量访问不是唯一病灶，`DataCopy(nd2nz)` / `LoadDataWithTranspose` / `Mmad` / `Fixpipe` 里还有雷 ⇒ 下一发把 `Mmad`+`Fixpipe` 换成不读 L1/L0 的形状（见下） |

## 3. 唯一的假阴性风险（诚实登记）

`AivFill` 与 `AicBody` 之间**没有跨核同步**（dav_c220 上 AIV→AIC 没有可用 barrier）。
AIV 侧是 3 条 DMA（24 KB，约 0.1 µs 量级），AIC 侧要先 nd2nz 再 LoadData 再 Mmad，
判题机同时起两块核 ⇒ **AIV 几乎必然先落地**。若输掉这场竞争，读数会变成 WA（「码不是 16」），
而**不会**变成假 Pass ⇒ 本包的 Pass 是可信的，WA 需要用 §4 的下一发复核。

## 4. 若判 WA / RE 的下一步

- WA ⇒ `v446` 把「数 0x10」换成「数到任何非零码即算导出发生」（用 `0x7F7F7F7F` 预铺，数变化量），
  把 A/B 竞争的干扰从判定里拿掉，只看「Fixpipe 有没有写」。
- RE ⇒ `v446` 用 A/B = 从**输入张量 `x` 的真实数据**读（彻底不依赖 AIV 铺数），
  且把 `LoadDataWithTranspose` 换成与 A 相同的 `LoadData`（B 全 1 时转不转置对 C 没影响，但换掉一个可疑原语）。

## 5. 台面结果

sid `6b01337685ad43bbe03f5280`：**Compile Error**。真因 = 拼接区间取到 `}  // namespace radprobe` 末尾，把 `using namespace AscendC;` 与 `matmul` 桩一起删掉（见 v448 NOTES §1）。
