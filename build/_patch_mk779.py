# -*- coding: utf-8 -*-
"""一次性补丁：给 build/cloud24_mk779.py 加 `scalar` 诊断模式。"""
import pathlib

p = pathlib.Path("build/cloud24_mk779.py")
t = p.read_text(encoding="utf-8", newline="")

OLD = '''def main():
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{NEW}")'''

NEW = '''DMA_BLOCK = """        const int rem = (int)a.k - st;
        if (rem > 0) {
            DataCopyExtParams cp2;
            cp2.blockCount = (uint16_t)1u;
            cp2.blockLen   = (uint32_t)(rem * 8);
            cp2.srcStride  = 0u;
            cp2.dstStride  = 0u;
            cp2.rsv        = 0u;
            DataCopyPad(gw0[slot + st], stg, cp2);
            DataCopyPad(gw1[slot + st], stg, cp2);
        }
"""
# 诊断变体（`scalar`）：只保留铺底区 Duplicate 与对齐上取，尾部仍逐槽标量写。
#   ⇒ 它对不上 = 铺底区 / UB 布局有问题；它对得上 = 问题在 DataCopyPad 落盘本身。
SCALAR_BLOCK = """        for (int64_t j=st; j<(int64_t)a.k; ++j) { a.o0[slot+j]=-1; a.o1[slot+j]=-1; }
"""


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "dma"
    assert mode in ("dma", "scalar"), mode
    name = NEW if mode == "dma" else NEW + "-dbg"
    src = pathlib.Path(f"ops/radius/{BASE}")
    dst = pathlib.Path(f"ops/radius/{name}")'''

assert t.count(OLD) == 1
t = t.replace(OLD, NEW, 1)

OLD2 = '    out = text.encode("utf-8")'
NEW2 = ('    if mode == "scalar":\n'
        '        assert text.count(DMA_BLOCK) == 1\n'
        '        text = text.replace(DMA_BLOCK, SCALAR_BLOCK, 1)\n'
        '    out = text.encode("utf-8")')
assert t.count(OLD2) == 1
t = t.replace(OLD2, NEW2, 1)

t = t.replace('    print(f"{NEW}: md5', '    print(f"{name}: md5', 1)
t = t.replace('        f"# {NEW}\\n\\n"', '        f"# {name}\\n\\n"', 1)
t = t.replace("import shutil\n", "import shutil\nimport sys\n", 1)
p.write_bytes(t.encode("utf-8"))
print("patched", len(t))
