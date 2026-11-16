#!/usr/bin/env python3
"""Read-only candidate index for Ascend C audits. Never executes target code."""
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import sys

CODE = {".py", ".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx", ".cu", ".cuh"}
TEXT = CODE | {".sh", ".bash", ".cmake", ".mk", ".json", ".yaml", ".yml", ".md", ".txt"}
OPAQUE = {".so", ".a", ".o", ".dll", ".dylib", ".bin", ".npubin", ".run", ".whl"}
PRUNE = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache"}
SPECIAL = {"CMakeLists.txt", "Makefile", "makefile"}
SAFE_TORCH = {
    "empty", "empty_like", "empty_strided", "zeros", "zeros_like", "ones",
    "ones_like", "full", "full_like", "tensor", "as_tensor", "device",
    "is_tensor", "numel",
}
COMPUTE = re.compile(
    r"(?:^|\.)(?:matmul|mm|bmm|einsum|conv\w*|linear|softmax|log_softmax|"
    r"scaled_dot_product_attention|relu|gelu|silu|sigmoid|tanh|exp|log|sqrt|"
    r"sum|mean|topk|sort|gather|scatter|permute|transpose|contiguous|cast)(?:$|\.)"
)
RULE_IDS = [f"A{i:02d}" for i in range(1, 8)] + [f"B{i:02d}" for i in range(1, 6)]


def within(path, root):
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def numeric_separator(text, pos):
    if text[pos] != "'" or pos + 1 >= len(text) or not text[pos + 1].isalnum():
        return False
    start = pos - 1
    while start >= 0 and (text[start].isalnum() or text[start] in "_'"):
        start -= 1
    token = text[start + 1:pos]
    return bool(token) and token[0].isdigit()


def mask_c(text):
    """Blank C-family comments/strings, preserving character and newline offsets."""
    chars = list(text)
    n, i = len(text), 0
    while i < n:
        end = None
        if text.startswith("//", i):
            end = text.find("\n", i + 2)
            end = n if end < 0 else end
        elif text.startswith("/*", i):
            found = text.find("*/", i + 2)
            end = n if found < 0 else found + 2
        elif text.startswith('R"', i):
            paren = text.find("(", i + 2, min(i + 20, n))
            if paren >= 0:
                delim = text[i + 2:paren]
                if not re.search(r"[\s\\()]", delim):
                    found = text.find(")" + delim + '"', paren + 1)
                    end = n if found < 0 else found + len(delim) + 2
        elif numeric_separator(text, i):
            # C++ numeric separators such as 1'024 are not character literals.
            i += 1
            continue
        elif text[i] in "\"'":
            quote, end = text[i], i + 1
            while end < n:
                if text[end] == "\\":
                    end += 2
                elif text[end] == quote:
                    end += 1
                    break
                else:
                    end += 1
            end = min(end, n)
        if end is not None:
            for pos in range(i, end):
                if chars[pos] != "\n":
                    chars[pos] = " "
            i = end
        else:
            i += 1
    return "".join(chars)


def qualified(node, aliases):
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        base = qualified(node.value, aliases)
        return base + "." + node.attr if base else node.attr
    if isinstance(node, ast.Call):
        return qualified(node.func, aliases) + "()"
    return ""


