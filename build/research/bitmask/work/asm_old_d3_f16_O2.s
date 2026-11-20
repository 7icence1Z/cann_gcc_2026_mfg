	.file	"asm_old_d3_f16_O2.cpp"
	.text
	.section	.text$_Z11RadiusDist2ILi3ELb1EEfPhxfff,"x"
	.linkonce discard
	.p2align 4
	.globl	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	.def	_Z11RadiusDist2ILi3ELb1EEfPhxfff;	.scl	2;	.type	32;	.endef
_Z11RadiusDist2ILi3ELb1EEfPhxfff:
.LFB1147:
	.cfi_startproc
	leaq	(%rdx,%rdx,2), %rax
	leaq	(%rcx,%rax,2), %rdx
	movzwl	(%rdx), %r8d
	movl	%r8d, %r9d
	movl	%r8d, %ecx
	movl	%r8d, %eax
	sall	$16, %r9d
	shrw	$10, %cx
	andl	$1023, %eax
	andl	$-2147483648, %r9d
	andw	$31, %cx
	jne	.L2
	movd	%r9d, %xmm0
	testw	$1023, %r8w
	je	.L4
	xorl	%ecx, %ecx
	.p2align 4
	.p2align 4
	.p2align 3
.L3:
	movl	%eax, %r8d
	addl	%eax, %eax
	addl	$1, %ecx
	testb	$4, %ah
	je	.L3
	movl	$113, %eax
	sall	$14, %r8d
	subl	%ecx, %eax
	andl	$8380416, %r8d
	sall	$23, %eax
	orl	%r9d, %eax
	orl	%r8d, %eax
	movd	%eax, %xmm0
.L4:
	movzwl	2(%rdx), %r8d
	subss	%xmm2, %xmm0
	movl	%r8d, %r9d
	movl	%r8d, %ecx
	movl	%r8d, %eax
	sall	$16, %r9d
	shrw	$10, %cx
	andl	$1023, %eax
	andl	$-2147483648, %r9d
	andw	$31, %cx
	jne	.L6
	movd	%r9d, %xmm1
	testw	$1023, %r8w
	je	.L8
	xorl	%ecx, %ecx
	.p2align 4
	.p2align 4
	.p2align 3
.L7:
	movl	%eax, %r8d
	addl	%eax, %eax
	addl	$1, %ecx
	testb	$4, %ah
	je	.L7
	movl	$113, %eax
	sall	$14, %r8d
	subl	%ecx, %eax
	andl	$8380416, %r8d
	sall	$23, %eax
	orl	%r9d, %eax
	orl	%r8d, %eax
	movd	%eax, %xmm1
.L8:
	subss	%xmm3, %xmm1
	mulss	%xmm0, %xmm0
	movzwl	4(%rdx), %ecx
	movl	%ecx, %r8d
	movl	%ecx, %edx
	movl	%ecx, %eax
	mulss	%xmm1, %xmm1
	sall	$16, %r8d
	andl	$1023, %eax
	shrw	$10, %dx
	andl	$-2147483648, %r8d
	addss	%xmm0, %xmm1
	andw	$31, %dx
	jne	.L10
	movd	%r8d, %xmm0
	testw	$1023, %cx
	je	.L12
	xorl	%edx, %edx
	.p2align 4
	.p2align 4
	.p2align 3
.L11:
	movl	%eax, %ecx
	addl	%eax, %eax
	addl	$1, %edx
	testb	$4, %ah
	je	.L11
	movl	$113, %eax
	sall	$14, %ecx
	subl	%edx, %eax
	andl	$8380416, %ecx
	sall	$23, %eax
	orl	%r8d, %eax
	orl	%ecx, %eax
	movd	%eax, %xmm0
.L12:
	subss	40(%rsp), %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	ret
	.p2align 4,,10
	.p2align 3
