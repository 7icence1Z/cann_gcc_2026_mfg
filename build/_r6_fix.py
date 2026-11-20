import pathlib, re
p = pathlib.Path(r"D:\cann_gcc_2026_mfg\build\devlab\research\c6\driver.cpp")
s = p.read_text(encoding="utf-8")
s = s.replace("static void run_one(aclrtStream stream", "static int run_one(aclrtStream stream")
s = s.replace('if (rc != 0) { printf("malloc fail n=%d m=%d\\n", n, m); return; }',
              'if (rc != 0) { printf("malloc fail n=%d m=%d\\n", n, m); return 2; }')
s = s.replace('if (!tx || !ty || !tpx || !tpy || !to) { printf("tensor fail\\n"); return; }',
              'if (!tx || !ty || !tpx || !tpy || !to) { printf("tensor fail\\n"); return 2; }')
s = s.replace("    aclrtFree(dx); aclrtFree(dy); aclrtFree(dpx); aclrtFree(dpy); aclrtFree(dout);\n}\n\nint main",
              "    aclrtFree(dx); aclrtFree(dy); aclrtFree(dpx); aclrtFree(dpy); aclrtFree(dout);\n    return 0;\n}\n\nint main")
s = s.replace("        run_one(stream, grid[i].n, grid[i].m, grid[i].k, grid[i].hits, REPS);",
              "        if (run_one(stream, grid[i].n, grid[i].m, grid[i].k, grid[i].hits, REPS) != 0) { printf(\"run_one FAIL\\n\"); break; }")
# 参数解析
s = s.replace("""    if (argc >= 6) {
        grid.push_back({atoi(argv[3]), atoi(argv[4]), atoi(argv[2]), atoi(argv[5])});
    } else if (argc >= 4) {
        // K 扫描：固定 n,m，扫 K
        int n = atoi(argv[3]), m = (argc > 4) ? atoi(argv[4]) : 20000;
        int ks[] = {4, 8, 16, 32, 63};
        for (int i = 0; i < 5; ++i) { grid.push_back({n, m, ks[i], 3}); }
    } else {
        int ks[] = {32};
        int n = (argc > 2) ? atoi(argv[2]) : 2048;
        int ms[] = {20000};
        for (int a = 0; a < 1; ++a) { for (int b = 0; b < 1; ++b) { grid.push_back({n, ms[b], ks[a], 3}); } }
    }""",
"""    if (argc >= 6) {
        // reps K n m hits
        grid.push_back({atoi(argv[3]), atoi(argv[4]), atoi(argv[2]), atoi(argv[5])});
    } else if (argc >= 5) {
        // reps K n m  -> 同 n,m 扫 hits
        int n = atoi(argv[3]), m = atoi(argv[4]);
        int hs[] = {0, 3, 12, 40};
        for (int i = 0; i < 4; ++i) { grid.push_back({n, m, atoi(argv[2]), hs[i]}); }
    } else if (argc >= 4) {
        // reps K n  -> K 扫描
        int n = atoi(argv[3]);
        int ks[] = {4, 8, 16, 32, 63};
        for (int i = 0; i < 5; ++i) { grid.push_back({n, 20000, ks[i], 3}); }
    } else {
        grid.push_back({2048, 20000, 32, 3});
    }""")
p.write_text(s, encoding="utf-8", newline="\n")
print("ok", len(s))
