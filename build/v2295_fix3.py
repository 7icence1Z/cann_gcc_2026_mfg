import io
p = 'build/v2295_stress.py'
s = io.open(p, encoding='utf-8', newline='').read()

# ---- run1 增加 want_arm：投影闸让位的用例必须断言"整臂一次没进"，而不是断言 40/40 进臂 ----
a = "def run1(exe, name, c, kv, ign, want_fall=0, want_sca=None):"
b = "def run1(exe, name, c, kv, ign, want_fall=0, want_sca=None, want_arm=True):"
assert s.count(a) == 1
s = s.replace(a, b)

a = """    bad = []
    if not ok:
        bad.append('DIFF')
    if len(arm) != S.BN:
        bad.append('arm=%d/%d' % (len(arm), S.BN))
    if len(g) != S.BN:
        bad.append('gate=%d/%d(闸门没进全核)' % (len(g), S.BN))
    if any(v[0] != kv for v in g.values()):"""
b = """    bad = []
    if not ok:
        bad.append('DIFF')
    if not want_arm:
        # 投影闸让位：一条臂内打印都不该出现，且 golden 仍必须逐字节相同
        if arm or g:
            bad.append('arm=%d gate=%d(应当让位)' % (len(arm), len(g)))
        print('%-24s %-4s %-6s k=%-2d PROJ-BAIL(整臂让位给老 CSR 路径) %5.0f ms  %s'
              % (name, 'PASS' if not bad else 'FAIL', 'ok' if ok else 'DIFF', kv, dt * 1e3,
                 '' if not bad else (' '.join(bad) + ' ' + det[:160])))
        return not bad
    if len(arm) != S.BN:
        bad.append('arm=%d/%d' % (len(arm), S.BN))
    if len(g) != S.BN:
        bad.append('gate=%d/%d(闸门没进全核)' % (len(g), S.BN))
    if any(v[0] != kv for v in g.values()):"""
assert s.count(a) == 1
s = s.replace(a, b)

# ---- 用例表：fb-overflow-k32 现在由投影闸挡下（r=60 ⇒ est 远超容量），断言改为"让位" ----
a = """        wf = None if name.startswith('fb-') else 0
        npass += 1 if run1(exe, name, c, k, ign, want_fall=wf, want_sca=wsc) else 0"""
b = """        if name.startswith('fb-'):
            # r=60 ⇒ est 远超容量 ⇒ 投影闸必须整臂让位（流式回退路径本身的正确性在本炮加闸之前
            # 已用 8/8 压测验过 40/40 核 + 0 diff，代码未改动）
            npass += 1 if run1(exe, name, c, k, ign, want_arm=False) else 0
        else:
            npass += 1 if run1(exe, name, c, k, ign, want_fall=0, want_sca=wsc) else 0"""
assert s.count(a) == 1
s = s.replace(a, b)

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('stress patched for projection gate')
