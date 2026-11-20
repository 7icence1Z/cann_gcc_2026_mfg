	.file	"asm_new_d3_f32_O2.cpp"
	.text
	.p2align 4
	.globl	probe_new_d3_f32_O2
	.def	probe_new_d3_f32_O2;	.scl	2;	.type	32;	.endef
probe_new_d3_f32_O2:
.LFB1062:
	.cfi_startproc
	pushq	%r15
	.cfi_def_cfa_offset 16
	.cfi_offset 15, -16
	movq	%r9, %r11
	pxor	%xmm0, %xmm0
	pushq	%r14
	.cfi_def_cfa_offset 24
	.cfi_offset 14, -24
	pushq	%r13
	.cfi_def_cfa_offset 32
	.cfi_offset 13, -32
	movq	%r8, %r13
	pushq	%r12
	.cfi_def_cfa_offset 40
	.cfi_offset 12, -40
	pushq	%rbp
	.cfi_def_cfa_offset 48
	.cfi_offset 6, -48
	pushq	%rdi
	.cfi_def_cfa_offset 56
	.cfi_offset 5, -56
	pushq	%rsi
	.cfi_def_cfa_offset 64
	.cfi_offset 4, -64
	movq	%rdx, %rsi
	pushq	%rbx
	.cfi_def_cfa_offset 72
	.cfi_offset 3, -72
	movq	%rcx, %rbx
	subq	$216, %rsp
	.cfi_def_cfa_offset 288
	movq	336(%rsp), %r8
	movaps	%xmm6, 48(%rsp)
	movq	328(%rsp), %r15
	.cfi_offset 23, -240
	movss	352(%rsp), %xmm6
	movaps	%xmm7, 64(%rsp)
	.cfi_offset 24, -224
	movss	360(%rsp), %xmm7
	movaps	%xmm9, 96(%rsp)
	imulq	%r8, %r11
	movaps	%xmm8, 80(%rsp)
	movaps	%xmm10, 112(%rsp)
	movaps	%xmm11, 128(%rsp)
	movaps	%xmm12, 144(%rsp)
	movaps	%xmm13, 160(%rsp)
	movaps	%xmm14, 176(%rsp)
	movaps	%xmm15, 192(%rsp)
	.cfi_offset 26, -192
	.cfi_offset 25, -208
	.cfi_offset 27, -176
	.cfi_offset 28, -160
	.cfi_offset 29, -144
	.cfi_offset 30, -128
	.cfi_offset 31, -112
	.cfi_offset 32, -96
	movss	368(%rsp), %xmm8
	movss	376(%rsp), %xmm1
	movss	384(%rsp), %xmm9
	comiss	%xmm0, %xmm1
	jbe	.L81
.L2:
	testq	%r8, %r8
	jle	.L1
	movq	$0, 24(%rsp)
	xorl	%eax, %eax
	movq	320(%rsp), %r12
	movabsq	$9223372036854775806, %rdi
.L41:
	leaq	7(%r12), %rdx
	cmpq	%r15, %rdx
	jge	.L82
	leaq	(%r12,%r12,2), %rdx
	movq	%r13, 32(%rsp)
	leaq	0(%r13,%rdx,4), %r10
	movq	$-8, %rdx
	movq	%r15, 40(%rsp)
	subq	%r12, %rdx
	addq	%r15, %rdx
	movq	344(%rsp), %r15
	andq	$-8, %rdx
	leaq	8(%r12,%rdx), %rbp
