import io, sys, json
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
for p in ["build/goldenheist/raw/re_01.bin", "build/goldenheist/raw/re_02.bin", "build/goldenheist/raw/re_03.bin"]:
    d = json.load(open(p, encoding="utf-8-sig"))
    print("==", p, d.get("_id"), d.get("status"), "result_n", len(d.get("result") or []), "total_tc", d.get("total_testcase_count"))
    for i, it in enumerate(d.get("result") or []):
        m = it.get("msg")
        if m:
            print(f"   case{i} {it.get('testcase_status')} msg={m[:900]!r}")
