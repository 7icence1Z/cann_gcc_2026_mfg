import io

def patch(path, old, new):
    s = io.open(path, encoding='utf-8').read()
    assert s.count(old) == 1, (path, s.count(old))
    s = s.replace(old, new)
    io.open(path, 'w', encoding='utf-8', newline='\n').write(s)
    return len(s)

banner196 = '''
> # ⛔ 本包已废，**不发**（2026-11-17 20:2x，lead 判定）
> 它的 `V = 97` 哨兵在 `E ≤ 97 + M` 时会被夹断成恒 `p = 0.5`，对 `E = 160` 是**盲的**；
> 且它建在**带三处题面偏离**的 `v115` 底座上。E 尺子的职责已由
> [`v204-emeter-faithful`](../v204-emeter-faithful/NOTES.md)（底座 `v202`，门控 `(bx>1||by>1)`，`E = 20/p`）接管。
> 保留本包只为留痕；**不要把它放进队列**。
'''

banner196b = '''
> # ⛔ 本包不发（2026-11-17 20:2x，lead 判定）
> 理由：①底座是 `v115`（三处题面偏离），读数无法归因；②门控是 `a.by > 1`，在 `bx>1 && by==1` 的形状上整例漏测。
> E 尺子已由 [`v204-emeter-faithful`](../v204-emeter-faithful/NOTES.md) 接管（`fidelity` 底座 `v202` + OR 门控）。
> 本包正文（校准区为何放末尾、末 40 槽为何 `(i,-1)`）仍然是**读 E 尺子读数时要看的东西**，只作参考。
'''

toler = '''
> **±1 末位容差**：判题面 `precision` 只给 **5 位小数**，故 `p·2E` 反解出的整数 `matched` 允许 **±1** 的舍入误差；
> 若反解出的小数部分落在 `.5` 附近，说明该炮的 `E` 猜错了，**不要**硬圆整（教训 9）。
'''

p1 = patch('ops/radius/v196-shapemeter/NOTES.md',
           '# v196-emeter —— **E 尺子**（仪器，不是候选实现；用例 2 读 `E = M·K`）\n',
           '# v196-emeter —— **E 尺子**（仪器，不是候选实现；用例 2 读 `E = M·K`）\n' + banner196)

p2 = patch('ops/radius/v196b-emeter-end/NOTES.md',
           '# v196b-emeter-end —— E 尺子（校准区在**末尾**）+ row0 坐标系探针\n',
           '# v196b-emeter-end —— E 尺子（校准区在**末尾**）+ row0 坐标系探针\n' + banner196b)

p3 = patch('ops/radius/v197-mmeter/NOTES.md',
           '# v197-mmeter —— **K 尺子**（仪器，不是候选实现；必须在 `v196-emeter` 之后发）\n',
           '# v197-mmeter —— **K 尺子**（仪器，不是候选实现；必须先有 `E` 才能解）\n' + banner196 +
           '\n> ⚠️ **本包自身仍有效**（`K = Matched/E`，不需要哨兵）。只是"E 从哪来"变了：'
           '**从 `v204-emeter-faithful` 的读数来，不再从 `v196`/`v196b` 来**。\n' + toler)

print('ok', p1, p2, p3)
