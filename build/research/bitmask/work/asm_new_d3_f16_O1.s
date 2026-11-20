	.file	"asm_new_d3_f16_O1.cpp"
	.text
	.section	.text$_Z11RadiusDist2ILi3ELb1EEfPhxfff,"x"
	.linkonce discard
	.globl	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	.def	_Z11RadiusDist2ILi3ELb1EEfPhxfff;	.scl	2;	.type	32;	.endef
_Z11RadiusDist2ILi3ELb1EEfPhxfff:
.LFB1147:
	.cfi_startproc
	leaq	(%rdx,%rdx,2), %rax
	leaq	(%rcx,%rax,2), %rdx
	movzwl	(%rdx), %eax
	movl	%eax, %ecx
	sall	$16, %ecx
	andl	$-2147483648, %ecx
	movl	%ecx, %r8d
	movl	%eax, %ecx
	shrw	$10, %cx
	andl	$1023, %eax
	andl	$31, %ecx
	jne	.L2
	movd	%r8d, %xmm1
	testl	%eax, %eax
	je	.L4
	.p2align 4
.L3:
	movl	%eax, %r9d
	addl	%eax, %eax
	addl	$1, %ecx
	testb	$4, %ah
	je	.L3
	movl	$113, %eax
	subl	%ecx, %eax
	sall	$23, %eax
	orl	%r8d, %eax
	sall	$14, %r9d
	andl	$8380416, %r9d
	orl	%r9d, %eax
	movd	%eax, %xmm1
	jmp	.L4
.L2:
	cmpl	$31, %ecx
	je	.L20
	addl	$112, %ecx
	sall	$23, %ecx
	sall	$13, %eax
	orl	%r8d, %eax
	orl	%eax, %ecx
	movd	%ecx, %xmm1
.L4:
	subss	%xmm2, %xmm1
	movzwl	2(%rdx), %eax
	movl	%eax, %ecx
	sall	$16, %ecx
	andl	$-2147483648, %ecx
	movl	%ecx, %r8d
	movl	%eax, %ecx
	shrw	$10, %cx
	andl	$1023, %eax
	andl	$31, %ecx
	jne	.L6
	movd	%r8d, %xmm0
	testl	%eax, %eax
	je	.L8
	.p2align 4
.L7:
	movl	%eax, %r9d
	addl	%eax, %eax
	addl	$1, %ecx
	testb	$4, %ah
	je	.L7
	movl	$113, %eax
	subl	%ecx, %eax
	sall	$23, %eax
	orl	%r8d, %eax
	sall	$14, %r9d
	andl	$8380416, %r9d
	orl	%r9d, %eax
	movd	%eax, %xmm0
	jmp	.L8
.L20:
	sall	$13, %eax
	orl	%r8d, %eax
	orl	$2139095040, %eax
	movd	%eax, %xmm1
	jmp	.L4
.L6:
	cmpl	$31, %ecx
	je	.L21
	sall	$13, %eax
	orl	%r8d, %eax
	addl	$112, %ecx
	sall	$23, %ecx
	orl	%ecx, %eax
	movd	%eax, %xmm0
.L8:
	subss	%xmm3, %xmm0
	mulss	%xmm1, %xmm1
	mulss	%xmm0, %xmm0
	addss	%xmm0, %xmm1
	movzwl	4(%rdx), %eax
	movl	%eax, %edx
	sall	$16, %edx
	andl	$-2147483648, %edx
	movl	%edx, %ecx
	movl	%eax, %edx
	shrw	$10, %dx
	andl	$1023, %eax
	andl	$31, %edx
	jne	.L10
	movd	%ecx, %xmm0
	testl	%eax, %eax
	je	.L12
	.p2align 4
.L11:
	movl	%eax, %r8d
	addl	%eax, %eax
	addl	$1, %edx
	testb	$4, %ah
	je	.L11
	movl	$113, %eax
	subl	%edx, %eax
	sall	$23, %eax
	orl	%ecx, %eax
	sall	$14, %r8d
	andl	$8380416, %r8d
	orl	%r8d, %eax
	movd	%eax, %xmm0
	jmp	.L12
.L21:
	sall	$13, %eax
	orl	%r8d, %eax
	orl	$2139095040, %eax
	movd	%eax, %xmm0
	jmp	.L8