.L10:
	sall	$13, %eax
	leal	112(%rdx), %ecx
	orl	%r8d, %eax
	sall	$23, %ecx
	orl	%eax, %ecx
	orl	$2139095040, %eax
	cmpw	$31, %dx
	cmove	%eax, %ecx
	movd	%ecx, %xmm0
	subss	40(%rsp), %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	ret
	.p2align 4,,10
	.p2align 3
.L6:
	sall	$13, %eax
	leal	112(%rcx), %r8d
	orl	%r9d, %eax
	sall	$23, %r8d
	orl	%eax, %r8d
	orl	$2139095040, %eax
	cmpw	$31, %cx
	cmove	%eax, %r8d
	movd	%r8d, %xmm1
	jmp	.L8
	.p2align 4,,10
	.p2align 3
.L2:
	sall	$13, %eax
	leal	112(%rcx), %r8d
	orl	%r9d, %eax
	sall	$23, %r8d
	orl	%eax, %r8d
	orl	$2139095040, %eax
	cmpw	$31, %cx
	cmove	%eax, %r8d
	movd	%r8d, %xmm0
	jmp	.L4
	.cfi_endproc
.LFE1147:
	.text
	.p2align 4
	.globl	probe_old_d3_f16_O2
	.def	probe_old_d3_f16_O2;	.scl	2;	.type	32;	.endef
probe_old_d3_f16_O2:
.LFB1062:
	.cfi_startproc
	pushq	%r15
	.cfi_def_cfa_offset 16
	.cfi_offset 15, -16
	pxor	%xmm0, %xmm0
	pushq	%r14
	.cfi_def_cfa_offset 24
	.cfi_offset 14, -24
	movq	%r9, %r14
	pushq	%r13
	.cfi_def_cfa_offset 32
	.cfi_offset 13, -32
	pushq	%r12
	.cfi_def_cfa_offset 40
	.cfi_offset 12, -40
	movq	%r8, %r12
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
	subq	$168, %rsp
	.cfi_def_cfa_offset 240
	movq	288(%rsp), %r15
	movaps	%xmm6, 80(%rsp)
	movss	328(%rsp), %xmm1
	movaps	%xmm7, 96(%rsp)
	movq	280(%rsp), %rbp
	.cfi_offset 23, -160
	.cfi_offset 24, -144
	movss	304(%rsp), %xmm6
	imulq	%r9, %r15
	comiss	%xmm0, %xmm1
	movaps	%xmm8, 112(%rsp)
	movss	312(%rsp), %xmm7
	movaps	%xmm10, 144(%rsp)
	.cfi_offset 25, -128
	.cfi_offset 27, -96
	movss	320(%rsp), %xmm8
	movss	336(%rsp), %xmm10
	movaps	%xmm9, 128(%rsp)
	.cfi_offset 26, -112
	jbe	.L124
.L28:
	cmpq	$0, 288(%rsp)
	jle	.L24
	movq	$0, 72(%rsp)
	movq	%rbp, %r13
	cmpq	$0, 296(%rsp)
	movq	%rcx, 240(%rsp)
	movq	272(%rsp), %rdi
	movq	%rdx, 248(%rsp)
	sete	71(%rsp)
	xorl	%ebx, %ebx
.L30:
	leaq	3(%rdi), %rcx
	movq	%rdi, %rsi
	cmpq	%rcx, %r13
	jle	.L77
	leaq	(%rdi,%rdi,2), %rax
	movq	%r13, 280(%rsp)
	leaq	12(%r12,%rax,2), %rbp
	movq	$-4, %rax
	subq	%rdi, %rax
	addq	%r13, %rax
	andq	$-4, %rax
	leaq	4(%rdi,%rax), %rsi
	movq	%rsi, 56(%rsp)
	movq	%rbx, %rsi
	movq	%rdi, %rbx
	movq	%rcx, %rdi
	.p2align 4
	.p2align 3
