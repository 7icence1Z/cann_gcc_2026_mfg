from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kernel_audit as ka


def test_strip_cpp_comments_and_cpu_debug_blocks() -> None:
    src = (
        "int a = 1; // PipeBarrier<PIPE_ALL>()\n"
        "/* PipeBarrier<PIPE_ALL>()\n"
        "   GetValue(0)\n"
        "*/\n"
        "#if defined(ASCENDC_CPU_DEBUG) && ASCENDC_CPU_DEBUG == 1\n"
        "float debugOnly = t.GetValue(0) + t.GetValue(1);\n"
        "#else\n"
        "vector_dup(ptr, 0, 1, 1, 1, 8, 0);\n"
        "#endif\n"
        "#if !defined(ASCENDC_CPU_DEBUG) || ASCENDC_CPU_DEBUG == 0\n"
        "AscendC::PipeBarrier<PIPE_V>();\n"
        "#else\n"
        "AscendC::PipeBarrier<PIPE_ALL>();\n"
        "#endif\n"
    )
    cleaned = ka.strip_cpu_debug_blocks(ka.strip_cpp_comments(src))
    assert cleaned.count("\n") == src.count("\n")
    assert "PIPE_ALL" not in cleaned
    assert "GetValue" not in cleaned
    assert "vector_dup" in cleaned
    assert "PIPE_V" in cleaned


def test_parse_binary_probe_filters_helpers_and_deduplicates_configs() -> None:
    sample = """
@@FILE DemoOp_cfg0.o
.ascend.meta. [0]: DemoOp_cfg0_0
KERNEL_TYPE: AIV
.ascend.meta. [0]: DemoOp_cfg0_256
KERNEL_TYPE: MIX
@@FUNC LOCAL 2600 _Z15HelperInlinedNoIfEvPU3AS6f
@@FUNC GLOBAL 4000 DemoOp_cfg0_0
@@FUNC WEAK 3200 _ZN6Kernel7FallbackEPU3AS1h
@@FUNC GLOBAL 9000 DemoOp_cfg0_256
@@STACK 008000000000000000c0000000000000
@@FILE DemoOp_cfg1.o
.ascend.meta. [0]: DemoOp_cfg1_0
KERNEL_TYPE: AIV
.ascend.meta. [0]: DemoOp_cfg1_256
KERNEL_TYPE: MIX
@@FUNC LOCAL 2600 _Z15HelperInlinedNoIfEvPU3AS6f
@@FUNC GLOBAL 4000 DemoOp_cfg1_0
@@FUNC WEAK 3200 _ZN6Kernel7FallbackEPU3AS1h
@@FUNC GLOBAL 9000 DemoOp_cfg1_256
@@STACK 008000000000000000c0000000000000
"""
    syms = ka.parse_binary_probe_output(sample)
    assert len(syms) == 2
    assert syms[0].object_file == "DemoOp_*.o (×2 configs)"
    assert syms[0].tiling_key_suffix == "0"
    assert syms[0].kernel_type == "AIV"
    assert syms[0].size_bytes == 4000
    assert syms[0].est_insns == 1000
    assert syms[0].stack_bytes == 0x8000
    assert syms[0].helper_func_count == 2
    assert syms[0].helper_size_bytes == 5800
    assert syms[1].tiling_key_suffix == "256"
    assert syms[1].kernel_type == "MIX"
    assert syms[1].stack_bytes == 0xC000


def test_audit_sources_safety_warnings_and_aic_support(tmp_path: Path) -> None:
    code = tmp_path / "code"
    (code / "op_kernel").mkdir(parents=True)
    (code / "op_host").mkdir(parents=True)
    (code / "op_kernel" / "demo.cpp").write_text(
        """
        #include "kernel_operator.h"
        void run() {
            AscendC::PipeBarrier<PIPE_ALL>();
            AscendC::SetFlag<AscendC::HardEvent::V_S>(0);
            AscendC::SetAtomicAdd<float>();
            AscendC::SyncAll();
            AscendC::LocalTensor<float> x;
            float v = x.GetValue(0) + x.GetValue(1) + x.GetValue(2)
                    + x.GetValue(3) + x.GetValue(4) + x.GetValue(5);
            AscendC::DataCopy(x, x, 64);
        }
        """,
        encoding="utf-8",
    )
    (code / "op_host" / "demo.cpp").write_text(
        "void TilingFunc() { context->SetBlockDim(40); }",
        encoding="utf-8",
    )

    metrics = ka.audit_sources(code)
    assert metrics.pipe_barrier_all == 1
    assert metrics.set_event_counts["V_S"] == 1
    assert metrics.wait_event_counts.get("V_S", 0) == 0
    assert metrics.atomic_enable_calls == 1
    assert metrics.atomic_none_calls == 0
    assert metrics.sync_all == 1
    assert metrics.dcci_calls == 0
    assert metrics.get_value == 6
    assert metrics.host_uses_platform_ascendc is False
    assert metrics.host_hardcoded_block_dims == ["40"]

    warnings = ka.evaluate_warnings(metrics, [])
    codes = {w.code for w in warnings}
    assert "PIPE_ALL_BARRIER" in codes
    assert "UNPAIRED_EVENT_SYNC" in codes
    assert "ATOMIC_NOT_RESET" in codes
    assert "SYNCALL_WITHOUT_DCCI" in codes
    assert "HOST_NO_DYNAMIC_CORE" in codes
    assert "HARDCODED_BLOCK_DIM" in codes
    assert "SCALAR_VECTOR_ACCESS" in codes

    # Pure AIC Cube host query should NOT trigger HOST_NO_DYNAMIC_CORE
    (code / "op_host" / "demo.cpp").write_text(
        "void TilingFunc() { platform_ascendc::PlatformAscendC p(ctx); auto c = p.GetCoreNumAic(); ctx->SetBlockDim(1); }",
        encoding="utf-8",
    )
    aic_metrics = ka.audit_sources(code)
    aic_codes = {w.code for w in ka.evaluate_warnings(aic_metrics, [])}
    assert "HOST_NO_DYNAMIC_CORE" not in aic_codes
    assert "HARDCODED_BLOCK_DIM" not in aic_codes


def test_parse_simulator_instr_csvs() -> None:
    csv_text = (
        "instr,addr,pipe,call_count,cycles,running_time(us),detail\n"
        'ST_XD_XN_IMM,100,SCALAR,16,500,0.11,"d"\n'
        'MOV_OUT_TO_UB,200,MTE2,2,400,0.20,"d"\n'
        'VGATHER,300,VECTOR,4,300,0.08,"d"\n'
    )
    prof = ka.parse_simulator_instr_csvs([csv_text])
    assert prof is not None
    assert prof.core_count == 1
    assert prof.total_cycles == 1200
    assert prof.pipe_cycles["SCALAR"] == 500
    assert prof.top_instructions[0].instr == "ST_XD_XN_IMM"
