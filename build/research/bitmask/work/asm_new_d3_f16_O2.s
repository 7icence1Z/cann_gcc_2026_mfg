	.file	"asm_new_d3_f16_O2.cpp"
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
	.globl	probe_new_d3_f16_O2
	.def	probe_new_d3_f16_O2;	.scl	2;	.type	32;	.endef
probe_new_d3_f16_O2:
.LFB1062:
	.cfi_startproc
	pushq	%r15
	.cfi_def_cfa_offset 16
	.cfi_offset 15, -16
	pxor	%xmm0, %xmm0
	pushq	%r14
	.cfi_def_cfa_offset 24
	.cfi_offset 14, -24
	movq	%rdx, %r14
	pushq	%r13
	.cfi_def_cfa_offset 32
	.cfi_offset 13, -32
	movq	%r8, %r13
	pushq	%r12
	.cfi_def_cfa_offset 40
	.cfi_offset 12, -40
	movq	%r9, %r12
	pushq	%rbp
	.cfi_def_cfa_offset 48
	.cfi_offset 6, -48
	movq	%r9, %rbp
	pushq	%rdi
	.cfi_def_cfa_offset 56
	.cfi_offset 5, -56
	pushq	%rsi
	.cfi_def_cfa_offset 64
	.cfi_offset 4, -64
	pushq	%rbx
	.cfi_def_cfa_offset 72
	.cfi_offset 3, -72
	subq	$248, %rsp
	.cfi_def_cfa_offset 320
	movq	368(%rsp), %rdi
	movaps	%xmm6, 80(%rsp)
	.cfi_offset 23, -240
	movss	384(%rsp), %xmm6
	movaps	%xmm7, 96(%rsp)
	.cfi_offset 24, -224
	movss	392(%rsp), %xmm7
	movaps	%xmm12, 176(%rsp)
	imulq	%rdi, %rbp
	movq	%rcx, 320(%rsp)
	movaps	%xmm8, 112(%rsp)
	movaps	%xmm9, 128(%rsp)
	movaps	%xmm10, 144(%rsp)
	movaps	%xmm11, 160(%rsp)
	movaps	%xmm13, 192(%rsp)
	movaps	%xmm14, 208(%rsp)
	movaps	%xmm15, 224(%rsp)
	.cfi_offset 29, -144
	.cfi_offset 25, -208
	.cfi_offset 26, -192
	.cfi_offset 27, -176
	.cfi_offset 28, -160
	.cfi_offset 30, -128
	.cfi_offset 31, -112
	.cfi_offset 32, -96
	movss	400(%rsp), %xmm8
	movss	408(%rsp), %xmm2
	movss	416(%rsp), %xmm12
	comiss	%xmm0, %xmm2
	jbe	.L103
.L25:
	testq	%rdi, %rdi
	jle	.L24
	movq	$0, 72(%rsp)
	movq	352(%rsp), %r15
	xorl	%ebx, %ebx
	movq	%r14, 328(%rsp)
.L63:
	leaq	7(%r15), %rax
	movq	%r15, %rsi
	cmpq	360(%rsp), %rax
	jge	.L35
	movq	$-8, %rdx
	movq	%r12, %r10
	movq	%rax, %r14
	movq	320(%rsp), %r12
	subq	%r15, %rdx
	addq	360(%rsp), %rdx
	andq	$-8, %rdx
	leaq	8(%r15,%rdx), %rsi
	movq	%rsi, 64(%rsp)
	movq	%r15, %rsi
