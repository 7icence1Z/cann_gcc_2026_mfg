# -*- coding: utf-8 -*-
"""一次性补丁：给 build/v2264_stream.py 加两条「本臂不得进入」的判题机形状用例。"""
import io

P = r'build\v2264_stream.py'
t = io.open(P, encoding='utf-8', newline='').read()

a = ("    cs.append(('stream-same-ign', 8192, 8192, 2, 64, 6.0, 'f16', True, True, 400))\n"
     "    return cs")
b = ("    cs.append(('stream-same-ign', 8192, 8192, 2, 64, 6.0, 'f16', True, True, 400))\n"
     "    # 判题机另两格（只在 V2264_SHAPES=1 时跑）：本臂**必须一格都不进**。\n"
     "    #   c4 同形但 fp32（D=2）=> 派发在 `kIsFp16` 的 else 支里；c5 是 fp16 但 D=3 => 被 `td_.d == 2u` 挡掉。\n"
     "    #   这两条只验「没被本臂接走」（进核=0）且结果与基线逐字节相同（A==B 仍只是旧路自比旧路）。\n"
     "    if os.environ.get('V2264_SHAPES') == '1':\n"
     "        cs.append(('shape-c4-n24k-m25600-f32', 24576, 25600, 2, 64, 6.0, 'f32', False, False, 400))\n"
     "        cs.append(('shape-c5-n57k-m5120-f16-d3', 57344, 5120, 3, 64, 6.0, 'f16', False, False, 400))\n"
     "    return cs")
assert a in t
t = t.replace(a, b)

a2 = "        if ent != BN:"
b2 = ("        want_ent = 0 if name.startswith('shape-') else BN\n"
      "        if ent != want_ent:")
assert a2 in t
t = t.replace(a2, b2)
t = t.replace("            chk.append('进入 %d/%d 核' % (ent, BN))",
              "            chk.append('进入 %d/%d 核（应 %d）' % (ent, BN, want_ent))")

a3 = "sys.exit(main())"
b3 = "if __name__ == '__main__':\n    sys.exit(main())"
assert t.rstrip().endswith(a3)
t = t.rstrip()[:-len(a3)] + b3 + "\n"

io.open(P, 'w', encoding='utf-8', newline='').write(t)
raw = open(P, 'rb').read()
print('patched bytes=%d CRLF=%d' % (len(raw), raw.count(b'\r\n')))
