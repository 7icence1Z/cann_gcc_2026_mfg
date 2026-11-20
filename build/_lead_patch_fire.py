import io

p = 'build/overnight/FIRE_1118.md'
s = io.open(p, encoding='utf-8').read()
reps = [
    ("扫描/窗/剔除/落批一字不动；`(bx>1\\|\\|by>1)` 门控",
     "扫描/窗/剔除/落批一字不动；`(bx>1\\|\\|by>1)` 门控。kernel 16175 B、md5 `39639eec`、上传 23637 B、`numstat` 22/8"),
    ("| **#3** | **`v208-jmeter-local`**（尺子） | 同 #2，但 `o1` 写 `j − xb` |",
     "| **#3** | **`v208-jmeter-local`**（尺子） | 同 #2，但 `o1` 写 `j − xb`（15994 B、md5 `1e8c08df`、上传 23456 B、`numstat` 24/13） |"),
    ("**`E = 20/p`**（`p = C/(2E)`，`C=min(40,E/2)`；只对 `E≥80` 成立，而 `E` 必是 160 的倍数） | `(bx>1\\|\\|by>1)` 门控 |",
     "**`E = 20/p`**（`p = C/(2E)`，`C=min(40,E/2)`；只对 `E≥80` 成立，而 `E` 必是 160 的倍数）。19:4x 把门控从 `a.by>1` 改成 `(bx>1\\|\\|by>1)`：17399 B、md5 `7ed58967`、上传 24861 B | `(bx>1\\|\\|by>1)` 门控 |"),
    ("所有 `o1` 写 `-1`**（`probe` 门控 `(bx>1\\|\\|by>1)`） |",
     "所有 `o1` 写 `-1`**（`probe` 门控 `(bx>1\\|\\|by>1)`；16270 B、md5 `14f69cbf`、上传 23732 B、`numstat` 21/6） |"),
]
for a, b in reps:
    assert s.count(a) == 1, (a[:40], s.count(a))
    s = s.replace(a, b)
io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('ok', len(s))
