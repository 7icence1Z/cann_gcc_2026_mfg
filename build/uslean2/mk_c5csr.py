"""build/uslean2/mk_c5csr.py —— 由 harness_uslean32.py 派生一份只多一个 c5 形状用例的驱动。

只读 harness_uslean32.py；产物是同目录的 harness_c5csr.py（新文件，不改任何既有脚本）。
新增用例的唯一目的：让 RadiusGlobalCSR<DD,true> 在本机 CPU shim 里被**真正执行**一次 ——
102 个既有用例里 m <= 77，永远过不了 CSR 的 `a.m >= 512` 门（AGENTS §9-⑳ 的同型盲点）。
"""
import io
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, 'harness_uslean32.py')
DST = os.path.join(HERE, 'harness_c5csr.py')

OLD = "    ('big-n4096m28', 4096, 28, 2, 8, 6.0, 'f32', 0, False, 400, 1, 1),"
NEW = OLD + "\n" + (
    "    # [c5csr] 新增：唯一能打开 RadiusGlobalCSR<3,true> 的用例\n"
    "    #   m=1515 >= 512 且 n=8192 >= 4096 且 m*k=96960 >= 65536 ⇒ SMALL_US=0, USE_CSR=1\n"
    "    #   r=42.5 / half=400 ⇒ r/L=0.0531（= 判题 c5 的比值）；c=800/9=88.9 ⇒ 2r/c=0.956 < 1 ⇒ v=8\n"
    "    ('c5v8-a', 8192, 1515, 3, 64, 42.5, 'f16', 0, False, 400, 1, 1),"
)

s = io.open(SRC, encoding='utf-8', newline='').read()
assert OLD in s, 'anchor line not found'
assert "c5v8-a" not in s, 'already patched'
io.open(DST, 'w', encoding='utf-8', newline='\n').write(s.replace(OLD, NEW))
print('written', DST, os.path.getsize(DST), 'B')
