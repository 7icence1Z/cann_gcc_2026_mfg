# -*- coding: utf-8 -*-
"""build/covermatrix/reach.py —— kernel 分支可达性检查（轻量静态求值）

它回答一个问题：**这套用例矩阵到底走到 kernel 的哪些分支？哪些 if 一次都没进过？**

做法（刻意保持"轻量"，不通读/不整文件解析 kernel）：
  1. 只取 `if (` 行（等价于 `grep -n 'if ('`），跨行的条件把括号配平后拼起来；
  2. 扫一遍 `const/标量 <名> = <表达式>;` 形式的**行级声明**与 `constexpr` 常量
     （含同目录 `radius_tiling.h`），按出现顺序求值 —— 这样 `tail = slots % 8`、
     `split = aligned && tail != 0 && splitBlocks > 1` 这种"拐了两道弯"的条件也能求；
  3. 把用例参数（`a.m/a.k/a.n/a.bx/a.by/a.seg`、`td.*`、`args_.*`）代入，用三值
     逻辑求值：能静态定的给 True/False，定不了的给 `?`（未定）；
  4. 汇总成「分支行号 × {真, 假, 未定}」，并单独列出**恒真/恒假**的分支
     —— 恒假 = `then` 一次都没执行过 = 我们从没测到它。

用法：
    python build/covermatrix/reach.py --kernel ops/radius/v195-nearestk/op_kernel/radius.cpp \
        --index build/check_v211/cases/index.tsv          # 旧 519 条
    python build/covermatrix/reach.py --kernel ops/radius/v195-nearestk/op_kernel/radius.cpp \
        --index build/covermatrix/cases/index.tsv         # 新矩阵

关键约定（都印在表头里，避免误读）：
  * `--blocks N`   ：`GetBlockNum()` 的取值（hostsim 的 `--io-bn`）。旧本地跑到过
                     1/3/7/40；`--io-case` 默认 1。多核分支对它是敏感的。
  * `--aligned 0|1`：`out` 指针是否 64B 对齐（`reinterpret_cast<uint64_t>(out) % 64 == 0`）。
                     静态无法得知，由调用方声明；默认 1。
  * `block`（`GetBlockIdx()`）当作自由变量，在 {0, blocks-1} 上取遍：
      "可达真" = 存在某个核执行到；"恒假" = 任何核都执行不到。
"""

import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# ==========================================================================
# 三值逻辑求值器
# ==========================================================================
class _Unk(object):
    __slots__ = ()

    def __repr__(self):
        return '?'


UNK = _Unk()

CAST_TYPES = {'int64_t', 'uint64_t', 'int32_t', 'uint32_t', 'int16_t',
              'uint16_t', 'int8_t', 'uint8_t', 'size_t', 'int', 'unsigned',
              'float', 'double', 'bool', 'int64_t*', 'char'}
SIZEOF = {'int64_t': 8, 'uint64_t': 8, 'int32_t': 4, 'uint32_t': 4,
          'int16_t': 2, 'uint16_t': 2, 'int8_t': 1, 'uint8_t': 1,
          'float': 4, 'double': 8, 'half': 2, 'float16': 2, 'char': 1}

TOK = re.compile(r"""
    \s*(?:
        (?P<num>0[xX][0-9a-fA-F]+[uUlL]*|(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?[fFlLuU]*)
      | (?P<id>[A-Za-z_]\w*)
      | (?P<op><<|>>|<=|>=|==|!=|&&|\|\||[-+*/%&|^~!<>?:()\[\].,])
    )""", re.X)


def tokenize(s):
    out = []
    i = 0
    while i < len(s):
        m = TOK.match(s, i)
        if not m:
            if s[i:].strip() == '':
                break
            out.append(('op', s[i]))
            i += 1
            continue
        if m.group('num') is not None:
            t = m.group('num').rstrip('uUlLfF') or m.group('num')
            try:
                v = int(t, 16) if t.lower().startswith('0x') else (
                    float(t) if ('.' in t or 'e' in t.lower()) else int(t))
            except ValueError:
                v = UNK
            out.append(('num', v))
        elif m.group('id') is not None:
            out.append(('id', m.group('id')))
        else:
            out.append(('op', m.group('op')))
        i = m.end()
    return out


