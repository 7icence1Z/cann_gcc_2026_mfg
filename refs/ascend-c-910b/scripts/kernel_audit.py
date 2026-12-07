#!/usr/bin/env python3
"""Ascend 910B (CANN 9.0.0) Kernel Binary, Hot-Path & Simulator Auditor.

Extracts objective bottleneck and correctness signals for AI optimization loops
without requiring physical NPU hardware:
1. Source-level hot-path & red-line audit (strips `#ifdef ASCENDC_CPU_DEBUG`
   simulation-only branches; audits `SetFlag`/`WaitFlag` pairing, `SetAtomicNone`
   resets, `SyncAll` D-Cache consistency, barriers, scalar accesses, and raw
   `__ubuf__` intrinsics).
2. Compiled 910B ELF binary audit via Docker (`msobjdump` + `readelf`):
   exact `.ascend.meta.` per-TilingKey `KERNEL_TYPE`, `.text` code size /
   32-bit instruction count, 1-to-1 `.ascend.stack.size.record` stack bytes,
   non-inlined helper function detection, and multi-config `.o` deduplication.
3. Optional 910B1 cycle-accurate simulator profiling (`--sim-prof` / `--sim-cmd`)
   via `msprof op simulator --soc-version=Ascend910B1`, summarizing per-pipe
   cycle share and Top bottleneck DaVinci instructions from `*_instr_exe.csv`.
"""

from __future__ import annotations

import argparse
import contextlib
import csv
import io
import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

DEFAULT_DOCKER_IMAGE = "quay.io/ascend/cann:9.0.0-910b-ubuntu22.04-py3.11-devel"

_BLOCK_COMMENT_RE = re.compile(r"/\*[\s\S]*?\*/")
_LINE_COMMENT_RE = re.compile(r"//[^\n]*")
_SET_EVENT_CPP_RE = re.compile(
    r"\bSetFlag\s*<\s*(?:AscendC::)?HardEvent::([A-Z0-9_]+)\s*>"
)
_WAIT_EVENT_CPP_RE = re.compile(
    r"\bWaitFlag\s*<\s*(?:AscendC::)?HardEvent::([A-Z0-9_]+)\s*>"
)
_SET_FLAG_RAW_RE = re.compile(
    r"\bset_flag\s*\(\s*PIPE_([A-Z0-9]+)\s*,\s*PIPE_([A-Z0-9]+)"
)
_WAIT_FLAG_RAW_RE = re.compile(
    r"\bwait_flag\s*\(\s*PIPE_([A-Z0-9]+)\s*,\s*PIPE_([A-Z0-9]+)"
)
_CPU_DEBUG_POS_RE = re.compile(
    r"^#\s*(?:ifdef\s+ASCENDC_CPU_DEBUG\b|if\s+(?:defined\s*\(\s*ASCENDC_CPU_DEBUG\s*\)|ASCENDC_CPU_DEBUG)\s*(?:&&\s*ASCENDC_CPU_DEBUG\s*(?:==\s*1|!=\s*0))?\s*$)"
)
_CPU_DEBUG_NEG_RE = re.compile(
    r"^#\s*(?:ifndef\s+ASCENDC_CPU_DEBUG\b|if\s+!defined\s*\(\s*ASCENDC_CPU_DEBUG\s*\)|if\s+ASCENDC_CPU_DEBUG\s*==\s*0)"
)
_PP_IF_RE = re.compile(r"^#\s*if(?:def|ndef)?\b")
_PP_ELSE_RE = re.compile(r"^#\s*else\b")
_PP_ELIF_RE = re.compile(r"^#\s*elif\b")
_PP_ENDIF_RE = re.compile(r"^#\s*endif\b")
_RAW_VEC_INTRINSIC_RE = re.compile(
    r"\b(?:"
    r"set_vector_mask|vector_dup|vdup|vsub|vadd|vmul|vmla|vmin|vmax|vadds|vmuls|"
    r"vcmax|vcmin|vreduce|vreducev2|vsel|"
    r"vcmpv_lt|vcmpv_gt|vcmpv_le|vcmpv_ge|vcmpv_eq|vcmpv_ne|"
    r"vcmpvs_lt|vcmpvs_gt|vcmpvs_le|vcmpvs_ge|vcmpvs_eq|vcmpvs_ne|"
    r"vgather|vcopy|dcci|"
    r"copy_gm_to_ubuf|copy_ubuf_to_gm|"
    r"copy_gm_to_ubuf_align_b16|copy_gm_to_ubuf_align_b32|"
    r"copy_ubuf_to_gm_align_b16|copy_ubuf_to_gm_align_b32"
    r")\s*\("
)


@dataclass(slots=True, frozen=True)
class KernelSymbolMetric:
    object_file: str
    symbol: str
    tiling_key_suffix: str
    kernel_type: str
    size_bytes: int
    est_insns: int
    stack_bytes: int | None
    config_count: int = 1
    helper_func_count: int = 0
    helper_size_bytes: int = 0


@dataclass(slots=True, frozen=True)
class SourceAuditMetrics:
    kernel_files: list[str]
    host_files: list[str]
    kernel_loc: int
    pipe_barrier_all: int
    pipe_barrier_v: int
    pipe_barrier_other: int
    sync_all: int
    event_counts: dict[str, int]
    set_event_counts: dict[str, int]
    wait_event_counts: dict[str, int]
    atomic_enable_calls: int
    atomic_none_calls: int
    dcci_calls: int
    get_value: int
    set_value: int
    data_copy: int
    data_copy_pad: int
    tque_uses: int
    local_tensor_uses: int
    raw_ubuf_uses: int
    raw_vec_intrinsics: int
    tpl_specializations: int
    host_uses_platform_ascendc: bool
    host_queries_aiv_cores: bool
    host_queries_aic_cores: bool
    host_queries_ub_size: bool
    host_sets_tiling_key: bool
    host_hardcoded_block_dims: list[str]


