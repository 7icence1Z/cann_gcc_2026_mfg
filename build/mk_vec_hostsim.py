import io
from pathlib import Path

src = Path("tools/radius_hostsim.py")
dst = Path("tools/radius_hostsim_vec.py")
t = src.read_text(encoding="utf-8")

# 1) 独立临时文件，避免与并发 agent 的 radius_sim.cpp 串味（AGENTS §8.3）
for a, b in (("radius_sim.cpp", "radius_sim_vec.cpp"),
             ("radius_sim.exe", "radius_sim_vec.exe"),
             ("radius_half.cpp", "radius_half_vec.cpp")):
    assert a in t, a
    t = t.replace(a, b)

# 2) 把向量桩接到 PRELUDE 后面（桩里有 AscendC::LocalTensor 等）
old = "#define __gm__\n'''"
assert t.count(old) == 1, t.count(old)
new = ("#define __gm__\n'''\n"
       "\n"
       "# [vec] 接上 AscendC 向量桩（仅本地语义门禁用；见 build/vec_shim.h）\n"
       "with open(os.path.join(ROOT, 'build', 'vec_shim.h'), encoding='utf-8') as _vf:\n"
       "    PRELUDE = PRELUDE + _vf.read()\n")
t = t.replace(old, new, 1)
dst.write_text(t, encoding="utf-8", newline="\n")
print("wrote", dst, len(t.encode("utf-8")), "B")
