	.file	"asm_old_d3_f32_O1.cpp"
	.text
	.section	.text$_Z15RadiusScanQueryILi3ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb,"x"
	.linkonce discard
	.globl	_Z15RadiusScanQueryILi3ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb
	.def	_Z15RadiusScanQueryILi3ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb;	.scl	2;	.type	32;	.endef
_Z15RadiusScanQueryILi3ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb:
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
	subq	$168, %rsp
	.cfi_def_cfa_offset 240
	movaps	%xmm6, 48(%rsp)
	movaps	%xmm7, 64(%rsp)
	movaps	%xmm8, 80(%rsp)
	movaps	%xmm9, 96(%rsp)
	movaps	%xmm10, 112(%rsp)
	movaps	%xmm11, 128(%rsp)
	movaps	%xmm12, 144(%rsp)
	.cfi_offset 23, -192
	.cfi_offset 24, -176
	.cfi_offset 25, -160
	.cfi_offset 26, -144
	.cfi_offset 27, -128
	.cfi_offset 28, -112
	.cfi_offset 29, -96
	movq	%rcx, %r9
	movq	%rdx, %rcx
	movq	%r8, %r12
	movss	280(%rsp), %xmm3
	movss	288(%rsp), %xmm4
	movss	296(%rsp), %xmm5
	movss	312(%rsp), %xmm2
	movq	320(%rsp), %r8
	movq	352(%rsp), %r10
	movq	360(%rsp), %rdi
	movq	368(%rsp), %r11
	movq	376(%rsp), %rbp
	movl	384(%rsp), %eax
	movq	400(%rsp), %r15
	movl	408(%rsp), %ebx
	movzbl	328(%rsp), %esi
	movb	%sil, 15(%rsp)
	movq	%r9, %rsi
	imulq	%r8, %rsi
	movss	304(%rsp), %xmm1
	pxor	%xmm0, %xmm0
	comiss	%xmm0, %xmm1
	jbe	.L104
.L2:
	testq	%r15, %r15
	setg	%dl
	testb	%al, %dl
	je	.L75
	cmpq	%rcx, 392(%rsp)
	jle	.L75
	leaq	(%rcx,%rcx,2), %rax
	movq	272(%rsp), %rbx
	leaq	(%rbx,%rax,4), %rax
	movq	%rcx, %rdx
	movl	$0, %r12d
	movzbl	15(%rsp), %r13d
	xorl	$1, %r13d
	movq	392(%rsp), %r14
	jmp	.L11
.L104:
	comiss	%xmm0, %xmm2
	ja	.L2
	movl	$0, %eax
.L3:
	cmpq	%rax, %r8
	jle	.L1
	addq	%rsi, %rax
	addq	%rsi, %r8
	movq	336(%rsp), %rcx
	movq	344(%rsp), %r9
	jmp	.L68
.L75:
	testq	%r8, %r8
	jle	.L1
	testb	%bl, %bl
	cmove	%rcx, %r15
	movq	%r15, 24(%rsp)
	cmovne	392(%rsp), %r12
	movq	%r12, 16(%rsp)
	movl	$0, %r14d
	movl	$0, %eax
	movzbl	15(%rsp), %r15d
	xorl	$1, %r15d
.L64:
	testq	%r14, %r14
	movq	24(%rsp), %r12
	cmove	16(%rsp), %r12
	leaq	3(%rcx), %rdx
	cmpq	%rdx, %r12
	jle	.L99
	leaq	(%rcx,%rcx,2), %rdx
	movq	272(%rsp), %rbx
	leaq	(%rbx,%rdx,4), %rdx
	movq	$-4, %rbx
	subq	%rcx, %rbx
	addq	%r12, %rbx
	andq	$-4, %rbx
	leaq	4(%rcx,%rbx), %r13
	movq	%r14, 32(%rsp)
	movq	%r12, 40(%rsp)
	movq	%r13, (%rsp)
	jmp	.L54
	.p2align 6
.L9:
	addq	$1, %rdx
	addq	$12, %rax
	cmpq	%rdx, %r14
	jle	.L105