.L12:
	movss	(%r10), %xmm1
	movss	4(%r10), %xmm0
	xorl	%ecx, %ecx
	movss	12(%r10), %xmm13
	movss	24(%r10), %xmm15
	subss	%xmm6, %xmm1
	subss	%xmm7, %xmm0
	movss	32(%r10), %xmm14
	movss	20(%r10), %xmm12
	subss	%xmm6, %xmm13
	subss	%xmm6, %xmm15
	movss	8(%r10), %xmm11
	movss	44(%r10), %xmm10
	subss	%xmm8, %xmm14
	subss	%xmm8, %xmm12
	movss	80(%r10), %xmm2
	mulss	%xmm0, %xmm0
	subss	%xmm8, %xmm11
	subss	%xmm8, %xmm10
	mulss	%xmm1, %xmm1
	subss	%xmm8, %xmm2
	mulss	%xmm13, %xmm13
	mulss	%xmm15, %xmm15
	mulss	%xmm14, %xmm14
	mulss	%xmm12, %xmm12
	addss	%xmm0, %xmm1
	movss	16(%r10), %xmm0
	mulss	%xmm11, %xmm11
	mulss	%xmm10, %xmm10
	subss	%xmm7, %xmm0
	mulss	%xmm2, %xmm2
	movss	%xmm1, 8(%rsp)
	movss	36(%r10), %xmm1
	addss	8(%rsp), %xmm11
	mulss	%xmm0, %xmm0
	subss	%xmm6, %xmm1
	mulss	%xmm1, %xmm1
	addss	%xmm0, %xmm13
	movss	28(%r10), %xmm0
	subss	%xmm7, %xmm0
	movaps	%xmm1, %xmm5
	movss	48(%r10), %xmm1
	addss	%xmm13, %xmm12
	mulss	%xmm0, %xmm0
	subss	%xmm6, %xmm1
	mulss	%xmm1, %xmm1
	addss	%xmm0, %xmm15
	movss	40(%r10), %xmm0
	subss	%xmm7, %xmm0
	movaps	%xmm1, %xmm4
	movss	60(%r10), %xmm1
	addss	%xmm15, %xmm14
	mulss	%xmm0, %xmm0
	subss	%xmm6, %xmm1
	comiss	%xmm14, %xmm9
	mulss	%xmm1, %xmm1
	setnb	%cl
	xorl	%edx, %edx
	addss	%xmm0, %xmm5
	movss	52(%r10), %xmm0
	sall	$2, %ecx
	comiss	%xmm12, %xmm9
	subss	%xmm7, %xmm0
	movaps	%xmm1, %xmm3
	movss	%xmm5, 12(%rsp)
	movss	56(%r10), %xmm5
	addss	12(%rsp), %xmm10
	setnb	%dl
	movss	84(%r10), %xmm1
	mulss	%xmm0, %xmm0
	addl	%edx, %edx
	subss	%xmm8, %xmm5
	orl	%ecx, %edx
	xorl	%ecx, %ecx
	subss	%xmm6, %xmm1
	comiss	%xmm11, %xmm9
	mulss	%xmm5, %xmm5
	mulss	%xmm1, %xmm1
	addss	%xmm0, %xmm4
	movss	64(%r10), %xmm0
	setnb	%cl
	orl	%ecx, %edx
	xorl	%ecx, %ecx
	subss	%xmm7, %xmm0
	comiss	%xmm10, %xmm9
	movss	%xmm4, 16(%rsp)
	movss	68(%r10), %xmm4
	addss	16(%rsp), %xmm5
	mulss	%xmm0, %xmm0
	setnb	%cl
	subss	%xmm8, %xmm4
	sall	$3, %ecx
	orl	%ecx, %edx
	xorl	%ecx, %ecx
	mulss	%xmm4, %xmm4
	comiss	%xmm5, %xmm9
	addss	%xmm0, %xmm3
	movss	76(%r10), %xmm0
	setnb	%cl
	subss	%xmm7, %xmm0
	sall	$4, %ecx
	movss	%xmm3, 20(%rsp)
	movss	72(%r10), %xmm3
	addss	20(%rsp), %xmm4
	orl	%ecx, %edx
	xorl	%ecx, %ecx
	subss	%xmm6, %xmm3
	mulss	%xmm0, %xmm0
	comiss	%xmm4, %xmm9
	mulss	%xmm3, %xmm3
	setnb	%cl
	sall	$5, %ecx
	orl	%ecx, %edx
	xorl	%ecx, %ecx
	addss	%xmm0, %xmm3
	movss	88(%r10), %xmm0
	subss	%xmm7, %xmm0
	addss	%xmm3, %xmm2
	mulss	%xmm0, %xmm0
	comiss	%xmm2, %xmm9
	setnb	%cl
	addss	%xmm0, %xmm1
	movss	92(%r10), %xmm0
	sall	$6, %ecx
	orl	%ecx, %edx
	xorl	%ecx, %ecx
	subss	%xmm8, %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm9
	setnb	%cl
	sall	$7, %ecx
	orl	%ecx, %edx
	testq	%r15, %r15
	je	.L4
	movl	%r9d, %ecx
	movq	%r9, %r14
	movl	$-2, %r13d
	subl	%r12d, %ecx
	subq	%r12, %r14
	roll	%cl, %r13d
	andl	%edx, %r13d
	cmpq	$7, %r14
	cmovbe	%r13d, %edx
