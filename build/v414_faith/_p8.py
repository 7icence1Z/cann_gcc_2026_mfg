import io
p = r"build\_v414_faith.py"
s = io.open(p, encoding="utf-8", newline="").read()
old = '''    for ds in ("c4", "c5"):
        for tag in ("r0002", "r0020"):'''
new = '''    for ds, tag in (("c4", "r0002"), ("c4", "r0020"),
                    ("c5", "r0002"), ("c5", "r0020"), ("mb", "r0020")):'''
assert s.count(old) == 1
s = s.replace(old, new)
old = '''            remote = "%s/data_%s/timing_%s.csv" % (RHARN, ds, tag)
            try:
                _devlab.get(remote, str(dst / ("timing_%s_%s.csv" % (ds, tag))))
            except Exception as e:
                print("  miss", remote, str(e)[:60])'''
new = '''        remote = "%s/data_%s/timing_%s.csv" % (RHARN, ds, tag)
        try:
            _devlab.get(remote, str(dst / ("timing_%s_%s.csv" % (ds, tag))))
        except Exception as e:
            print("  miss", remote, str(e)[:60])'''
assert s.count(old) == 1
s = s.replace(old, new)
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("fetch patched")