.L11:
	movss	(%rax), %xmm0
	subss	%xmm3, %xmm0
	movss	4(%rax), %xmm1
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm0, %xmm1
	movss	8(%rax), %xmm0
	subss	%xmm5, %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L9
	cmpq	%rdx, %r9
	setne	%bl
	orl	%r13d, %ebx
	movzbl	%bl, %ebx
	addq	%rbx, %r12
	jmp	.L9
.L105:
	cmpq	%r8, %r12
	cmovg	%r8, %r12
	testq	%r12, %r12
	jle	.L73
	movq	272(%rsp), %rdx
	movl	$0, %ebx
	movl	$0, %eax
	movzbl	15(%rsp), %r14d
	xorl	$1, %r14d
	movq	%rcx, 248(%rsp)
	jmp	.L18
.L107:
	movq	344(%rsp), %rcx
	movq	%rbx, (%rcx,%r13,8)
.L17:
	addq	$1, %rax
.L13:
	addq	$1, %rbx
	addq	$12, %rdx
	cmpq	%rbx, %r15
	jle	.L100
	cmpq	%r12, %rax
	jge	.L106
.L18:
	movss	(%rdx), %xmm0
	subss	%xmm3, %xmm0
	movss	4(%rdx), %xmm1
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm0, %xmm1
	movss	8(%rdx), %xmm0
	subss	%xmm5, %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L13
	testb	%r14b, %r14b
	jne	.L78
	cmpq	%rbx, %r9
	je	.L13
.L78:
	leaq	(%rsi,%rax), %r13
	cmpq	%r10, %r13
	jl	.L16
	cmpq	%rdi, %r13
	jge	.L16
	movq	336(%rsp), %rcx
	movq	%r9, (%rcx,%r13,8)
.L16:
	cmpq	%r11, %r13
	jl	.L17
	cmpq	%rbp, %r13
	jl	.L107
	jmp	.L17
.L106:
	movq	248(%rsp), %rcx
.L12:
	cmpq	%rax, %r8
	jle	.L1
	movl	$0, %r13d
	movq	%rcx, 16(%rsp)
	movzbl	15(%rsp), %r14d
	xorl	$1, %r14d
	movq	%r15, 400(%rsp)
	movq	344(%rsp), %r15
	jmp	.L29
.L73:
	movl	$0, %eax
	jmp	.L12
.L100:
	movq	248(%rsp), %rcx
	jmp	.L12
.L74:
	movq	16(%rsp), %r12
	movl	$0, %ecx
	jmp	.L20
.L26:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L22:
	addq	$1, %rcx
	addq	$12, %rdx
	cmpq	%rcx, %r12
	je	.L108
.L28:
	movss	(%rdx), %xmm0
	subss	%xmm3, %xmm0
	movss	4(%rdx), %xmm1
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm0, %xmm1
	movss	8(%rdx), %xmm0
	subss	%xmm5, %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L22
	testb	%r14b, %r14b
	jne	.L80
	cmpq	%rcx, %r9
	je	.L22
.L80:
	leaq	(%rsi,%rax), %rbx
	cmpq	%r10, %rbx
	jl	.L25
	cmpq	%rdi, %rbx
	jge	.L25
	movq	336(%rsp), %r13
	movq	%r9, 0(%r13,%rbx,8)
.L25:
	cmpq	%r11, %rbx
	jl	.L26
	cmpq	%rbp, %rbx
	jge	.L26
	movq	%rcx, (%r15,%rbx,8)
	jmp	.L26
.L108:
	movq	(%rsp), %r13
.L21:
	addq	$1, %r13
	cmpq	$1, %r13
	jg	.L3
	cmpq	%r8, %rax
	jge	.L3
.L29:
	testq	%r13, %r13
	jne	.L74
	movq	392(%rsp), %rcx
	movq	400(%rsp), %r12
.L20:
	cmpq	%rcx, %r12
	jle	.L21
	leaq	(%rcx,%rcx,2), %rdx
	movq	272(%rsp), %rbx
	leaq	(%rbx,%rdx,4), %rdx
	movq	%r13, (%rsp)
	jmp	.L28
