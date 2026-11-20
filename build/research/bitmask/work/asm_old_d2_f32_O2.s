	.file	"asm_old_d2_f32_O2.cpp"
	.text
	.p2align 4
	.globl	probe_old_d2_f32_O2
	.def	probe_old_d2_f32_O2;	.scl	2;	.type	32;	.endef
probe_old_d2_f32_O2:
.LFB1062:
	.cfi_startproc
	pushq	%r15
	.cfi_def_cfa_offset 16
	.cfi_offset 15, -16
	pxor	%xmm0, %xmm0
	pushq	%r14
	.cfi_def_cfa_offset 24
	.cfi_offset 14, -24
	pushq	%r13
	.cfi_def_cfa_offset 32
	.cfi_offset 13, -32
	movq	%rdx, %r13
	pushq	%r12
	.cfi_def_cfa_offset 40
	.cfi_offset 12, -40
	movq	%rcx, %r12
	pushq	%rbp
	.cfi_def_cfa_offset 48
	.cfi_offset 6, -48
	pushq	%rdi
	.cfi_def_cfa_offset 56
	.cfi_offset 5, -56
	pushq	%rsi
	.cfi_def_cfa_offset 64
	.cfi_offset 4, -64
	pushq	%rbx
	.cfi_def_cfa_offset 72
	.cfi_offset 3, -72
	movq	%r8, %rbx
	movq	%r9, %r8
	subq	$72, %rsp
	.cfi_def_cfa_offset 144
	movq	192(%rsp), %r11
	movaps	%xmm6, 16(%rsp)
	movss	232(%rsp), %xmm1
	movaps	%xmm7, 32(%rsp)
	movq	184(%rsp), %r14
	movq	200(%rsp), %r15
	imulq	%r11, %r8
	comiss	%xmm0, %xmm1
	movss	208(%rsp), %xmm5
	.cfi_offset 23, -128
	.cfi_offset 24, -112
	movss	216(%rsp), %xmm6
	movss	240(%rsp), %xmm7
	movaps	%xmm8, 48(%rsp)
	.cfi_offset 25, -96
	jbe	.L59
.L5:
	testq	%r11, %r11
	jle	.L1
	movq	$0, 8(%rsp)
	testq	%r15, %r15
	movq	176(%rsp), %rcx
	movabsq	$9223372036854775806, %rsi
	movq	%r12, 144(%rsp)
	sete	7(%rsp)
	xorl	%edx, %edx
.L7:
	leaq	3(%rcx), %rbp
	movq	%rcx, %r10
	cmpq	%r14, %rbp
	jge	.L30
	movq	$-4, %r10
	movq	%r14, 184(%rsp)
	leaq	(%rbx,%rcx,8), %rax
	subq	%rcx, %r10
	movq	%rbx, 160(%rsp)
	addq	%r14, %r10
	movq	144(%rsp), %r14
	andq	$-4, %r10
	leaq	4(%rcx,%r10), %r10
	jmp	.L29
	.p2align 4,,10
	.p2align 3
.L64:
	cmpq	%rcx, %r9
	jne	.L10
	cmpb	$0, 7(%rsp)
	jne	.L10
	comiss	%xmm2, %xmm7
	jnb	.L11
	comiss	%xmm8, %xmm7
	jnb	.L12
.L62:
	comiss	%xmm1, %xmm7
	jb	.L14
.L13:
	cmpq	%rbp, %r9
	je	.L14
.L27:
	leaq	(%r8,%rdx), %rbx
	cmpq	%rbx, %rsi
	jb	.L28
	movq	%r9, (%r14,%rbx,8)
	movq	%rbp, 0(%r13,%rbx,8)
.L28:
	addq	$1, %rdx
	cmpq	%rdx, %r11
	je	.L1
.L14:
	addq	$4, %rcx
	addq	$32, %rax
	cmpq	%rcx, %r10
	je	.L60
	leaq	3(%rcx), %rbp
.L29:
	movss	8(%rax), %xmm2
	movss	(%rax), %xmm0
	leaq	1(%rcx), %rbx
	leaq	2(%rcx), %rdi
	movss	12(%rax), %xmm1
	movss	16(%rax), %xmm4
	subss	%xmm5, %xmm2
	movss	4(%rax), %xmm3
	subss	%xmm5, %xmm0
	subss	%xmm6, %xmm1
	subss	%xmm5, %xmm4
	subss	%xmm6, %xmm3
	mulss	%xmm2, %xmm2
	mulss	%xmm1, %xmm1
	mulss	%xmm4, %xmm4
	mulss	%xmm0, %xmm0
	mulss	%xmm3, %xmm3
	addss	%xmm1, %xmm2
	movss	20(%rax), %xmm1
	subss	%xmm6, %xmm1
	addss	%xmm3, %xmm0
	mulss	%xmm1, %xmm1
	comiss	%xmm0, %xmm7
	addss	%xmm1, %xmm4
	movss	24(%rax), %xmm1
	subss	%xmm5, %xmm1
	movaps	%xmm4, %xmm8
	movss	28(%rax), %xmm4
	subss	%xmm6, %xmm4
	mulss	%xmm1, %xmm1
	mulss	%xmm4, %xmm4
	addss	%xmm4, %xmm1
	jnb	.L64
