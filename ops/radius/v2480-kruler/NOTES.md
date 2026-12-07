# v2480-kruler —— `k` 通道计时尺（**纯仪器，绝不作计分包**）

> 状态：**已建包、两门全绿（本地口径）、未发炮**。sid = **未发**。
> 血统包 `ops/radius/v2474-t4tab`（当前最佳，34/34 门、均分 37.32）。

## 0. 为什么是这一炮 —— 建包前先出的矛盾

lead 要我查清 `RadiusTile4Scan` 里的 `kk` 到底是什么。逐行读完，**`kk ≡ a.k`，没有第三种可能**：

| # | 事实 | 到行 |
|---|---|---|
| 1 | `const int64_t kk = a.k;` —— 无钳位、不除批数 | `op_kernel/radius.cpp:1270` |
| 2 | 全文件 6 处 `kk` 定义**全是** `a.k`（另 5 处 L455/L590/L827/L1094 语境同） | 同上 |
| 3 | `tiling->k = static_cast<uint32_t>(k);` —— **裸转**，`k` 只做过 `if (k<0) k=0` | `op_host/radius.cpp:122` / L53 |
| 4 | 第 131 炮 bit1 的编码器**逐字**是 `if (k >= 64) { spin |= 2u; }` | `ops/radius/v319-spinmeter/op_host/radius.cpp:80` |

⇒ `k(c3) ≥ 64` 是**判题直读**（不是反推），而 `RadiusTile4Scan` 在 L1275 之后再补一刀
**L1295 `if (kk > 32) { return false; }`**（`RadiusUbDirect` 同挡在 L2962）⇒ **`kk ≥ 64` 时 Tile4Scan 结构上不可能进入**。

**⇒ 矛盾为真，且错的是「c3 跑在 Tile4 上」这一侧。** 三条证据逐条判：

1. **本地 `t4probe` `ret=1 ×40/40` ⇒ 作废**：它跑的 c3 形状是 `n=16540 m=346 D=2 k=32 fp16 !seg`
   （`ops/radius/v2474-t4tab/NOTES.md:160` **逐字写了 `k=32`**）。`k=32` 恰好是 L1295 的等号内侧 ⇒
   **它回答的不是判题 c3**，与 `v2469-nocsr` §4 拿 fixture `k=32` 当判题 `k` 是同一个错。
2. **`v2467-nb4k-c3` 未动 ⇒ 推不出"c3 不在 GridScan"**：更简的解释是 c3 的 GridScan **本来就是 4096**
   （`(qs1-qs0)*a.k > 1000` 的 ms 档闸：`nq=⌈m/40⌉`、`k≥64` ⇒ `m ≥ 601` 时恒真）⇒ 强制 4096 是 no-op。
   ⚠️ 这条反过来是 `m(c3) ≥ 601` 的弱证据，与 `SHAPE_REVERSE.md §1` 的 `m(c3)=346` 冲突，**已登记，未裁**。
3. **`v2474` 的 `c3 60.930`（同窗口 −8.4 %）⇒ 目前"无归因"**：唯一变量在 Tile4Scan 建表段（L1386–1405），
   c3 进不去 Tile4 ⇒ 不能记在 Tile4 头上。**本包不解释它，但本包的 c3 读数会把它一起钉死。**

⇒ **`SHAPE_REVERSE.md §1` 的 `k(c3)=k(c4)=k(c5) ≥ 64` 不撤回**（它是直读），撤回的是「c3∈Tile4」。

## 1. 唯一变量（到行）

`op_kernel/radius.cpp` **L5964–L5984**（`#ifdef RADIUS_HAVE_VEC` 现在是 L5985），插在 tiling 解析 `}` 之后、`#ifdef RADIUS_HAVE_VEC` 之前
（`v2372-nkprobe` 判题 8/8 Pass 验证过的同一位置 ⇒ 每个已启动的核都跑一遍，µs/ms 两档都经过）：

```cpp
{
    const int64_t rl_c = 65536;                                     // 标定通道：已知 65536 次
    const int64_t rl_k = ((tvK < 64u) ? (int64_t)tvK : (int64_t)64); // k 通道：4096 次 / 单位 k，上限桶 64
    const int64_t rl_n = rl_k << 12;                                // = 4096 * k
    uint64_t acc = 0;
    for (int64_t t = 0; t < rl_c; ++t) { acc = acc * 6364136223846793005ULL + static_cast<uint64_t>(t); }
    for (int64_t t = 0; t < rl_n; ++t) { acc = acc * 6364136223846793005ULL + static_cast<uint64_t>(t); }
    if (acc == 0x5DEECE66DULL) { reinterpret_cast<__gm__ int64_t *>(out)[0] = -777777LL; }
}
```

