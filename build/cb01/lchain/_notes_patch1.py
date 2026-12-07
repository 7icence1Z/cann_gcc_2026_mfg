import io
p = r'D:\cann_gcc_2026_mfg\ops\radius\v1440-lchain\NOTES.md'
t = io.open(p, encoding='utf-8').read()

a = "| c2 | 同 | 3 | `6,7,7` | 6 | `0,1,2,3` | 20 | 相同 |"
b = a + """
| c1/c7 | 同 | 40 | `1×5, 2×35` | 40 | `5,35,0,0` | 75 | 相同 |
| c2 | 同 | 40 | `1×20`（另 20 核无查询、无帧） | 20 | `20,0,0,0` | 20 | 相同 |
| clean4 | 同 | 40 | `2×40` | 40 | `0,40,0,0` | 80 | 相同 |"""
assert t.count(a) == 1, t.count(a)
t = t.replace(a, b)

old4 = """4. **门禁盲区**：`n < 256` 不进稠密臂、`_suite_vec` 29 例大多 `segGate=true` ⇒ 29/29 全绿**不能**当交错臂的证据；
   本包的交错证据只来自 `fx.py` 的 77 例 + 每核 `L_eff` 直方图。"""
new4 = """4. **门禁盲区的准确形状**：`_suite_vec` 是 `bn=1` ⇒ 每核 `q = m`，29 例里 **21 例 `q·k ≤ 4096` ⇒ `segGate=false`**，
   帧臂真的跑多轮（q=33 ⇒ `8×4+1`、q=97 ⇒ `24×4+1`，**尾帧宽 1 也在其中**）⇒ 29/29 对帧臂是有覆盖的。
   但 `n < 256` 那几例根本不进稠密臂（L1970/L1992 的 `a.n >= 256`），且 `_suite_vec` 没有 `L_eff` 视野、只跑单核
   ⇒「与标量列逐字节相同」只证语义；每核直方图只来自 `fx.py` 的 85 例。"""
assert t.count(old4) == 1, t.count(old4)
t = t.replace(old4, new4)

io.open(p, 'w', encoding='utf-8', newline='\n').write(t)
print('ok', len(t))