.L8:
	comiss	%xmm2, %xmm7
	jb	.L19
	cmpq	%rbx, %r9
	jne	.L11
	cmpb	$0, 7(%rsp)
	je	.L65
.L11:
	leaq	(%r8,%rdx), %r12
	cmpq	%r12, %rsi
	jb	.L22
	movq	%r9, (%r14,%r12,8)
	movq	%rbx, 0(%r13,%r12,8)
.L22:
	addq	$1, %rdx
	cmpq	%rdx, %r11
	je	.L1
.L19:
	comiss	%xmm8, %xmm7
	jb	.L23
	testq	%r15, %r15
	jne	.L21
.L12:
	leaq	(%r8,%rdx), %rbx
	cmpq	%rbx, %rsi
	jb	.L25
	movq	%r9, (%r14,%rbx,8)
	movq	%rdi, 0(%r13,%rbx,8)
.L25:
	addq	$1, %rdx
	cmpq	%rdx, %r11
	je	.L1
.L23:
	comiss	%xmm1, %xmm7
	jb	.L14
	testq	%r15, %r15
	je	.L27
	jmp	.L13
	.p2align 4,,10
	.p2align 3
.L10:
	leaq	(%r8,%rdx), %r12
	cmpq	%r12, %rsi
	jb	.L15
	movq	%r9, (%r14,%r12,8)
	movq	%rcx, 0(%r13,%r12,8)
.L15:
	addq	$1, %rdx
	cmpq	%rdx, %r11
	jne	.L8
.L1:
	movaps	16(%rsp), %xmm6
	movaps	32(%rsp), %xmm7
	movaps	48(%rsp), %xmm8
	addq	$72, %rsp
	.cfi_remember_state
	.cfi_restore 25
	.cfi_restore 24
	.cfi_restore 23
	.cfi_def_cfa_offset 72
	popq	%rbx
	.cfi_restore 3
	.cfi_def_cfa_offset 64
	popq	%rsi
	.cfi_restore 4
	.cfi_def_cfa_offset 56
	popq	%rdi
	.cfi_restore 5
	.cfi_def_cfa_offset 48
	popq	%rbp
	.cfi_restore 6
	.cfi_def_cfa_offset 40
	popq	%r12
	.cfi_restore 12
	.cfi_def_cfa_offset 32
	popq	%r13
	.cfi_restore 13
	.cfi_def_cfa_offset 24
	popq	%r14
	.cfi_restore 14
	.cfi_def_cfa_offset 16
	popq	%r15
	.cfi_restore 15
	.cfi_def_cfa_offset 8
	ret
	.p2align 4,,10
	.p2align 3
.L65:
	.cfi_restore_state
	comiss	%xmm8, %xmm7
	jb	.L62
	.p2align 4
	.p2align 3
.L21:
	cmpq	%rdi, %r9
	jne	.L12
	jmp	.L62
	.p2align 4,,10
	.p2align 3
.L60:
	movq	160(%rsp), %rbx
	movq	184(%rsp), %r14
.L30:
	cmpq	%r10, %r14
	jle	.L32
	movzbl	7(%rsp), %ebp
	movq	144(%rsp), %r12
	movabsq	$9223372036854775806, %rcx
	jmp	.L37
	.p2align 6
	.p2align 4,,10
	.p2align 3
.L33:
	addq	$1, %r10
	cmpq	%r10, %r14
	je	.L32
.L37:
	movss	(%rbx,%r10,8), %xmm0
	movss	4(%rbx,%r10,8), %xmm1
	subss	%xmm5, %xmm0
	subss	%xmm6, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm7
	jb	.L33
	cmpq	%r10, %r9
	jne	.L46
	testb	%bpl, %bpl
	je	.L33
.L46:
	leaq	(%r8,%rdx), %rax
	cmpq	%rax, %rcx
	jb	.L36
	movq	%r9, (%r12,%rax,8)
	movq	%r10, 0(%r13,%rax,8)
.L36:
	addq	$1, %rdx
	cmpq	%rdx, %r11
	je	.L1
	addq	$1, %r10
	cmpq	%r10, %r14
	jne	.L37
.L32:
	movzbl	8(%rsp), %r10d
	movq	$1, 8(%rsp)
	xorl	$1, %r10d
	cmpq	%rdx, %r11
	setg	%al
	xorl	%ecx, %ecx
	testb	%al, %r10b
	je	.L66
	movq	176(%rsp), %r14
	jmp	.L7
	.p2align 4,,10
	.p2align 3
.L59:
	xorl	%edx, %edx
	comiss	%xmm0, %xmm7
	ja	.L5
.L6:
	cmpq	%rdx, %r11
	jle	.L1
	movabsq	$9223372036854775806, %rax
	addq	%r8, %rdx
	addq	%r8, %r11
	.p2align 5
	.p2align 4
	.p2align 3
.L39:
	cmpq	%rdx, %rax
	jb	.L38
	movq	$-1, (%r12,%rdx,8)
	movq	$-1, 0(%r13,%rdx,8)
.L38:
	addq	$1, %rdx
	cmpq	%rdx, %r11
	jne	.L39
	jmp	.L1
.L66:
	movq	144(%rsp), %r12
	jmp	.L6
	.cfi_endproc
.LFE1062:
	.ident	"GCC: (MinGW-W64 x86_64-msvcrt-posix-seh, built by Brecht Sanders, r5) 15.2.0"
