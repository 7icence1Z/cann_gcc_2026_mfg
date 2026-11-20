	.file	"asm_old_d2_f32_O1.cpp"
	.text
	.section	.text$_Z15RadiusScanQueryILi2ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb,"x"
	.linkonce discard
	.globl	_Z15RadiusScanQueryILi2ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb
	.def	_Z15RadiusScanQueryILi2ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb;	.scl	2;	.type	32;	.endef
_Z15RadiusScanQueryILi2ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb:
.LFB1108:
	.cfi_startproc
	pushq	%r15
	.cfi_def_cfa_offset 16
	.cfi_offset 15, -16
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
	pushq	%rsi
	.cfi_def_cfa_offset 64
	.cfi_offset 4, -64
	pushq	%rbx
	.cfi_def_cfa_offset 72
	.cfi_offset 3, -72
	subq	$120, %rsp
	.cfi_def_cfa_offset 192
	movaps	%xmm6, 48(%rsp)
	movaps	%xmm7, 64(%rsp)
	movaps	%xmm8, 80(%rsp)
	movaps	%xmm9, 96(%rsp)
	.cfi_offset 23, -144
	.cfi_offset 24, -128
	.cfi_offset 25, -112
	.cfi_offset 26, -96
	movq	%rcx, %r10
	movq	%rdx, %r9
	movq	%r8, %r13
	movq	224(%rsp), %rcx
	movss	232(%rsp), %xmm3
	movss	240(%rsp), %xmm4
	movss	264(%rsp), %xmm2
	movq	272(%rsp), %r8
	movq	304(%rsp), %r11
	movq	312(%rsp), %r14
	movq	320(%rsp), %rbx
	movq	328(%rsp), %rbp
	movl	336(%rsp), %eax
	movq	352(%rsp), %r15
	movl	360(%rsp), %edx
	movzbl	280(%rsp), %esi
	movb	%sil, 15(%rsp)
	movq	%r10, %rsi
	imulq	%r8, %rsi
	movss	256(%rsp), %xmm1
	pxor	%xmm0, %xmm0
	comiss	%xmm0, %xmm1
	jbe	.L106
.L2:
	testq	%r15, %r15
	setg	%dil
	testb	%al, %dil
	je	.L75
	movq	%r9, %rax
	movl	$0, %edi
	movzbl	15(%rsp), %r12d
	xorl	$1, %r12d
	cmpq	%r9, 344(%rsp)
	jle	.L75
	movq	344(%rsp), %r13
	jmp	.L5
.L106:
	comiss	%xmm0, %xmm2
	ja	.L2
	movl	$0, %eax
.L3:
	cmpq	%rax, %r8
	jle	.L1
	addq	%rsi, %rax
	addq	%rsi, %r8
	movq	288(%rsp), %rcx
	movq	296(%rsp), %r9
	jmp	.L67
.L75:
	testq	%r8, %r8
	jle	.L1
	testb	%dl, %dl
	cmove	%r9, %r15
	movq	%r15, 24(%rsp)
	cmovne	344(%rsp), %r13
	movq	%r13, 16(%rsp)
	movl	$0, %r13d
	movl	$0, %eax
	movzbl	15(%rsp), %r15d
	xorl	$1, %r15d
	movq	%r14, 312(%rsp)
	movq	%r13, %r14
.L63:
	testq	%r14, %r14
	movq	24(%rsp), %r13
	cmove	16(%rsp), %r13
	leaq	3(%r9), %rdx
	cmpq	%rdx, %r13
	jle	.L100
	leaq	(%rcx,%r9,8), %rdx
	movq	$-4, %rdi
	subq	%r9, %rdi
	addq	%r13, %rdi
	andq	$-4, %rdi
	leaq	4(%r9,%rdi), %r12
	movq	%r14, 32(%rsp)
	movq	%r13, 40(%rsp)
	movq	%r12, (%rsp)
	movq	%rcx, 224(%rsp)
	movq	312(%rsp), %r13
	jmp	.L53
	.p2align 6
.L9:
	addq	$1, %rax
	cmpq	%rax, %r13
	jle	.L107