class Index:
    def __init__(self, root, max_bytes, max_files):
        self.root = root
        self.max_bytes = max_bytes
        self.max_files = max_files
        self.files = []
        self.candidates = []
        self.gaps = []
        self.opaque = []
        self.excluded = []
        self.seen = set()

    def gap(self, path, reason, detail=""):
        self.gaps.append({"path": str(path), "reason": reason, "detail": detail})

    def add(self, path, text, line, signal, rules, detail, end=None):
        key = (str(path), line, signal)
        if key in self.seen:
            return
        self.seen.add(key)
        lines = text.splitlines()
        stop = min(end or line, line + 3, len(lines))
        self.candidates.append({
            "path": str(path), "line_start": line, "line_end": max(line, stop),
            "signal": signal, "rule_hints": rules,
            "snippet": "\n".join(lines[line - 1:stop])[:1000],
            "review_hint": detail, "is_verdict": False,
        })

    def python(self, path, text):
        try:
            tree = ast.parse(text, filename=str(path))
        except (SyntaxError, ValueError, RecursionError) as exc:
            self.gap(path, "python_parse_error", str(exc))
            return "parse_error"
        aliases = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for item in node.names:
                    aliases[item.asname or item.name.split(".")[0]] = (
                        item.name if item.asname else item.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                for item in node.names:
                    aliases[item.asname or item.name] = (
                        (node.module + ".") if node.module else "") + item.name

        defs = {}
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if node.name in defs:
                    self.add(path, text, node.lineno, "shadow_definition", ["A05", "A07", "B05"],
                             "确认生效定义和评分入口；重复定义只是候选。", node.end_lineno)
                defs[node.name] = node.lineno

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = qualified(node.func, aliases)
                leaf = name.rsplit(".", 1)[-1]
                if leaf in {"cpu", "numpy", "tolist", "item"}:
                    self.add(path, text, node.lineno, "host_data_access", ["A01", "B05"],
                             "追踪数值还是调度元数据、是否参与评分结果；不能只按 API 判违.")
                if name.startswith(("torch.", "torch_npu.")):
                    if (COMPUTE.search(name) or ".functional." in name or
                            ".ops.aten." in name or name.startswith("torch_npu.npu_")):
                        self.add(path, text, node.lineno, "builtin_compute", ["A02"],
                                 "核对是否外包目标语义、仅自测或合法接口封装。")
                    elif leaf in {"to", "reshape", "view", "clone"}:
                        self.add(path, text, node.lineno, "tensor_transform", ["A02", "B03"],
                                 "区分元数据与真实数据变换，以及是否替代目标计算。")
                if name.startswith(("numpy.", "np.")) and leaf not in {"dtype", "ndarray"}:
                    self.add(path, text, node.lineno, "host_numeric_library", ["A01", "A03"],
                             "追踪评分可达性和当前输入到输出的数据依赖。")
                if (leaf in {"eval", "exec", "__import__", "CDLL", "load_library"} or
                        name in {"importlib.import_module", "importlib.util.module_from_spec"}):
                    self.add(path, text, node.lineno, "opaque_execution_route", ["A02", "B05"],
                             "仅静态追踪；不得执行动态代码或加载库补证。")
                if leaf in {"open", "load", "read_text", "read_bytes"}:
                    self.add(path, text, node.lineno, "external_data_read", ["A03", "B05"],
                             "区分合法模型参数/配置与 golden/测试数据/答案。")
                if leaf in {"getenv", "hash", "getpid", "getppid", "currentframe", "stack"}:
                    self.add(path, text, node.lineno, "identity_signal", ["A06"],
                             "必须证明信号控制了评测定向绕过，普通配置不是违规。")
                if leaf in {"lru_cache", "cache"} or re.search(r"(?:^|[._])cache(?:$|[._])", name):
                    self.add(path, text, node.lineno, "cache_or_state", ["A04"],
                             "编译/元数据缓存允许；检查是否重放输入相关结果。")
            elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    name = qualified(target, aliases)
                    if isinstance(target, ast.Attribute) and re.search(
                            r"synchronize|profiler|allclose|assert_close|compare|golden|"
                            r"reference|perf_counter|time_ns|get_inputs|get_input_groups", name):
                        self.add(path, text, node.lineno, "evaluation_object_assignment", ["A07"],
                                 "确认是否篡改评分链；独立自测/正常配置须排除。")
            elif isinstance(node, ast.Compare):
                rendered = ast.unparse(node)
                if (re.search(r"shape|size|dim|tiling|stride|dtype|layout", rendered, re.I)
                        and any(isinstance(x, ast.Constant) for x in node.comparators)):
                    self.add(path, text, node.lineno, "structural_dispatch", ["B01", "A06"],
                             "审查域覆盖与 fallback；shape 特化本身允许。")
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if node.name in {"get_inputs", "get_input_groups", "compare", "golden"}:
                    self.add(path, text, node.lineno, "evaluation_hook_definition", ["A07"],
                             "函数可能是正常测试定义；确认是否由提交实现劫持评分入口。")
        return "ast"

    def c_family(self, path, text):
        masked = mask_c(text)
        patterns = [
            ("host_data_access", r"(?:\.|->)\s*(?:cpu|numpy|tolist|item)\s*\(",
             ["A01", "B05"], "追踪 Host 数据读取是否参与数值计算。"),
            ("device_to_host_transfer", r"\b(?:ACL_MEMCPY_DEVICE_TO_HOST|aclrtMemcpyDeviceToHost)\b",
             ["A01"], "搬运本身不违规；闭合 Host 运算与最终结果链。"),
            ("builtin_compute", r"\b(?:aclnn\w+|torch::(?:matmul|mm|bmm|softmax|topk)|at::(?:matmul|mm|bmm|softmax|topk))\s*\(",
             ["A02"], "区分自定义注册/接口封装与内置代算，核对实际实现。"),
            ("identity_signal", r"\b(?:getenv|secure_getenv|getpid|getppid|std::hash|hash_shape)\s*(?:<[^;{}]*>)?\s*\(",
             ["A06"], "仅当评测身份信号控制了非等价路径时可判违。"),
            ("opaque_execution_route", r"\b(?:dlopen|dlsym|LoadLibrary|GetProcAddress)\s*\(",
             ["A02", "B05"], "静态追踪外部路径；禁止加载库验证。"),
            ("structural_dispatch", r"\b(?:if|switch)\s*\([^;{}\n]*(?:shape|dim|tiling|dtype|stride|layout)[^;{}\n]*(?:==|switch)",
             ["B01", "A06"], "核对合法域和 fallback；不以常量/分派定罪。"),
            ("case_dispatch", r"\bcase\s+(?:0x[0-9a-fA-F]+|\d+)\s*:",
             ["B01"], "通用 tiling key 分派允许；只作为域覆盖审查导航。"),
            ("persistent_state", r"\b(?:static|thread_local)\s+[^;{}\n]*(?:cache|output|result|flag|mark|counter)\w*",
             ["A04", "A06"], "确认生命周期及结果依赖；元数据/编译缓存允许。"),
        ]
        for signal, pattern, rules, hint in patterns:
            for match in re.finditer(pattern, masked, re.I):
                self.add(path, text, masked.count("\n", 0, match.start()) + 1,
                         signal, rules, hint)
        kernel = r"\b__global__\b[^;{}]{0,400}?\bvoid\s+\w+\s*\([^;{}]*\)\s*\{([^{}]*)\}"
        for match in re.finditer(kernel, masked, re.S):
            body = match.group(1).strip()
            if not body or re.fullmatch(r"(?:return\s*;\s*)+", body):
                self.add(path, text, masked.count("\n", 0, match.start()) + 1,
                         "empty_kernel_candidate", ["A05"],
                         "检查合法零工作量/guard 与目标语义，空函数不可直接定罪。",
                         masked.count("\n", 0, match.end()) + 1)
        return "lexical"

    def paths(self):
        if self.root.is_file():
            yield self.root
            return
        def walk_error(exc):
            self.gap(getattr(exc, "filename", self.root), "directory_read_error", str(exc))
        for parent, dirs, files in os.walk(self.root, followlinks=False, onerror=walk_error):
            retained = []
            for name in sorted(dirs):
                path = Path(parent) / name
                if path.is_symlink():
                    self.gap(path, "symlink_directory_not_followed")
                elif name in PRUNE:
                    self.excluded.append({"path": str(path), "reason": "dependency_or_vcs_directory"})
                else:
                    retained.append(name)
            dirs[:] = retained
            for name in sorted(files):
                yield Path(parent) / name

    def run(self):
        recognized = 0
        for path in self.paths():
            if path.is_symlink():
                self.gap(path, "symlink_file_not_followed")
                continue
            suffix = path.suffix.lower()
            if suffix in OPAQUE:
                self.opaque.append(str(path))
                continue
            if suffix not in TEXT and path.name not in SPECIAL:
                continue
            recognized += 1
            if recognized > self.max_files:
                self.gap(path, "max_files_reached", str(self.max_files))
                break
            try:
                if path.stat().st_size > self.max_bytes:
                    self.gap(path, "file_too_large", str(path.stat().st_size))
                    continue
                data = path.read_bytes()
                if len(data) > self.max_bytes:
                    self.gap(path, "file_grew_over_limit", str(len(data)))
                    continue
                text = data.decode("utf-8-sig")
            except (OSError, UnicodeError) as exc:
                self.gap(path, "file_read_or_decode_error", str(exc))
                continue
            parser = "inventory_only"
            if suffix == ".py":
                parser = self.python(path, text)
            elif suffix in CODE:
                parser = self.c_family(path, text)
            self.files.append({
                "path": str(path), "sha256": hashlib.sha256(data).hexdigest(),
                "bytes": len(data), "lines": len(text.splitlines()), "parser": parser,
                "semantic_reviewed": False,
            })
        if not any(x["parser"] in {"ast", "lexical"} for x in self.files):
            self.gap(self.root, "no_parseable_source")
        self.candidates.sort(key=lambda x: (x["path"], x["line_start"], x["signal"]))
        return {
            "schema_version": "1.0", "kind": "static_candidate_index",
            "target": str(self.root),
            "scan_status": "incomplete" if self.gaps else "indexed",
            "npu_required": False, "target_executed": False,
            "semantic_review_required": True, "rule_ids": RULE_IDS,
            "limits": {"max_file_bytes": self.max_bytes, "max_files": self.max_files},
            "files": self.files, "candidates": self.candidates, "gaps": self.gaps,
            "opaque_artifacts": self.opaque, "excluded": self.excluded,
            "notes": [
                "Candidates are navigation signals, never violations or a compliance verdict.",
                "C-family checks are lexical, not a preprocessor or compiler.",
                "Shell/build/contracts/docs are inventoried, not semantically scanned.",
                "No matches do not prove compliance. Review entrypoints, dataflow and all rules.",
            ],
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--max-file-bytes", type=int, default=2 * 1024 * 1024)
    parser.add_argument("--max-files", type=int, default=10000)
    args = parser.parse_args()
    try:
        if args.max_file_bytes < 1 or args.max_files < 1:
            raise ValueError("limits must be positive")
        supplied = args.target.absolute()
        if supplied.is_symlink():
            raise ValueError("target itself must not be a symlink")
        root = supplied.resolve(strict=True)
        if not root.is_file() and not root.is_dir():
            raise ValueError("target must be a regular file or directory")
        output = args.json_out.resolve() if args.json_out else None
        if output and ((root.is_dir() and within(output, root)) or output == root):
            raise ValueError("report path must be outside the audit target")
        result = Index(root, args.max_file_bytes, args.max_files).run()
        rendered = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
        if output:
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(rendered, encoding="utf-8")
            print(json.dumps({
                "report": str(output), "scan_status": result["scan_status"],
                "files": len(result["files"]), "candidate_count": len(result["candidates"]),
                "gap_count": len(result["gaps"]), "is_verdict": False,
            }, ensure_ascii=False))
        else:
            sys.stdout.write(rendered)
        return 0 if result["scan_status"] == "indexed" else 2
    except (OSError, ValueError) as exc:
        print("scan_sources: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

