import io, sys, hashlib, os
p = r"ops\radius\v613-armvec\op_kernel\radius.cpp"
s = io.open(p, encoding="utf-8", newline="").read()
old = """    for (uint32_t e = 0; e < (uint32_t)VEC_CH; ++e) {\r\n        idx.SetValue(e, e * (uint32_t)(DD * 4));\r\n    }\r\n    PipeBarrier<PIPE_ALL>();"""
if old not in s:
    old = old.replace("\r\n", "\n")
n = s.count(old)
print("occurrences:", n)
new = """    // [v613] 向量造表，替换 1024 次标量 SetValue：与第 127 炮 `v326-vecgate` 同位置、同 count\r\n    //   (`VEC_CH=1024`)、同形态，真机 8/8 Pass。v599 是 [v327] 回退成标量版的，此处换回。\r\n    //   纯省时项：表内容逐位不变（off32[e] = e*(DD*4)），Gather 的偏移表语义不动。\r\n    {\r\n        LocalTensor<int32_t> off32 = idx.ReinterpretCast<int32_t>();\r\n        CreateVecIndex(off32, int32_t(0), (int32_t)VEC_CH);\r\n        PipeBarrier<PIPE_V>();\r\n        Muls(off32, off32, (int32_t)(DD * 4), (int32_t)VEC_CH);\r\n    }\r\n    PipeBarrier<PIPE_ALL>();"""
if "\r\n" not in old:
    new = new.replace("\r\n", "\n")
s = s.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="").write(s)
def md5(f):
    h = hashlib.md5()
    h.update(io.open(f, "rb").read())
    return h.hexdigest()
print("kernel md5:", md5(p))
print("host   md5:", md5(r"ops\radius\v613-armvec\op_host\radius.cpp"))
