import io

p = r'ops/radius/v2226-c3-break/op_kernel/radius.cpp'
s = io.open(p, encoding='utf-8', newline='').read()

anchor = 'template <int DD>\nstruct RadiusCsrUB {'
assert s.count(anchor) == 1, s.count(anchor)
gate = '''// ===== [v2226] 三道刀的总闸（1=开；bisect / 回退用，改这一个数字即可逐刀开关）=====
static constexpr int V2226_PACKV    = 1;   // 阶段 2 向量域算 (x,y) 打包字，阶段 4 少 2 次 UB 读
static constexpr int V2226_CIDMOV   = 1;   // 阶段 2 格号缓存改整块 `Adds<int32_t>`
static constexpr int V2226_HISTSCAN = 1;   // 阶段 3 四十行直方图前缀改 Hillis-Steele 扫描

'''
s = s.replace(anchor, gate + anchor, 1)

old = "    const bool packP = f16s && (!useHalo)"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, "    const bool packP = (V2226_PACKV != 0) && f16s && (!useHalo)", 1)

old = "    const bool scanHist = shHist && (DD == 2) && FP16 && (!kW)"
assert s.count(old) == 1, s.count(old)
s = s.replace(old, "    const bool scanHist = (V2226_HISTSCAN != 0) && shHist && (DD == 2) && FP16 && (!kW)", 1)

old = "        if (cidCache) { Adds(cidP[(uint32_t)(cidBase + pb0)], u.cidA, (int32_t)0, (uint32_t)len); }"
assert s.count(old) == 1, s.count(old)
new = """        if ((V2226_CIDMOV != 0) && cidCache) {
            Adds(cidP[(uint32_t)(cidBase + pb0)], u.cidA, (int32_t)0, (uint32_t)len);
        } else if (cidCache) {
            for (int32_t t2 = 0; t2 < len; ++t2) {
                cidP.SetValue((uint32_t)(cidBase + pb0 + t2), u.cidA.GetValue((uint32_t)t2));
            }
        }"""
s = s.replace(old, new, 1)

old = "        if (cidCache) { Adds(cidP[(uint32_t)(cidBase + (int32_t)npt + qb0)], u.cidA, (int32_t)0, (uint32_t)len); }"
assert s.count(old) == 1, s.count(old)
new = """        if ((V2226_CIDMOV != 0) && cidCache) {
            Adds(cidP[(uint32_t)(cidBase + (int32_t)npt + qb0)], u.cidA, (int32_t)0, (uint32_t)len);
        } else if (cidCache) {
            for (int32_t t2 = 0; t2 < len; ++t2) {
                cidP.SetValue((uint32_t)(cidBase + (int32_t)npt + qb0 + t2),
                              u.cidA.GetValue((uint32_t)t2));
            }
        }"""
s = s.replace(old, new, 1)

io.open(p, 'w', encoding='utf-8', newline='').write(s)
b = s.encode('utf-8')
print('patched, bytes =', len(b), 'crlf =', b.count(b'\r\n'), 'loneCR =', b.count(b'\r') - b.count(b'\r\n'))