.L5:
	movss	(%rcx,%rax,8), %xmm0
	subss	%xmm3, %xmm0
	movss	4(%rcx,%rax,8), %xmm1
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L9
	cmpq	%rax, %r10
	setne	%dl
	orl	%r12d, %edx
	movzbl	%dl, %edx
	addq	%rdx, %rdi
	jmp	.L9
.L107:
	cmpq	%r8, %rdi
	cmovg	%r8, %rdi
	testq	%rdi, %rdi
	jle	.L73
	movl	$0, %edx
	movl	$0, %eax
	movzbl	15(%rsp), %r13d
	xorl	$1, %r13d
	movq	%r8, 272(%rsp)
	jmp	.L17
.L109:
	movq	296(%rsp), %r8
	movq	%rdx, (%r8,%r12,8)
.L16:
	addq	$1, %rax
.L12:
	addq	$1, %rdx
	cmpq	%rdx, %r15
	jle	.L102
	cmpq	%rdi, %rax
	jge	.L108
.L17:
	movss	(%rcx,%rdx,8), %xmm0
	subss	%xmm3, %xmm0
	movss	4(%rcx,%rdx,8), %xmm1
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L12
	testb	%r13b, %r13b
	jne	.L78
	cmpq	%rdx, %r10
	je	.L12
.L78:
	leaq	(%rsi,%rax), %r12
	cmpq	%r11, %r12
	jl	.L15
	cmpq	%r14, %r12
	jge	.L15
	movq	288(%rsp), %r8
	movq	%r10, (%r8,%r12,8)
.L15:
	cmpq	%rbx, %r12
	jl	.L16
	cmpq	%rbp, %r12
	jl	.L109
	jmp	.L16
.L108:
	movq	272(%rsp), %r8
.L11:
	cmpq	%rax, %r8
	jle	.L1
	movl	$0, %r12d
	movq	%r9, 16(%rsp)
	movzbl	15(%rsp), %r13d
	xorl	$1, %r13d
	movq	%r15, 352(%rsp)
	movq	296(%rsp), %r15
	jmp	.L28
.L73:
	movl	$0, %eax
	jmp	.L11
.L102:
	movq	272(%rsp), %r8
	jmp	.L11
.L74:
	movq	16(%rsp), %rdi
	movl	$0, %edx
	jmp	.L19
.L25:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L21:
	addq	$1, %rdx
	cmpq	%rdx, %rdi
	je	.L110
.L27:
	movss	(%rcx,%rdx,8), %xmm0
	subss	%xmm3, %xmm0
	movss	4(%rcx,%rdx,8), %xmm1
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L21
	testb	%r13b, %r13b
	jne	.L80
	cmpq	%rdx, %r10
	je	.L21
.L80:
	leaq	(%rsi,%rax), %r9
	cmpq	%r11, %r9
	jl	.L24
	cmpq	%r14, %r9
	jge	.L24
	movq	288(%rsp), %r12
	movq	%r10, (%r12,%r9,8)
.L24:
	cmpq	%rbx, %r9
	jl	.L25
	cmpq	%rbp, %r9
	jge	.L25
	movq	%rdx, (%r15,%r9,8)
	jmp	.L25
.L110:
	movq	(%rsp), %r12
.L20:
	addq	$1, %r12
	cmpq	$1, %r12
	jg	.L3
	cmpq	%r8, %rax
	jge	.L3
.L28:
	testq	%r12, %r12
	jne	.L74
	movq	344(%rsp), %rdx
	movq	352(%rsp), %rdi
.L19:
	cmpq	%rdx, %rdi
	jle	.L20
	movq	%r12, (%rsp)
	jmp	.L27
.L82:
	leaq	(%rsi,%rax), %rdi
	cmpq	%r11, %rdi
	jl	.L36
	cmpq	%r13, %rdi
	jge	.L36
	movq	288(%rsp), %r12
	movq	%r10, (%r12,%rdi,8)
.L36:
	cmpq	%rbx, %rdi
	jl	.L37
	cmpq	%rbp, %rdi
	jge	.L37
	movq	296(%rsp), %r12
	movq	%r9, (%r12,%rdi,8)