@dataclass(slots=True, frozen=True)
class SimInstructionHotspot:
    instr: str
    pipe: str
    call_count: int
    cycles: int
    time_us: float


@dataclass(slots=True, frozen=True)
class SimulatorProfileSummary:
    core_count: int
    total_cycles: int
    pipe_cycles: dict[str, int]
    top_instructions: list[SimInstructionHotspot]


@dataclass(slots=True, frozen=True)
class AuditWarning:
    level: str  # RED | YELLOW | INFO
    code: str
    message: str


@dataclass(slots=True, frozen=True)
class AuditReport:
    target_dir: str
    code_dir: str
    source: SourceAuditMetrics
    binary_symbols: list[KernelSymbolMetric]
    binary_note: str | None
    simulator: SimulatorProfileSummary | None
    warnings: list[AuditWarning]


def configure_console() -> None:
    """Ensure UTF-8 output on Windows consoles."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            with contextlib.suppress(Exception):
                stream.reconfigure(encoding="utf-8", errors="replace")


def strip_cpp_comments(source: str) -> str:
    """Remove C/C++ comments while preserving line count."""
    no_block = _BLOCK_COMMENT_RE.sub(lambda m: "\n" * m.group(0).count("\n"), source)
    return _LINE_COMMENT_RE.sub("", no_block)


def strip_cpu_debug_blocks(source: str) -> str:
    """Strip `#ifdef ASCENDC_CPU_DEBUG` simulation-only branches while keeping NPU branches."""
    # Stack items: ("other", True) | ("cpu_only", active_for_npu)
    stack: list[tuple[str, bool]] = []
    out_lines: list[str] = []

    for line in source.splitlines():
        stripped = line.strip()
        if _PP_IF_RE.match(stripped):
            parent_active = all(active for _, active in stack)
            if _CPU_DEBUG_POS_RE.match(stripped):
                stack.append(("cpu_pos", False))
            elif _CPU_DEBUG_NEG_RE.match(stripped):
                stack.append(("cpu_neg", parent_active))
            else:
                stack.append(("other", parent_active))
            out_lines.append("")
            continue

        if _PP_ELSE_RE.match(stripped) and stack:
            kind, _ = stack[-1]
            parent_active = all(active for _, active in stack[:-1])
            if kind == "cpu_pos":
                stack[-1] = ("cpu_pos_else", parent_active)
            elif kind == "cpu_neg":
                stack[-1] = ("cpu_neg_else", False)
            else:
                stack[-1] = ("other", parent_active)
            out_lines.append("")
            continue

        if _PP_ELIF_RE.match(stripped) and stack:
            kind, _ = stack[-1]
            parent_active = all(active for _, active in stack[:-1])
            if kind in {"cpu_pos", "cpu_neg", "cpu_pos_else", "cpu_neg_else"}:
                stack[-1] = ("other", parent_active)
            out_lines.append("")
            continue

        if _PP_ENDIF_RE.match(stripped) and stack:
            stack.pop()
            out_lines.append("")
            continue

        if all(active for _, active in stack):
            out_lines.append(line)
        else:
            out_lines.append("")

    suffix = "\n" if source.endswith("\n") else ""
    return "\n".join(out_lines) + suffix


def resolve_code_dir(target: Path) -> Path:
    """Resolve problem template directory or `code/` directory."""
    resolved = target.resolve()
    if (resolved / "op_kernel").is_dir():
        return resolved
    if (resolved / "code" / "op_kernel").is_dir():
        return resolved / "code"
    raise FileNotFoundError(f"未在 {resolved} 或 {resolved / 'code'} 下找到 op_kernel/ 目录")


def audit_sources(code_dir: Path) -> SourceAuditMetrics:
    """Perform static hot-path and red-line audit on NPU-active op_kernel and op_host sources."""
    kernel_dir = code_dir / "op_kernel"
    host_dir = code_dir / "op_host"

    kernel_paths = sorted(
        p
        for p in kernel_dir.rglob("*")
        if p.is_file() and p.suffix in {".cpp", ".cc", ".h", ".hpp"}
    )
    host_paths = (
        sorted(
            p
            for p in host_dir.rglob("*")
            if p.is_file() and p.suffix in {".cpp", ".cc", ".h", ".hpp"}
        )
        if host_dir.is_dir()
        else []
    )

    kernel_npu_chunks: list[str] = []
    kernel_loc = 0
    for p in kernel_paths:
        raw = p.read_text(encoding="utf-8", errors="replace")
        no_comments = strip_cpp_comments(raw)
        kernel_loc += sum(1 for line in no_comments.splitlines() if line.strip())
        kernel_npu_chunks.append(strip_cpu_debug_blocks(no_comments))

    ktext = "\n".join(kernel_npu_chunks)

    host_clean_chunks = [
        strip_cpp_comments(p.read_text(encoding="utf-8", errors="replace")) for p in host_paths
    ]
    htext = "\n".join(host_clean_chunks)

    pipe_barrier_all = len(
        re.findall(r"\b(?:PipeBarrier|pipe_barrier)\s*(?:<\s*|\(\s*)PIPE_ALL\b", ktext)
    )
    pipe_barrier_v = len(
        re.findall(r"\b(?:PipeBarrier|pipe_barrier)\s*(?:<\s*|\(\s*)PIPE_V\b", ktext)
    )
    total_barriers = len(re.findall(r"\b(?:PipeBarrier|pipe_barrier)\s*(?:<|\()", ktext))
    pipe_barrier_other = max(0, total_barriers - pipe_barrier_all - pipe_barrier_v)

    sync_all = len(re.findall(r"\bSyncAll\s*(?:<|\()", ktext))

    set_event_counts: dict[str, int] = {}
    wait_event_counts: dict[str, int] = {}
    for ev in _SET_EVENT_CPP_RE.findall(ktext):
        set_event_counts[ev] = set_event_counts.get(ev, 0) + 1
    for src_p, dst_p in _SET_FLAG_RAW_RE.findall(ktext):
        key = f"{src_p}_{dst_p}"
        set_event_counts[key] = set_event_counts.get(key, 0) + 1

    for ev in _WAIT_EVENT_CPP_RE.findall(ktext):
        wait_event_counts[ev] = wait_event_counts.get(ev, 0) + 1
    for src_p, dst_p in _WAIT_FLAG_RAW_RE.findall(ktext):
        key = f"{src_p}_{dst_p}"
        wait_event_counts[key] = wait_event_counts.get(key, 0) + 1

    event_counts: dict[str, int] = {}
    for ev_key in set(set_event_counts) | set(wait_event_counts):
        event_counts[ev_key] = set_event_counts.get(ev_key, 0) + wait_event_counts.get(ev_key, 0)

    atomic_enable_calls = len(
        re.findall(r"\bSetAtomic(?:Add|Min|Max|Type)\s*(?:<|\()", ktext)
    )
    atomic_none_calls = len(re.findall(r"\b(?:SetAtomicNone|DisableDmaAtomic)\s*\(", ktext))
    dcci_calls = len(re.findall(r"\b(?:DataCacheCleanAndInvalid|dcci)\s*(?:<|\()", ktext))

    get_value = len(re.findall(r"\.GetValue\s*\(", ktext))
    set_value = len(re.findall(r"\.SetValue\s*\(", ktext))
    data_copy_pad = len(re.findall(r"\bDataCopyPad\s*\(", ktext))
    data_copy = len(re.findall(r"\bDataCopy\s*\(", ktext))
    tque_uses = len(re.findall(r"\bTQue\s*<", ktext))
    local_tensor_uses = len(re.findall(r"\bLocalTensor\s*<", ktext))
    raw_ubuf_uses = len(re.findall(r"\b__ubuf__\b", ktext))
    raw_vec_intrinsics = len(_RAW_VEC_INTRINSIC_RE.findall(ktext))
    tpl_specializations = len(re.findall(r"\b(?:ASCENDC_TPL_|TILING_KEY_IS\s*\()", ktext))

    host_uses_platform = "PlatformAscendC" in htext
    host_queries_aiv = bool(re.search(r"\b(?:GetCoreNumAiv|GetCoreNumVector)\b", htext))
    host_queries_aic = bool(
        re.search(r"\b(?:GetCoreNumAic|MultiCoreMatmulTiling|MatmulApiTiling)\b", htext)
    )
    host_queries_ub = "GetCoreMemSize" in htext
    host_sets_tiling_key = bool(re.search(r"\b(?:ASCENDC_TPL_SEL_PARAM|SetTilingKey)\b", htext))
    hardcoded_dims = re.findall(r"\bSetBlockDim\s*\(\s*(\d+[uU]?)\s*\)", htext)

    return SourceAuditMetrics(
        kernel_files=[str(p.relative_to(code_dir)).replace("\\", "/") for p in kernel_paths],
        host_files=[str(p.relative_to(code_dir)).replace("\\", "/") for p in host_paths],
        kernel_loc=kernel_loc,
        pipe_barrier_all=pipe_barrier_all,
        pipe_barrier_v=pipe_barrier_v,
        pipe_barrier_other=pipe_barrier_other,
        sync_all=sync_all,
        event_counts=dict(sorted(event_counts.items())),
        set_event_counts=dict(sorted(set_event_counts.items())),
        wait_event_counts=dict(sorted(wait_event_counts.items())),
        atomic_enable_calls=atomic_enable_calls,
        atomic_none_calls=atomic_none_calls,
        dcci_calls=dcci_calls,
        get_value=get_value,
        set_value=set_value,
        data_copy=data_copy,
        data_copy_pad=data_copy_pad,
        tque_uses=tque_uses,
        local_tensor_uses=local_tensor_uses,
        raw_ubuf_uses=raw_ubuf_uses,
        raw_vec_intrinsics=raw_vec_intrinsics,
        tpl_specializations=tpl_specializations,
        host_uses_platform_ascendc=host_uses_platform,
        host_queries_aiv_cores=host_queries_aiv,
        host_queries_aic_cores=host_queries_aic,
        host_queries_ub_size=host_queries_ub,
        host_sets_tiling_key=host_sets_tiling_key,
        host_hardcoded_block_dims=hardcoded_dims,
    )


def parse_binary_probe_output(stdout: str, deduplicate: bool = True) -> list[KernelSymbolMetric]:
    """Parse structured probe output from Docker (`msobjdump` + `readelf`).

    Matches `.ascend.meta.` kernel entry symbols 1-to-1 with `.ascend.stack.size.record`
    entries while isolating non-inlined C++ helper functions (`_Z...` / `LOCAL` / `WEAK`)
    so they never corrupt TilingKey tables or stack pairing.
    """
    per_file_groups: list[tuple[str, list[KernelSymbolMetric]]] = []
    cur_file = ""
    meta_order: list[str] = []
    kernel_types: dict[str, str] = {}
    stack_sizes: list[int] = []
    func_entries: list[tuple[str, int, str]] = []  # (name, size_bytes, bind)
    pending_meta_sym: str | None = None

    def flush_file() -> None:
        if not cur_file:
            return
        size_map = {name: size for name, size, _ in func_entries}
        meta_set = set(meta_order)

        if meta_order:
            entry_names = [name for name in meta_order if name in size_map]
            stack_by_name = {
                name: (stack_sizes[idx] if idx < len(stack_sizes) else None)
                for idx, name in enumerate(meta_order)
            }
            helper_funcs = [
                (name, size) for name, size, _ in func_entries if name not in meta_set
            ]
        else:
            entry_names = [
                name
                for name, _, bind in func_entries
                if bind == "GLOBAL" and not name.startswith("_Z")
            ]
            if not entry_names:
                entry_names = [name for name, _, _ in func_entries if not name.startswith("_Z")]
            entry_set = set(entry_names)
            stack_by_name = {
                name: (stack_sizes[idx] if idx < len(stack_sizes) else None)
                for idx, name in enumerate(entry_names)
            }
            helper_funcs = [
                (name, size) for name, size, _ in func_entries if name not in entry_set
            ]

        helper_cnt = len(helper_funcs)
        helper_bytes = sum(sz for _, sz in helper_funcs)
        file_syms: list[KernelSymbolMetric] = []
        for sym_name in entry_names:
            size_bytes = size_map.get(sym_name, 0)
            suffix = sym_name.rsplit("_", 1)[-1] if "_" in sym_name else sym_name
            file_syms.append(
                KernelSymbolMetric(
                    object_file=cur_file,
                    symbol=sym_name,
                    tiling_key_suffix=suffix,
                    kernel_type=kernel_types.get(sym_name, "UNKNOWN"),
                    size_bytes=size_bytes,
                    est_insns=size_bytes // 4,
                    stack_bytes=stack_by_name.get(sym_name),
                    config_count=1,
                    helper_func_count=helper_cnt,
                    helper_size_bytes=helper_bytes,
                )
            )
        if file_syms:
            per_file_groups.append((cur_file, file_syms))

    for raw_line in stdout.splitlines():
        line = raw_line.strip()
        if line.startswith("@@FILE "):
            flush_file()
            cur_file = line[7:].strip()
            meta_order = []
            kernel_types = {}
            stack_sizes = []
            func_entries = []
            pending_meta_sym = None
        elif line.startswith(".ascend.meta.") and ":" in line:
            sym = line.split(":", 1)[1].strip()
            pending_meta_sym = sym
            if sym and sym not in kernel_types:
                meta_order.append(sym)
                kernel_types[sym] = "UNKNOWN"
        elif line.startswith("KERNEL_TYPE:") and pending_meta_sym:
            kernel_types[pending_meta_sym] = line.split(":", 1)[1].strip()
            pending_meta_sym = None
        elif line.startswith("@@FUNC "):
            parts = line.split()
            # Supports both `@@FUNC <bind> <size> <name>` and legacy `@@FUNC <size> <name>`
            if len(parts) >= 4:
                with contextlib.suppress(ValueError):
                    func_entries.append((parts[3], int(parts[2]), parts[1]))
            elif len(parts) == 3:
                with contextlib.suppress(ValueError):
                    func_entries.append((parts[2], int(parts[1]), "GLOBAL"))
        elif line.startswith("@@STACK "):
            hex_blob = line[8:].strip().replace(" ", "")
            for off in range(0, len(hex_blob) - 15, 16):
                chunk = bytes.fromhex(hex_blob[off : off + 16])
                stack_sizes.append(int.from_bytes(chunk, byteorder="little"))

    flush_file()

    if not deduplicate or len(per_file_groups) <= 1:
        return [sym for _, grp in per_file_groups for sym in grp]

    # Deduplicate multi-dtype object files that compile to identical per-TilingKey profiles
    grouped: dict[
        tuple[tuple[str, str, int, int | None, int, int], ...],
        list[tuple[str, list[KernelSymbolMetric]]],
    ] = {}
    for fname, grp in per_file_groups:
        sig = tuple(
            (
                s.tiling_key_suffix,
                s.kernel_type,
                s.size_bytes,
                s.stack_bytes,
                s.helper_func_count,
                s.helper_size_bytes,
            )
            for s in grp
        )
        grouped.setdefault(sig, []).append((fname, grp))

    merged_symbols: list[KernelSymbolMetric] = []
    for entries in grouped.values():
        first_fname, first_grp = entries[0]
        cnt = len(entries)
        if cnt > 1:
            prefix = first_fname.split("_", 1)[0] if "_" in first_fname else Path(first_fname).stem
            obj_label = f"{prefix}_*.o (×{cnt} configs)"
        else:
            obj_label = first_fname
        for s in first_grp:
            merged_symbols.append(
                KernelSymbolMetric(
                    object_file=obj_label,
                    symbol=s.symbol,
                    tiling_key_suffix=s.tiling_key_suffix,
                    kernel_type=s.kernel_type,
                    size_bytes=s.size_bytes,
                    est_insns=s.est_insns,
                    stack_bytes=s.stack_bytes,
                    config_count=cnt,
                    helper_func_count=s.helper_func_count,
                    helper_size_bytes=s.helper_size_bytes,
                )
            )
    return merged_symbols


def audit_binaries_in_docker(
    code_dir: Path,
    docker_image: str = DEFAULT_DOCKER_IMAGE,
) -> tuple[list[KernelSymbolMetric], str | None]:
    """Run readelf + msobjdump inside CANN Docker on compiled 910B kernel `.o` files."""
    bin_root = code_dir / "build" / "op_kernel" / "ascendc_kernels" / "binary" / "ascend910b"
    if not bin_root.is_dir() or not any(bin_root.rglob("*.o")):
        return (
            [],
            f"未找到已编译的 910B kernel `.o` 文件 ({bin_root})；先完成 Docker 编译即可解锁二进制体积与栈体检。",
        )

    probe_script = r"""
