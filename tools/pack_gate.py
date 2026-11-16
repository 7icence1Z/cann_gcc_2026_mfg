#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""提交前门禁（pack gate）—— 只读，绝不修改被检查的文件。

依据：
  * docs/repo-distillation.md §A（4 条门禁）
  * AGENTS.md §3（提交面硬规则）
  * 判题 API 提交对象的 ``files`` 字段（= 平台**真正上传**的 8 个文件），
    并由 ``ops/<算子>/template/_template.json`` 的 ``files[].path / editable`` 二次核实::

        CMakeLists.txt              (平台固定件, editable=False)
        README.md                   (平台固定件, editable=False)
        op_host/CMakeLists.txt      (平台固定件, editable=False)
        op_kernel/CMakeLists.txt    (平台固定件, editable=False)
        op_host/<算子>.cpp          (你写的 · 会被编译)
        op_kernel/<算子>.cpp        (你写的 · 会被编译)
        op_kernel/<算子>_tiling.h   (你写的 · 会被编译)
        op_kernel/tiling_key_<算子>.h(你写的 · 会被编译)

用法::

    python tools/pack_gate.py ops/radius/v12          # 检查一个变体目录
    python tools/pack_gate.py ops/radius/v01 ops/radius/v07
    python tools/pack_gate.py --all                   # 扫 ops/*/v*
    python tools/pack_gate.py --all --strict-warn      # WARN 当 FAIL（CI 用）