.L76:
	movaps	%xmm7, %xmm3
	movaps	%xmm6, %xmm2
	movq	%rbx, %rdx
	movq	%r12, %rcx
	movss	%xmm8, 32(%rsp)
	leaq	1(%rbx), %r13
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movaps	%xmm7, %xmm3
	movq	%r12, %rcx
	movaps	%xmm6, %xmm2
	movss	%xmm8, 32(%rsp)
	movq	%r13, %rdx
	movaps	%xmm0, %xmm9
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movzwl	0(%rbp), %r11d
	leaq	2(%rbx), %rcx
	movaps	%xmm0, %xmm3
	movl	%r11d, %r9d
	movl	%r11d, %r10d
	movl	%r11d, %eax
	sall	$16, %r9d
	shrw	$10, %r10w
	andl	$1023, %eax
	andl	$-2147483648, %r9d
	andw	$31, %r10w
	jne	.L31
	movd	%r9d, %xmm0
	testw	$1023, %r11w
	je	.L33
	xorl	%r10d, %r10d
	.p2align 4
	.p2align 4
	.p2align 3
.L32:
	movl	%eax, %r11d
	addl	%eax, %eax
	addl	$1, %r10d
	testb	$4, %ah
	je	.L32
	movl	$113, %eax
	sall	$14, %r11d
	subl	%r10d, %eax
	andl	$8380416, %r11d
	sall	$23, %eax
	orl	%eax, %r9d
	orl	%r11d, %r9d
	movd	%r9d, %xmm0
.L33:
	movzwl	2(%rbp), %r11d
	subss	%xmm6, %xmm0
	movl	%r11d, %r9d
	movl	%r11d, %r10d
	movl	%r11d, %eax
	sall	$16, %r9d
	shrw	$10, %r10w
	andl	$1023, %eax
	andl	$-2147483648, %r9d
	andw	$31, %r10w
	jne	.L35
	movd	%r9d, %xmm1
	testw	$1023, %r11w
	je	.L37
	xorl	%r10d, %r10d
	.p2align 4
	.p2align 4
	.p2align 3
.L36:
	movl	%eax, %r11d
	addl	%eax, %eax
	addl	$1, %r10d
	testb	$4, %ah
	je	.L36
	movl	$113, %eax
	sall	$14, %r11d
	subl	%r10d, %eax
	andl	$8380416, %r11d
	sall	$23, %eax
	orl	%eax, %r9d
	orl	%r11d, %r9d
	movd	%r9d, %xmm1
.L37:
	subss	%xmm7, %xmm1
	mulss	%xmm0, %xmm0
	movzwl	4(%rbp), %r11d
	movl	%r11d, %r9d
	movl	%r11d, %r10d
	movl	%r11d, %eax
	mulss	%xmm1, %xmm1
	sall	$16, %r9d
	andl	$1023, %eax
	shrw	$10, %r10w
	andl	$-2147483648, %r9d
	addss	%xmm1, %xmm0
	andw	$31, %r10w
	jne	.L39
	movd	%r9d, %xmm1
	testw	$1023, %r11w
	je	.L41
	xorl	%r10d, %r10d
	.p2align 4
	.p2align 4
	.p2align 3
.L40:
	movl	%eax, %r11d
	addl	%eax, %eax
	addl	$1, %r10d
	testb	$4, %ah
	je	.L40
	movl	$113, %eax
	sall	$14, %r11d
	subl	%r10d, %eax
	andl	$8380416, %r11d
	sall	$23, %eax
	orl	%eax, %r9d
	orl	%r11d, %r9d
	movd	%r9d, %xmm1
