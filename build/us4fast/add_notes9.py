import io

p = 'ops/radius/v2596-us4fast/NOTES.md'
t = io.open(p, encoding='utf-8', newline='').read()
assert '## 9.' not in t

add = """---

## 9. 真机记录（HiDevLab 910B3 · CANN 9.2.1 · 48 AIV）—— 2026-12-06

> 这一节是**唯一**有真机读数的部分；§5 的 −0.20 µs 仍然 `[UNVERIFIED]`（见 §9.4）。
> 设备：`python -B build\\devlab9502.py ping` → `{"ok": true, "host": "fbf90611bd43"}`；
> 每个变体都在 `/workspace/run_9502/` 下 `build.sh <src> <tag>`（msopgen aclnn，`SOC=ai_core-ascend910b3`，
> 装到 `inst/<tag>/install`），再用 `run_us4.sh <tag> <reps>` 只跑 c1/c7/c2/c8。

### 9.1 编译 + 安装 PASS

| 项 | 值 |
|---|---|
| 上传的 4 个文件 md5 | kernel `a9eb69c33319c72764e08f0f86e499f5` / tiling `28ddfd862c53c09e7c8a28b2a1169fdf` / key `afada4ae46bf3485043760dd0bd40bde` / host `eafbc7aca74284818198732620af95fa` |
| 设备侧回落 md5 | 与上表**逐字相同**（`build_v2596us4.progress`） |
| `gen rc` / `BUILD_RC` / `INSTALL_RC` | `0` / `0` / `0`，耗时 40 s（03:55:27 → 03:56:07） |
| 产物 | `custom_opp_openEuler_aarch64.run` 1 212 117 B |

⇒ `RadiusTilingData` 从 48 B 涨到 568 B **不影响**真机编译/安装/加载。§8 第 3 条那条风险的
"框架按 `sizeof` 申请" 已被证实（`GetTilingData<T>()` 的实现是
`if (tiling_data->GetCapacity() < sizeof(T)) return nullptr;`，设备侧头文件
`cann-9.2.1/.../exe_graph/runtime/tiling_context.h` L395 逐字确认）。

### 9.2 语义：与父包逐格相同

`reps=40` 与 `reps=6` 两轮，四格每次都是：

| 格 | 本包 | 父包 `v2571-yub` |
|---|---|---|
| c1 | `verify=PASS mismatches=0/4800` | 同 |
| c7 | `verify=PASS mismatches=0/4800` | 同 |
| c2 | `verify=FAIL mismatches=4156/10240` | **同一个数**（harness/golden 既有问题，非回归） |
| c8 | `verify=PASS mismatches=0/10240` | 同 |

`workspace_bytes = 0`、`nb_x/nb_y` 正确，四格全对。

### 9.3 机制证明：薄路径**真的在跑，而且真的兑现**（本节是重点）

**光看"语义没变"证明不了任何事**——`RadiusSmallDirect` 返回 `false` 时父包会**自动退回厚路径**，
输出照样正确。所以必须证明"薄路径自己写完了"。做了三个变体（都只改 `build/us4fast/` 下的临时副本）：

1. **入口探针（`neg2`）**：在 `if (tCode == 1u) {` 顶上插一行把 `out[0]` 写坏 + `return`。
   结果 **c1 4800/4800、c7 4800/4800、c8 10240/10240 全错，c2 保持 4156 不变**
   ⇒ ① `tOn == true`（元字 bit31 真的到了 kernel，§8 第 3 条的担心排除）；
   ② 所有核的 `tCode == 1`（host 闸生效）；
   ③ **c2 一个核都没进**（`bx > 1` 不发表，与设计一字不差）。
2. **去掉退路（`neg6`，决定性）**：`if (hit) {...}` 之后直接 `return`，**不让它退回厚路径**。
   结果 **c1 0/4800、c7 0/4800、c8 0/10240，c2 仍 4156**
   ⇒ 薄路径**自己**把每一格、每一个核的全部槽位写对了（任何一个核没写都会留下未写槽 ⇒ 大面积失配）。
   **这就是 P1 兑现的直接证据**，也是 `hit == true`（探针 36 恒为 0）的直接证据。
3. **负对照走了两个弯路，全部记下来**（都不影响上面两条的结论）：
   - 第一版把 `fa.r` 改成 `1000.0f`：**无效**。原因是薄路径的距离判据读的是 **`a.r2`**（L2767 / L2798
     的 `CompareScalar(..., a.r2, CMPMODE::LE, ...)`），`a.r` **只有闸在用**（`!(a.r > 0.0f)`）⇒ 改它本来就该无效。
   - 第二版把 `fa.r2` 改成 `0.0f`：**也基本无效**（c1/c7 仍然 0 失配）。原因是判题 µs 四格的 fixture 是
     **0.5 格点 + `r = 0.1`** ⇒ 任何两个不同点之间最近距离 0.5 > 0.1 ⇒ **根本没有非自身命中**，
     `r2 = 0.01` 与 `r2 = 0` 的输出**逐位相同**（球内只有自己）。
     ⇒ 在判题形状上，"改半径"这类负对照**天生无效**，别再用它验证薄路径；
     要验就用 1 号/2 号那种"改控制流"的探针。
     （c8 在 `r2=0` 下出现 84/10240 失配，是这个退化现象在 fp16 舍入边界上的残留，同样不解锁"兑现/不兑现"。）

### 9.4 A/B 计时：**不可判定**，不报收益

同机同包、每轮 `reps=40` 的逐格中位数（µs）：

| 轮次 | 包 | c1 | c7 | c2 | c8 |
|---|---|---|---|---|---|
| 1 | A `v2571-yub` | 15.700 | 28.060 | 26.440 | 26.920 |
| 1 | B `v2596-us4fast` | 25.040 | 23.500 | 30.560 | 25.120 |
| 2 | A | 14.140 | 24.160 | 26.780 | 19.760 |
| 2 | B | 14.620 | 27.020 | 16.380 | 15.860 |

- **同包跨轮极差**：A 1.56 / 3.90 / 0.34 / 7.16 µs，B 10.42 / 3.52 / 14.18 / 9.26 µs。
- 预期效应 **0.20 µs** ⇒ 噪声比效应大 **20–70 倍**。这台机器是共享/有竞争的，且
  **绝对读数（14–30 µs）本身就远高于判题机的 6.7–7.2 µs**（harness 含 aclnn/launch 开销）
  ⇒ 它既不能定量也不能定性判 A/B。
- **结论：本包不主张任何提速。** §5 的 −0.20 µs 保持 `[UNVERIFIED]`，发炮决策必须由判题机读数做，
  不能被我这里的数字支撑，也不能被它否决。
"""
io.open(p, 'w', encoding='utf-8', newline='\n').write(t + add)
b = open(p, 'rb').read()
print('NOTES bytes', len(b), 'CRLF', b.count(b'\r\n'), 'BOM', b[:3] == b'\xef\xbb\xbf')
print('U+FFFD', b.decode('utf-8').count('\ufffd'))
print('ctrl', [hex(ord(c)) for c in b.decode('utf-8') if ord(c) < 0x20 and c not in '\n\t'])