.L4:
	movq	%r12, %rcx
	testl	%edx, %edx
	jne	.L10
	jmp	.L8
	.p2align 5
	.p2align 4,,10
	.p2align 3
.L83:
	shrl	%edx
	addq	$1, %rcx
.L10:
	testb	$1, %dl
	jne	.L9
	shrl	%edx
	addq	$1, %rcx
	.p2align 4
	.p2align 3
.L46:
	testb	$1, %dl
	je	.L83
.L9:
	leaq	(%r11,%rax), %r13
	cmpq	%r13, %rdi
	jb	.L6
	movq	%r9, (%rbx,%r13,8)
	movq	%rcx, (%rsi,%r13,8)
.L6:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
	shrl	%edx
	je	.L8
	addq	$1, %rcx
	jmp	.L46
	.p2align 4,,10
	.p2align 3
.L8:
	addq	$8, %r12
	addq	$96, %r10
	cmpq	%rbp, %r12
	jne	.L12
	movq	32(%rsp), %r13
	movq	40(%rsp), %r15
.L13:
	leaq	3(%rbp), %r12
	cmpq	%r12, %r15
	jle	.L47
	cmpq	$0, 344(%rsp)
	leaq	0(%rbp,%rbp,2), %rdx
	movq	%r13, 304(%rsp)
	movabsq	$9223372036854775806, %r10
	sete	8(%rsp)
	leaq	0(%r13,%rdx,4), %rdx
	jmp	.L34
	.p2align 4,,10
	.p2align 3
.L85:
	cmpq	%rbp, %r9
	jne	.L18
	cmpb	$0, 8(%rsp)
	jne	.L18
	comiss	%xmm3, %xmm9
	jnb	.L19
	comiss	%xmm4, %xmm9
	jnb	.L20
.L79:
	comiss	%xmm5, %xmm9
	jb	.L22
.L21:
	cmpq	%r12, %r9
	je	.L22
.L32:
	leaq	(%r11,%rax), %rcx
	cmpq	%rcx, %r10
	jb	.L33
	movq	%r9, (%rbx,%rcx,8)
	movq	%r12, (%rsi,%rcx,8)
.L33:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L22:
	leaq	4(%rbp), %rcx
	addq	$7, %rbp
	addq	$48, %rdx
	cmpq	%rbp, %r15
	jle	.L84
	movq	%rcx, %rbp
	leaq	3(%rcx), %r12
.L34:
	movss	12(%rdx), %xmm2
	movss	(%rdx), %xmm1
	leaq	1(%rbp), %rcx
	leaq	2(%rbp), %r13
	movss	16(%rdx), %xmm3
	movss	28(%rdx), %xmm4
	subss	%xmm6, %xmm2
	movss	4(%rdx), %xmm0
	subss	%xmm6, %xmm1
	movss	40(%rdx), %xmm5
	subss	%xmm7, %xmm3
	subss	%xmm7, %xmm4
	subss	%xmm7, %xmm0
	subss	%xmm7, %xmm5
	mulss	%xmm2, %xmm2
	mulss	%xmm3, %xmm3
	mulss	%xmm4, %xmm4
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	mulss	%xmm5, %xmm5
	addss	%xmm3, %xmm2
	movss	20(%rdx), %xmm3
	subss	%xmm8, %xmm3
	addss	%xmm0, %xmm1
	movss	8(%rdx), %xmm0
	mulss	%xmm3, %xmm3
	subss	%xmm8, %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm2, %xmm3
	movss	24(%rdx), %xmm2
	subss	%xmm6, %xmm2
	addss	%xmm1, %xmm0
	mulss	%xmm2, %xmm2
	comiss	%xmm0, %xmm9
	addss	%xmm4, %xmm2
	movss	32(%rdx), %xmm4
	subss	%xmm8, %xmm4
	mulss	%xmm4, %xmm4
	addss	%xmm2, %xmm4
	movss	36(%rdx), %xmm2
	subss	%xmm6, %xmm2
	mulss	%xmm2, %xmm2
	addss	%xmm5, %xmm2
	movss	44(%rdx), %xmm5
	subss	%xmm8, %xmm5
	mulss	%xmm5, %xmm5
	addss	%xmm2, %xmm5
	jnb	.L85
