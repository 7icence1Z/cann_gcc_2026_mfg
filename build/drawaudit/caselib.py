"""Tolerant case loader (read-only helper for the audit).

radius_ref.load_case() rejects the degenerate M=0 / N=0 cases whose float
payload is the literal '-' placeholder.  This helper reproduces its logic but
accepts '-' as an empty payload, so the audit can *count* the degenerate cases
instead of silently dropping them.  Everything else is byte-for-byte the same
decode as radius_ref (float32 widening of the stored f16/f32 payload).
"""
import io
import os
import sys

import numpy as np

ROOT = r'D:\cann_gcc_2026_mfg'
sys.path.insert(0, os.path.join(ROOT, 'tools'))
import radius_ref as R


def read_lines(path):
    with io.open(path, 'r', encoding='utf-8-sig', newline='') as f:
        text = f.read()
    lines = [ln.strip() for ln in text.splitlines()]
    while len(lines) > 7 and lines[-1] == '':
        lines.pop()
    return lines


def decode(hexstr, dtype, shape):
    if hexstr == '-':
        return np.zeros((int(shape[0]), int(shape[1])), dtype=np.float32)
    return R._decode_floats(hexstr, dtype, shape)


def load(path):
    """Returns (case, meta).  case has empty x/y when the payload is '-'."""
    lines = read_lines(path)
    head = lines[0].split()
    n, m, d, k = (int(head[0]), int(head[1]), int(head[2]), int(head[3]))
    ign = int(head[4])
    dtype = head[5].lower()
    r = float.fromhex(lines[1])
    bb = lines[2].split()
    bx, by = int(bb[0]), int(bb[1])
    px = np.array([int(t) for t in lines[3].split()], dtype=np.int64)
    py = np.array([int(t) for t in lines[4].split()], dtype=np.int64)
    x = decode(lines[5], dtype, (n, d))
    y = decode(lines[6], dtype, (m, d))
    degenerate = (n == 0 or m == 0 or k == 0)
    case = R.CASE(x=x, y=y, r=r, k=k, ptr_x=px, ptr_y=py,
                  ignore_same=bool(ign), dtype=dtype)
    meta = dict(n=n, m=m, d=d, k=k, ign=ign, dtype=dtype, bx=bx, by=by,
                degenerate=degenerate,
                d2pairs=int(n) * int(m))
    return case, meta


def list_cases(dirpath):
    return sorted(f for f in os.listdir(dirpath)
                  if f.endswith('.txt') and f.startswith('case'))
