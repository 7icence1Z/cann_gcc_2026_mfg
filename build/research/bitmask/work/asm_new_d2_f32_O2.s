	.file	"asm_new_d2_f32_O2.cpp"
	.text
	.p2align 4
	.globl	probe_new_d2_f32_O2
	.def	probe_new_d2_f32_O2;	.scl	2;	.type	32;	.endef
probe_new_d2_f32_O2:
.LFB1062:
	.cfi_startproc
	pushq	%r15
	.cfi_def_cfa_offset 16
	.cfi_offset 15, -16
	movq	%r9, %r10
	pxor	%xmm0, %xmm0
	movq	%rcx, %r11
	pushq	%r14
	.cfi_def_cfa_offset 24
	.cfi_offset 14, -24
	pushq	%r13
	.cfi_def_cfa_offset 32
	.cfi_offset 13, -32
	pushq	%r12
	.cfi_def_cfa_offset 40
	.cfi_offset 12, -40
	pushq	%rbp
	.cfi_def_cfa_offset 48
	.cfi_offset 6, -48
	pushq	%rdi
	.cfi_def_cfa_offset 56
	.cfi_offset 5, -56
	movq	%r8, %rdi
	pushq	%rsi
	.cfi_def_cfa_offset 64
	.cfi_offset 4, -64
	pushq	%rbx
	.cfi_def_cfa_offset 72
	.cfi_offset 3, -72
	movq	%rdx, %rbx
	subq	$216, %rsp
	.cfi_def_cfa_offset 288
	movq	336(%rsp), %rdx
	movaps	%xmm8, 80(%rsp)
	movq	328(%rsp), %r15
	.cfi_offset 25, -208
	movss	352(%rsp), %xmm8
	movaps	%xmm9, 96(%rsp)
	.cfi_offset 26, -192
	movss	360(%rsp), %xmm9
	movaps	%xmm6, 48(%rsp)
	imulq	%rdx, %r10
	movaps	%xmm7, 64(%rsp)
	movaps	%xmm10, 112(%rsp)
	movaps	%xmm11, 128(%rsp)
	movaps	%xmm12, 144(%rsp)
	movaps	%xmm13, 160(%rsp)
	movaps	%xmm14, 176(%rsp)
	movaps	%xmm15, 192(%rsp)
	.cfi_offset 23, -240
	.cfi_offset 24, -224
	.cfi_offset 27, -176
	.cfi_offset 28, -160
	.cfi_offset 29, -144
	.cfi_offset 30, -128
	.cfi_offset 31, -112
	.cfi_offset 32, -96
	movss	384(%rsp), %xmm10
	movss	376(%rsp), %xmm1
	comiss	%xmm0, %xmm1
	jbe	.L81
.L2:
	testq	%rdx, %rdx
	jle	.L1
	movq	$0, 24(%rsp)
	xorl	%eax, %eax
	movq	%rdi, %r14
	movq	320(%rsp), %r13
	movabsq	$9223372036854775806, %rsi
.L41:
	leaq	7(%r13), %rcx
	cmpq	%r15, %rcx
	jge	.L82
	movq	$-8, %rcx
	movq	%r14, 32(%rsp)
	leaq	(%r14,%r13,8), %rdi
	subq	%r13, %rcx
	movq	%r15, 40(%rsp)
	addq	%r15, %rcx
	movq	344(%rsp), %r15
	andq	$-8, %rcx
	leaq	8(%r13,%rcx), %rbp
