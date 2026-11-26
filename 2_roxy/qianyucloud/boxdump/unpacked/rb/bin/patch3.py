
import pathlib
src = pathlib.Path("/root/rb/bin/driver2.cpp").read_text()
old = "int64_t pd[1] = {2}, ps[1] = {1};"
if old not in src:
    old = "int64_t pd[1] = {2}; int64_t ps[1] = {1};"
assert old in src, [l for l in src.splitlines() if "pd[1]" in l or "ps[1]" in l]
new = ("int64_t pd[1] = {(int64_t)(bpx.size() / 8)};   /* [driver3] ptr 长度按文件实际条目数 */\n"
       "    int64_t ps[1] = {1};")
src = src.replace(old, new, 1)
assert "driver3" in src
pathlib.Path("/root/rb/bin/driver3.cpp").write_text(src)
print("patched", "pd[1]" in src, len(src))

