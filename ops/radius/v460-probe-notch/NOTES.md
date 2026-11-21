# v460-probe-notch —— 仪器：核函数**不读 tiling** 就 return（不是交付件）

## 一句话
血统 = `v431-pairnb`（内核 md5 `B2ED181809CB6FFA6BFA5B7D41289903`，均分 22.09）**整目录复制**，
唯一变量 = 核函数体换成「立刻 return」，**连 `GET_TILING_DATA_WITH_STRUCT` 都不做**，host 一字不动。

## 为什么值得花一炮
`v177-nullkernel` 在**取完 tiling 之后** return，读 **13.283 µs（c1）**；而平台地板（上届同平台）约 3.6–4.1 µs。
⇒ 13.283 里必有一块钱是 `GET_TILING_DATA_WITH_STRUCT` 那一次 GM→UB DMA（40 个核同撞同一段 44 B 的 tiling，
`docs/speedup-playbook.md:50` 记着「多核同时撞同一 512 B GM 窗口会被串行」）。
**这一发就是把它单独量出来**：

| 本包读数（c1） | 含义 | 下一步 |
|---|---|---|
| ≈ 9–11 µs | 取 tiling 只值 2–4 µs ⇒ 地板是 launch 本身 | 入口这条线**关闭**，别再想 |
| ≈ 4–6 µs | 取 tiling 值 **7–9 µs** | 立刻改 tiling 取法（标量 GM 读 / 缩结构体 / 只让 1 个核读）⇒ 四格 +2 均分 |
| ≈ 13 µs | tiling 免费 | 同上关闭，且说明 13 µs 是纯 launch ⇒ 只能靠减 block 数 |

## 预期与判据
- **预期读数 ≈ 10 µs（`[UNVERIFIED]`）**，依据：v177 = 13.283 且 tiling 结构体只有 44 B。
  反证条件：若读数 < 4 µs，则「44 B × 40 核串行」是真凶，那 v177 的 13.283 里有 9 µs 是它。
- 本包 **8/8 必 WA**（out 一个字节都不写）——这是仪器，不是优化炮。**唯一要的是 c1 的 µs。**
- 判据：只要 c1 回了 µs 就算这一炮成立（WA 不影响读数回收，v177 已证明）。

## 唯一的风险
比 `v177` 少了 `REGISTER_TILING_DEFAULT` + `GET_TILING_DATA_WITH_STRUCT` 两个宏 ⇒ 若 bisheng/框架
要求 kernel 必须注册 tiling 类型才有可能编过/跑过（**未知**），会读 CE 或 RE。真出 CE/RE，本包即作废、
结论改由「v460 无解 ⇒ tiling 宏是必须的」这一条承担。

## 台账
**未发**。（发后在此写 sid + 8 格读数；本包不含任何别人的 sid。）