.L10:
	cmpl	$31, %edx
	je	.L22
	sall	$13, %eax
	orl	%ecx, %eax
	addl	$112, %edx
	sall	$23, %edx
	orl	%edx, %eax
	movd	%eax, %xmm0
.L12:
	subss	40(%rsp), %xmm0
	mulss	%xmm0, %xmm0
	addss	%xmm1, %xmm0
	ret
.L22:
	sall	$13, %eax
	orl	%ecx, %eax
	orl	$2139095040, %eax
	movd	%eax, %xmm0
	jmp	.L12
	.cfi_endproc
.LFE1147:
	.section	.text$_Z15RadiusScanQueryILi3ELb1EEvxxxxPhfffffxbPxS1_xxxxbxxb,"x"
	.linkonce discard
	.globl	_Z15RadiusScanQueryILi3ELb1EEvxxxxPhfffffxbPxS1_xxxxbxxb
	.def	_Z15RadiusScanQueryILi3ELb1EEvxxxxPhfffffxbPxS1_xxxxbxxb;	.scl	2;	.type	32;	.endef
_Z15RadiusScanQueryILi3ELb1EEvxxxxPhfffffxbPxS1_xxxxbxxb:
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
	subq	$280, %rsp
	.cfi_def_cfa_offset 352
	movaps	%xmm6, 112(%rsp)
	movaps	%xmm7, 128(%rsp)
	movaps	%xmm8, 144(%rsp)
	movaps	%xmm9, 160(%rsp)
	movaps	%xmm10, 176(%rsp)
	movaps	%xmm11, 192(%rsp)
	movaps	%xmm12, 208(%rsp)
	movaps	%xmm13, 224(%rsp)
	movaps	%xmm14, 240(%rsp)
	movaps	%xmm15, 256(%rsp)
	.cfi_offset 23, -240
	.cfi_offset 24, -224
	.cfi_offset 25, -208
	.cfi_offset 26, -192
	.cfi_offset 27, -176
	.cfi_offset 28, -160
	.cfi_offset 29, -144
	.cfi_offset 30, -128
	.cfi_offset 31, -112
	.cfi_offset 32, -96
	movq	%rcx, %r15
	movq	%rdx, %r10
	movq	384(%rsp), %rsi
	movss	392(%rsp), %xmm7
	movss	400(%rsp), %xmm8
	movss	408(%rsp), %xmm9
	movss	424(%rsp), %xmm6
	movq	464(%rsp), %r14
	movq	480(%rsp), %r13
	movl	496(%rsp), %edx
	movl	520(%rsp), %eax
	movzbl	440(%rsp), %ecx
	movb	%cl, 56(%rsp)
	movq	%r15, %rcx
	imulq	432(%rsp), %rcx
	movq	%rcx, 48(%rsp)
	movss	416(%rsp), %xmm1
	pxor	%xmm0, %xmm0
	comiss	%xmm0, %xmm1
	jbe	.L142
.L24:
	cmpq	$0, 512(%rsp)
	setg	%cl
	testb	%dl, %cl
	je	.L108
	movq	%r10, %rbx
	movl	$0, %edi
	movzbl	56(%rsp), %ebp
	xorl	$1, %ebp
	cmpq	%r10, 504(%rsp)
	jle	.L108
	movq	%r10, %r12
	movb	%bpl, 64(%rsp)
	movq	504(%rsp), %rbp
	jmp	.L27
.L142:
	comiss	%xmm0, %xmm6
	ja	.L24
	movl	$0, %ebx
.L25:
	cmpq	%rbx, 432(%rsp)
	jle	.L23
	movq	48(%rsp), %rax
	addq	%rax, %rbx
	addq	432(%rsp), %rax
	movq	%rax, %rdx
	movq	448(%rsp), %r9
	movq	456(%rsp), %r10
	movq	472(%rsp), %rcx
	movq	488(%rsp), %r8
	jmp	.L97
.L108:
	cmpq	$0, 432(%rsp)
	jle	.L23
	testb	%al, %al
	movq	%r10, %rdx
	cmovne	512(%rsp), %rdx
	cmovne	504(%rsp), %r8
	movq	$0, 88(%rsp)
	movl	$0, %ebx
	movq	%r8, 96(%rsp)
	movq	%rdx, 104(%rsp)
	movq	48(%rsp), %r12
	movq	%r15, 352(%rsp)
	movq	%r10, %r15