.L41:
	subss	%xmm8, %xmm1
	movzwl	6(%rbp), %r11d
	movl	%r11d, %r9d
	movl	%r11d, %r10d
	movl	%r11d, %eax
	mulss	%xmm1, %xmm1
	sall	$16, %r9d
	andl	$1023, %eax
	shrw	$10, %r10w
	andl	$-2147483648, %r9d
	addss	%xmm0, %xmm1
	andw	$31, %r10w
	jne	.L43
	movd	%r9d, %xmm0
	testw	$1023, %r11w
	je	.L45
	xorl	%r10d, %r10d
	.p2align 4
	.p2align 4
	.p2align 3
.L44:
	movl	%eax, %r11d
	addl	%eax, %eax
	addl	$1, %r10d
	testb	$4, %ah
	je	.L44
	movl	$113, %eax
	sall	$14, %r11d
	subl	%r10d, %eax
	andl	$8380416, %r11d
	sall	$23, %eax
	orl	%eax, %r9d
	orl	%r11d, %r9d
	movd	%r9d, %xmm0
.L45:
	movzwl	8(%rbp), %r11d
	subss	%xmm6, %xmm0
	movl	%r11d, %r9d
	movl	%r11d, %r10d
	movl	%r11d, %eax
	sall	$16, %r9d
	shrw	$10, %r10w
	andl	$1023, %eax
	andl	$-2147483648, %r9d
	andw	$31, %r10w
	jne	.L47
	movd	%r9d, %xmm2
	testw	$1023, %r11w
	je	.L49
	xorl	%r10d, %r10d
	.p2align 4
	.p2align 4
	.p2align 3
.L48:
	movl	%eax, %r11d
	addl	%eax, %eax
	addl	$1, %r10d
	testb	$4, %ah
	je	.L48
	movl	$113, %eax
	sall	$14, %r11d
	subl	%r10d, %eax
	andl	$8380416, %r11d
	sall	$23, %eax
	orl	%eax, %r9d
	orl	%r11d, %r9d
	movd	%r9d, %xmm2
.L49:
	subss	%xmm7, %xmm2
	mulss	%xmm0, %xmm0
	movzwl	10(%rbp), %r11d
	movl	%r11d, %r9d
	movl	%r11d, %r10d
	movl	%r11d, %eax
	mulss	%xmm2, %xmm2
	sall	$16, %r9d
	andl	$1023, %eax
	shrw	$10, %r10w
	andl	$-2147483648, %r9d
	addss	%xmm2, %xmm0
	andw	$31, %r10w
	jne	.L51
	movd	%r9d, %xmm2
	testw	$1023, %r11w
	je	.L53
	xorl	%r10d, %r10d
	.p2align 4
	.p2align 4
	.p2align 3
.L52:
	movl	%eax, %r11d
	addl	%eax, %eax
	addl	$1, %r10d
	testb	$4, %ah
	je	.L52
	movl	$113, %eax
	sall	$14, %r11d
	subl	%r10d, %eax
	andl	$8380416, %r11d
	sall	$23, %eax
	orl	%eax, %r9d
	orl	%r11d, %r9d
	movd	%r9d, %xmm2
.L53:
	subss	%xmm8, %xmm2
	comiss	%xmm9, %xmm10
	mulss	%xmm2, %xmm2
	addss	%xmm0, %xmm2
	jb	.L55
	cmpq	%rbx, %r14
	jne	.L57
	cmpb	$0, 71(%rsp)
	jne	.L57
	comiss	%xmm3, %xmm10
	jnb	.L58
	comiss	%xmm1, %xmm10
	jnb	.L59
.L127:
	comiss	%xmm2, %xmm10
	jb	.L61
.L60:
	cmpq	%rdi, %r14
	je	.L61
.L74:
	movabsq	$9223372036854775806, %rdx
	leaq	(%r15,%rsi), %rax
	cmpq	%rax, %rdx
	jb	.L75
	movq	240(%rsp), %rdx
	movq	%r14, (%rdx,%rax,8)
	movq	248(%rsp), %rdx
	movq	%rdi, (%rdx,%rax,8)
.L75:
	addq	$1, %rsi
	cmpq	%rsi, 288(%rsp)
	je	.L24
