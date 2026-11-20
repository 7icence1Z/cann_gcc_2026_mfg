# -*- coding: utf-8 -*-
"""cellrank/verify_gates —— 逐行核实 v125/v134/v151 与 v173 的窗口表达式与剔除条件，
并对整段「语义核心」做去注释归一化 diff（防止标签相同但代码另有差异）。"""
import io, os, re, difflib

P KGS = [("v173-closedattrg", None), ("v125-closedglobal", "v173-closedattrg"),
         ("v134-closedlocal", "v173-closedattrg"), ("v151-closedby", "v173-closedattrg"),
         ("v115-suffixlocal", "v173-closedattrg")]

def load(pkg):
    p = os.path.join("ops", "radius", pkg, "op_kernel", "radius.cpp")
    return io.open(p, encoding="utf-8").read().split("\n")

def core_norm(lines):
    """只保留 unsigned int64 core 里的代码行：去 // 注释、去空行、去行首尾空白。"""
    out, on = [], False
    for ln in lines:
        if "[CORE-BEGIN]" in ln:
            on = True
        if not on:
            continue
        s = ln.split("//")[0].rstrip()
        if not s.strip():
            continue
        out.append(s.strip())
        if "[CORE-END]" in ln:
            break
    return out
