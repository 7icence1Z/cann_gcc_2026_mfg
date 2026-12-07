import io
p = r"build/cb01/c6gate/cov.py"
s = io.open(p, encoding="utf-8", newline="").read()
s = s.replace("""    (962, 'const int64_t NB  = ((DD == 2) && (!FP16) && (a.k < 64))',
     '    for (int gz = 0; gz < 24; ++gz) { G_cur[gz] = 0; }'),""",
"""    (963, ': (int64_t)GrdChunk<DD>::NB;',
     '    for (int gz = 0; gz < 24; ++gz) { G_cur[gz] = 0; }'),""")
s = s.replace("""    (1482, 'GatherMask(sel, ixseg.ReinterpretCast<int32_t>()', '                        { ++GI(13); }'),
""", "")
s = s.replace("""PATCH_BEFORE_RET = (""",
"""PATCH_BEFORE = [
    (1482, 'GatherMask(sel, ixseg.ReinterpretCast<int32_t>()', '                        { ++GI(13); }'),
]

PATCH_BEFORE_RET = (""")
s = s.replace("""    ln, need, text = PATCH_BEFORE_RET""",
"""    for ln, need, text in PATCH_BEFORE:
        if need not in out[ln - 1]:
            raise SystemExit('前置探针锚点 L%d 内容不符：%r' % (ln, out[ln - 1]))
        out[ln - 1] = text + '\\n' + out[ln - 1]
    ln, need, text = PATCH_BEFORE_RET""")
io.open(p, "w", encoding="utf-8", newline="\n").write(s)
print("patched")