.L61:
	addq	$4, %rbx
	addq	$24, %rbp
	cmpq	56(%rsp), %rbx
	je	.L125
	leaq	3(%rbx), %rdi
	jmp	.L76
	.p2align 4,,10
	.p2align 3
.L57:
	movabsq	$9223372036854775806, %rdx
	leaq	(%r15,%rsi), %rax
	cmpq	%rax, %rdx
	jb	.L62
	movq	240(%rsp), %rdx
	movq	%r14, (%rdx,%rax,8)
	movq	248(%rsp), %rdx
	movq	%rbx, (%rdx,%rax,8)
.L62:
	addq	$1, %rsi
	cmpq	%rsi, 288(%rsp)
	je	.L24
.L55:
	comiss	%xmm3, %xmm10
	jb	.L66
	cmpq	%r13, %r14
	jne	.L58
	cmpb	$0, 71(%rsp)
	je	.L128
.L58:
	movabsq	$9223372036854775806, %rdx
	leaq	(%r15,%rsi), %rax
	cmpq	%rax, %rdx
	jb	.L69
	movq	240(%rsp), %rdx
	movq	%r14, (%rdx,%rax,8)
	movq	248(%rsp), %rdx
	movq	%r13, (%rdx,%rax,8)
.L69:
	addq	$1, %rsi
	cmpq	%rsi, 288(%rsp)
	je	.L24
.L66:
	comiss	%xmm1, %xmm10
	jb	.L70
	cmpq	$0, 296(%rsp)
	jne	.L68
.L59:
	movabsq	$9223372036854775806, %rdx
	leaq	(%r15,%rsi), %rax
	cmpq	%rax, %rdx
	jb	.L72
	movq	240(%rsp), %rdx
	movq	%r14, (%rdx,%rax,8)
	movq	248(%rsp), %rdx
	movq	%rcx, (%rdx,%rax,8)
.L72:
	addq	$1, %rsi
	cmpq	%rsi, 288(%rsp)
	je	.L24
.L70:
	comiss	%xmm2, %xmm10
	jb	.L61
	cmpq	$0, 296(%rsp)
	je	.L74
	jmp	.L60
	.p2align 4,,10
	.p2align 3
.L51:
	sall	$13, %eax
	orl	%eax, %r9d
	leal	112(%r10), %eax
	sall	$23, %eax
	orl	%r9d, %eax
	orl	$2139095040, %r9d
	cmpw	$31, %r10w
	cmove	%r9d, %eax
	movd	%eax, %xmm2
	jmp	.L53
	.p2align 4,,10
	.p2align 3
.L47:
	sall	$13, %eax
	orl	%eax, %r9d
	leal	112(%r10), %eax
	sall	$23, %eax
	orl	%r9d, %eax
	orl	$2139095040, %r9d
	cmpw	$31, %r10w
	cmove	%r9d, %eax
	movd	%eax, %xmm2
	jmp	.L49
	.p2align 4,,10
	.p2align 3
.L43:
	sall	$13, %eax
	orl	%eax, %r9d
	leal	112(%r10), %eax
	sall	$23, %eax
	orl	%r9d, %eax
	orl	$2139095040, %r9d
	cmpw	$31, %r10w
	cmove	%r9d, %eax
	movd	%eax, %xmm0
	jmp	.L45
	.p2align 4,,10
	.p2align 3
.L39:
	sall	$13, %eax
	orl	%eax, %r9d
	leal	112(%r10), %eax
	sall	$23, %eax
	orl	%r9d, %eax
	orl	$2139095040, %r9d
	cmpw	$31, %r10w
	cmove	%r9d, %eax
	movd	%eax, %xmm1
	jmp	.L41
	.p2align 4,,10
	.p2align 3