.L93:
	cmpq	$0, 88(%rsp)
	movq	104(%rsp), %r8
	cmove	96(%rsp), %r8
	leaq	7(%r15), %rax
	cmpq	%rax, %r8
	jle	.L134
	movq	$-8, %rax
	subq	%r15, %rax
	addq	%r8, %rax
	andq	$-8, %rax
	leaq	8(%r15,%rax), %rdi
	movq	%r8, 80(%rsp)
	movq	%rdi, 72(%rsp)
	movq	432(%rsp), %rbp
	jmp	.L60
.L31:
	addq	$1, %rbx
	cmpq	%rbx, %rbp
	jle	.L143
.L27:
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%rbx, %rdx
	movq	%rsi, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	comiss	%xmm0, %xmm6
	jb	.L31
	cmpq	%rbx, %r15
	setne	%al
	orb	64(%rsp), %al
	movzbl	%al, %eax
	addq	%rax, %rdi
	jmp	.L31
.L143:
	movq	%r12, %r10
	cmpq	432(%rsp), %rdi
	cmovg	432(%rsp), %rdi
	movq	%rdi, %rbp
	testq	%rdi, %rdi
	jle	.L104
	movl	$0, %edi
	movl	$0, %ebx
	movzbl	56(%rsp), %r12d
	xorl	$1, %r12d
	movq	%r10, 360(%rsp)
	movq	%r13, 480(%rsp)
	movl	%r12d, %r13d
	movq	%r15, %r12
	movq	512(%rsp), %r15
	jmp	.L39
.L145:
	movq	456(%rsp), %rcx
	movq	%rdi, (%rcx,%rax,8)
.L38:
	addq	$1, %rbx
.L34:
	addq	$1, %rdi
	cmpq	%rdi, %r15
	jle	.L136
	cmpq	%rbp, %rbx
	jge	.L144
.L39:
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%rdi, %rdx
	movq	%rsi, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	comiss	%xmm0, %xmm6
	jb	.L34
	testb	%r13b, %r13b
	jne	.L111
	cmpq	%rdi, %r12
	je	.L34
.L111:
	movq	48(%rsp), %rax
	addq	%rbx, %rax
	cmpq	%r14, %rax
	jl	.L37
	cmpq	472(%rsp), %rax
	jge	.L37
	movq	448(%rsp), %rcx
	movq	%r12, (%rcx,%rax,8)
.L37:
	cmpq	488(%rsp), %rax
	jge	.L38
	cmpq	480(%rsp), %rax
	jge	.L145
	jmp	.L38
.L144:
	movq	%r12, %r15
	movq	360(%rsp), %r10
	movq	480(%rsp), %r13
.L33:
	cmpq	%rbx, 432(%rsp)
	jle	.L23
	movl	$0, %ecx
	movq	%r10, 64(%rsp)
	movzbl	56(%rsp), %ebp
	xorl	$1, %ebp
	movq	432(%rsp), %r12
	movq	%r13, 480(%rsp)
	jmp	.L50
.L104:
	movl	$0, %ebx
	jmp	.L33
.L136:
	movq	%r12, %r15
	movq	360(%rsp), %r10
	movq	480(%rsp), %r13
	jmp	.L33
.L105:
	movq	64(%rsp), %r13
	movl	$0, %edi
	jmp	.L41
.L47:
	addq	$1, %rbx
	cmpq	%rbx, %rsi
	je	.L23
.L43:
	addq	$1, %rdi
	cmpq	%rdi, %r15
	je	.L146
.L49:
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%rdi, %rdx
	movq	%r12, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	comiss	%xmm0, %xmm6
	jb	.L43
	testb	%bpl, %bpl
	jne	.L113
	cmpq	%rdi, %r13
	je	.L43
.L113:
	movq	48(%rsp), %rax
	addq	%rbx, %rax
	cmpq	%r14, %rax
	jl	.L46
	cmpq	472(%rsp), %rax
	jge	.L46
	movq	448(%rsp), %rcx
	movq	%r13, (%rcx,%rax,8)