source /usr/local/Ascend/cann-9.0.0/set_env.sh 2>/dev/null || true
MSOBJ=/usr/local/Ascend/cann-9.0.0/tools/msobjdump/msobjdump
for OBJ in $(find /code/build/op_kernel/ascendc_kernels/binary/ascend910b -type f -name "*.o" | sort); do
  echo "@@FILE $(basename "$OBJ")"
  cp "$OBJ" /tmp/audit_obj.o
  "$MSOBJ" -d /tmp/audit_obj.o 2>/dev/null || true
  rm -f /tmp/audit_obj.o
  readelf -sW "$OBJ" 2>/dev/null | awk '$4=="FUNC" {print "@@FUNC", $5, $3, $8}'
  HEX=$(readelf -x .ascend.stack.size.record "$OBJ" 2>/dev/null | awk '/^\s*0x/ {print $2$3$4$5}' | tr -d '\n')
  if [ -n "$HEX" ]; then
    echo "@@STACK $HEX"
  fi
done
"""
    mount_src = str(code_dir).replace("\\", "/")
    cmd = [
        "docker",
        "run",
        "--rm",
        "-i",
        "-v",
        f"{mount_src}:/code:ro",
        docker_image,
        "bash",
        "-c",
        "tr -d '\\r' | bash",
    ]
    try:
        proc = subprocess.run(
            cmd,
            input=probe_script,
            text=True,
            capture_output=True,
            timeout=60,
            check=False,
        )
    except FileNotFoundError:
        return [], "未检测到 docker 命令，已跳过 ELF 二进制体检。"
    except subprocess.TimeoutExpired:
        return [], "Docker 二进制体检超时 (60s)。"

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip().splitlines()[:3]
        return [], f"Docker 二进制体检失败 (exit {proc.returncode}): {' | '.join(err)}"

    symbols = parse_binary_probe_output(proc.stdout)
    if not symbols:
        return [], "未能从 `.o` 中解析出核函数入口符号。"
    return symbols, None


def parse_simulator_instr_csvs(csv_texts: list[str], top_k: int = 8) -> SimulatorProfileSummary | None:
    """Aggregate `core*_instr_exe.csv` outputs from `msprof op simulator`."""
    if not csv_texts:
        return None
    pipe_cycles: dict[str, int] = {}
    instr_agg: dict[tuple[str, str], tuple[int, int, float]] = {}
    core_count = 0

    for text in csv_texts:
        if not text.strip():
            continue
        core_count += 1
        reader = csv.DictReader(io.StringIO(text))
        for row in reader:
            instr = (row.get("instr") or "").strip()
            pipe = (row.get("pipe") or "OTHER").strip()
            if not instr:
                continue
            with contextlib.suppress(ValueError):
                calls = int(row.get("call_count") or 0)
                cycles = int(row.get("cycles") or 0)
                t_us = float(row.get("running_time(us)") or 0.0)
                pipe_cycles[pipe] = pipe_cycles.get(pipe, 0) + cycles
                prev_calls, prev_cyc, prev_us = instr_agg.get((instr, pipe), (0, 0, 0.0))
                instr_agg[(instr, pipe)] = (prev_calls + calls, prev_cyc + cycles, prev_us + t_us)

    total_cycles = sum(pipe_cycles.values())
    if total_cycles == 0 and not instr_agg:
        return None

    ranked = sorted(instr_agg.items(), key=lambda kv: kv[1][1], reverse=True)[:top_k]
    hotspots = [
        SimInstructionHotspot(
            instr=k[0],
            pipe=k[1],
            call_count=v[0],
            cycles=v[1],
            time_us=round(v[2], 3),
        )
        for k, v in ranked
    ]
    sorted_pipes = dict(sorted(pipe_cycles.items(), key=lambda kv: kv[1], reverse=True))
    return SimulatorProfileSummary(
        core_count=core_count,
        total_cycles=total_cycles,
        pipe_cycles=sorted_pipes,
        top_instructions=hotspots,
    )


def load_local_sim_profile(prof_target: Path) -> SimulatorProfileSummary | None:
    """Load `*_instr_exe.csv` from a local `msprof op simulator` output directory or CSV file."""
    resolved = prof_target.resolve()
    if resolved.is_file():
        return parse_simulator_instr_csvs([resolved.read_text(encoding="utf-8", errors="replace")])
    if resolved.is_dir():
        csv_files = sorted(resolved.rglob("*_instr_exe.csv"))
        return parse_simulator_instr_csvs([
            p.read_text(encoding="utf-8", errors="replace") for p in csv_files
        ])
    return None


def run_simulator_in_docker(
    code_dir: Path,
    sim_cmd: str,
    docker_image: str = DEFAULT_DOCKER_IMAGE,
) -> tuple[SimulatorProfileSummary | None, str | None]:
    """Install `.run` custom package in Docker and profile `sim_cmd` on `Ascend910B1` camodel."""
    run_pkg = code_dir / "build" / "custom_opp_ubuntu_x86_64.run"
    if not run_pkg.is_file():
        return None, f"未找到算子安装包 {run_pkg}；请先完成 Docker 算子包编译。"

    script = f"""