.L16:
	comiss	%xmm3, %xmm9
	jb	.L24
	cmpq	%rcx, %r9
	jne	.L19
	cmpb	$0, 8(%rsp)
	je	.L86
.L19:
	leaq	(%r11,%rax), %r14
	cmpq	%r14, %r10
	jb	.L27
	movq	%r9, (%rbx,%r14,8)
	movq	%rcx, (%rsi,%r14,8)
.L27:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L24:
	comiss	%xmm4, %xmm9
	jb	.L28
	cmpq	$0, 344(%rsp)
	jne	.L26
.L20:
	leaq	(%r11,%rax), %rcx
	cmpq	%rcx, %r10
	jb	.L30
	movq	%r9, (%rbx,%rcx,8)
	movq	%r13, (%rsi,%rcx,8)
.L30:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L28:
	comiss	%xmm5, %xmm9
	jb	.L22
	cmpq	$0, 344(%rsp)
	je	.L32
	jmp	.L21
	.p2align 4,,10
	.p2align 3
.L81:
	xorl	%eax, %eax
	comiss	%xmm0, %xmm9
	ja	.L2
.L3:
	cmpq	%r8, %rax
	jge	.L1
	movabsq	$9223372036854775806, %rdx
	addq	%r11, %rax
	addq	%r11, %r8
	.p2align 5
	.p2align 4
	.p2align 3
.L43:
	cmpq	%rax, %rdx
	jb	.L42
	movq	$-1, (%rbx,%rax,8)
	movq	$-1, (%rsi,%rax,8)
.L42:
	addq	$1, %rax
	cmpq	%r8, %rax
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
	leaq	(%r11,%rax), %r14
	cmpq	%r14, %r10
	jb	.L23
	movq	%r9, (%rbx,%r14,8)
	movq	%rbp, (%rsi,%r14,8)
.L23:
	addq	$1, %rax
	cmpq	%rax, %r8
	jne	.L16
	jmp	.L1
	.p2align 4,,10
	.p2align 3
.L86:
	comiss	%xmm4, %xmm9
	jb	.L79
	.p2align 4
	.p2align 3
.L26:
	cmpq	%r13, %r9
	jne	.L20
	jmp	.L79
.L84:
	movq	304(%rsp), %r13
.L15:
	cmpq	%r15, %rcx
	jge	.L35
	cmpq	$0, 344(%rsp)
	leaq	(%rcx,%rcx,2), %rdx
	movabsq	$9223372036854775806, %r12
	sete	%bpl
	leaq	0(%r13,%rdx,4), %rdx
	jmp	.L40
	.p2align 4,,10
	.p2align 3
.L87:
	testb	%bpl, %bpl
	jne	.L56
.L36:
	addq	$1, %rcx
	addq	$12, %rdx
	cmpq	%rcx, %r15
	je	.L35
.L40:
	movss	(%rdx), %xmm0
	movss	4(%rdx), %xmm1
	subss	%xmm6, %xmm0
	subss	%xmm7, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm0, %xmm1
	movss	8(%rdx), %xmm0
	subss	%xmm8, %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm9
	jb	.L36
	cmpq	%rcx, %r9
	je	.L87
.L56:
	leaq	(%r11,%rax), %r10
	cmpq	%r10, %r12
	jb	.L39
	movq	%r9, (%rbx,%r10,8)
	movq	%rcx, (%rsi,%r10,8)
.L39:
	addq	$1, %rax
	cmpq	%rax, %r8
	jne	.L36
	jmp	.L1
.L35:
	movzbl	24(%rsp), %ecx
	movq	$1, 24(%rsp)
	xorl	$1, %ecx
	cmpq	%rax, %r8
	setg	%dl
	xorl	%r12d, %r12d
	testb	%dl, %cl
	je	.L3
	movq	320(%rsp), %r15
	jmp	.L41
.L82:
	movq	%r12, %rbp
	jmp	.L13
.L47:
	movq	%rbp, %rcx
	jmp	.L15
	.cfi_endproc
.LFE1062:
	.ident	"GCC: (MinGW-W64 x86_64-msvcrt-posix-seh, built by Brecht Sanders, r5) 15.2.0"
