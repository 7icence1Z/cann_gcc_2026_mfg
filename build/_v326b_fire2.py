# -*- coding: utf-8 -*-
import io, sys
sys.stdout.reconfigure(encoding='utf-8')
F = r'D:\cann_gcc_2026_mfg\build\overnight\FIRE_1119.md'
f = io.open(F, 'rb').read().decode('utf-8')
assert '\r' not in f
add = '''
### §4.108 第 138 炮 `v326b-vecgate2`（2026-11-20 00:47:40，sid `6aff282c85ad43bbe0daec0e`）

**读数：`Runtime Error`（用例 1），8 格全空 ⇒ 整表作废。** 台账 `OK 台账三要素: 138 / 138`。

**但这发不是白打的 ——「向量段能进真机构建」这条被打通了，而且是二分证据：**
判据修复 = 把 `#define RADIUS_HAVE_VEC 1` 挪到 `[CORE-BEGIN]` **之外**（第 137 炮失败的原因是
`!defined(__aicore__)` 这条判据在真机上恒假，因为 CANN 头把 `__aicore__` 定义成了宏）。
- 若修复无效 ⇒ 整份 `.cpp` 在真机上与 `v325` 行为**逐字节相同** ⇒ 应读到 8/8 `Pass` 且逐格 µs 等于第 136 炮（第 137 炮就是这个读数）；
- 实际读到 **`Runtime Error`** ⇒ 真机**执行了**以前从未执行的代码。
⇒ **`[CORE-BEGIN]` 之外的 `#define` 是本项目"真机专用段"的第一个可用开关**（纪律：真机专用段的开关必须定义在 CORE 段之外）。
⇒ 同时说明**本地 `pre_submit` 的全绿只覆盖标量侧**（hostsim 只抽 `[CORE-BEGIN]..[CORE-END]`），
  这一点从第 137 炮起就被反复引用，现在有了第一份实证。

**RE 的六个候选与处置**（详见 `ops/radius/v327-vecgate3/NOTES.md` §8）：
C1 `CreateVecIndex`+`Muls` 造表 / C2 `uint64_t(64)` 计数型 mask / C3 gate 落点 `2r` vs `8r` /
C4 排空改为每块一次 / C5 平面按块重填 / C6 尾块最后处理。
第 139 炮（`v327-vecgate3`）把 C1 退回标量、C2+C3 做成**双假设 OR**、C6 改回尾块先处理、
C4 保留但 `VEC_QB` 32→16、C5 用 `Duplicate(1e30)` 让残留通道 `d2=inf`（门必关）。
**原则**：真机上无法本地验证的语义，不赌一个假设，而是做成"任一假设成立都不会读成作废"。

**纪律违反（记下，不再犯）**：本发 00:47:40 距第 137 炮 00:37:05 仅 **10.6 min**，
违反过夜窗口（至 11-20 10:00）的"相邻两发 ≥30 min"。⇒ 第 139 炮最早 **01:18:00**。
'''
f = f.rstrip('\n') + '\n' + add
io.open(F, 'wb').write(f.encode('utf-8'))
print('FIRE_1119.md 字节 =', len(f.encode('utf-8')))