7 项检查（每条 OK / WARN / FAIL + 一行原因）::

    A1 上传集合 + include 可解析 —— 只有上表 8 个文件存在线上；4 个逻辑文件必须各 1 个；
       上传文件里的 #include "x" 必须解析到「这 8 个之一」或 CANN/系统头，
       解析到本地自造文件 ⇒ 编译期 No such file or directory（唯一致命项）。
       第二个 *.cpp / 多余 *.h 不会被上传 ⇒ 只 WARN。
    A2 编译面字节  —— 4 个上传文件合计 < 390 KB（上届 404 KB 编译超时 ⇒ 全 8 格 0 分）
    A3 workspace=0 —— op_host/*.cpp 里 GetWorkspaceSizes(1)[0] 必须赋 0（否则 +920~1020 µs）
    A4 敏感串      —— cookie(eyJ1c) / cannjudge_auth= / gho_ / 私钥 / cookie 键值串 / 凭据文件
    A5 禁用设施    —— PRINTF / getenv / printf( / std::cout（队规禁用、线上不可读）
    A6 行尾        —— 上传文件必须是 LF（CRLF ⇒ 远端 bash: $'\\r'）
    A7 算子名一致  —— op_host 注册名 / kernel 文件名 / tiling 结构体名 要能互相对上（仅 WARN）

退出码：0 = PASS，1 = FAIL（存在 FAIL 行）。
"""

from __future__ import annotations

import argparse
import posixpath
import re
import sys
from pathlib import Path

# ---------------------------------------------------------------- 常量

KB = 1024
MAX_UPLOAD_BYTES = 390 * KB  # 编译时间悬崖：>= 此值即报错（上届 404 KB 超时）

# 会被平台上传的 8 个文件（= 判题 API 里提交对象的 files 字段）
UPLOAD_FIXED = (
    "CMakeLists.txt",
    "README.md",
    "op_host/CMakeLists.txt",
    "op_kernel/CMakeLists.txt",
)
# 4 个「你写的」逻辑文件模板（%s = 算子名）
UPLOAD_SRC_TMPL = (
    "op_host/%s.cpp",
    "op_kernel/%s.cpp",
    "op_kernel/%s_tiling.h",
    "op_kernel/tiling_key_%s.h",
)

# 本地产物：不上传、忽略即可
LOCAL_DOCS = {"NOTES.md", "LEDGER.md", "_template.json", ".DS_Store"}

# C/C++ 标准头（引号形式也算系统头）
STD_HEADERS = {
    "algorithm", "array", "atomic", "bitset", "cassert", "cctype", "cerrno", "cfenv",
    "cfloat", "cinttypes", "climits", "cmath", "cstdarg", "cstddef", "cstdint", "cstdio",
    "cstdlib", "cstring", "ctime", "cwchar", "cwctype", "deque", "exception", "filesystem",
    "functional", "initializer_list", "iomanip", "ios", "iosfwd", "iostream", "istream",
    "iterator", "limits", "list", "map", "memory", "mutex", "new", "numeric", "ostream",
    "queue", "random", "ratio", "set", "sstream", "stack", "stdexcept", "stdint.h",
    "stdio.h", "stdlib.h", "string", "string.h", "string_view", "thread", "tuple", "type_traits",
    "typeinfo", "unistd.h", "unordered_map", "unordered_set", "utility", "vector",
}

# CANN / 昇腾侧头（引号形式、但由 -I 解析，不在包内）
CANN_HEADERS_EXACT = {
    "kernel_operator.h", "kernel_operator_intf.h", "tikicpulib.h", "any_value.h",
    "tiling_context_faker.h", "infershape_context_faker.h", "tiling_case_executor.h",
    "infershape_case_executor.h", "op_infer_shape_context_builder.h",
    "op_tiling_context_builder.h", "platform_infos_def.h", "op_def_registry.h",
}
CANN_HEADER_PREFIXES = (
    "register/", "tiling/", "ascendc/", "base/", "exe_graph/", "op_common/", "graph/",
    "platform/", "kernel_tiling/", "acl/", "nlohmann/", "gtest/", "cce/", "utils/",
    "securec", "autofuse/", "common/", "exe_graph/runtime/",
)

# A4 敏感串（只扫被提交目录；不扫 tools/ —— tools/cannjudge.py 里出现 header 名字是正常的）
SENSITIVE_PATTERNS = [
    ("cannjudge cookie 特征 eyJ1c", re.compile(rb"eyJ1c")),
    ("cookie 名 cannjudge_auth=", re.compile(rb"cannjudge_auth\s*=")),
    ("GitHub token gho_", re.compile(rb"gho_[A-Za-z0-9_]{8,}")),
    ("私钥块 BEGIN *PRIVATE KEY", re.compile(rb"BEGIN [A-Z ]{0,20}PRIVATE KEY")),
    (
        "auth.txt 内容特征（cookie 键值串）",
        re.compile(rb"(?:acw_tc|JSESSIONID|_cannjudge|token|cookie)\s*=\s*[A-Za-z0-9%._\-]{16,}", re.I),
    ),
]
SENSITIVE_FILENAMES = re.compile(r"(?:^|/)(?:auth\.txt|\.secret[^/]*|\.env|id_rsa)$", re.I)

# A5 禁用设施（扫去掉注释后的代码，避免注释里提到 PRINTF 就报错）
FORBIDDEN = [
    ("PRINTF", re.compile(r"\bPRINTF\b")),
    ("getenv", re.compile(r"\bgetenv\b")),
    ("printf(", re.compile(r"(?<![\w.])printf\s*\(")),
    ("std::cout", re.compile(r"std::(?:cout|cerr)\b")),
]

NAME_SUFFIXES = ("tilingdata", "tiling")
INCLUDE_RE = re.compile(r'^[ \t]*#[ \t]*include[ \t]*([<"])([^>"\n]+)[>"]', re.M)

EXTRA_CANN_HEADERS = set()  # --allow-header 叠加


# ---------------------------------------------------------------- 基础工具

def strip_comments(src: str) -> str:
    """去掉 C/C++ 注释（保留换行数，行号不变）；字符串/字符字面量内部不动。"""
    out = []
    i, n = 0, len(src)
    state = None  # None | 'line' | 'block' | 'str' | 'chr'
    while i < n:
        c = src[i]
        nxt = src[i + 1] if i + 1 < n else ""
        if state is None:
            if c == "/" and nxt == "/":
                state, i = "line", i + 2
                out.append(" ")
                continue
            if c == "/" and nxt == "*":
                state, i = "block", i + 2
                out.append(" ")
                continue
            state = "str" if c == '"' else ("chr" if c == "'" else None)
            out.append(c)
            i += 1
            continue
        if state == "line":
            if c == "\n":
                state = None
                out.append("\n")
            i += 1
            continue
        if state == "block":
            if c == "*" and nxt == "/":
                state, i = None, i + 2
            else:
                if c == "\n":
                    out.append("\n")  # 保住行号
                i += 1
            continue
        quote = '"' if state == "str" else "'"
        if c == "\\":
            out.append(c)
            out.append(nxt)
            i += 2
            continue
        if c == quote:
            state = None
        out.append(c)
        i += 1
    return "".join(out)


def read_bytes(path: Path) -> bytes:
    """只读打开（门禁绝不写被检查的文件）。"""
    with open(path, "rb") as fh:
        return fh.read()


def read_text(path: Path) -> str:
    return read_bytes(path).decode("utf-8", errors="replace")


def human_kb(nbytes: int) -> str:
    return "%.1f KB" % (nbytes / KB)


def line_of(text, pos: int) -> int:
    """1-based 行号；text 可以是 str 或 bytes。"""
    nl = b"\n" if isinstance(text, (bytes, bytearray)) else "\n"
    return text.count(nl, 0, pos) + 1


def mask(snippet: bytes, keep: int = 6) -> str:
    """敏感串只露前几位，避免门禁自己把秘密打进日志。"""
    s = re.sub(r"\s+", " ", snippet.decode("utf-8", errors="replace")).strip()
    return (s[:keep] + "…") if len(s) > keep else s + "…"


def normalize_name(name: str) -> str:
    n = re.sub(r"[^0-9A-Za-z]", "", name).lower()
    for suf in NAME_SUFFIXES:
        if n.endswith(suf) and len(n) > len(suf):
            n = n[: -len(suf)]
    return n


def is_external_header(inc: str) -> bool:
    low = inc.lower()
    if "/" not in low and low in STD_HEADERS:
        return True
    if low in CANN_HEADERS_EXACT or low in EXTRA_CANN_HEADERS:
        return True
    return any(low.startswith(p) for p in CANN_HEADER_PREFIXES)


# ---------------------------------------------------------------- 报告

class Report:
    def __init__(self, pack: Path):
        self.pack = pack
        self.rows = []  # (status, check_id, message)

    def add(self, status, cid, msg):
        self.rows.append((status, cid, msg))

    def ok(self, cid, msg):
        self.add("OK", cid, msg)

    def warn(self, cid, msg):
        self.add("WARN", cid, msg)

    def fail(self, cid, msg):
        self.add("FAIL", cid, msg)

    @property
    def failed(self) -> bool:
        return any(r[0] == "FAIL" for r in self.rows)

    def render(self) -> str:
        lines = ["== %s ==" % self.pack.as_posix()]
        width = max([len(r[1]) for r in self.rows] + [2])
        for status, cid, msg in self.rows:
            lines.append("%-4s [%s] %s" % (status, cid.ljust(width), msg))
        lines.append("RESULT: %s" % ("FAIL" if self.failed else "PASS"))
        return "\n".join(lines)


# ---------------------------------------------------------------- A1 上传集合

def _pick_primary(files, prefix):
    """多份同类文件时，挑与文件前缀同名的那份（剩下的只 WARN）。"""
    if not files:
        return None
    if prefix:
        for p in files:
            if p.stem.lower() == prefix.lower():
                return p
    return files[0]


def infer_cpp_name(host_cpps):
    """C++ 侧算子名：OP_ADD(X) 优先，其次 class X : public OpDef。"""
    for p in host_cpps:
        code = strip_comments(read_text(p))
        m = re.search(r"OP_ADD\s*\(\s*([A-Za-z_]\w*)\s*\)", code)
        if m:
            return m.group(1)
        m = re.search(r"class\s+([A-Za-z_]\w*)\s*:\s*public\s+OpDef", code)
        if m:
            return m.group(1)
    return None


def infer_file_prefix(host_cpps, kernel_cpps, tiling_hs, key_hs, cpp_name):
    """文件命名前缀（平台按模板文件名上传）：取四个槽位文件名里出现最多的那个。"""
    votes = {}
    for p in kernel_cpps:
        votes[p.stem] = votes.get(p.stem, 0) + 1
    for p in host_cpps:
        votes[p.stem] = votes.get(p.stem, 0) + 1
    for p in tiling_hs:
        stem = p.name[: -len("_tiling.h")]
        votes[stem] = votes.get(stem, 0) + 1
    for p in key_hs:
        stem = p.name[len("tiling_key_"): -len(".h")]
        votes[stem] = votes.get(stem, 0) + 1
    if not votes:
        return None
    if cpp_name:
        for stem in sorted(votes):
            if stem.lower() == cpp_name.lower():
                return stem
    return sorted(votes.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]


def check_upload_set(pack: Path, rep: Report):
    """返回 dict：primary(4 个逻辑文件) / upload_rel(8 个线上文件) / docs / extras。"""
    op_host, op_kernel = pack / "op_host", pack / "op_kernel"
    if not op_host.is_dir() or not op_kernel.is_dir():
        rep.fail(
            "A1",
            "不是提交包目录（缺 op_host/ 或 op_kernel/）"
            "—— 用法：python tools/pack_gate.py ops/<算子>/v<NN>",
        )
        return None

    kernel_cpps = sorted(op_kernel.glob("*.cpp"))
    host_cpps = sorted(op_host.glob("*.cpp"))
    kernel_hs = sorted(op_kernel.glob("*.h"))
    key_hs = [p for p in kernel_hs if p.name.startswith("tiling_key_")]
    tiling_hs = [p for p in kernel_hs if p.name.endswith("_tiling.h") and p not in key_hs]
    stray_hs = [p for p in kernel_hs if p not in tiling_hs and p not in key_hs]
    extra_headers = sorted(list(op_host.glob("*.h")) + list(op_host.glob("*.hpp")) + list(op_kernel.glob("*.hpp")))

    op_name = infer_cpp_name(host_cpps)
    prefix = infer_file_prefix(host_cpps, kernel_cpps, tiling_hs, key_hs, op_name)
    if not prefix:
        rep.fail("A1", "推断不出文件名前缀（op_host / op_kernel 里都没有 cpp/h 源文件）")
        return None

    slots = {
        "op_host/%s.cpp" % prefix: host_cpps,
        "op_kernel/%s.cpp" % prefix: kernel_cpps,
        "op_kernel/%s_tiling.h" % prefix: tiling_hs,
        "op_kernel/tiling_key_%s.h" % prefix: key_hs,
    }

    primary = {}
    for rel, found in slots.items():
        if len(found) == 1:
            primary[rel] = found[0]
        elif not found:
            rep.fail(
                "A1",
                "上传集缺件：%s（4 个逻辑文件必须各 1 个；缺了线上就不存在这个文件）" % rel,
            )
        else:
            chosen = _pick_primary(found, prefix)
            primary[rel] = chosen
            rep.warn(
                "A1",
                "%s 出现 %d 个（%s）—— 平台只上传 %s 这一份，其余不会参与编译；"
                "别误以为改的是线上那份"
                % (
                    rel,
                    len(found),
                    ", ".join(p.relative_to(pack).as_posix() for p in found),
                    chosen.relative_to(pack).as_posix(),
                ),
            )

    upload_rel = set(UPLOAD_FIXED) | set(slots)

    # 4 个逻辑文件必须真的在包里
    if len(primary) == 4:
        rep.ok(
            "A1",
            "上传集 4 个逻辑文件齐全（各 1 个）：%s"
            % ", ".join(Path(r).as_posix() for r in slots),
        )

    # 平台固定件（上传但不该动）
    missing_fixed = [r for r in UPLOAD_FIXED if not (pack / r).exists()]
    if missing_fixed:
        rep.warn(
            "A1",
            "缺平台固定件 %s —— 它们也在 8 文件上传集里；平台通常会自动补，"
            "但如果线上 files 列表里没有它，编译会立刻停" % ", ".join(missing_fixed),
        )
        upload_rel = upload_rel | set(missing_fixed)  # include 解析时仍视作可解析
    else:
        rep.ok("A1", "平台固定件齐全（上传但不必改）：%s" % ", ".join(UPLOAD_FIXED))

    # 多出来的源文件：不上传 ⇒ 不参与编译；只有被 #include 才致命（见 A1i）
    chosen = set(primary.values())
    extras = [p for p in list(stray_hs) + list(extra_headers) + list(host_cpps) + list(kernel_cpps)
              if p not in chosen]
    extras_rel = {p.relative_to(pack).as_posix() for p in extras}
    if extras:
        rep.warn(
            "A1",
            "包内有多余源文件 %d 个，不会被上传（不参与编译；只有被 #include 引到才会炸）：%s"
            % (len(extras), ", ".join(sorted(extras_rel))),
        )

    # 其余文件：本地文档 ⇒ 忽略；其它 ⇒ 线上不存在
    all_files = sorted(p for p in pack.rglob("*") if p.is_file())
    rels = {p.relative_to(pack).as_posix(): p for p in all_files}
    docs, unknown = [], []
    for rel in rels:
        if rel in upload_rel or rel in extras_rel:
            continue
        if Path(rel).name in LOCAL_DOCS:
            docs.append(rel)
        else:
            unknown.append(rel)
    if docs:
        rep.ok(
            "A1",
            "本地文档 %d 个（不在 8 文件上传集里，会被忽略、不影响判题）：%s"
            % (len(docs), ", ".join(docs)),
        )
    if unknown:
        rep.warn(
            "A1",
            "包内非上传文件 %d 个（线上不存在；只有被 #include 引到才会编译失败）：%s"
            % (len(unknown), ", ".join(unknown)),
        )

    return {"primary": primary, "upload_rel": upload_rel, "rels": rels,
            "op_name": prefix, "cpp_name": op_name}


# ---------------------------------------------------------------- A1i include 可解析

def resolve_include(pack: Path, rels, includer_rel: str, inc: str):
    """把 #include "x" 解析到包内相对路径；解析不到返回 None。"""
    base = posixpath.dirname(includer_rel)
    cand = posixpath.normpath(posixpath.join(base, inc))
    if cand in rels:
        return cand
    root = posixpath.normpath(inc)
    if root in rels:
        return root
    hits = sorted(r for r in rels if r == inc or r.endswith("/" + inc))
    if hits:
        return hits[0]
    return None


def check_includes(pack: Path, rep: Report, ctx):
    primary, upload_rel, rels = ctx["primary"], ctx["upload_rel"], ctx["rels"]
    bad, local_ok, external = [], [], set()
    scanned = 0
    for rel, path in sorted(primary.items()):
        code = strip_comments(read_text(path))
        for m in INCLUDE_RE.finditer(code):
            bracket, inc = m.group(1), m.group(2).strip()
            scanned += 1
            ln = line_of(code, m.start())
            if bracket == "<" and is_external_header(inc):
                external.add(inc)
                continue
            target = resolve_include(pack, rels, rel, inc)
            if target is None:
                if is_external_header(inc) and not inc.endswith(".cpp"):
                    external.add(inc)
                else:
                    bad.append(
                        "%s:%d #include \"%s\" 在包里找不到，也不是已知 CANN/系统头"
                        "（若确实是 CANN 头，加 --allow-header %s）" % (rel, ln, inc, inc)
                    )
                continue
            if target in upload_rel:
                local_ok.append("%s:%d %s → %s" % (rel, ln, inc, target))
            else:
                bad.append(
                    "%s:%d #include \"%s\" → %s，但它不在 8 文件上传集里 "
                    "⇒ 线上 No such file or directory"
                    % (rel, ln, inc, target)
                )
    if not scanned:
        rep.warn("A1i", "4 个上传文件里没有任何 #include（正常包至少会引 tiling 头与 kernel_operator.h）")
        return
    if bad:
        rep.fail("A1i", "本地相对头解析失败 %d 处（这才是编译期 No such file or directory 的成因）：%s"
                 % (len(bad), "；".join(bad)))
    else:
        rep.ok(
            "A1i",
            "本地相对头 %d 处全部落在 8 文件上传集内%s%s"
            % (
                len(local_ok),
                ("：" + "；".join(sorted(set(local_ok))[:4])) if local_ok else "",
                ("（另有 CANN/系统头 %d 个不计：%s）" % (len(external), ", ".join(sorted(external))))
                if external else "",
            ),
        )


def _primary_or_fail(rep: Report, ctx, cid):
    """四个上传文件没凑齐时，后面这些「检查上传文件」的项没有意义，直接记为 FAIL。"""
    primary = (ctx or {}).get("primary") or {}
    if not primary:
        rep.fail(cid, "没有可检查的上传文件（先修 A1）")
        return None
    return primary


# ---------------------------------------------------------------- A2 编译面字节

def check_bytes(pack: Path, rep: Report, ctx):
    primary = _primary_or_fail(rep, ctx, "A2")
    if not primary:
        return
    total = 0
    detail = []
    for rel, p in sorted(primary.items()):
        n = p.stat().st_size
        total += n
        detail.append("%s=%s" % (rel, human_kb(n)))
    if total >= MAX_UPLOAD_BYTES:
        rep.fail(
            "A2",
            "编译面 %s >= 上限 %s（上届 404 KB 编译超时 ⇒ 全 8 格 0 分）：%s"
            % (human_kb(total), human_kb(MAX_UPLOAD_BYTES), ", ".join(detail)),
        )
    else:
        rep.ok(
            "A2",
            "编译面 %s / %s（余 %s）：%s"
            % (
                human_kb(total),
                human_kb(MAX_UPLOAD_BYTES),
                human_kb(MAX_UPLOAD_BYTES - total),
                ", ".join(detail),
            ),
        )


# ---------------------------------------------------------------- A3 workspace = 0

WS_CALL = re.compile(r"GetWorkspaceSizes\s*\(")
ZERO_LITERAL = r"(?:0|0[uUlL]{0,3}|static_cast<[^>]*>\s*\(\s*0\s*\)|NULL|nullptr)"


def _match_paren(code: str, open_idx: int) -> int:
    depth = 0
    for i in range(open_idx, len(code)):
        if code[i] == "(":
            depth += 1
        elif code[i] == ")":
            depth -= 1
            if depth == 0:
                return i
    return -1


def check_workspace(pack: Path, rep: Report, ctx):
    primary = (ctx or {}).get("primary") or {}
    host_rel = [r for r in primary if r.startswith("op_host/") and r.endswith(".cpp")]
    if not host_rel:
        rep.fail("A3", "op_host/*.cpp 不存在，无法检查 workspace（先修 A1）")
        return
    rel = host_rel[0]
    code = strip_comments(read_text(primary[rel]))
    calls = list(WS_CALL.finditer(code))
    if not calls:
        rep.fail(
            "A3",
            "%s 里没有 GetWorkspaceSizes ⇒ 无法保证 workspace=0"
            "（必须显式 context->GetWorkspaceSizes(1)[0] = 0）" % rel,
        )
        return
    oks, problems = [], []
    for m in calls:
        open_idx = code.index("(", m.end() - 1)
        close_idx = _match_paren(code, open_idx)
        ln = line_of(code, m.start())
        if close_idx < 0:
            problems.append("%s:%d GetWorkspaceSizes( 括号不配对" % (rel, ln))
            continue
        tail = code[close_idx + 1: close_idx + 1 + 240]

        m1 = re.match(r"\s*\[[^\]]*\]\s*=\s*" + ZERO_LITERAL + r"\b", tail)  # 直接解引用
        if m1:
            oks.append("%s:%d 直接 [0]=0" % (rel, ln))
            continue
        m1n = re.match(r"\s*\[[^\]]*\]\s*=\s*([^;]+);", tail)
        if m1n:
            problems.append("%s:%d workspace 被赋非 0：%s" % (rel, ln, m1n.group(1).strip()[:60]))
            continue

        mv = re.search(r"(\w+)\s*=\s*[^;{}]*$", code[max(0, m.start() - 200): m.start()])  # 先存变量
        if not mv:
            near = code[close_idx: close_idx + 800]
            if re.search(r"\[\s*0\s*\]\s*=\s*" + ZERO_LITERAL + r"\b", near):
                oks.append("%s:%d 调用附近有 [0]=0" % (rel, ln))
            else:
                problems.append("%s:%d GetWorkspaceSizes 的返回值没被赋 0（找不到 [0] = 0）" % (rel, ln))
            continue
        var = mv.group(1)
        if re.search(r"\b" + re.escape(var) + r"\s*\[\s*[^\]]*\]\s*=\s*" + ZERO_LITERAL + r"\b", code):
            oks.append("%s:%d %s[0]=0" % (rel, ln, var))
        elif re.search(r"memset\s*\(\s*" + re.escape(var) + r"\s*,\s*0\s*,", code) or re.search(
            r"\bfill\s*\(\s*" + re.escape(var) + r"[^)]*,\s*0\s*\)", code
        ):
            oks.append("%s:%d %s 被清零" % (rel, ln, var))
        else:
            mnz = re.search(r"\b" + re.escape(var) + r"\s*\[\s*[^\]]*\]\s*=\s*([^;]+);", code)
            if mnz:
                problems.append("%s:%d %s[..] 被赋非 0：%s" % (rel, ln, var, mnz.group(1).strip()[:60]))
            else:
                problems.append(
                    "%s:%d GetWorkspaceSizes 的返回值 %s 没被赋 0（找不到 %s[0] = 0）"
                    % (rel, ln, var, var)
                )
    if problems:
        rep.fail("A3", "workspace 不等于 0（+920~1020 µs 惩罚 / 小用例直接归零）：" + "；".join(problems))
    else:
        rep.ok("A3", "workspace = 0：" + "；".join(oks[:4]) + ("" if len(oks) <= 4 else " 等"))


# ---------------------------------------------------------------- A4 敏感串

def check_secrets(pack: Path, rep: Report):
    hits, namehits = [], []
    for p in sorted(pack.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(pack).as_posix()
        if SENSITIVE_FILENAMES.search(rel):
            namehits.append(rel)
            continue
        data = read_bytes(p)
        if not data:
            continue
        for label, rx in SENSITIVE_PATTERNS:
            m = rx.search(data)
            if m:
                hits.append("%s:%d %s「%s」" % (rel, line_of(data, m.start()), label, mask(m.group(0))))
    if hits or namehits:
        parts = []
        if hits:
            parts.append("内容命中 %d 处：%s" % (len(hits), "；".join(hits)))
        if namehits:
            parts.append("出现凭据文件名：%s" % ", ".join(namehits))
        rep.fail("A4", "敏感串/凭据进了提交包（会泄露）：" + "；".join(parts))
    else:
        rep.ok("A4", "敏感串扫描干净（eyJ1c / cannjudge_auth= / gho_ / PRIVATE KEY / cookie 键值串 / 凭据文件）")


# ---------------------------------------------------------------- A5 禁用设施

def check_forbidden(pack: Path, rep: Report, ctx):
    primary = _primary_or_fail(rep, ctx, "A5")
    if not primary:
        return
    bad, comments_only = [], []
    for rel, p in sorted(primary.items()):
        if p.suffix not in (".cpp", ".h"):
            continue
        raw = read_text(p)
        code = strip_comments(raw)
        for label, rx in FORBIDDEN:
            m = rx.search(code)
            if m:
                bad.append("%s:%d %s" % (rel, line_of(code, m.start()), label))
            elif rx.search(raw):
                comments_only.append("%s %s（只在注释里）" % (rel, label))
    if bad:
        rep.fail("A5", "上传文件里出现禁用设施（队规禁用 / 线上不可读）：" + "；".join(bad))
    else:
        rep.ok("A5", "无 PRINTF / getenv / printf( / std::cout")
    if comments_only:
        rep.warn("A5", "以下只在注释里出现，不影响编译，建议删掉免得混淆：" + "；".join(comments_only))


# ---------------------------------------------------------------- A6 行尾 LF

def check_line_endings(pack: Path, rep: Report, ctx):
    primary = _primary_or_fail(rep, ctx, "A6")
    if not primary:
        return
    bad = []
    for rel, p in sorted(primary.items()):
        data = read_bytes(p)
        crlf = data.count(b"\r\n")
        lone_cr = data.count(b"\r") - crlf
        if crlf or lone_cr:
            bad.append(
                "%s（CRLF %d 处%s）"
                % (rel, crlf, ", 裸 CR %d 处" % lone_cr if lone_cr else "")
            )
    if bad:
        rep.fail(
            "A6",
            "上传文件必须是 LF（远端报 bash: $'\\r'）：%s —— 用 python 按 newline='' 重写，"
            "别用 PowerShell Get-Content/Set-Content" % "；".join(bad),
        )
    else:
        rep.ok("A6", "4 个上传文件都是 LF（无 CRLF）")


# ---------------------------------------------------------------- A7 算子名一致性

def check_names(pack: Path, rep: Report, ctx):
    primary = (ctx or {}).get("primary") or {}
    facts = {}

    def note(name, evidence):
        key = normalize_name(name)
        if key:
            facts.setdefault(key, []).append(evidence)

    for rel, p in primary.items():
        code = strip_comments(read_text(p))
        base = rel.rsplit("/", 1)[1]
        if "/" in rel and rel.startswith("op_host/") and p.suffix == ".cpp":
            for m in re.finditer(r"OP_ADD\s*\(\s*([A-Za-z_]\w*)\s*\)", code):
                note(m.group(1), "op_host OP_ADD(%s)" % m.group(1))
            for m in re.finditer(r"class\s+([A-Za-z_]\w*)\s*:\s*public\s+OpDef", code):
                note(m.group(1), "op_host class %s" % m.group(1))
            for m in re.finditer(r"GetTilingData\s*<\s*([A-Za-z_]\w*)\s*>", code):
                note(m.group(1), "op_host GetTilingData<%s>" % m.group(1))
        if p.suffix == ".cpp" and rel.startswith("op_kernel/"):
            note(p.stem, "op_kernel/%s" % base)
        if base.endswith("_tiling.h"):
            note(base[: -len("_tiling.h")], "op_kernel/%s" % base)
            for m in re.finditer(r"struct\s+([A-Za-z_]\w*)\s*(?:\{|$)", code, re.M):
                note(m.group(1), "struct %s（%s）" % (m.group(1), base))
        if base.startswith("tiling_key_"):
            note(base[len("tiling_key_"): -len(".h")], "op_kernel/%s" % base)
            for m in re.finditer(r"ASCENDC_TPL_(?:ARGS|SEL)_DECL\s*\(\s*([A-Za-z_]\w*)", code):
                note(m.group(1), "ASCENDC_TPL_*_DECL(%s)" % m.group(1))

    op_names = set()
    for rel, p in primary.items():
        if rel.startswith("op_host/") and p.suffix == ".cpp":
            code = strip_comments(read_text(p))
            op_names |= {normalize_name(m.group(1)) for m in
                         re.finditer(r"OP_ADD\s*\(\s*([A-Za-z_]\w*)\s*\)", code)}
    summary = "；".join(
        "%s = %s" % (k, ", ".join(dict.fromkeys(v))) for k, v in facts.items()
    )
    if not facts:
        rep.warn("A7", "取不到任何算子名证据，跳过一致性检查")
    elif not op_names:
        rep.warn(
            "A7",
            "op_host 里没找到 OP_ADD(...)（aclnn 接口可能不存在，判题框架调不到）：%s" % summary,
        )
    else:
        mismatch = {k: v for k, v in facts.items() if k not in op_names}
        if mismatch:
            rep.warn(
                "A7",
                "算子名对不上（判题框架调不到 aclnn 接口；不阻塞但上机必错）："
                "op_host 注册名 %s vs 其它证据 %s"
                % ("/".join(sorted(op_names)),
                   "；".join("%s = %s" % (k, ", ".join(v)) for k, v in mismatch.items())),
            )
        else:
            rep.ok("A7", "算子名一致（归一后都是 %s）：%s"
                   % ("/".join(sorted(op_names)), summary))


# ---------------------------------------------------------------- 主流程

def gate_one(pack: Path, strict_warn: bool = False) -> Report:
    rep = Report(pack)
    if not pack.exists():
        rep.fail("A1", "目录不存在：%s" % pack)
        return rep
    ctx = check_upload_set(pack, rep)
    check_bytes(pack, rep, ctx)
    check_workspace(pack, rep, ctx)
    check_secrets(pack, rep)
    check_forbidden(pack, rep, ctx)
    check_line_endings(pack, rep, ctx)
    check_names(pack, rep, ctx)
    if ctx:
        check_includes(pack, rep, ctx)
    if strict_warn:
        for i, (status, cid, msg) in enumerate(rep.rows):
            if status == "WARN":
                rep.rows[i] = ("FAIL", cid, msg + "（--strict-warn）")
    return rep


def discover(root: Path):
    packs = []
    if root.is_dir():
        for op_dir in sorted(p for p in root.iterdir() if p.is_dir()):
            packs.extend(sorted(p for p in op_dir.glob("v*") if p.is_dir()))
    return packs


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        description="提交前门禁：8 文件上传集 / include 可解析 / <390KB / workspace=0 / 敏感串 / 禁用设施 / LF / 算子名",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("packs", nargs="*", help="变体目录，如 ops/radius/v12")
    ap.add_argument("--all", action="store_true", help="扫 ops/*/v*（配合 --root）")
    ap.add_argument("--root", default="ops", help="--all 的根目录，默认 ops")
    ap.add_argument("--strict-warn", action="store_true", help="把 WARN 升级成 FAIL（CI 用）")
    ap.add_argument("--quiet-ok", action="store_true", help="只打 WARN/FAIL 行（仍打印 RESULT）")
    ap.add_argument(
        "--allow-header", action="append", default=[], metavar="HDR",
        help="额外认可为 CANN/系统头的名字（可重复），如 --allow-header some_cann.h",
    )
    args = ap.parse_args(argv)

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    EXTRA_CANN_HEADERS.update(a.strip().lower() for a in args.allow_header)

    targets = [Path(p) for p in args.packs]
    if args.all:
        targets.extend(discover(Path(args.root)))
    if not targets:
        ap.print_help()
        return 1

    reports = []
    for t in targets:
        rep = gate_one(t, strict_warn=args.strict_warn)
        reports.append(rep)
        text = rep.render()
        if args.quiet_ok:
            text = "\n".join(
                ln for ln in text.splitlines() if ln.startswith(("WARN", "FAIL", "==", "RESULT"))
            )
        print(text)
        print()

    failed = [r for r in reports if r.failed]
    if len(reports) > 1:
        print("SUMMARY: %d 个包，PASS %d，FAIL %d" % (len(reports), len(reports) - len(failed), len(failed)))
        if failed:
            print("FAILED: %s" % ", ".join(r.pack.as_posix() for r in failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
