import pathlib
p = pathlib.Path(r"D:\cann_gcc_2026_mfg\build\devlab\research\c6\driver.cpp")
s = p.read_text(encoding="utf-8")
s = s.replace("static int run_one(aclrtStream stream, int n, int m, int K, int HITS, int REPS)",
              "static int run_one(aclrtStream stream, int n, int m, int K, int HITS, int REPS, bool FULL)")
# 计时环：FULL 模式下每轮重做 host tiling
s = s.replace("""        for (int it = 0; it < WARM + REPS; ++it) {
            CK(aclrtSynchronizeStream(stream));
            CK(aclrtRecordEvent(e0, stream));
            CK(aclnnRadius(ws, wsSize, exec, stream));
            CK(aclrtRecordEvent(e1, stream));""",
"""        for (int it = 0; it < WARM + REPS; ++it) {
            CK(aclrtSynchronizeStream(stream));
            CK(aclrtRecordEvent(e0, stream));
            if (FULL) {
                uint64_t ws2 = 0; aclOpExecutor* ex2 = nullptr;
                int g2 = (int)aclnnRadiusGetWorkspaceSize(tx, ty, tpx, tpy, (double)r, (int64_t)K, false, to, &ws2, &ex2);
                if (g2 != 0) { printf("FULL tiling FAIL %d %s\\n", g2, aclGetRecentErrMsg()); return 2; }
                CK(aclnnRadius(ws, wsSize, ex2, stream));
            } else {
                CK(aclnnRadius(ws, wsSize, exec, stream));
            }
            CK(aclrtRecordEvent(e1, stream));""")
s = s.replace('''        if (run_one(stream, grid[i].n, grid[i].m, grid[i].k, grid[i].hits, REPS) != 0)''',
              '''        if (run_one(stream, grid[i].n, grid[i].m, grid[i].k, grid[i].hits, REPS, FULL) != 0)''')
s = s.replace('''    int REPS = (argc > 1) ? atoi(argv[1]) : 10;''',
'''    bool FULL = (argc > 1 && strcmp(argv[1], "full") == 0);
    if (FULL) { for (int i = 1; i < argc; ++i) { argv[i] = argv[i + 1]; } --argc; }
    int REPS = (argc > 1) ? atoi(argv[1]) : 10;''')
p.write_text(s, encoding="utf-8", newline="\n")
print("ok")