set -e
source /usr/local/Ascend/cann-9.0.0/set_env.sh 2>/dev/null || true
/code/build/custom_opp_ubuntu_x86_64.run --quiet >/dev/null
export LD_LIBRARY_PATH="/usr/local/Ascend/cann-9.0.0/opp/vendors/custom/op_api/lib:$LD_LIBRARY_PATH"
mkdir -p /tmp/sim_work /tmp/sim_prof
cd /tmp/sim_work
cat > /tmp/sim_work/user_sim.sh << 'EOSIM'
#!/usr/bin/env bash
set -e
{sim_cmd}
EOSIM
chmod +x /tmp/sim_work/user_sim.sh
msprof op simulator --soc-version=Ascend910B1 --aic-metrics=PipeUtilization,ResourceConflictRatio --output=/tmp/sim_prof /tmp/sim_work/user_sim.sh >/tmp/sim_msprof.log 2>&1
for CSV in $(find /tmp/sim_prof -name "*_instr_exe.csv" | sort); do
  echo "@@SIMCSV $CSV"
  cat "$CSV"
done
"""
    mount_src = str(code_dir).replace("\\", "/")
    cmd = [
        "docker",
        "run",
        "--rm",
        "-i",
        "-v",
        f"{mount_src}:/code:ro",
        docker_image,
        "bash",
        "-c",
        "tr -d '\\r' | bash",
    ]
    try:
        proc = subprocess.run(
            cmd, input=script, text=True, capture_output=True, timeout=180, check=False
        )
    except FileNotFoundError:
        return None, "未检测到 docker 命令，无法运行模拟器。"
    except subprocess.TimeoutExpired:
        return None, "Docker 910B1 模拟器运行超时 (180s)；请缩小仿真测例规模。"

    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout).strip().splitlines()[-5:]
        return None, f"模拟器执行失败 (exit {proc.returncode}): {' | '.join(err)}"

    chunks: list[str] = []
    cur: list[str] = []
    for line in proc.stdout.splitlines():
        if line.startswith("@@SIMCSV "):
            if cur:
                chunks.append("\n".join(cur))
                cur = []
        else:
            cur.append(line)
    if cur:
        chunks.append("\n".join(cur))
    summary = parse_simulator_instr_csvs(chunks)
    if summary is None:
        return None, "模拟器未产出 `*_instr_exe.csv` 数据（请确认命令内实际调用了 aclnn 核函数）。"
    return summary, None


def evaluate_warnings(
    src: SourceAuditMetrics,
    symbols: list[KernelSymbolMetric],
) -> list[AuditWarning]:
    """Generate actionable 910B bottleneck & safety warnings from static + binary signals."""
    warnings: list[AuditWarning] = []

    if src.pipe_barrier_all > 0:
        warnings.append(
            AuditWarning(
                level="RED",
                code="PIPE_ALL_BARRIER",
                message=(
                    f"检测到 {src.pipe_barrier_all} 处 PIPE_ALL 全局屏障，会强行排空全部流水线；"
                    "若处于热循环内，应改用精准 HardEvent 或 PipeBarrier<PIPE_V>()。"
                ),
            )
        )

    all_events = sorted(set(src.set_event_counts) | set(src.wait_event_counts))
    unpaired = [
        f"{ev}(Set={src.set_event_counts.get(ev, 0)}, Wait={src.wait_event_counts.get(ev, 0)})"
        for ev in all_events
        if (src.set_event_counts.get(ev, 0) == 0) != (src.wait_event_counts.get(ev, 0) == 0)
    ]
    if unpaired:
        warnings.append(
            AuditWarning(
                level="RED",
                code="UNPAIRED_EVENT_SYNC",
                message=(
                    f"存在单边未配对同步事件: {', '.join(unpaired)}；"
                    "真机必现流水线死锁挂起或脏读 0 分（tikicpulib 串行仿真无法检出）。"
                ),
            )
        )
    else:
        asymmetric = [
            f"{ev}(Set={src.set_event_counts.get(ev, 0)}, Wait={src.wait_event_counts.get(ev, 0)})"
            for ev in all_events
            if src.set_event_counts.get(ev, 0) != src.wait_event_counts.get(ev, 0)
        ]
        if asymmetric:
            warnings.append(
                AuditWarning(
                    level="YELLOW",
                    code="ASYMMETRIC_EVENT_SYNC",
                    message=(
                        f"静态 SetFlag/WaitFlag 出现次数不等: {', '.join(asymmetric)}；"
                        "请核对各条件分支运行时是否严格 1:1 成对执行，防止残留未消费事件卡死后续循环。"
                    ),
                )
            )

    if src.atomic_enable_calls > 0 and src.atomic_none_calls == 0:
        warnings.append(
            AuditWarning(
                level="RED",
                code="ATOMIC_NOT_RESET",
                message=(
                    f"检测到 {src.atomic_enable_calls} 处 SetAtomicAdd/Min/Max 但未调用 SetAtomicNone() 复位；"
                    "会污染后续常规 GM 写出，且务必确认目标 GM 在原子累加前已初始化清零。"
                ),
            )
        )

    if src.sync_all > 0 and src.dcci_calls == 0:
        warnings.append(
            AuditWarning(
                level="YELLOW",
                code="SYNCALL_WITHOUT_DCCI",
                message=(
                    f"检测到 {src.sync_all} 处 SyncAll 但无 DataCacheCleanAndInvalid / dcci；"
                    "若跨核协作后通过 PIPE_S 标量读取共享 GM，910B L1 D-Cache 会命中脏缓存导致真机 0 分。"
                ),
            )
        )

    has_dynamic_core = src.host_queries_aiv_cores or src.host_queries_aic_cores
    if not src.host_uses_platform_ascendc or not has_dynamic_core:
        warnings.append(
            AuditWarning(
                level="RED",
                code="HOST_NO_DYNAMIC_CORE",
                message="Host 侧未检测到 PlatformAscendC 及 GetCoreNumAiv/GetCoreNumAic 动态查核，违反 910B 多 SKU 硬件规范。",
            )
        )

    if src.host_hardcoded_block_dims:
        non_trivial_dims = [d for d in src.host_hardcoded_block_dims if d.rstrip("uU") != "1"]
        if non_trivial_dims:
            warnings.append(
                AuditWarning(
                    level="YELLOW",
                    code="HARDCODED_BLOCK_DIM",
                    message=f"Host 侧检测到非单核字面量 SetBlockDim({', '.join(non_trivial_dims)})，严禁写死物理核数。",
                )
            )

    scalar_ops = src.get_value + src.set_value
    if scalar_ops >= 6:
        warnings.append(
            AuditWarning(
                level="YELLOW",
                code="SCALAR_VECTOR_ACCESS",
                message=(
                    f"NPU 分支存在 {src.get_value} 处 GetValue 和 {src.set_value} 处 SetValue；"
                    "务必核查是否落在热循环内导致 PIPE_S 瓶颈与高频 V_S/S_V 气泡。"
                ),
            )
        )

    vs_syncs = src.event_counts.get("V_S", 0) + src.event_counts.get("S_V", 0)
    if vs_syncs >= 6:
        warnings.append(
            AuditWarning(
                level="INFO",
                code="FREQUENT_VS_SYNC",
                message=f"检测到 {vs_syncs} 处 V_S/S_V 跨流水线同步；冲前 3 时检查能否合并标量读写或用纯 Vector 路径替代。",
            )
        )

    if src.raw_ubuf_uses == 0 and (src.tque_uses > 0 or src.local_tensor_uses > 0):
        warnings.append(
            AuditWarning(
                level="INFO",
                code="HIGH_LEVEL_WRAPPER_ONLY",
                message=(
                    "当前 Kernel 仅使用高层 LocalTensor/TQue 封装，未使用 __ubuf__ raw intrinsic；"
                    "当距 Top3/榜一进入 <1.3x 冲刺期且小 Shape 占比高时，下沉到 raw intrinsic 通常可消去封装与标量开销。"
                ),
            )
        )

    if not src.host_sets_tiling_key or src.tpl_specializations == 0:
        warnings.append(
            AuditWarning(
                level="INFO",
                code="NO_TILING_KEY_SPLIT",
                message="未检测到 TilingKey/ASCENDC_TPL 多路径特化；若 Small/Medium/Large 耗时分化，应拆 TilingKey 合体各档最优路径。",
            )
        )

    seen_helper_objs: set[str] = set()
    for sym in symbols:
        if sym.size_bytes > 8192:
            warnings.append(
                AuditWarning(
                    level="YELLOW",
                    code="LARGE_KERNEL_CODE",
                    message=(
                        f"TilingKey _{sym.tiling_key_suffix} ({sym.object_file}) 机器码体积达 {sym.size_bytes}B (~{sym.est_insns} insns)，"
                        "检查是否因未拆分 TilingKey 分支或过度循环展开造成 I-Cache 抖动。"
                    ),
                )
            )
        if sym.stack_bytes is not None and sym.stack_bytes > 32768:
            warnings.append(
                AuditWarning(
                    level="YELLOW",
                    code="HIGH_STACK_USAGE",
                    message=f"TilingKey _{sym.tiling_key_suffix} 预留栈空间 {sym.stack_bytes}B (>32KB)，请排查寄存器溢出或栈上大数组。",
                )
            )
        if sym.helper_func_count > 0 and sym.object_file not in seen_helper_objs:
            seen_helper_objs.add(sym.object_file)
            warnings.append(
                AuditWarning(
                    level="INFO",
                    code="NON_INLINED_DEVICE_HELPERS",
                    message=(
                        f"{sym.object_file} 含 {sym.helper_func_count} 个未内联设备子函数 (共 {sym.helper_size_bytes}B)；"
                        "若位于热循环调用链上，建议加 `__aicore__ inline` 消除函数调用栈开销。"
                    ),
                )
            )

    return warnings


def render_markdown_report(report: AuditReport, sim_note: str | None = None) -> str:
    """Render concise Markdown summary optimized for AI diagnosis."""
    src = report.source
    event_detail = (
        ", ".join(
            f"{k}={src.set_event_counts.get(k, 0)}S/{src.wait_event_counts.get(k, 0)}W"
            for k in sorted(src.event_counts)
        )
        or "无显式事件"
    )
    lines: list[str] = [
        f"## Ascend 910B Kernel 瓶颈体检报告 (`{Path(report.target_dir).name}`)",
        "",
        "### 1. 源码热路径与硬件原语统计（已自动剔除 `ASCENDC_CPU_DEBUG` 仿真分支）",
        f"- **Kernel 文件 ({src.kernel_loc} LOC)**: {', '.join(src.kernel_files)}",
        f"- **Host 文件**: {', '.join(src.host_files) or '-'}",
        f"- **抽象层级**: `LocalTensor`={src.local_tensor_uses} | `TQue`={src.tque_uses} | `__ubuf__`={src.raw_ubuf_uses} | raw vec intrinsics={src.raw_vec_intrinsics} | `TPL/TilingKey`={src.tpl_specializations}",
        f"- **屏障与核间同步**: `PIPE_ALL`={src.pipe_barrier_all} | `PIPE_V`={src.pipe_barrier_v} | 其他 Barrier={src.pipe_barrier_other} | `SyncAll`={src.sync_all} | `DCCI`={src.dcci_calls}",
        f"- **跨流水线事件 (Set/Wait)**: {event_detail}",
        f"- **标量/访存/原子**: `GetValue`={src.get_value} | `SetValue`={src.set_value} | `DataCopy`={src.data_copy} | `DataCopyPad`={src.data_copy_pad} | `SetAtomic*`={src.atomic_enable_calls} (`None`={src.atomic_none_calls})",
        f"- **Host 规范检查**: `PlatformAscendC`={'OK' if src.host_uses_platform_ascendc else 'MISSING'} | `AIV`={'OK' if src.host_queries_aiv_cores else '-'} | `AIC`={'OK' if src.host_queries_aic_cores else '-'} | `UBSize`={'OK' if src.host_queries_ub_size else 'MISSING'} | `TilingKey`={'OK' if src.host_sets_tiling_key else 'NONE'}",
        "",
        "### 2. 编译产物 ELF 体积与栈空间（按 `.ascend.meta.` 真实 TilingKey 入口）",
    ]

    if report.binary_symbols:
        lines.append("| Object | TilingKey | Type | `.text` Bytes | 估算指令数 (B/4) | Stack Bytes |")
        lines.append("| :--- | :--- | :--- | ---: | ---: | ---: |")
        for s in report.binary_symbols:
            stk = str(s.stack_bytes) if s.stack_bytes is not None else "-"
            lines.append(
                f"| `{s.object_file}` | `_{s.tiling_key_suffix}` | {s.kernel_type} | {s.size_bytes} | ~{s.est_insns} | {stk} |"
            )
    else:
        lines.append(f"- {report.binary_note or '无二进制信息'}")

    if report.simulator is not None:
        sim = report.simulator
        lines.extend(["", "### 3. Ascend910B1 周期级模拟器流水线与热点指令 (`msprof op simulator`)"])
        pipe_str = " | ".join(
            f"`{p}`={c} cyc ({(c * 100.0 / sim.total_cycles):.1f}%)"
            for p, c in sim.pipe_cycles.items()
            if sim.total_cycles > 0
        )
        lines.append(f"- **采样核数**: {sim.core_count} | **累计指令周期**: {sim.total_cycles} | **各流水线占比**: {pipe_str}")
        if sim.top_instructions:
            lines.append("| 达芬奇指令 | Pipe | 调用次数 | 累计 Cycles | 耗时 (us) |")
            lines.append("| :--- | :--- | ---: | ---: | ---: |")
            for h in sim.top_instructions:
                lines.append(
                    f"| `{h.instr}` | {h.pipe} | {h.call_count} | {h.cycles} | {h.time_us:.3f} |"
                )
    elif sim_note:
        lines.extend(["", "### 3. Ascend910B1 模拟器状态", f"- {sim_note}"])

    lines.append("")
    lines.append("### 4. 自动诊断告警" if (report.simulator or sim_note) else "### 3. 自动诊断告警")
    if report.warnings:
        for w in report.warnings:
            lines.append(f"- **[{w.level}] `{w.code}`**: {w.message}")
    else:
        lines.append("- 未触发静态或 ELF 级异常告警。")

    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="kernel_audit.py",
        description="Ascend 910B (CANN 9.0.0) Kernel ELF 二进制、热路径与 910B1 模拟器体检工具",
    )
    parser.add_argument("dir", help="题目模板根目录或 code/ 目录路径")
    parser.add_argument("--no-docker", action="store_true", help="跳过 Docker ELF 体检，仅跑秒级源码审计")
    parser.add_argument(
        "--sim-prof",
        help="解析已生成的 msprof op simulator 目录或 *_instr_exe.csv 文件",
    )
    parser.add_argument(
        "--sim-cmd",
        help="在容器内安装 custom_opp_*.run 并用 msprof op simulator (Ascend910B1) 执行指定命令采集真实达芬奇指令周期",
    )
    parser.add_argument("--image", default=DEFAULT_DOCKER_IMAGE, help="CANN Docker 镜像名")
    parser.add_argument("--json", action="store_true", help="输出 JSON 格式")
    return parser


def main(argv: list[str] | None = None) -> int:
    configure_console()
    args = build_parser().parse_args(argv)
    target = Path(args.dir)
    try:
        code_dir = resolve_code_dir(target)
    except FileNotFoundError as exc:
        print(f"错误: {exc}", file=sys.stderr)
        return 1

    src_metrics = audit_sources(code_dir)
    if args.no_docker:
        symbols, bin_note = [], "已通过 `--no-docker` 跳过 ELF 二进制体检。"
    else:
        symbols, bin_note = audit_binaries_in_docker(code_dir, docker_image=args.image)

    sim_summary: SimulatorProfileSummary | None = None
    sim_note: str | None = None
    if args.sim_prof:
        sim_summary = load_local_sim_profile(Path(args.sim_prof))
        if sim_summary is None:
            sim_note = f"未能从 {args.sim_prof} 解析出有效的 `*_instr_exe.csv`。"
    elif args.sim_cmd:
        sim_summary, sim_note = run_simulator_in_docker(
            code_dir, sim_cmd=args.sim_cmd, docker_image=args.image
        )

    warnings = evaluate_warnings(src_metrics, symbols)
    report = AuditReport(
        target_dir=str(target.resolve()),
        code_dir=str(code_dir),
        source=src_metrics,
        binary_symbols=symbols,
        binary_note=bin_note,
        simulator=sim_summary,
        warnings=warnings,
    )

    if args.json:
        print(json.dumps(asdict(report), ensure_ascii=False, indent=2))
    else:
        print(render_markdown_report(report, sim_note=sim_note))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
