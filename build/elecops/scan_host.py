import os, re, io, sys

ROOT = r"D:\cann_gcc_2026_mfg\build\elecops\_repo\2026_elec_operator_competition"
OUT = r"D:\cann_gcc_2026_mfg\build\elecops\_scan_host.txt"

# representative files: (op, team, relpath)
REPS = [
    ("pinv", "whu_hyosungsink", r"preliminary\submissioins\whu_hyosungsink\code\pinv\op_host\linalg_pinv.cpp"),
    ("det", "ecjtu_dihidao", r"preliminary\submissioins\ecjtu_dihidao\code\det\op_host\linalg_det.cpp"),
    ("det", "zju_liantian", r"preliminary\submissioins\zju_liantian\code\det\op_host\linalg_det.cpp"),
    ("eigh", "xdInternet", r"preliminary\submissioins\xdInternet\code\LinalgEigh\op_host\linalg_eigh.cpp"),
    ("lstsq", "qunzhongjia", r"preliminary\submissioins\qunzhongjia\code\lstsq\op_host\linalg_lstsq.cpp"),
    ("solve", "snnu", r"preliminary\submissioins\snnu_To_the_distant_horizon\code\solve\op_host\linalg_solve.cpp"),
    ("swiglu", "ceprei_Tnx", r"preliminary\submissioins\ceprei_Tnx\code\swiglu\op_host\swi_glu.cpp"),
    ("swiglu", "jnu_operators-selling", r"preliminary\submissioins\jnu_operators-selling\code\op_host\swi_glu.cpp"),
    ("firedecode", "nju_beyond-attention", r"preliminary\submissioins\nju_beyond-attention\code\firecandidatedecodefusion\op_host\fire_candidate_decode_fusion.cpp"),
    ("safetybelt", "xjtu_delicate02", r"preliminary\submissioins\xjtu_delicate02\code\safetybeltviolationgeometry\op_host\safety_belt_violation_geometry.cpp"),
    ("splineconv", "jnu_op-dhltat", r"preliminary\submissioins\jnu_op-dhltat\code\splineconv\op_host\spline_conv.cpp"),
    ("treeline", "xjtu_qingmengyaxinghe", r"preliminary\submissioins\xjtu_qingmengyaxinghe\code\treelinemindistance\op_host\tree_line_min_distance.cpp"),
    ("kptsoftargmax", "xdInternet", r"final\submissioins\xdInternet\code\FusedDisconnectorKeypointSoftArgmax\op_host\fused_disconnector_keypoint_soft_argmax.cpp"),
    ("kptsoftargmax", "nju_beyond-attention", r"final\submissioins\nju_beyond-attention\code\fuseddisconnectorkptsoftargmax\op_host\fused_disconnector_keypoint_soft_argmax.cpp"),
    ("unique_v3", "repo", r"..\unique_v3\op_host\unique_v3_tiling.cpp"),
]

pat = re.compile(r"SetBlockDim|GetWorkspaceSizes|workspace|ASCENDC_TPL|SetTilingKey|AddTiling|BlockDim|TilingData|coreNum|CoreNum")

out = []
for op, team, rel in REPS:
    p = os.path.normpath(os.path.join(ROOT, rel))
    if not os.path.exists(p):
        out.append("### MISSING %s %s %s" % (op, team, p)); continue
    with io.open(p, "r", encoding="utf-8", errors="replace", newline="") as f:
        lines = f.read().split("\n")
    out.append("=" * 100)
    out.append("### %s | %s | %s | %d lines | %d bytes" % (op, team, rel, len(lines), os.path.getsize(p)))
    hits = [i for i, l in enumerate(lines) if pat.search(l)]
    # merge into blocks with +-4 context
    blocks = []
    for i in hits:
        a, b = max(0, i - 4), min(len(lines) - 1, i + 4)
        if blocks and a <= blocks[-1][1] + 1:
            blocks[-1][1] = b
        else:
            blocks.append([a, b])
    for a, b in blocks:
        out.append("--- L%d-%d" % (a + 1, b + 1))
        for k in range(a, b + 1):
            out.append("%6d| %s" % (k + 1, lines[k].rstrip()))
with io.open(OUT, "w", encoding="utf-8", newline="\n") as f:
    f.write("\n".join(out))
print("wrote", OUT, len(out), "lines")