.L34:
	movaps	%xmm7, %xmm3
	movaps	%xmm6, %xmm2
	movq	%rsi, %rdx
	movq	%r13, %rcx
	movss	%xmm8, 32(%rsp)
	movq	%rsi, %r15
	movq	%r10, 56(%rsp)
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	leaq	1(%rsi), %rdx
	movaps	%xmm7, %xmm3
	movaps	%xmm6, %xmm2
	movq	%r13, %rcx
	movss	%xmm8, 32(%rsp)
	movaps	%xmm0, %xmm13
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	leaq	2(%rsi), %rdx
	movaps	%xmm7, %xmm3
	movaps	%xmm6, %xmm2
	movq	%r13, %rcx
	movss	%xmm8, 32(%rsp)
	movaps	%xmm0, %xmm14
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	leaq	3(%rsi), %rdx
	movaps	%xmm7, %xmm3
	movaps	%xmm6, %xmm2
	movq	%r13, %rcx
	movss	%xmm8, 32(%rsp)
	movaps	%xmm0, %xmm15
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	leaq	4(%rsi), %rdx
	movaps	%xmm7, %xmm3
	movaps	%xmm6, %xmm2
	movq	%r13, %rcx
	movss	%xmm8, 32(%rsp)
	movss	%xmm0, 52(%rsp)
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	leaq	5(%rsi), %rdx
	movaps	%xmm7, %xmm3
	movaps	%xmm6, %xmm2
	movq	%r13, %rcx
	movss	%xmm8, 32(%rsp)
	movaps	%xmm0, %xmm11
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	leaq	6(%rsi), %rdx
	movaps	%xmm7, %xmm3
	movaps	%xmm6, %xmm2
	movq	%r13, %rcx
	movss	%xmm8, 32(%rsp)
	movaps	%xmm0, %xmm10
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movq	%r14, %rdx
	movaps	%xmm7, %xmm3
	movaps	%xmm6, %xmm2
	movss	%xmm8, 32(%rsp)
	movq	%r13, %rcx
	movaps	%xmm0, %xmm9
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	xorl	%eax, %eax
	comiss	%xmm15, %xmm12
	movq	56(%rsp), %r10
	movabsq	$9223372036854775806, %r9
	setnb	%al
	xorl	%edx, %edx
	sall	$2, %eax
	comiss	%xmm14, %xmm12
	setnb	%dl
	addl	%edx, %edx
	orl	%edx, %eax
	xorl	%edx, %edx
	comiss	%xmm13, %xmm12
	setnb	%dl
	orl	%edx, %eax
	xorl	%edx, %edx
	comiss	52(%rsp), %xmm12
	setnb	%dl
	sall	$3, %edx
	orl	%edx, %eax
	xorl	%edx, %edx
	comiss	%xmm11, %xmm12
	setnb	%dl
	sall	$4, %edx
	orl	%edx, %eax
	xorl	%edx, %edx
	comiss	%xmm10, %xmm12
	setnb	%dl
	sall	$5, %edx
	orl	%edx, %eax
	xorl	%edx, %edx
	comiss	%xmm9, %xmm12
	setnb	%dl
	sall	$6, %edx
	orl	%edx, %eax
	xorl	%edx, %edx
	comiss	%xmm0, %xmm12
	setnb	%dl
	sall	$7, %edx
	orl	%edx, %eax
	cmpq	$0, 376(%rsp)
	je	.L27
	movl	%r10d, %ecx
	movq	%r10, %r14
	movl	$-2, %edx
	subl	%esi, %ecx
	subq	%rsi, %r14
	roll	%cl, %edx
	andl	%eax, %edx
	cmpq	$7, %r14
	cmovbe	%edx, %eax
.L27:
	movq	328(%rsp), %r8
	testl	%eax, %eax
	jne	.L33
	jmp	.L31
	.p2align 5
	.p2align 4,,10
	.p2align 3
.L104:
	shrl	%eax
	addq	$1, %r15
.L33:
	testb	$1, %al
	jne	.L32
	shrl	%eax
	addq	$1, %r15
	.p2align 4
	.p2align 3
.L68:
	testb	$1, %al
	je	.L104
.L32:
	leaq	0(%rbp,%rbx), %rdx
	cmpq	%rdx, %r9
	jb	.L29
	movq	%r10, (%r12,%rdx,8)
	movq	%r15, (%r8,%rdx,8)
.L29:
	addq	$1, %rbx
	cmpq	%rbx, %rdi
	je	.L24
	shrl	%eax
	je	.L31
	addq	$1, %r15
	jmp	.L68
	.p2align 4,,10
	.p2align 3
.L31:
	addq	$8, %rsi
	cmpq	64(%rsp), %rsi
	je	.L100
	leaq	7(%rsi), %r14
	jmp	.L34
	.p2align 4,,10
	.p2align 3