.L46:
	cmpq	480(%rsp), %rax
	jl	.L47
	cmpq	488(%rsp), %rax
	jge	.L47
	movq	456(%rsp), %rcx
	movq	%rdi, (%rcx,%rax,8)
	jmp	.L47
.L146:
	movq	56(%rsp), %rcx
	movq	%r13, %r15
	movq	%rsi, 432(%rsp)
	movq	%r12, %rsi
	movq	432(%rsp), %r12
.L42:
	addq	$1, %rcx
	cmpq	$1, %rcx
	jg	.L137
	cmpq	%r12, %rbx
	jge	.L147
.L50:
	testq	%rcx, %rcx
	jne	.L105
	movq	504(%rsp), %rdi
	movq	512(%rsp), %r13
.L41:
	cmpq	%rdi, %r13
	jle	.L42
	movq	%rcx, 56(%rsp)
	movq	%r15, 352(%rsp)
	movq	%r13, %r15
	movq	%r12, 432(%rsp)
	movq	%rsi, %r12
	movq	432(%rsp), %rsi
	movq	352(%rsp), %r13
	jmp	.L49
.L147:
	movq	480(%rsp), %r13
	jmp	.L25
.L58:
	addq	$8, %r15
	movq	72(%rsp), %rax
	cmpq	%rax, %r15
	je	.L148
.L60:
	movq	%r15, %rdi
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%r15, %rdx
	movq	%rsi, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movaps	%xmm0, %xmm12
	leaq	1(%r15), %rdx
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%rsi, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movaps	%xmm0, %xmm11
	leaq	2(%r15), %rdx
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%rsi, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movaps	%xmm0, %xmm10
	leaq	3(%r15), %rdx
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%rsi, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movaps	%xmm0, %xmm13
	leaq	4(%r15), %rdx
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%rsi, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movaps	%xmm0, %xmm14
	leaq	5(%r15), %rdx
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%rsi, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movaps	%xmm0, %xmm15
	leaq	6(%r15), %rdx
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%rsi, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movss	%xmm0, 64(%rsp)
	leaq	7(%r15), %rdx
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%rsi, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	comiss	%xmm10, %xmm6
	setnb	%al
	movzbl	%al, %eax
	sall	$2, %eax
	comiss	%xmm11, %xmm6
	setnb	%dl
	movzbl	%dl, %edx
	addl	%edx, %edx
	orl	%edx, %eax
	comiss	%xmm12, %xmm6
	setnb	%dl
	movzbl	%dl, %edx
	orl	%edx, %eax
	comiss	%xmm13, %xmm6
	setnb	%dl
	movzbl	%dl, %edx
	sall	$3, %edx
	orl	%edx, %eax
	comiss	%xmm14, %xmm6
	setnb	%dl
	movzbl	%dl, %edx
	sall	$4, %edx
	orl	%edx, %eax
	comiss	%xmm15, %xmm6
	setnb	%dl
	movzbl	%dl, %edx
	sall	$5, %edx
	orl	%edx, %eax
	comiss	64(%rsp), %xmm6
	setnb	%dl
	movzbl	%dl, %edx
	sall	$6, %edx
	orl	%edx, %eax
	comiss	%xmm0, %xmm6
	setnb	%dl
	movzbl	%dl, %edx
	sall	$7, %edx
	orl	%edx, %eax
	cmpb	$0, 56(%rsp)
	je	.L54
	movq	352(%rsp), %r8
	subq	%r15, %r8
	movl	352(%rsp), %ecx
	subl	%r15d, %ecx
	movl	$-2, %edx
	roll	%cl, %edx
	andl	%eax, %edx
	cmpq	$7, %r8
	cmovbe	%edx, %eax
.L54:
	testl	%eax, %eax
	jne	.L59
	jmp	.L58
.L148:
	movq	80(%rsp), %r8
	movq	%rax, %rdi
.L61:
	leaq	3(%rdi), %rax
	cmpq	%rax, %r8
	jle	.L106
	movzbl	56(%rsp), %eax
	xorl	$1, %eax
	movb	%al, 72(%rsp)
	movq	%r12, 64(%rsp)
	movq	%r8, 80(%rsp)
	movq	352(%rsp), %r15
	movq	%r14, 464(%rsp)
	jmp	.L85
.L134:
	movq	%r15, %rdi
	jmp	.L61
