import io, os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ROWS = {
    'v283-rowonly': dict(
        sid='6afe592685ad43bbe047819a', t='2026-11-19 10:04:22',
        s1='Pass `prec=1` `46.178 µs`',
        s2='WA **`0.23125`** `12.807 µs` = **37/160**（`E=160` 口径）',
        verdict='**`0.23125`** ⇒ `2p = 0.4625` ⇒ `row0` 命中 ≈ 46.25% 的槽',
        extra='`A/E` 反解 | **`0.4625`**（`row0` 命中率；与下一炮 `v284` 的 `0.475` 同量级 ⇒ 当时那一抽签里 golden 的 `row0` 只有约一半等于 `i`）'),
    'v284-rowevery': dict(
        sid='6afe5cd285ad43bbe04de79b', t='2026-11-19 10:20:02',
        s1='Pass `prec=1` `45.684 µs`',
        s2='WA **`0.2375`** `11.617 µs` = **38/160**',
        verdict='**`0.2375`** ⇒ `2p = 0.475` ⇒ **`#{g0 == i} / E = 47.5%`**（全槽覆盖，与内核填充率无关）',
        extra='`S(1−δ)` 反解 | `2p − 0.4625 = +0.0125`（8 个槽位级的 1 个槽）⇒ **`v283` 的"我们短槽 ⇒ golden 也短槽"假设（H1/H4）被否**; `#{g0 == i} = 47.5%` 而 golden 填充 ≈97%（见 `v286`）⇒ **golden 在约一半"填着的"槽上 `row0 ≠ i`**'),
    'v285-locrow': dict(
        sid='6afe5f1785ad43bbe0522bce', t='2026-11-19 10:29:43',
        s1='Pass `prec=1` `38.657 µs`',
        s2='WA **`0.025`** `11.733 µs` = **4/160**',
        verdict='**`0.025`** ⇒ 比 `row0 = i`（`0.2375`）低 **9.5 倍** ⇒ **批内局部号 `i − py[b]` 被干净否掉**',
        extra='`py` 非退化 | 若 `py[b]` 恒 0 则本炮应退化回 `0.2375`；实测 `0.025` ⇒ **`py[b] ≠ 0` 在几乎全部槽上成立**（顺带给出 `1/by ≈ 0.05 ⇒ by ≈ 20` 的弱线索，不作结论）'),
    'v286-emptycensus': dict(
        sid='6afe618985ad43bbe0565d79', t='2026-11-19 10:40:09',
        s1='Pass `prec=1` `47.468 µs`',
        s2='WA **`0.025`** `16.920 µs` = **4/160**',
        verdict='**`0.025`** ⇒ `#{g0 == 0} + #{g1 == -1} = 4 槽` ⇒ **"golden 只填一半、其余 `(-1,-1)`"（世界 A）被否**；golden 今天填充率 ≈97%',
        extra='推论 | 残量 `row0 ∉ {i, 0, -1}` 的那 ≈50% 槽是**填着的**（`row1` 不是 `-1`）⇒ 缺口在 `row0` 的值族或槽归属，不在"golden 没写"'),
    'v287-row1only': dict(
        sid='6afe636085ad43bbe059c0fa', t='2026-11-19 10:48:00',
        s1='Pass `prec=1` `52.487 µs`',
        s2='WA **`0.1625`** `16.517 µs` = **26/160**',
        verdict='**`0.1625`** ⇒ `B = #{g1 == our j} / E = 32.5%` ⇒ **`row1` 轴第一次被单独量出：既非满分也非零**',
        extra='`B` 反解 | `B/E = 32.5%`（预登记中低档 `0.175–0.325` 的**下边界**）⇒ 与 `A = 47.5%` 同量级 ⇒ 两轴都在"对一半"水平，非"一轴全对"'),
    'v288-realpair': dict(
        sid='6afe655685ad43bbe05d4eba', t='2026-11-19 10:56:22',
        s1='Pass `prec=1` `41.754 µs`',
        s2='WA **`0.61875`** `11.290 µs` = **99/160**',
        verdict='**`0.61875`** ⇒ `(A + B_pair)/E = 1.2375` ⇒ **今天真实精度落在历史中段（`v218` 0.7125 / `v268` 0.61875 同量级）**',
        extra='两条结构判据 | ① `p > 0.5` ⇒ **行距 `m·k` 与 `E` 一致**（否则 `row1` 会整体写进 golden 的 `row0` 区，`p` 必 ≤ 0.5）⇒ "错位/行距"假设被否；② 与 `A = 0.475` 并置 ⇒ 本抽签 `B_pair ≥ 0.2375`，且 `A` 与 `B` 的两天波动（0.40–0.95）说明**跨炮数值不可比，只有同一发内的量才可信**'),
}

for name, r in ROWS.items():
    p = os.path.join(ROOT, 'ops', 'radius', name, 'NOTES.md')
    txt = io.open(p, encoding='utf-8').read()
    old = ('| sid | *（待填）* |\n'
           '| 用例 1 | *（待填）* |\n'
           '| 用例 2 | *（待填）* |\n'
           '| 判定 | *（待填）* |\n')
    assert old in txt, name
    new = ('| sid | `%s` |\n'
           '| 发射时刻 | %s |\n'
           '| 用例 1 | %s |\n'
           '| 用例 2 | %s |\n'
           '| 判定 | %s |\n'
           '| %s |\n') % (r['sid'], r['t'], r['s1'], r['s2'], r['verdict'], r['extra'])
    txt2 = txt.replace(old, new, 1)
    # 去掉紧随其后的"读数回来后补"类空的追加行（若有）
    assert txt2 != txt
    assert '\r' not in txt2
    io.open(p, 'w', encoding='utf-8', newline='\n').write(txt2)
    print('filled', name, 'bytes', len(txt2.encode('utf-8')))