.L12:
	movss	16(%rdi), %xmm5
	movss	20(%rdi), %xmm14
	xorl	%ecx, %ecx
	movss	8(%rdi), %xmm4
	movss	12(%rdi), %xmm13
	subss	%xmm8, %xmm5
	subss	%xmm9, %xmm14
	movss	(%rdi), %xmm3
	movss	4(%rdi), %xmm12
	subss	%xmm8, %xmm4
	subss	%xmm9, %xmm13
	movss	24(%rdi), %xmm2
	movss	28(%rdi), %xmm11
	subss	%xmm8, %xmm3
	subss	%xmm9, %xmm12
	movss	32(%rdi), %xmm1
	movss	36(%rdi), %xmm7
	mulss	%xmm5, %xmm5
	subss	%xmm8, %xmm2
	subss	%xmm9, %xmm11
	movss	44(%rdi), %xmm6
	mulss	%xmm14, %xmm14
	subss	%xmm8, %xmm1
	subss	%xmm9, %xmm7
	movss	40(%rdi), %xmm0
	mulss	%xmm4, %xmm4
	subss	%xmm9, %xmm6
	movss	56(%rdi), %xmm15
	mulss	%xmm13, %xmm13
	subss	%xmm8, %xmm0
	mulss	%xmm3, %xmm3
	subss	%xmm8, %xmm15
	mulss	%xmm12, %xmm12
	movss	%xmm6, 12(%rsp)
	movss	48(%rdi), %xmm6
	addss	%xmm14, %xmm5
	mulss	%xmm2, %xmm2
	mulss	%xmm1, %xmm1
	subss	%xmm8, %xmm6
	movss	%xmm15, 20(%rsp)
	movss	60(%rdi), %xmm15
	addss	%xmm13, %xmm4
	mulss	%xmm11, %xmm11
	mulss	%xmm7, %xmm7
	comiss	%xmm5, %xmm10
	subss	%xmm9, %xmm15
	addss	%xmm12, %xmm3
	mulss	%xmm0, %xmm0
	movss	%xmm6, 16(%rsp)
	movss	52(%rdi), %xmm6
	subss	%xmm9, %xmm6
	mulss	%xmm15, %xmm15
	setnb	%cl
	xorl	%r8d, %r8d
	sall	$2, %ecx
	comiss	%xmm4, %xmm10
	addss	%xmm11, %xmm2
	addss	%xmm7, %xmm1
	mulss	%xmm6, %xmm6
	setnb	%r8b
	addl	%r8d, %r8d
	orl	%ecx, %r8d
	xorl	%ecx, %ecx
	comiss	%xmm3, %xmm10
	setnb	%cl
	orl	%ecx, %r8d
	xorl	%ecx, %ecx
	comiss	%xmm2, %xmm10
	setnb	%cl
	sall	$3, %ecx
	orl	%ecx, %r8d
	xorl	%ecx, %ecx
	comiss	%xmm1, %xmm10
	movss	12(%rsp), %xmm1
	mulss	%xmm1, %xmm1
	setnb	%cl
	sall	$4, %ecx
	orl	%ecx, %r8d
	xorl	%ecx, %ecx
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm10
	movss	16(%rsp), %xmm0
	mulss	%xmm0, %xmm0
	setnb	%cl
	sall	$5, %ecx
	orl	%ecx, %r8d
	xorl	%ecx, %ecx
	addss	%xmm0, %xmm6
	movss	20(%rsp), %xmm0
	mulss	%xmm0, %xmm0
	comiss	%xmm6, %xmm10
	setnb	%cl
	addss	%xmm0, %xmm15
	sall	$6, %ecx
	orl	%ecx, %r8d
	xorl	%ecx, %ecx
	comiss	%xmm15, %xmm10
	setnb	%cl
	sall	$7, %ecx
	orl	%ecx, %r8d
	testq	%r15, %r15
	je	.L4
	movl	%r9d, %ecx
	movq	%r9, %r14
	movl	$-2, %r12d
	subl	%r13d, %ecx
	subq	%r13, %r14
	roll	%cl, %r12d
	andl	%r8d, %r12d
	cmpq	$7, %r14
	cmovbe	%r12d, %r8d
.L4:
	movq	%r13, %rcx
	testl	%r8d, %r8d
	jne	.L10
	jmp	.L8
	.p2align 5
	.p2align 4,,10
	.p2align 3
.L83:
	shrl	%r8d
	addq	$1, %rcx
.L10:
	testb	$1, %r8b
	jne	.L9
	shrl	%r8d
	addq	$1, %rcx
	.p2align 4
	.p2align 3
.L46:
	testb	$1, %r8b
	je	.L83
.L9:
	leaq	(%r10,%rax), %r12
	cmpq	%r12, %rsi
	jb	.L6
	movq	%r9, (%r11,%r12,8)
	movq	%rcx, (%rbx,%r12,8)