.L37:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L32:
	comiss	%xmm1, %xmm2
	jb	.L38
	cmpq	%r10, %r14
	jne	.L70
	testb	%r15b, %r15b
	je	.L38
.L70:
	leaq	(%rax,%rsi), %rdi
	cmpq	%r11, %rdi
	jl	.L41
	cmpq	%r13, %rdi
	jge	.L41
	movq	288(%rsp), %r12
	movq	%r10, (%r12,%rdi,8)
.L41:
	cmpq	%rbx, %rdi
	jl	.L42
	cmpq	%rbp, %rdi
	jge	.L42
	movq	296(%rsp), %r12
	movq	%r14, (%r12,%rdi,8)
.L42:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L38:
	subss	%xmm3, %xmm5
	movaps	%xmm5, %xmm0
	movaps	%xmm8, %xmm1
	subss	%xmm4, %xmm1
	mulss	%xmm5, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L43
	leaq	2(%rcx), %r14
	cmpq	%r10, %r14
	jne	.L85
	testb	%r15b, %r15b
	je	.L43
.L85:
	leaq	(%rax,%rsi), %rdi
	cmpq	%r11, %rdi
	jl	.L46
	cmpq	%r13, %rdi
	jge	.L46
	movq	288(%rsp), %r12
	movq	%r10, (%r12,%rdi,8)
.L46:
	cmpq	%rbx, %rdi
	jl	.L47
	cmpq	%rbp, %rdi
	jge	.L47
	movq	296(%rsp), %r12
	movq	%r14, (%r12,%rdi,8)
.L47:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L43:
	subss	%xmm3, %xmm6
	subss	%xmm4, %xmm9
	mulss	%xmm6, %xmm6
	mulss	%xmm9, %xmm9
	addss	%xmm9, %xmm6
	comiss	%xmm6, %xmm2
	jb	.L48
	addq	$3, %rcx
	cmpq	%rcx, %r10
	jne	.L87
	testb	%r15b, %r15b
	je	.L48
.L87:
	leaq	(%rax,%rsi), %rdi
	cmpq	%r11, %rdi
	jl	.L51
	cmpq	%r13, %rdi
	jge	.L51
	movq	288(%rsp), %r14
	movq	%r10, (%r14,%rdi,8)
.L51:
	cmpq	%rbx, %rdi
	jl	.L52
	cmpq	%rbp, %rdi
	jge	.L52
	movq	296(%rsp), %r14
	movq	%rcx, (%r14,%rdi,8)
.L52:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L48:
	addq	$4, %r9
	addq	$32, %rdx
	movq	(%rsp), %rdi
	cmpq	%rdi, %r9
	je	.L111
.L53:
	movq	%r9, %rcx
	movss	(%rdx), %xmm0
	subss	%xmm3, %xmm0
	movss	4(%rdx), %xmm7
	subss	%xmm4, %xmm7
	leaq	1(%r9), %r14
	movss	8(%rdx), %xmm1
	subss	%xmm3, %xmm1
	movss	12(%rdx), %xmm5
	subss	%xmm4, %xmm5
	mulss	%xmm1, %xmm1
	mulss	%xmm5, %xmm5
	addss	%xmm5, %xmm1
	movss	16(%rdx), %xmm5
	movss	20(%rdx), %xmm8
	movss	24(%rdx), %xmm6
	movss	28(%rdx), %xmm9
	mulss	%xmm0, %xmm0
	mulss	%xmm7, %xmm7
	addss	%xmm7, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L32
	testb	%r15b, %r15b
	jne	.L82
	cmpq	%r9, %r10
	jne	.L82
	comiss	%xmm1, %xmm2
	jb	.L38
	jmp	.L70
.L111:
	movq	32(%rsp), %r14
	movq	40(%rsp), %r13
	movq	%rdi, %r12
	movq	224(%rsp), %rcx
.L54:
	cmpq	%r12, %r13
	jle	.L56
	movzbl	15(%rsp), %r9d
	xorl	$1, %r9d
	movq	%r14, (%rsp)
	movq	312(%rsp), %rdi
	jmp	.L62
