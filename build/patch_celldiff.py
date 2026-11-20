import io, sys
P = "tools/cell_diff.py"
s = io.open(P, encoding="utf-8").read()

def sub1(old, new, tag):
    global s
    n = s.count(old)
    if n != 1:
        print("FAIL %s: %d 次" % (tag, n)); sys.exit(1)
    s = s.replace(old, new); print("  ok", tag)

# build_once 改为用第一个真实用例触发编译（原来用不存在的 _build.txt）
sub1(
'''def build_once(kernel):
    """用第一个用例编译出 IO exe 并保留，后面所有用例直接复用（省掉 N 次 g++）。"""
    if os.path.exists(IO_EXE):
        try:
            os.remove(IO_EXE)
        except OSError:
            pass
    case = os.path.join(WORK, "_build.txt")
    out = os.path.join(WORK, "_build_out.txt")
    cmd = [sys.executable, HOSTSIM, "--kernel", kernel, "--io-case", case,
           "--io-out", out, "--io-bn", "1", "--keep"]''',
'''def build_once(kernel, first_case):
    """借第一个用例触发一次编译并 --keep 住 exe，后面所有用例直接复用（省掉 N 次 g++）。"""
    if os.path.exists(IO_EXE):
        try:
            os.remove(IO_EXE)
        except OSError:
            pass
    out = os.path.join(WORK, "_build_out.txt")
    cmd = [sys.executable, HOSTSIM, "--kernel", kernel, "--io-case", first_case,
           "--io-out", out, "--io-bn", "1", "--keep"]''',
    "build_once-sig")

sub1(
'''    if not build_once(kernel):
        return 2''',
'''    if not build_once(kernel, cases[0][3]):
        return 2''',
    "build_once-call")

io.open(P, "w", encoding="utf-8", newline="\n").write(s)
print("cell_diff.py 补丁完成")