.L115:
	movq	64(%rsp), %rax
	addq	%rbx, %rax
	cmpq	464(%rsp), %rax
	jl	.L68
	cmpq	472(%rsp), %rax
	jge	.L68
	movq	448(%rsp), %rcx
	movq	%r15, (%rcx,%rax,8)
.L68:
	cmpq	%r13, %rax
	jl	.L69
	cmpq	488(%rsp), %rax
	jge	.L69
	movq	456(%rsp), %rcx
	movq	%rdi, (%rcx,%rax,8)
.L69:
	addq	$1, %rbx
	cmpq	%rbx, 432(%rsp)
	je	.L23
.L64:
	comiss	%xmm11, %xmm6
	jb	.L70
	cmpq	%r15, %r14
	jne	.L100
	cmpb	$0, 72(%rsp)
	je	.L70
.L100:
	movq	64(%rsp), %rax
	addq	%rbx, %rax
	cmpq	464(%rsp), %rax
	jl	.L73
	cmpq	472(%rsp), %rax
	jge	.L73
	movq	448(%rsp), %rcx
	movq	%r15, (%rcx,%rax,8)
.L73:
	cmpq	%r13, %rax
	jl	.L74
	cmpq	488(%rsp), %rax
	jge	.L74
	movq	456(%rsp), %rcx
	movq	%r14, (%rcx,%rax,8)
.L74:
	addq	$1, %rbx
	cmpq	%rbx, 432(%rsp)
	je	.L23
.L70:
	comiss	%xmm12, %xmm6
	jb	.L75
	cmpq	%r15, %rbp
	jne	.L118
	cmpb	$0, 72(%rsp)
	je	.L75
.L118:
	movq	64(%rsp), %rax
	addq	%rbx, %rax
	cmpq	464(%rsp), %rax
	jl	.L78
	cmpq	472(%rsp), %rax
	jge	.L78
	movq	448(%rsp), %rcx
	movq	%r15, (%rcx,%rax,8)
.L78:
	cmpq	%r13, %rax
	jl	.L79
	cmpq	488(%rsp), %rax
	jge	.L79
	movq	456(%rsp), %rcx
	movq	%rbp, (%rcx,%rax,8)
.L79:
	addq	$1, %rbx
	cmpq	%rbx, 432(%rsp)
	je	.L23
.L75:
	comiss	%xmm0, %xmm6
	jb	.L80
	cmpq	%r12, %r15
	jne	.L120
	cmpb	$0, 72(%rsp)
	je	.L80
.L120:
	movq	64(%rsp), %rax
	addq	%rbx, %rax
	cmpq	464(%rsp), %rax
	jl	.L83
	cmpq	472(%rsp), %rax
	jge	.L83
	movq	448(%rsp), %rcx
	movq	%r15, (%rcx,%rax,8)
.L83:
	cmpq	%r13, %rax
	jl	.L84
	cmpq	488(%rsp), %rax
	jge	.L84
	movq	456(%rsp), %rcx
	movq	%r12, (%rcx,%rax,8)
.L84:
	addq	$1, %rbx
	cmpq	%rbx, 432(%rsp)
	je	.L23
.L80:
	leaq	4(%rdi), %rbp
	addq	$7, %rdi
	cmpq	%rdi, 80(%rsp)
	jle	.L149
	movq	%rbp, %rdi
.L85:
	leaq	3(%rdi), %r12
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%rdi, %rdx
	movq	%rsi, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movaps	%xmm0, %xmm10
	leaq	1(%rdi), %r14
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%r14, %rdx
	movq	%rsi, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movaps	%xmm0, %xmm11
	leaq	2(%rdi), %rbp
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%rbp, %rdx
	movq	%rsi, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	movaps	%xmm0, %xmm12
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%r12, %rdx
	movq	%rsi, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	comiss	%xmm10, %xmm6
	jb	.L64
	cmpb	$0, 72(%rsp)
	jne	.L115
	cmpq	%rdi, %r15
	jne	.L115
	comiss	%xmm11, %xmm6
	jnb	.L100
	jmp	.L70
.L149:
	movq	64(%rsp), %r12
	movq	80(%rsp), %r8
	movq	464(%rsp), %r14
.L63:
	cmpq	%rbp, %r8
	jle	.L86
	movzbl	56(%rsp), %edi
	xorl	$1, %edi
	movq	%r8, %r15
	jmp	.L92
