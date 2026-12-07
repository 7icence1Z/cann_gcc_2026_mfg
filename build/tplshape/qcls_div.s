	.file	"qcls_div.cpp"
	.intel_syntax noprefix
	.text
	.p2align 4
	.globl	seg_runtime
	.def	seg_runtime;	.scl	2;	.type	32;	.endef
seg_runtime:
.LFB0:
	.cfi_startproc
	mov	eax, edx
	imul	eax, ecx
	cdq
	idiv	r8d
	ret
	.cfi_endproc
.LFE0:
	.p2align 4
	.globl	seg_const_75_19
	.def	seg_const_75_19;	.scl	2;	.type	32;	.endef
seg_const_75_19:
.LFB1:
	.cfi_startproc
	imul	ecx, ecx, 75
	movsx	rax, ecx
	sar	ecx, 31
	imul	rax, rax, 1808407283
	sar	rax, 35
	sub	eax, ecx
	ret
	.cfi_endproc
.LFE1:
	.p2align 4
	.globl	seg_const_77_20
	.def	seg_const_77_20;	.scl	2;	.type	32;	.endef
seg_const_77_20:
.LFB2:
	.cfi_startproc
	imul	ecx, ecx, 77
	movsx	rax, ecx
	sar	ecx, 31
	imul	rax, rax, 1717986919
	sar	rax, 35
	sub	eax, ecx
	ret
	.cfi_endproc
.LFE2:
	.p2align 4
	.globl	seg_nq_const
	.def	seg_nq_const;	.scl	2;	.type	32;	.endef
seg_nq_const:
.LFB3:
	.cfi_startproc
	lea	edx, 1[rcx]
	imul	edx, edx, 75
	imul	ecx, ecx, 75
	movsx	rax, edx
	sar	edx, 31
	imul	rax, rax, 1808407283
	sar	rax, 35
	sub	eax, edx
	movsx	rdx, ecx
	sar	ecx, 31
	imul	rdx, rdx, 1808407283
	sar	rdx, 35
	sub	ecx, edx
	add	eax, ecx
	ret
	.cfi_endproc
.LFE3:
	.ident	"GCC: (MinGW-W64 x86_64-msvcrt-posix-seh, built by Brecht Sanders, r5) 15.2.0"