.L82:
	leaq	(%rsi,%rax), %r12
	cmpq	%r10, %r12
	jl	.L37
	cmpq	%rdi, %r12
	jge	.L37
	movq	336(%rsp), %r13
	movq	%r9, 0(%r13,%r12,8)
.L37:
	cmpq	%r11, %r12
	jl	.L38
	cmpq	%rbp, %r12
	jge	.L38
	movq	344(%rsp), %r13
	movq	%rcx, 0(%r13,%r12,8)
.L38:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L33:
	comiss	%xmm7, %xmm2
	jb	.L39
	cmpq	%r9, %r14
	jne	.L71
	testb	%r15b, %r15b
	je	.L39
.L71:
	leaq	(%rax,%rsi), %r12
	cmpq	%r10, %r12
	jl	.L42
	cmpq	%rdi, %r12
	jge	.L42
	movq	336(%rsp), %r13
	movq	%r9, 0(%r13,%r12,8)
.L42:
	cmpq	%r11, %r12
	jl	.L43
	cmpq	%rbp, %r12
	jge	.L43
	movq	344(%rsp), %r13
	movq	%r14, 0(%r13,%r12,8)
.L43:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L39:
	movaps	%xmm8, %xmm0
	subss	%xmm3, %xmm0
	movaps	%xmm12, %xmm1
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm1, %xmm0
	subss	%xmm5, %xmm6
	mulss	%xmm6, %xmm6
	addss	%xmm0, %xmm6
	comiss	%xmm6, %xmm2
	jb	.L44
	leaq	2(%rbx), %r14
	cmpq	%r9, %r14
	jne	.L85
	testb	%r15b, %r15b
	je	.L44
.L85:
	leaq	(%rax,%rsi), %r12
	cmpq	%r10, %r12
	jl	.L47
	cmpq	%rdi, %r12
	jge	.L47
	movq	336(%rsp), %r13
	movq	%r9, 0(%r13,%r12,8)
.L47:
	cmpq	%r11, %r12
	jl	.L48
	cmpq	%rbp, %r12
	jge	.L48
	movq	344(%rsp), %r13
	movq	%r14, 0(%r13,%r12,8)
.L48:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L44:
	subss	%xmm3, %xmm9
	subss	%xmm4, %xmm11
	mulss	%xmm9, %xmm9
	mulss	%xmm11, %xmm11
	addss	%xmm11, %xmm9
	subss	%xmm5, %xmm10
	mulss	%xmm10, %xmm10
	addss	%xmm9, %xmm10
	comiss	%xmm10, %xmm2
	jb	.L49
	addq	$3, %rbx
	cmpq	%rbx, %r9
	jne	.L87
	testb	%r15b, %r15b
	je	.L49
.L87:
	leaq	(%rax,%rsi), %r12
	cmpq	%r10, %r12
	jl	.L52
	cmpq	%rdi, %r12
	jge	.L52
	movq	336(%rsp), %r14
	movq	%r9, (%r14,%r12,8)
.L52:
	cmpq	%r11, %r12
	jl	.L53
	cmpq	%rbp, %r12
	jge	.L53
	movq	344(%rsp), %r14
	movq	%rbx, (%r14,%r12,8)
.L53:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L49:
	addq	$4, %rcx
	addq	$48, %rdx
	movq	(%rsp), %rbx
	cmpq	%rbx, %rcx
	je	.L109
.L54:
	movq	%rcx, %rbx
	movss	(%rdx), %xmm1
	subss	%xmm3, %xmm1
	movss	4(%rdx), %xmm0
	subss	%xmm4, %xmm0
	mulss	%xmm1, %xmm1
	mulss	%xmm0, %xmm0
	addss	%xmm0, %xmm1
	movss	8(%rdx), %xmm0
	subss	%xmm5, %xmm0
	leaq	1(%rcx), %r14
	movss	12(%rdx), %xmm6
	subss	%xmm3, %xmm6
	movss	16(%rdx), %xmm7
	subss	%xmm4, %xmm7
	mulss	%xmm6, %xmm6
	mulss	%xmm7, %xmm7
	addss	%xmm7, %xmm6
	movss	20(%rdx), %xmm7
	subss	%xmm5, %xmm7
	mulss	%xmm7, %xmm7
	addss	%xmm6, %xmm7
	movss	24(%rdx), %xmm8
	movss	28(%rdx), %xmm12
	movss	32(%rdx), %xmm6
	movss	36(%rdx), %xmm9
	movss	40(%rdx), %xmm11
	movss	44(%rdx), %xmm10
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L33
	testb	%r15b, %r15b
	jne	.L82
	cmpq	%rcx, %r9
	jne	.L82
	comiss	%xmm7, %xmm2
	jb	.L39
	jmp	.L71
