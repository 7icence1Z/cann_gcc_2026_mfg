import io
for p in ["tools/radius_hostsim_vec.py", "build/mk_vec_hostsim.py"]:
    s = io.open(p, encoding="utf-8").read()
    print("==", p, len(s), "B  ljy:", s.count("ljy"), " case19:", s.count("case 19:"), " ring:", s.count("ring"))
s = io.open("tools/radius_hostsim.py", encoding="utf-8").read()
print("main hostsim ljy:", s.count("ljy"))