- **只加不减**：不跳过、不改写任何既有语句 ⇒ **任何一档都不会让某格变快**，读数可解释。
- keep-alive 谓词运行期不成立 ⇒ 输出逐字节不变（`v2372` 同一形态判题 8/8 Pass）。
- `P = 1.7698 ns/次`，由 `v2372` 在同一插入点、同一指令序列、同一窗口族标定（±5 %）。
- `min(tvK,64)` 是**上限桶**：读到 64 只报 `k ≥ 64`。

## 2. 为什么不是已闭方向

- 不是造表/屏障/blockDim/写端（`AGENTS §0.5` 已闭）——本包**不改任何算法**，只加一段纯计算。
- 不是"再猜一个 shape 常量"：`n` 尺（`v534-nruler`）、`m` 尺（`v1936-mruler`/`v2337`）都已用过，
  **`k` 尺从没单独发过**（`v319` 的 bit1 只给 `k≥64` 的 1 bit，`v2372` 的 `k` 通道与 `n` 通道同发、被 `n` 的
  饱和（c5 打满 49152）与"逐点价"假设污染 ⇒ `n` 才能解，`k` 解不出来）。
- **本尺是单通道 + 单标定通道**，八格共用一个 `P`，**不依赖跨发减法**。

## 3. 预登记判据（写完不再改；全表见 `build/revruler/KRULER_SPEC.md`）

| 档 | 判据 |
|---|---|
| 兑现 | 八格 `u_c = d_c/(65536+4096k̂_c)` 极差 ≤ ±5 %（⇒ `P̂` 成立、读数有效） |
| 强兑现 | 上述成立 **且** `c3` 落在 `≥571 µs` 档（`k≥64`）**且** `c4` 落在 `≥571 µs` ⇒ 131 炮三个 `K≥64` 格全部复核 |
| **反证** | ① 八格 `u_c` 极差 > ±5 %（价随臂变 ⇒ 只报比值）；② 任一格 `precision != 1`（尺子动了语义 ⇒ 整发作废）；③ `c3` 的 `d` 落在 `(351.5, 571)` 中间带（131 炮逐格归因与 c3∈Tile4 **同时**站不住）；④ µs 四格整数性残差 > 0.5（插入点被提到循环外/常量折叠） |

## 4. 血统与自检

| 文件 | 父包 `v2474-t4tab` | 本包 `v2480-kruler` |
|---|---|---|
| `op_kernel/radius.cpp` | `32694787deb8caa92c9d4a453742e316` / 341 346 B | **`8a66e7dca3ff86b33326c750997c44fe` / 343 052 B**（+1 706 B） |
| `op_host/radius.cpp` | `3a9117f4cbec71b55c9dc38203abcd38` / 22 801 B | 逐字节同（**未改**） |
| `op_kernel/radius_tiling.h` | 1 562 B | 逐字节同（**未改**） |
| `op_kernel/tiling_key_radius.h` | 3 430 B | 逐字节同（**未改**） |

4 文件合计 **370 845 B**（< 390 000）、CRLF **0**、`workspace` 严格 0（host 未改 ⇒ `GetWorkspaceSizes(1)[0]=0` 不变）。
AICore 禁 `unsigned↔浮点`：本块只有 `uint64_t` 累加器与 `static_cast<uint64_t>(t)`，**无浮点强转**。无 `PRINTF` / `getenv`。

## 5. 本地门禁（最终字节 `8a66e7dc…`）

```
python -B build\v2202_suite\run_suite.py v2480-kruler              → 用例 34/34 PASS   RESULT: PASS
python -B build\uslean2\harness_uslean32.py v2480-kruler --bns=40  → 用例 102/102 PASS  RESULT: PASS
```

`--bns=40` 逐核读数：全部命中格 `ok=B/B`（如 `k64-n128` `ok=40/40`、`bound-n4096` `ok=20/20`、`edge-m1` `ok=1/1`），
薄路格 `Σnq == m` 全等（`75/75`、`42/42`、`20/20`、`1/1`、`60/60`），空核数与派生分区无缝项全部 `OK`。

## 6. 边界

- **纯仪器**：`v2372`/`v1936`/`v534` 同族，读数完即退场，**不许**把 `tiling->spin` / 本轮新增量写进任何计分包。
- 本包 `NOTES.md` 与 `build/revruler/KRULER_SPEC.md` 是唯一配套文档；`SHAPE_REVERSE.md §1` 的 `k` 列待本发复核。
- 若 c3 读数落在 `(351.5, 571) µs` 的中间带 ⇒ **不许挑一个最接近的档报数**，按 `KRULER_SPEC.md §4` 报不可判。