.L35:
	sall	$13, %eax
	orl	%eax, %r9d
	leal	112(%r10), %eax
	sall	$23, %eax
	orl	%r9d, %eax
	orl	$2139095040, %r9d
	cmpw	$31, %r10w
	cmove	%r9d, %eax
	movd	%eax, %xmm1
	jmp	.L37
	.p2align 4,,10
	.p2align 3
.L31:
	sall	$13, %eax
	orl	%eax, %r9d
	leal	112(%r10), %eax
	sall	$23, %eax
	orl	%r9d, %eax
	orl	$2139095040, %r9d
	cmpw	$31, %r10w
	cmove	%r9d, %eax
	movd	%eax, %xmm0
	jmp	.L33
.L124:
	xorl	%ebx, %ebx
	comiss	%xmm0, %xmm10
	ja	.L28
.L29:
	cmpq	%rbx, 288(%rsp)
	jle	.L24
	movabsq	$9223372036854775806, %rax
	addq	%r15, %rbx
	addq	288(%rsp), %r15
	.p2align 5
	.p2align 4
	.p2align 3
.L86:
	cmpq	%rbx, %rax
	jb	.L85
	movq	$-1, (%rcx,%rbx,8)
	movq	$-1, (%rdx,%rbx,8)
.L85:
	addq	$1, %rbx
	cmpq	%rbx, %r15
	jne	.L86
.L24:
	movaps	80(%rsp), %xmm6
	movaps	96(%rsp), %xmm7
	movaps	128(%rsp), %xmm9
	movaps	112(%rsp), %xmm8
	movaps	144(%rsp), %xmm10
	addq	$168, %rsp
	.cfi_remember_state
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
.L128:
	.cfi_restore_state
	comiss	%xmm1, %xmm10
	jb	.L127
	.p2align 4
	.p2align 3
.L68:
	cmpq	%rcx, %r14
	jne	.L59
	jmp	.L127
	.p2align 4,,10
	.p2align 3
.L125:
	movq	%rsi, %rbx
	movq	280(%rsp), %r13
	movq	56(%rsp), %rsi
.L77:
	cmpq	%r13, %rsi
	jge	.L79
	movabsq	$9223372036854775806, %rdi
	movq	%rsi, %rbp
	movzbl	71(%rsp), %esi
	jmp	.L84
	.p2align 4,,10
	.p2align 3
.L80:
	addq	$1, %rbp
	cmpq	%rbp, %r13
	je	.L79
.L84:
	movss	%xmm8, 32(%rsp)
	movaps	%xmm7, %xmm3
	movaps	%xmm6, %xmm2
	movq	%rbp, %rdx
	movq	%r12, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	comiss	%xmm0, %xmm10
	jb	.L80
	cmpq	%rbp, %r14
	jne	.L99
	testb	%sil, %sil
	je	.L80
.L99:
	leaq	(%r15,%rbx), %rdx
	cmpq	%rdx, %rdi
	jb	.L83
	movq	240(%rsp), %rax
	movq	%r14, (%rax,%rdx,8)
	movq	248(%rsp), %rax
	movq	%rbp, (%rax,%rdx,8)
.L83:
	addq	$1, %rbx
	cmpq	%rbx, 288(%rsp)
	je	.L24
	addq	$1, %rbp
	cmpq	%rbp, %r13
	jne	.L84
.L79:
	movzbl	72(%rsp), %edx
	movq	$1, 72(%rsp)
	xorl	$1, %edx
	cmpq	%rbx, 288(%rsp)
	setg	%al
	xorl	%edi, %edi
	testb	%al, %dl
	je	.L129
	movq	272(%rsp), %r13
	jmp	.L30
.L129:
	movq	240(%rsp), %rcx
	movq	248(%rsp), %rdx
	jmp	.L29
	.cfi_endproc
.LFE1062:
	.ident	"GCC: (MinGW-W64 x86_64-msvcrt-posix-seh, built by Brecht Sanders, r5) 15.2.0"