.L100:
	movq	%r9, %r12
	jmp	.L54
.L61:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L57:
	addq	$1, %r12
	cmpq	%r13, %r12
	je	.L112
.L62:
	movss	(%rcx,%r12,8), %xmm0
	subss	%xmm3, %xmm0
	movss	4(%rcx,%r12,8), %xmm1
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L57
	testb	%r9b, %r9b
	jne	.L89
	cmpq	%r12, %r10
	je	.L57
.L89:
	leaq	(%rsi,%rax), %rdx
	cmpq	%r11, %rdx
	jl	.L60
	cmpq	%rdi, %rdx
	jge	.L60
	movq	288(%rsp), %r14
	movq	%r10, (%r14,%rdx,8)
.L60:
	cmpq	%rbx, %rdx
	jl	.L61
	cmpq	%rbp, %rdx
	jge	.L61
	movq	296(%rsp), %r14
	movq	%r12, (%r14,%rdx,8)
	jmp	.L61
.L112:
	movq	(%rsp), %r14
.L56:
	addq	$1, %r14
	movl	$0, %r9d
	cmpq	$1, %r14
	jg	.L104
	cmpq	%r8, %rax
	jl	.L63
	movq	312(%rsp), %r14
	jmp	.L3
.L113:
	movq	$-1, (%r9,%rax,8)
.L66:
	addq	$1, %rax
	cmpq	%r8, %rax
	je	.L1
.L67:
	movq	%rax, %rdx
	cmpq	%r11, %rax
	jl	.L65
	cmpq	%r14, %rax
	jge	.L65
	movq	$-1, (%rcx,%rax,8)
.L65:
	cmpq	%rbx, %rdx
	jl	.L66
	cmpq	%rbp, %rdx
	jl	.L113
	jmp	.L66
.L104:
	movq	312(%rsp), %r14
	jmp	.L3
.L1:
	movaps	48(%rsp), %xmm6
	movaps	64(%rsp), %xmm7
	movaps	80(%rsp), %xmm8
	movaps	96(%rsp), %xmm9
	addq	$120, %rsp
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
	.cfi_endproc
.LFE1108:
	.text
	.globl	probe_old_d2_f32_O1
	.def	probe_old_d2_f32_O1;	.scl	2;	.type	32;	.endef
probe_old_d2_f32_O1:
.LFB1062:
	.cfi_startproc
	subq	$184, %rsp
	.cfi_def_cfa_offset 192
	movq	%rcx, %r10
	movq	%r9, %rcx
	movl	$0, 168(%rsp)
	movq	$0, 160(%rsp)
	movq	$0, 152(%rsp)
	movl	$0, 144(%rsp)
	movabsq	$9223372036854775807, %rax
	movq	%rax, 136(%rsp)
	movq	$0, 128(%rsp)
	movq	%rax, 120(%rsp)
	movq	$0, 112(%rsp)
	movq	%rdx, 104(%rsp)
	movq	%r10, 96(%rsp)
	cmpq	$0, 248(%rsp)
	setne	%al
	movzbl	%al, %eax
	movl	%eax, 88(%rsp)
	movq	240(%rsp), %rax
	movq	%rax, 80(%rsp)
	movss	288(%rsp), %xmm0
	movss	%xmm0, 72(%rsp)
	movss	280(%rsp), %xmm0
	movss	%xmm0, 64(%rsp)
	movss	272(%rsp), %xmm0
	movss	%xmm0, 56(%rsp)
	movss	264(%rsp), %xmm0
	movss	%xmm0, 48(%rsp)
	movss	256(%rsp), %xmm0
	movss	%xmm0, 40(%rsp)
	movq	%r8, 32(%rsp)
	movl	$0, %r9d
	movq	232(%rsp), %r8
	movq	224(%rsp), %rdx
	call	_Z15RadiusScanQueryILi2ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb
	addq	$184, %rsp
	.cfi_def_cfa_offset 8
	ret
	.cfi_endproc
.LFE1062:
	.ident	"GCC: (MinGW-W64 x86_64-msvcrt-posix-seh, built by Brecht Sanders, r5) 15.2.0"