.L109:
	movq	32(%rsp), %r14
	movq	40(%rsp), %r12
	movq	%rbx, %r13
.L55:
	cmpq	%r13, %r12
	jle	.L57
	leaq	0(%r13,%r13,2), %rdx
	movq	272(%rsp), %rbx
	leaq	(%rbx,%rdx,4), %rdx
	movzbl	15(%rsp), %ebx
	xorl	$1, %ebx
	movq	%r14, (%rsp)
	jmp	.L63
.L99:
	movq	%rcx, %r13
	jmp	.L55
.L62:
	addq	$1, %rax
	cmpq	%rax, %r8
	je	.L1
.L58:
	addq	$1, %r13
	addq	$12, %rdx
	cmpq	%r12, %r13
	je	.L110
.L63:
	movss	(%rdx), %xmm0
	subss	%xmm3, %xmm0
	movss	4(%rdx), %xmm1
	subss	%xmm4, %xmm1
	mulss	%xmm0, %xmm0
	mulss	%xmm1, %xmm1
	addss	%xmm0, %xmm1
	movss	8(%rdx), %xmm0
	subss	%xmm5, %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	comiss	%xmm0, %xmm2
	jb	.L58
	testb	%bl, %bl
	jne	.L89
	cmpq	%r13, %r9
	je	.L58
.L89:
	leaq	(%rsi,%rax), %rcx
	cmpq	%r10, %rcx
	jl	.L61
	cmpq	%rdi, %rcx
	jge	.L61
	movq	336(%rsp), %r14
	movq	%r9, (%r14,%rcx,8)
.L61:
	cmpq	%r11, %rcx
	jl	.L62
	cmpq	%rbp, %rcx
	jge	.L62
	movq	344(%rsp), %r14
	movq	%r13, (%r14,%rcx,8)
	jmp	.L62
.L110:
	movq	(%rsp), %r14
.L57:
	addq	$1, %r14
	movl	$0, %ecx
	cmpq	$1, %r14
	jg	.L3
	cmpq	%r8, %rax
	jl	.L64
	jmp	.L3
.L111:
	movq	$-1, (%r9,%rax,8)
.L67:
	addq	$1, %rax
	cmpq	%r8, %rax
	je	.L1
.L68:
	movq	%rax, %rdx
	cmpq	%r10, %rax
	jl	.L66
	cmpq	%rdi, %rax
	jge	.L66
	movq	$-1, (%rcx,%rax,8)
.L66:
	cmpq	%r11, %rdx
	jl	.L67
	cmpq	%rbp, %rdx
	jl	.L111
	jmp	.L67
.L1:
	movaps	48(%rsp), %xmm6
	movaps	64(%rsp), %xmm7
	movaps	80(%rsp), %xmm8
	movaps	96(%rsp), %xmm9
	movaps	112(%rsp), %xmm10
	movaps	128(%rsp), %xmm11
	movaps	144(%rsp), %xmm12
	addq	$168, %rsp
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
	.cfi_endproc
.LFE1108:
	.text
	.globl	probe_old_d3_f32_O1
	.def	probe_old_d3_f32_O1;	.scl	2;	.type	32;	.endef
probe_old_d3_f32_O1:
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
	call	_Z15RadiusScanQueryILi3ELb0EEvxxxxPhfffffxbPxS1_xxxxbxxb
	addq	$184, %rsp
	.cfi_def_cfa_offset 8
	ret
	.cfi_endproc
.LFE1062:
	.ident	"GCC: (MinGW-W64 x86_64-msvcrt-posix-seh, built by Brecht Sanders, r5) 15.2.0"