.L103:
	xorl	%ebx, %ebx
	comiss	%xmm0, %xmm12
	ja	.L25
.L26:
	cmpq	%rdi, %rbx
	jge	.L24
	movq	320(%rsp), %rdx
	addq	%rbp, %rbx
	addq	%rbp, %rdi
	movabsq	$9223372036854775806, %rax
	.p2align 5
	.p2align 4
	.p2align 3
.L65:
	cmpq	%rbx, %rax
	jb	.L64
	movq	$-1, (%rdx,%rbx,8)
	movq	$-1, (%r14,%rbx,8)
.L64:
	addq	$1, %rbx
	cmpq	%rdi, %rbx
	jne	.L65
.L24:
	movaps	80(%rsp), %xmm6
	movaps	96(%rsp), %xmm7
	movaps	128(%rsp), %xmm9
	movaps	112(%rsp), %xmm8
	movaps	144(%rsp), %xmm10
	movaps	160(%rsp), %xmm11
	movaps	176(%rsp), %xmm12
	movaps	192(%rsp), %xmm13
	movaps	208(%rsp), %xmm14
	movaps	224(%rsp), %xmm15
	addq	$248, %rsp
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
.L100:
	.cfi_restore_state
	movq	64(%rsp), %rsi
	movq	%r10, %r12
.L35:
	leaq	3(%rsi), %r15
	cmpq	%r15, 360(%rsp)
	jle	.L69
	cmpq	$0, 376(%rsp)
	movq	%rdi, 368(%rsp)
	movq	%rsi, %r14
	sete	52(%rsp)
	jmp	.L56
	.p2align 4,,10
	.p2align 3
.L106:
	cmpq	%r14, %r12
	jne	.L40
	cmpb	$0, 52(%rsp)
	jne	.L40
	comiss	%xmm10, %xmm12
	jnb	.L41
	comiss	%xmm11, %xmm12
	jnb	.L42
.L102:
	comiss	%xmm0, %xmm12
	jb	.L44
.L43:
	cmpq	%r15, %r12
	je	.L44
.L54:
	movabsq	$9223372036854775806, %rax
	leaq	0(%rbp,%rbx), %rdx
	cmpq	%rdx, %rax
	jb	.L55
	movq	320(%rsp), %rax
	movq	%r12, (%rax,%rdx,8)
	movq	328(%rsp), %rax
	movq	%r15, (%rax,%rdx,8)
.L55:
	addq	$1, %rbx
	cmpq	%rbx, 368(%rsp)
	je	.L24
.L44:
	leaq	4(%r14), %r15
	leaq	7(%r14), %rax
	cmpq	360(%rsp), %rax
	jge	.L105
	movq	%r15, %r14
	leaq	3(%r15), %r15
.L56:
	movaps	%xmm7, %xmm3
	movaps	%xmm6, %xmm2
	movq	%r14, %rdx
	movq	%r13, %rcx
	movss	%xmm8, 32(%rsp)
	leaq	1(%r14), %rdi
	leaq	2(%r14), %rsi
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movaps	%xmm7, %xmm3
	movaps	%xmm6, %xmm2
	movq	%rdi, %rdx
	movq	%r13, %rcx
	movss	%xmm8, 32(%rsp)
	movaps	%xmm0, %xmm9
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movaps	%xmm7, %xmm3
	movaps	%xmm6, %xmm2
	movq	%rsi, %rdx
	movq	%r13, %rcx
	movss	%xmm8, 32(%rsp)
	movaps	%xmm0, %xmm10
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movaps	%xmm7, %xmm3
	movaps	%xmm6, %xmm2
	movq	%r15, %rdx
	movss	%xmm8, 32(%rsp)
	movq	%r13, %rcx
	movaps	%xmm0, %xmm11
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	comiss	%xmm9, %xmm12
	jnb	.L106
.L38:
	comiss	%xmm10, %xmm12
	jb	.L46
	cmpq	%rdi, %r12
	jne	.L41
	cmpb	$0, 52(%rsp)
	je	.L107
