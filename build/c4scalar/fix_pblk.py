import io

fixes = {
    r'ops\radius\v2557-c4scalar\NOTES.md': [
        ("`cidBase = (gp+7)&~7` ✓、点段 `pb0 ∈ {0, 2048, ...}`（`pblk` 是 8 的倍数）✓、",
         "`cidBase = (gp+7)&~7` ✓、点段 `pb0 = k·pblk`，`pblk = 512`（8 的整数倍）✓、"),
    ],
    r'build\c4scalar\REPORT_SCALAR.md': [
        ("（`cidBase = (gp+7)&~7`、`pb0` 步进 `pblk`、`qidBase` 对齐等）",
         "（`cidBase`、`pb0`、`qidBase` 对齐等）"),
    ],
}
for p, reps in fixes.items():
    s = io.open(p, encoding='utf-8', newline='').read()
    for o, n in reps:
        if s.count(o) == 1:
            s = s.replace(o, n)
            print('patched:', p, '|', o[:30])
        else:
            print('MISS(%d):' % s.count(o), p, '|', o[:40])
    io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