.L106:
	movq	%rdi, %rbp
	jmp	.L63
.L91:
	addq	$1, %rbx
	cmpq	%rbx, 432(%rsp)
	je	.L23
.L87:
	addq	$1, %rbp
	cmpq	%r15, %rbp
	je	.L86
.L92:
	movss	%xmm9, 32(%rsp)
	movaps	%xmm8, %xmm3
	movaps	%xmm7, %xmm2
	movq	%rbp, %rdx
	movq	%rsi, %rcx
	call	_Z11RadiusDist2ILi3ELb1EEfPhxfff
	comiss	%xmm0, %xmm6
	jb	.L87
	testb	%dil, %dil
	jne	.L122
	cmpq	%rbp, 352(%rsp)
	je	.L87
.L122:
	leaq	(%r12,%rbx), %rax
	cmpq	%r14, %rax
	jl	.L90
	cmpq	472(%rsp), %rax
	jge	.L90
	movq	448(%rsp), %rcx
	movq	352(%rsp), %rdx
	movq	%rdx, (%rcx,%rax,8)
.L90:
	cmpq	%r13, %rax
	jl	.L91
	cmpq	488(%rsp), %rax
	jge	.L91
	movq	456(%rsp), %rcx
	movq	%rbp, (%rcx,%rax,8)
	jmp	.L91
.L86:
	addq	$1, 88(%rsp)
	movq	88(%rsp), %rax
	movl	$0, %r15d
	cmpq	$1, %rax
	jg	.L25
	cmpq	432(%rsp), %rbx
	jl	.L93
	jmp	.L25
.L96:
	addq	$1, %rbx
	cmpq	%rbx, %rdx
	je	.L23
.L97:
	movq	%rbx, %rax
	cmpq	%r14, %rbx
	jl	.L95
	cmpq	%rcx, %rbx
	jge	.L95
	movq	$-1, (%r9,%rbx,8)
.L95:
	cmpq	%r13, %rax
	jl	.L96
	cmpq	%r8, %rax
	jge	.L96
	movq	$-1, (%r10,%rbx,8)
	jmp	.L96
.L137:
	movq	480(%rsp), %r13
	jmp	.L25
	.p2align 4
.L55:
	shrl	%eax
	addq	$1, %rdi
.L59:
	testb	$1, %al
	je	.L55
	leaq	(%r12,%rbx), %rdx
	cmpq	%r14, %rdx
	jl	.L56
	cmpq	472(%rsp), %rdx
	jge	.L56
	movq	448(%rsp), %rcx
	movq	352(%rsp), %r11
	movq	%r11, (%rcx,%rdx,8)
.L56:
	cmpq	%r13, %rdx
	jl	.L57
	cmpq	488(%rsp), %rdx
	jge	.L57
	movq	456(%rsp), %rcx
	movq	%rdi, (%rcx,%rdx,8)
.L57:
	addq	$1, %rbx
	cmpq	%rbx, %rbp
	je	.L23
	shrl	%eax
	je	.L58
	addq	$1, %rdi
	jmp	.L59
.L23:
	movaps	112(%rsp), %xmm6
	movaps	128(%rsp), %xmm7
	movaps	144(%rsp), %xmm8
	movaps	160(%rsp), %xmm9
	movaps	176(%rsp), %xmm10
	movaps	192(%rsp), %xmm11
	movaps	208(%rsp), %xmm12
	movaps	224(%rsp), %xmm13
	movaps	240(%rsp), %xmm14
	movaps	256(%rsp), %xmm15
	addq	$280, %rsp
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
	.cfi_endproc
.LFE1108:
	.text
	.globl	probe_new_d3_f16_O1
	.def	probe_new_d3_f16_O1;	.scl	2;	.type	32;	.endef
probe_new_d3_f16_O1:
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
	call	_Z15RadiusScanQueryILi3ELb1EEvxxxxPhfffffxbPxS1_xxxxbxxb
	addq	$184, %rsp
	.cfi_def_cfa_offset 8
	ret
	.cfi_endproc
.LFE1062:
	.ident	"GCC: (MinGW-W64 x86_64-msvcrt-posix-seh, built by Brecht Sanders, r5) 15.2.0"