.L6:
	addq	$1, %rax
	cmpq	%rax, %rdx
	je	.L1
	shrl	%r8d
	je	.L8
	addq	$1, %rcx
	jmp	.L46
	.p2align 4,,10
	.p2align 3
.L8:
	addq	$8, %r13
	addq	$64, %rdi
	cmpq	%rbp, %r13
	jne	.L12
	movq	32(%rsp), %r14
	movq	40(%rsp), %r15
.L13:
	leaq	3(%rbp), %rdi
	cmpq	%rdi, %r15
	jle	.L47
	cmpq	$0, 344(%rsp)
	movq	%r14, 304(%rsp)
	leaq	(%r14,%rbp,8), %rcx
	movq	%r11, 288(%rsp)
	movq	344(%rsp), %r14
	sete	12(%rsp)
	jmp	.L34
	.p2align 4,,10
	.p2align 3
.L85:
	cmpq	%rbp, %r9
	jne	.L18
	cmpb	$0, 12(%rsp)
	jne	.L18
	comiss	%xmm2, %xmm10
	jnb	.L19
	comiss	%xmm5, %xmm10
	jnb	.L20
.L79:
	comiss	%xmm1, %xmm10
	jb	.L22
.L21:
	cmpq	%rdi, %r9
	je	.L22
.L32:
	movabsq	$9223372036854775806, %r11
	leaq	(%r10,%rax), %r8
	cmpq	%r8, %r11
	jb	.L33
	movq	288(%rsp), %r11
	movq	%r9, (%r11,%r8,8)
	movq	%rdi, (%rbx,%r8,8)
.L33:
	addq	$1, %rax
	cmpq	%rax, %rdx
	je	.L1
.L22:
	leaq	4(%rbp), %r8
	addq	$7, %rbp
	addq	$32, %rcx
	cmpq	%rbp, %r15
	jle	.L84
	movq	%r8, %rbp
	leaq	3(%r8), %rdi
.L34:
	movss	8(%rcx), %xmm2
	movss	(%rcx), %xmm0
	leaq	1(%rbp), %r8
	leaq	2(%rbp), %r12
	movss	12(%rcx), %xmm1
	movss	16(%rcx), %xmm4
	subss	%xmm8, %xmm2
	movss	4(%rcx), %xmm3
	subss	%xmm8, %xmm0
	subss	%xmm9, %xmm1
	subss	%xmm8, %xmm4
	subss	%xmm9, %xmm3
	mulss	%xmm2, %xmm2
	mulss	%xmm1, %xmm1
	mulss	%xmm4, %xmm4
	mulss	%xmm0, %xmm0
	mulss	%xmm3, %xmm3
	addss	%xmm1, %xmm2
	movss	20(%rcx), %xmm1
	movaps	%xmm4, %xmm5
	movss	28(%rcx), %xmm4
	subss	%xmm9, %xmm1
	subss	%xmm9, %xmm4
	addss	%xmm3, %xmm0
	mulss	%xmm1, %xmm1
	mulss	%xmm4, %xmm4
	comiss	%xmm0, %xmm10
	addss	%xmm1, %xmm5
	movss	24(%rcx), %xmm1
	subss	%xmm8, %xmm1
	mulss	%xmm1, %xmm1
	addss	%xmm4, %xmm1
	jnb	.L85
.L16:
	comiss	%xmm2, %xmm10
	jb	.L24
	cmpq	%r8, %r9
	jne	.L19
	cmpb	$0, 12(%rsp)
	je	.L86
.L19:
	movabsq	$9223372036854775806, %r11
	leaq	(%r10,%rax), %r13
	cmpq	%r13, %r11
	jb	.L27
	movq	288(%rsp), %r11
	movq	%r9, (%r11,%r13,8)
	movq	%r8, (%rbx,%r13,8)
.L27:
	addq	$1, %rax
	cmpq	%rax, %rdx
	je	.L1
.L24:
	comiss	%xmm5, %xmm10
	jb	.L28
	testq	%r14, %r14
	jne	.L26
.L20:
	movabsq	$9223372036854775806, %r11
	leaq	(%r10,%rax), %r8
	cmpq	%r8, %r11
	jb	.L30
	movq	288(%rsp), %r11
	movq	%r9, (%r11,%r8,8)
	movq	%r12, (%rbx,%r8,8)
