# 独立算术自检：把三颗尺子 probe 分支的**写值语义**逐槽照抄成 python，
# 再与 §2/§4 的手推闭式比对。判分口径：matched = 逐元素相等数（两行都算），p = matched/(2E)。
#
# 说明：本自检只验证"写值语义"（-2 / 局部号 / -1 这些约定）。
#       扫描窗的语义仍是 v202 的、三颗尺子一字未动，不在本自检范围内；
#       所以 A/D 两组用 filter_hits=False 直接喂"假说中的候选表"，避免窗把候选表裁掉。

K, M = 4, 40
E = M * K                 # 160
DX = 1000


def b_of(by, py):
    out, b = [], 0
    for i in range(M):
        while (b + 1) < by and py[b + 1] <= i:
            b += 1
        out.append(b)
    return out


def xb_of(by, py, bx, px, n):
    bo = b_of(by, py)
    seg = bx > 1
    xs = []
    for i in range(M):
        b = bo[i]
        if seg and b < bx:
            xs.append(px[b])
        else:
            xs.append(0)
    return xs


def ours(hits, xb_list, probe, ruler, filter_hits, xb_for_filter=None):
    o0, o1 = [0] * E, [0] * E
    for i in range(M):
        hs = hits[i]
        if filter_hits:
            lo, hi = xb_for_filter[i]
            hs = [j for j in hs if lo <= j < hi]
        xb = xb_list[i]
        cnt = 0
        for j in hs[:K]:
            s = i * K + cnt
            o0[s] = (-2 if (probe and ruler != 'v209') else i)
            if ruler == 'v202':
                o1[s] = j
            elif ruler == 'v207':
                o1[s] = j
            elif ruler == 'v208':
                o1[s] = (j - xb) if probe else j
            elif ruler == 'v209':
                o1[s] = -1 if probe else j
            cnt += 1
            if cnt == K:
                break
        for c in range(cnt, K):
            s = i * K + c
            if ruler == 'v209':
                o0[s], o1[s] = -1, -1
            else:
                o0[s] = -2 if probe else -1
                o1[s] = -2 if probe else -1
    return o0, o1


def golden(g, bo, py, row0mode='global', row1mode='global'):
    o0, o1 = [0] * E, [0] * E
    for i in range(M):
        b = bo[i]
        gg = g[i]
        for s in range(K):
            idx = i * K + s
            if s < len(gg):
                o0[idx] = i if row0mode == 'global' else i - py[b]
                o1[idx] = gg[s] if row1mode == 'global' else gg[s] - px_ref[b]
            else:
                o0[idx] = -1
                o1[idx] = -1
    return o0, o1


def prec(a0, a1, b0, b1):
    m0 = sum(1 for x, y in zip(a0, b0) if x == y)
    m1 = sum(1 for x, y in zip(a1, b1) if x == y)
    return m0, m1, m0 + m1, (m0 + m1) / (2 * E)


# ---------------- 场景：E=160, F=159, by=3, bx=3 ----------------
by, bx = 3, 3
py = [0, 13, 27, 40]
px_ref = [0, 5, 12, 20]
n = 20
BO = b_of(by, py)
XS = xb_of(by, py, bx, px_ref, n)
g = [[(bb * 3 + s) % n for s in range(K)] for bb in range(M)]
g[7] = g[7][:K - 1]                                  # F=159, Z=1（空槽在 b==0 的 query7 上）
F = sum(len(x) for x in g)
Z = E - F
b0_q = [i for i in range(M) if BO[i] == 0]
f0 = K * len(b0_q) / E
F_b0 = sum(len(g[i]) for i in b0_q)
print(f"E={E} F={F} Z={Z} F/E={F/E:.8f}  f0={f0:.6f} F_b0={F_b0} Z_b0={sum(K-len(g[i]) for i in b0_q)}")
print(f"闭式 A/B: v207(F 全球)={F/(2*E):.6f} v208(F 局部)={F/(2*E):.6f}"
      f" v208(全球,<=F_b0)={F_b0/(2*E):.6f}<=f0/2={f0/2:.6f}  v209=(E+Z)/(2E)={(E+Z)/(2*E):.6f}")

print("\n--- A：我方候选表 ≡ golden 命中表（filter_hits=False，golden row1=全局）---")
g0, g1 = golden(g, BO, py)
for r in ('v207', 'v208', 'v209'):
    o0, o1 = ours(g, XS, True, r, False)
    m0, m1, m, p = prec(o0, o1, g0, g1)
    print(f"{r}: row0项={m0:3d} row1项={m1:3d} matched={m:3d} p={p:.6f}")

print("\n--- 局部号世界：golden row1 = j - px[b]（v208 应读 F/(2E)）---")
g0l, g1l = golden(g, BO, py, row1mode='local')
for r in ('v207', 'v208'):
    o0, o1 = ours(g, XS, True, r, False)
    m0, m1, m, p = prec(o0, o1, g0l, g1l)
    print(f"{r}: row0项={m0:3d} row1项={m1:3d} matched={m:3d} p={p:.6f}")

print("\n--- B：golden row0 = 全局 i 且 c_i=g_i（A 假说自带 c_i=g_i）---")
print("（v207/v208 row0 项恒 0，见上面 A 组的第一列；v209 见 A 组）")

print("\n--- D：我方 j 与 golden row1 完全不对（同填充数，j 全部 +DX）---")
bad = [[j + DX for j in g[i]] for i in range(M)]
for r in ('v207', 'v208', 'v209'):
    o0, o1 = ours(bad, XS, True, r, False)
    m0, m1, m, p = prec(o0, o1, g0, g1)
    print(f"{r}: row0项={m0:3d} row1项={m1:3d} matched={m:3d} p={p:.6f}")

print("\n--- v209 端点：我方全空 / 我方全填 ---")
for name, h in (("全空", [[] for _ in range(M)]), ("全填", [[0, 1, 2, 3] for _ in range(M)])):
    o0, o1 = ours(h, XS, True, 'v209', False)
    m0, m1, m, p = prec(o0, o1, g0, g1)
    print(f"v209 {name}: row0项={m0:3d} row1项={m1:3d} matched={m:3d} p={p:.6f}"
          f"   闭式 2Z/(2E)={2*Z/(2*E):.6f} / (E-1+Z)/(2E)={(E-1+Z)/(2*E):.6f}")

print("\n--- v208 只在 xb==0 的批上能对上（用窗把 b>0 的候选裁掉 = 闭窗的真实效果）---")
flt = [(XS[i], px_ref[BO[i] + 1] if BO[i] + 1 < len(px_ref) else n) for i in range(M)]
for i in range(M):
    flt[i] = (XS[i], px_ref[BO[i] + 1]) if BO[i] + 1 < bx + 1 else (0, 0)
o0, o1 = ours(g, XS, True, 'v208', True, flt)
m0, m1, m, p = prec(o0, o1, g0, g1)
print(f"v208(闭窗 + golden 全局号): row0项={m0} row1项={m1} matched={m} p={p:.6f}")

print("\n--- 单批退化：bx=by=1 ⇒ probe==false（且 seg==false ⇒ xb==0）---")
XS1 = xb_of(1, [0, 40], 1, [0, 20], 20)
base = ours(g, XS1, False, 'v202', False)
for r in ('v207', 'v208', 'v209'):
    o = ours(g, XS1, False, r, False)
    print(f"{r} 与 v202 逐位相同: {o == base}")
b0, b1 = golden(g, b_of(1, [0, 40]), [0, 40])
print(f"单批下三颗尺子读数 = v202 读数 = {prec(*base, b0, b1)[3]:.6f}")