.L41:
	movabsq	$9223372036854775806, %rax
	leaq	0(%rbp,%rbx), %rdx
	cmpq	%rdx, %rax
	jb	.L49
	movq	320(%rsp), %rax
	movq	%r12, (%rax,%rdx,8)
	movq	328(%rsp), %rax
	movq	%rdi, (%rax,%rdx,8)
.L49:
	addq	$1, %rbx
	cmpq	%rbx, 368(%rsp)
	je	.L24
.L46:
	comiss	%xmm11, %xmm12
	jb	.L50
	cmpq	$0, 376(%rsp)
	jne	.L48
.L42:
	movabsq	$9223372036854775806, %rax
	leaq	0(%rbp,%rbx), %rdx
	cmpq	%rdx, %rax
	jb	.L52
	movq	320(%rsp), %rax
	movq	%r12, (%rax,%rdx,8)
	movq	328(%rsp), %rax
	movq	%rsi, (%rax,%rdx,8)
.L52:
	addq	$1, %rbx
	cmpq	%rbx, 368(%rsp)
	je	.L24
.L50:
	comiss	%xmm0, %xmm12
	jb	.L44
	cmpq	$0, 376(%rsp)
	je	.L54
	jmp	.L43
	.p2align 4,,10
	.p2align 3
.L40:
	movabsq	$9223372036854775806, %rax
	leaq	0(%rbp,%rbx), %rdx
	cmpq	%rdx, %rax
	jb	.L45
	movq	320(%rsp), %rax
	movq	%r12, (%rax,%rdx,8)
	movq	328(%rsp), %rax
	movq	%r14, (%rax,%rdx,8)
.L45:
	addq	$1, %rbx
	cmpq	%rbx, 368(%rsp)
	jne	.L38
	jmp	.L24
	.p2align 4,,10
	.p2align 3
.L107:
	comiss	%xmm11, %xmm12
	jb	.L102
	.p2align 4
	.p2align 3
.L48:
	cmpq	%rsi, %r12
	jne	.L42
	jmp	.L102
.L105:
	movq	368(%rsp), %rdi
.L37:
	cmpq	360(%rsp), %r15
	jge	.L57
	cmpq	$0, 376(%rsp)
	movq	%r15, %r14
	movq	%rdi, %r15
	movabsq	$9223372036854775806, %rsi
	movq	360(%rsp), %rdi
	sete	52(%rsp)
	jmp	.L62
	.p2align 4,,10
	.p2align 3
.L109:
	cmpb	$0, 52(%rsp)
	jne	.L78
.L58:
	addq	$1, %r14
	cmpq	%r14, %rdi
	je	.L108
.L62:
	movss	%xmm8, 32(%rsp)
	movaps	%xmm7, %xmm3
	movaps	%xmm6, %xmm2
	movq	%r14, %rdx
	movq	%r13, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	comiss	%xmm0, %xmm12
	jb	.L58
	cmpq	%r14, %r12
	je	.L109
.L78:
	leaq	0(%rbp,%rbx), %rdx
	cmpq	%rdx, %rsi
	jb	.L61
	movq	320(%rsp), %rax
	movq	%r12, (%rax,%rdx,8)
	movq	328(%rsp), %rax
	movq	%r14, (%rax,%rdx,8)
.L61:
	addq	$1, %rbx
	cmpq	%rbx, %r15
	jne	.L58
	jmp	.L24
.L108:
	movq	%r15, %rdi
.L57:
	movzbl	72(%rsp), %edx
	movq	$1, 72(%rsp)
	xorl	$1, %edx
	cmpq	%rbx, %rdi
	setg	%al
	xorl	%r15d, %r15d
	testb	%al, %dl
	je	.L110
	movq	352(%rsp), %rax
	movq	%rax, 360(%rsp)
	jmp	.L63
.L69:
	movq	%rsi, %r15
	jmp	.L37
.L110:
	movq	328(%rsp), %r14
	jmp	.L26
	.cfi_endproc
.LFE1062:
	.ident	"GCC: (MinGW-W64 x86_64-msvcrt-posix-seh, built by Brecht Sanders, r5) 15.2.0"
