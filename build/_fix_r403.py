# -*- coding: utf-8 -*-
"""r4_03 修两处 unsigned->float 强转（CCE 禁止）：改用浮点累加器。"""
import io

p = r'build\devlab\research\c4\r4_03_packprobe.sh'
s = io.open(p, encoding='utf-8', newline='').read()
miss = []


def rep(old, new, tag):
    global s
    if old in s:
        s = s.replace(old, new, 1)
    else:
        miss.append(tag)


# 1) 模 8 表：用浮点累加器（e % 8u 与 (float) 都删掉）
rep("""    for (uint32_t e = 0u; e < NB; ++e) {
        ixs.SetValue((int32_t)e, (int32_t)e);
        ixb.SetValue((int32_t)e, (int32_t)(e * 8u));
        md.SetValue((int32_t)e, (float)(e % 8u));
    }""",
    """    float fv = 0.0f;   // CCE 禁止 uint32->float 强转 ⇒ 用浮点累加器造 (i % 8) 表
    for (uint32_t e = 0u; e < NB; ++e) {
        ixs.SetValue((int32_t)e, (int32_t)e);
        ixb.SetValue((int32_t)e, (int32_t)(e * 8u));
        md.SetValue((int32_t)e, fv);
        fv += 1.0f;
        if (fv > 7.0f) { fv = 0.0f; }
    }""", 'modtable')

# 2) 掩码比较的标量：同样用浮点累加器
rep("""                for (uint32_t t8 = 0u; t8 < Q8; ++t8) {
                    LocalTensor<uint8_t> mq = m8[(int32_t)(t8 * 1024u)];
                    CompareScalar(mq, md, (float)t8, CMPMODE::EQ, al);""",
    """                float ft8 = 0.0f;
                for (uint32_t t8 = 0u; t8 < Q8; ++t8, ft8 += 1.0f) {
                    LocalTensor<uint8_t> mq = m8[(int32_t)(t8 * 1024u)];
                    CompareScalar(mq, md, ft8, CMPMODE::EQ, al);""", 'maskscalar')

io.open(p, 'w', encoding='utf-8', newline='\n').write(s)
print('miss:', miss)
bad = [c for c in s if ord(c) < 0x20 and c not in '\n\t']
print('control:', bad, 'bytes:', len(s.encode('utf-8')))