.L30:
	addq	$1, %rax
	cmpq	%rax, %rdx
	je	.L1
.L28:
	comiss	%xmm1, %xmm10
	jb	.L22
	testq	%r14, %r14
	je	.L32
	jmp	.L21
	.p2align 4,,10
	.p2align 3
.L81:
	xorl	%eax, %eax
	comiss	%xmm0, %xmm10
	ja	.L2
.L3:
	cmpq	%rdx, %rax
	jge	.L1
	movabsq	$9223372036854775806, %rcx
	addq	%r10, %rax
	addq	%r10, %rdx
	.p2align 5
	.p2align 4
	.p2align 3
.L43:
	cmpq	%rax, %rcx
	jb	.L42
	movq	$-1, (%r11,%rax,8)
	movq	$-1, (%rbx,%rax,8)
.L42:
	addq	$1, %rax
	cmpq	%rdx, %rax
	jne	.L43
.L1:
	movaps	48(%rsp), %xmm6
	movaps	64(%rsp), %xmm7
	movaps	80(%rsp), %xmm8
	movaps	96(%rsp), %xmm9
	movaps	128(%rsp), %xmm11
	movaps	112(%rsp), %xmm10
	movaps	144(%rsp), %xmm12
	movaps	160(%rsp), %xmm13
	movaps	176(%rsp), %xmm14
	movaps	192(%rsp), %xmm15
	addq	$216, %rsp
	.cfi_remember_state
	.cfi_restore 32
	.cfi_restore 31
	.cfi_restore 30
	.cfi_restore 29
	.cfi_restore 28
	.cfi_restore 27
	.cfi_restore 26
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
.L18:
	.cfi_restore_state
	movabsq	$9223372036854775806, %r11
	leaq	(%r10,%rax), %r13
	cmpq	%r13, %r11
	jb	.L23
	movq	288(%rsp), %r11
	movq	%r9, (%r11,%r13,8)
	movq	%rbp, (%rbx,%r13,8)
.L23:
	addq	$1, %rax
	cmpq	%rax, %rdx
	jne	.L16
	jmp	.L1
	.p2align 4,,10
	.p2align 3
.L86:
	comiss	%xmm5, %xmm10
	jb	.L79
	.p2align 4
	.p2align 3
.L26:
	cmpq	%r12, %r9
	jne	.L20
	jmp	.L79
.L84:
	movq	288(%rsp), %r11
	movq	304(%rsp), %r14
.L15:
	cmpq	%r15, %r8
	jge	.L35
	cmpq	$0, 344(%rsp)
	movabsq	$9223372036854775806, %rbp
	sete	%dil
	jmp	.L40
	.p2align 4,,10
	.p2align 3
.L87:
	testb	%dil, %dil
	jne	.L56
.L36:
	addq	$1, %r8
	cmpq	%r8, %r15
	je	.L35
.L40:
	movss	(%r14,%r8,8), %xmm0
	movss	4(%r14,%r8,8), %xmm1
	subss	%xmm8, %xmm0
	subss	%xmm9, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm10
	jb	.L36
	cmpq	%r8, %r9
	je	.L87
.L56:
	leaq	(%r10,%rax), %rcx
	cmpq	%rcx, %rbp
	jb	.L39
	movq	%r9, (%r11,%rcx,8)
	movq	%r8, (%rbx,%rcx,8)
.L39:
	addq	$1, %rax
	cmpq	%rax, %rdx
	jne	.L36
	jmp	.L1
.L35:
	movzbl	24(%rsp), %r8d
	movq	$1, 24(%rsp)
	xorl	$1, %r8d
	cmpq	%rax, %rdx
	setg	%cl
	xorl	%r13d, %r13d
	testb	%cl, %r8b
	je	.L3
	movq	320(%rsp), %r15
	jmp	.L41
.L82:
	movq	%r13, %rbp
	jmp	.L13
.L47:
	movq	%rbp, %r8
	jmp	.L15
	.cfi_endproc
.LFE1062:
	.ident	"GCC: (MinGW-W64 x86_64-msvcrt-posix-seh, built by Brecht Sanders, r5) 15.2.0"
