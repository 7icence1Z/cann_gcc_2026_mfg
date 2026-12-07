import io
p = r"build\v414_faith\_v414_gen.sh"
s = io.open(p, encoding="utf-8", newline="").read()
if "RadiusFaithG" not in s:
    s = s.replace(
      'msopgen gen -i radius_faith_f.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op RadiusFaithF -m 1 > "$B/gen_f.log" 2>&1',
      'msopgen gen -i radius_faith_f.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op RadiusFaithF -m 1 > "$B/gen_f.log" 2>&1\n'
      'msopgen gen -i radius_faith_g.json -c ai_core-ascend910b3 -f aclnn -lan cpp -out proj -op RadiusFaithG -m 1 > "$B/gen_g.log" 2>&1')
    s = s.replace('cp -f "$B/files/radius_faith_f.cpp" "$B/proj/op_kernel/"',
                  'cp -f "$B/files/radius_faith_f.cpp" "$B/proj/op_kernel/"\ncp -f "$B/files/radius_faith_g.cpp" "$B/proj/op_kernel/"')
    s = s.replace('cp -f "$B/files/radius_faith_f.host.cpp" "$B/proj/op_host/radius_faith_f.cpp"',
                  'cp -f "$B/files/radius_faith_f.host.cpp" "$B/proj/op_host/radius_faith_f.cpp"\ncp -f "$B/files/radius_faith_g.host.cpp" "$B/proj/op_host/radius_faith_g.cpp"')
    s = s.replace('6-op', '7-op')
    io.open(p, "w", encoding="utf-8", newline="").write(s)
    print("gen.sh -> 7 ops,", len(s), "B")

p = r"build\_v414_faith.py"
s = io.open(p, encoding="utf-8", newline="").read()
s = s.replace('ARMS = "abcdef"', 'ARMS = "abcdefg"')
s = s.replace('{oracle.py,driver.cpp,data_c4,data_c5}', '{oracle.py,driver.cpp,data_c4,data_c5,data_mb}')
io.open(p, "w", encoding="utf-8", newline="").write(s)
print("stage ARMS -> abcdefg")
