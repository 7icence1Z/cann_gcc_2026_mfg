import io
P = "tools/cannjudge.py"
s = io.open(P, encoding="utf-8", errors="surrogateescape").read()
if "shots.py" in s:
    print("钩子已存在，跳过"); raise SystemExit(0)
anchor = "    if sid and wait:\n"
assert s.count(anchor) == 1, "anchor=%d" % s.count(anchor)
hook = '''    # 自动登记炮次：sid 是唯一键，成绩与耗时由查询端回填（见 tools/shots.py）。
    # 审计发现过「打了上百炮却查不到读数」，所以登记必须自动，不能靠手写。
    if sid:
        try:
            import subprocess as _sp
            _sp.run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                                  "shots.py"), "add", str(sid),
                     os.path.basename(os.path.abspath(directory or ""))], check=False)
        except Exception as _e:
            print("[submit] 炮次登记失败（不影响提交）: %s" % _e)
''' + anchor
s = s.replace(anchor, hook)
io.open(P, "w", encoding="utf-8", newline="\n", errors="surrogateescape").write(s)
print("已给 submit 装上自动登记钩子")