class Parser(object):
    def __init__(self, toks):
        self.t = toks
        self.i = 0

    def peek(self, k=0):
        j = self.i + k
        return self.t[j] if j < len(self.t) else (None, None)

    def eat(self, val):
        if self.peek()[1] == val:
            self.i += 1
            return True
        return False

    def parse(self):
        e = self.ternary()
        return e

    def ternary(self):
        c = self.binary(0)
        if self.eat('?'):
            a = self.ternary()
            self.eat(':')
            b = self.ternary()
            return ('tern', c, a, b)
        return c

    LEVELS = [('||',), ('&&',), ('|',), ('^',), ('&',), ('==', '!='),
              ('<', '<=', '>', '>='), ('<<', '>>'), ('+', '-'),
              ('*', '/', '%')]

    def binary(self, lv):
        if lv >= len(self.LEVELS):
            return self.unary()
        left = self.binary(lv + 1)
        while True:
            k, v = self.peek()
            if k == 'op' and v in self.LEVELS[lv]:
                self.i += 1
                right = self.binary(lv + 1)
                left = ('bin', v, left, right)
            else:
                return left

    def unary(self):
        k, v = self.peek()
        if k == 'op' and v in ('!', '-', '+', '~'):
            self.i += 1
            return ('un', v, self.unary())
        return self.postfix()

    def postfix(self):
        e = self.primary()
        while True:
            k, v = self.peek()
            if k == 'op' and v == '.':
                self.i += 1
                k2, v2 = self.peek()
                if k2 != 'id':
                    return e
                self.i += 1
                e = ('mem', e, v2)
            elif k == 'op' and v == '[':
                self.i += 1
                self.ternary()
                self.eat(']')
                e = ('unk',)
            elif k == 'op' and v == '(':
                self.i += 1
                args = []
                if not self.eat(')'):
                    while True:
                        args.append(self.ternary())
                        if self.eat(')'):
                            break
                        self.eat(',')
                e = ('call', e, args)
            else:
                return e

    def primary(self):
        k, v = self.peek()
        if k == 'num':
            self.i += 1
            return ('num', v)
        if k == 'op' and v == '(':
            self.i += 1
            e = self.ternary()
            self.eat(')')
            return e
        if k == 'id':
            nxt = self.peek(1)
            if v == 'sizeof':
                self.i += 2                       # sizeof (
                depth = 1
                parts = []
                while depth and self.i < len(self.t):
                    kk, vv = self.t[self.i]
                    if kk == 'op' and vv == '(':
                        depth += 1
                    elif kk == 'op' and vv == ')':
                        depth -= 1
                        if depth == 0:
                            self.i += 1
                            break
                    if depth:
                        parts.append(str(vv))
                    self.i += 1
                ty = ''.join(parts).strip()
                return ('num', SIZEOF[ty]) if ty in SIZEOF else ('unk',)
            if nxt[0] == 'op' and nxt[1] == '<' and (v in ('static_cast',
                                                          'reinterpret_cast',
                                                          'const_cast')):
                self.i += 2
                depth = 1
                parts = []
                while depth and self.i < len(self.t):
                    kk, vv = self.t[self.i]
                    if kk == 'op' and vv == '<':
                        depth += 1
                    elif kk == 'op' and vv == '>':
                        depth -= 1
                        if depth == 0:
                            self.i += 1
                            break
                        parts.append(str(vv))
                    elif depth > 1:
                        parts.append(str(vv))
                    elif depth == 1:
                        parts.append(str(vv))
                    self.i += 1
                ty = ''.join(parts).strip()
                inner = self.unary()
                if v == 'reinterpret_cast':
                    return ('unk',)
                return ('cast', ty, inner)
            if v == 'true':
                self.i += 1
                return ('num', True)
            if v == 'false':
                self.i += 1
                return ('num', False)
            self.i += 1
            return ('id', v)
        self.i += 1
        return ('unk',)


def parse_expr(s):
    try:
        return Parser(tokenize(s)).parse()
    except Exception:
        return ('unk',)


def _num(x):
    return not isinstance(x, _Unk)


def ev(node, env):
    op = node[0]
    if op == 'num':
        return node[1]
    if op == 'unk':
        return UNK
    if op == 'id':
        return env.get(node[1], UNK)
    if op == 'mem':
        base = ev(node[1], env)
        # 成员访问只认 "a.k" 这种点号名字：直接查 env 里的全名
        name = _memname(node)
        if name is not None:
            return env.get(name, UNK)
        return UNK if not isinstance(base, _Unk) else UNK
    if op == 'un':
        a = ev(node[2], env)
        if not _num(a):
            return UNK
        if node[1] == '!':
            return (not a)
        if node[1] == '-':
            return -a
        if node[1] == '+':
            return +a
        if node[1] == '~':
            return ~int(a)
        return UNK
    if op == 'cast':
        a = ev(node[2], env)
        if not _num(a):
            return UNK
        ty = node[1]
        if ty in ('float', 'double'):
            return float(a)
        if ty == 'bool':
            return bool(a)
        try:
            return int(a)
        except Exception:
            return UNK
    if op == 'call':
        name = _callee(node[1])
        if name == 'GetBlockNum':
            return env.get('__blocks', UNK)
        if name == 'GetBlockIdx':
            return env.get('__block', UNK)
        return UNK
    if op == 'tern':
        c = ev(node[1], env)
        if isinstance(c, _Unk):
            return UNK
        return ev(node[2], env) if c else ev(node[3], env)
    if op == 'bin':
        a = ev(node[2], env)
        b = ev(node[3], env)
        o = node[1]
        if o == '&&':
            if _num(a) and not a:
                return False
            if _num(b) and not b:
                return False
            if _num(a) and _num(b):
                return bool(a) and bool(b)
            return UNK
        if o == '||':
            if _num(a) and a:
                return True
            if _num(b) and b:
                return True
            if _num(a) and _num(b):
                return bool(a) or bool(b)
            return UNK
        if not (_num(a) and _num(b)):
            return UNK
        try:
            if o == '+':
                return a + b
            if o == '-':
                return a - b
            if o == '*':
                return a * b
            if o == '/':
                return (a // b) if isinstance(a, int) and isinstance(b, int) else a / b
            if o == '%':
                return a % b
            if o == '==':
                return a == b
            if o == '!=':
                return a != b
            if o == '<':
                return a < b
            if o == '<=':
                return a <= b
            if o == '>':
                return a > b
            if o == '>=':
                return a >= b
            if o == '&':
                return int(a) & int(b)
            if o == '|':
                return int(a) | int(b)
            if o == '^':
                return int(a) ^ int(b)
            if o == '<<':
                return int(a) << int(b)
            if o == '>>':
                return int(a) >> int(b)
        except Exception:
            return UNK
    return UNK


def _memname(node):
    """把 a.k / td.n / args_.bx / td_.r2 还原成 'a.k' 这样的全名。"""
    parts = []
    cur = node
    while cur[0] == 'mem':
        parts.append(cur[2])
        cur = cur[1]
    if cur[0] != 'id':
        return None
    parts.append(cur[1])
    return '.'.join(reversed(parts))


def _callee(node):
    if node[0] == 'id':
        return node[1]
    if node[0] == 'mem':
        return _memname(node)
    return None


# ==========================================================================
# kernel 侧：取 if 行 + 行级声明求值
# ==========================================================================
DECL_RE = re.compile(
    r'^\s*(?:const\s+|constexpr\s+|static\s+)*'
    r'(u?int(?:8|16|32|64)_t|size_t|float|double|bool|int|unsigned|char)'
    r'\s+([A-Za-z_]\w*)\s*=\s*(.+?);\s*(?://.*)?$')
CONSTEXPR_RE = re.compile(
    r'^\s*(?:constexpr|const)\s+\w+\s+([A-Za-z_]\w*)\s*=\s*(.+?);')
SEG_RE = re.compile(r'\b(?:args_|a)\.seg\s*=\s*(.+?);')


def read_lines(path):
    with open(path, 'r', encoding='utf-8', errors='replace') as f:
        return f.read().split('\n')


def is_comment(line):
    s = line.strip()
    return s.startswith('//') or s.startswith('*') or s.startswith('/*')


def extract_if_lines(lines):
    """返回 [(lineno, 条件字符串)]。跨行条件按括号配平合并（最多 5 行）。"""
    out = []
    for idx, raw in enumerate(lines):
        if is_comment(raw):
            continue
        m = re.search(r'(?:^|\s|})\s*(?:else\s+)?if\s*\(', raw)
        if not m:
            continue
        start = raw.index('(', m.start())
        buf = raw[start:]
        ln = idx
        depth = 0
        joined = ''
        while ln < len(lines) and ln - idx < 5:
            seg = buf if ln == idx else lines[ln]
            for ch in seg:
                joined += ch
                if ch == '(':
                    depth += 1
                elif ch == ')':
                    depth -= 1
                    if depth == 0:
                        break
            if depth == 0:
                break
            ln += 1
        if depth != 0:
            continue
        cond = joined.strip()
        if cond.startswith('(') and cond.endswith(')'):
            cond = cond[1:-1]
        cond = re.sub(r'\s+', ' ', cond)
        out.append((idx + 1, cond))
    return out


def scrape_constants(lines, symbols):
    """把行级 `T x = expr;` / `constexpr T x = expr;` 依次求值进 symbols。"""
    for idx, raw in enumerate(lines):
        if is_comment(raw):
            continue
        m = CONSTEXPR_RE.match(raw) or DECL_RE.match(raw)
        if not m:
            continue
        name = m.group(1)
        rhs = m.group(2).strip()
        if name in PROTECTED:
            continue
        if '[' in rhs or '{' in rhs:
            continue
        node = parse_expr(rhs)
        v = ev(node, symbols)
        symbols[name] = v


PROTECTED = {'blocks', 'block', 'aligned'}


def parse_decls(lines):
    """把行级声明预解析成 [(name, node)]，供每条用例代入 td.* 后顺序求值。"""
    prog = []
    for raw in lines:
        if is_comment(raw):
            continue
        m = CONSTEXPR_RE.match(raw) or DECL_RE.match(raw)
        if not m:
            continue
        name = m.group(1)
        rhs = m.group(2).strip()
        if name in PROTECTED or '[' in rhs or '{' in rhs:
            continue
        prog.append((name, parse_expr(rhs)))
    return prog


def apply_decls(prog, env):
    for name, node in prog:
        v = ev(node, env)
        if isinstance(v, _Unk) and name in env:
            continue                       # 别用 ? 覆盖已知值
        env[name] = v
    return env


def split_atoms(cond):
    """把条件按顶层 && / || 切成原子，用来暴露"复合条件里恒真的那一项"。"""
    atoms = []
    depth = 0
    cur = ''
    i = 0
    while i < len(cond):
        two = cond[i:i + 2]
        if two in ('&&', '||'):
            if depth == 0:
                atoms.append(cur.strip())
                cur = ''
            else:
                cur += two
            i += 2
            continue
        ch = cond[i]
        if ch == '(':
            depth += 1
        elif ch == ')':
            depth -= 1
        cur += ch
        i += 1
    atoms.append(cur.strip())
    return [x for x in atoms if x]


def find_seg_expr(lines):
    for raw in lines:
        if is_comment(raw):
            continue
        m = SEG_RE.search(raw)
        if m:
            return m.group(1).strip()
    return None


# ==========================================================================
# 用例侧
# ==========================================================================
def load_index(path):
    cases = []
    with open(path, 'r', encoding='utf-8') as f:
        for ln in f:
            t = ln.rstrip('\n').split('\t')
            if len(t) < 11:
                continue
            try:
                cases.append(dict(
                    idx=int(t[0]), N=int(t[2]), M=int(t[3]), D=int(t[4]),
                    K=int(t[5]), ign=int(t[6]), fp16=int(t[7]),
                    r=float.fromhex(t[8]) if 'p' in t[8] else float(t[8]),
                    bx=int(t[9]), by=int(t[10])))
            except ValueError:
                continue
    return cases


def f32(x):
    import struct
    try:
        return struct.unpack('<f', struct.pack('<f', x))[0]
    except OverflowError:
        return float('inf') if x > 0 else float('-inf')


def case_env(c, blocks, aligned, seg_expr, base_syms, seg_mode):
    N, M, D, K = c['N'], c['M'], c['D'], c['K']
    bx, by, ign, fp16, r = c['bx'], c['by'], c['ign'], c['fp16'], c['r']
    rv = f32(r)
    r2v = f32(rv * rv) if rv > 0.0 else 0.0
    env = dict(base_syms)
    pairs = {
        'm': M, 'n': N, 'k': K, 'bx': bx, 'by': by, 'd': D,
        'ignSame': ign, 'r2': r2v, 'isFp16': fp16, 'radius': rv,
        'queryCount': M, 'referenceCount': N, 'referenceBatches': by,
        'neighbors': K, 'dimension': D,
        'D': D, 'DD': D, 'FP16': fp16, 'T': UNK, 'Clipped': UNK,
    }
    for k, v in list(pairs.items()):
        env[k] = v
    for pref in ('a', 'td', 'td_', 'args_'):
        for k, v in list(pairs.items()):
            env['%s.%s' % (pref, k)] = v
    env['GetBlockNum'] = UNK
    env['__blocks'] = blocks
    env['__block'] = 0
    env['blocks'] = blocks          # GetBlockNum() 的声明值（PROTECTED，不走 decl）
    env['block'] = 0                # 由 truth_set 在 {0, blocks-1} 上取遍
    env['aligned'] = aligned
    # seg
    seg = UNK
    if seg_mode == '1':
        seg = 1
    elif seg_mode == '0':
        seg = 0
    elif seg_mode == 'bx>1':
        seg = (bx > 1)
    elif seg_mode == 'by>1':
        seg = (by > 1)
    elif seg_mode == 'ign':
        seg = ign
    elif seg_expr:
        seg = ev(parse_expr(seg_expr), env)
    env['a.seg'] = seg
    env['seg'] = seg
    return env


def truth_set(cond_node, env, blocks):
    """在 block ∈ {0, blocks-1} 上取遍，返回可能的真值集合。"""
    ts = set()
    cands = set([0])
    if blocks > 1:
        cands.add(blocks - 1)
    cands |= set(range(min(blocks, 3)))
    for blk in sorted(cands):
        env['__block'] = blk
        env['block'] = blk
        v = ev(cond_node, env)
        if isinstance(v, _Unk):
            ts.add('?')
        else:
            ts.add(bool(v))
    return ts


def _verdict(any_true, any_false, nT, nF, nQ):
    if not any_true and not any_false:
        return '全未定'
    if not any_true:
        base = '恒假 ⇒ then 从未执行'
    elif not any_false:
        base = '恒真 ⇒ else 从未执行'
    elif nT == 0 and nF == 0:
        return '仅运行期可变'
    else:
        base = '真假都有'
    return base + ('*' if nQ else '')


def _tally(nodes, cases, blocks, aligned, seg_expr, base_syms, seg_mode, prog):
    """对一个节点列表逐用例求值并汇总。"""
    res = []
    envs = []
    for c in cases:
        env = case_env(c, blocks, aligned, seg_expr, base_syms, seg_mode)
        apply_decls(prog, env)
        envs.append(env)
    for label, node in nodes:
        nT = nF = nQ = 0
        anyT = anyF = False
        for env in envs:
            ts = truth_set(node, env, blocks)
            if '?' in ts:
                nQ += 1
                anyT = anyT or (True in ts)
                anyF = anyF or (False in ts)
            elif ts == {True}:
                nT += 1
                anyT = True
            elif ts == {False}:
                nF += 1
                anyF = True
            else:
                nQ += 1
                anyT = anyF = True
        res.append(dict(label=label, T=nT, F=nF, Q=nQ, anyT=anyT, anyF=anyF,
                        verdict=_verdict(anyT, anyF, nT, nF, nQ)))
    return res


def analyze(kernel, index, blocks, aligned, seg_mode, tiling_header):
    lines = read_lines(kernel)
    if_lines = extract_if_lines(lines)
    seg_expr = find_seg_expr(lines)

    base_syms = {'__blocks': blocks, '__block': 0}
    hdr_lines = []
    if tiling_header and os.path.exists(tiling_header):
        hdr_lines = read_lines(tiling_header)
        scrape_constants(hdr_lines, base_syms)
    base_syms['__blocks'] = blocks
    base_syms['__block'] = 0
    prog = parse_decls(lines)

    cases = load_index(index)
    if not cases:
        raise SystemExit('用例索引 %s 里没有可解析的行' % index)

    branch_nodes = [(lineno, parse_expr(cond)) for lineno, cond in if_lines]
    rows = _tally(branch_nodes, cases, blocks, aligned, seg_expr,
                  base_syms, seg_mode, prog)
    conds = dict(if_lines)
    for r in rows:
        r['line'] = r['label']
        r['cond'] = conds[r['label']]

    atom_nodes = []
    seen = set()
    for lineno, cond in if_lines:
        for at in split_atoms(cond):
            if (lineno, at) in seen:
                continue
            seen.add((lineno, at))
            atom_nodes.append(((lineno, at), parse_expr(at)))
    arows = _tally(atom_nodes, cases, blocks, aligned, seg_expr,
                   base_syms, seg_mode, prog)
    for r in arows:
        r['line'], r['atom'] = r['label']
    return rows, arows, len(cases), seg_expr


def fmt_table(rows, width, keyname):
    out = []
    out.append('| 行号 | %-*s | 真 | 假 | 未定 | 可达真 | 可达假 | 判定 |'
               % (width, keyname))
    out.append('|---:|---|---:|---:|---:|:--:|:--:|---|')
    for r in rows:
        txt = r[keyname]
        if len(txt) > width:
            txt = txt[:width - 1] + '…'
        out.append('| %d | `%s` | %d | %d | %d | %s | %s | %s |'
                   % (r['line'], txt, r['T'], r['F'], r['Q'],
                      'Y' if r['anyT'] else '-', 'Y' if r['anyF'] else '-',
                      r['verdict']))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--kernel', required=True)
    ap.add_argument('--index', required=True)
    ap.add_argument('--blocks', type=int, default=2,
                    help='GetBlockNum() 的取值（hostsim --io-bn）；默认 2')
    ap.add_argument('--aligned', type=int, default=1, choices=[0, 1],
                    help='out 指针 64B 对齐？默认 1')
    ap.add_argument('--seg-mode', default='auto',
                    choices=['auto', '0', '1', 'bx>1', 'by>1', 'ign'])
    ap.add_argument('--tiling-header', default=None,
                    help='默认取 kernel 同目录的 *tiling.h')
    ap.add_argument('--width', type=int, default=52)
    ap.add_argument('--label', default='', help='表标题（写报告用）')
    ap.add_argument('--no-atoms', action='store_true',
                    help='不印"复合条件的原子"表')
    ap.add_argument('--only-const', action='store_true',
                    help='分支表只印恒真/恒假行')
    ap.add_argument('--compare', default=None,
                    help='再读一份 index.tsv，只印"判定发生变化"的分支/原子')
    a = ap.parse_args()

    th = a.tiling_header
    if th is None:
        d = os.path.dirname(os.path.abspath(a.kernel))
        for fn in sorted(os.listdir(d)):
            if fn.endswith('tiling.h'):
                th = os.path.join(d, fn)
                break
    rows, arows, ncase, seg_expr = analyze(a.kernel, a.index, a.blocks,
                                           a.aligned, a.seg_mode, th)

    def rel(p):
        return os.path.relpath(p, ROOT).replace('\\', '/') if os.path.abspath(p).startswith(ROOT) else p

    print('## %s' % (a.label or os.path.basename(a.kernel)))
    print('')
    print('- kernel : `%s`' % rel(a.kernel))
    print('- cases  : `%s`（%d 条）' % (rel(a.index), ncase))
    print('- 假设   : blocks=%d, aligned=%d, seg=%s'
          % (a.blocks, a.aligned,
             seg_expr if (a.seg_mode == 'auto' and seg_expr) else a.seg_mode))
    const = [r for r in rows if r['verdict'].startswith('恒')]
    print('- if 分支 : %d 条，其中恒真/恒假 %d 条' % (len(rows), len(const)))
    acnst = [r for r in arows if r['verdict'].startswith('恒')]
    print('- 原子    : %d 个，其中恒真/恒假 %d 个'
          % (len(arows), len(acnst)))
    print('')
    show = [r for r in rows if (r['verdict'].startswith('恒')
                                or not a.only_const)]
    print('### 分支表（if 行 × {真,假,未定}）')
    print('')
    print('\n'.join(fmt_table(show, a.width, 'cond')))
    print('')
    print('### 恒真/恒假的分支（= 本地从未覆盖到）')
    print('')
    if not const:
        print('（没有）')
    for r in const:
        print('- L%d `%s` → %s（真 %d / 假 %d / 未定 %d）'
              % (r['line'], r['cond'], r['verdict'], r['T'], r['F'], r['Q']))
    if not a.no_atoms:
        print('')
        print('### 复合条件的原子（暴露"恒真的那一项"）')
        print('')
        print('\n'.join(fmt_table(arows, a.width, 'atom')))
        print('')
        print('### 恒真/恒假的原子')
        print('')
        if not acnst:
            print('（没有）')
        for r in acnst:
            print('- L%d `%s` → %s（真 %d / 假 %d / 未定 %d）'
                  % (r['line'], r['atom'], r['verdict'], r['T'], r['F'], r['Q']))
    print('')
    print('> 判定带 `*` = 结论只建立在"已定"用例上（另有未定用例）。')

    if a.compare:
        orows, oarows, oncase, _ = analyze(a.kernel, a.compare, a.blocks,
                                           a.aligned, a.seg_mode, th)
        print('')
        print('### 判定变化：`%s`（%d 条）→ `%s`（%d 条），blocks=%d'
              % (rel(a.compare), oncase, rel(a.index), ncase, a.blocks))
        print('')
        print('| 行号 | 条件/原子 | 旧 | 新 | 旧(真/假/未定) | 新(真/假/未定) |')
        print('|---:|---|---|---|---|---|')
        nch = 0
        for tag, orow, nrow, key in (
                [('分支', o, n, 'cond') for o, n in zip(orows, rows)] +
                [('原子', o, n, 'atom') for o, n in zip(oarows, arows)]):
            if orow['verdict'] == nrow['verdict']:
                continue
            nch += 1
            print('| %d | %s `%s` | %s | %s | %d/%d/%d | %d/%d/%d |'
                  % (nrow['line'], tag, nrow[key], orow['verdict'],
                     nrow['verdict'], orow['T'], orow['F'], orow['Q'],
                     nrow['T'], nrow['F'], nrow['Q']))
        if not nch:
            print('| - | （没有变化） | - | - | - | - |')
        print('')
        print('变化条数 = %d' % nch)
    return 0


if __name__ == '__main__':
    sys.exit(main())
