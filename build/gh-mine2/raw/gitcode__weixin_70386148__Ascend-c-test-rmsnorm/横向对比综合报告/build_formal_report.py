"""Create formal DOCX and PDF reports without modifying the Markdown source."""

import argparse
from datetime import date
from hashlib import sha256
from html import escape
import json
from pathlib import Path
import re

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import BaseDocTemplate, Frame, Image, KeepTogether, NextPageTemplate, PageBreak, PageTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.platypus.tableofcontents import TableOfContents


HERE = Path(__file__).resolve().parent
NAME = 'Ascend950_RMSNorm_七语言横向对比综合报告'
NAVY, TEAL, INK, GRAY, PALE = '#173454', '#087E8B', '#253548', '#617185', '#EDF3F8'
WIDTH = 174 * mm
TABLE_TITLES = [
    '核心结果与实现特征总览', '面向交付目标的选型建议', '编程抽象层与开发责任',
    '代码责任分类及评价含义', '核心交付代码责任构成', '数据路径、归约方式与调度特征',
    '主要优化阶段与性能机制证据', '实现类型定义与处理原则', '六维开发体验及统一加权总分',
    '环境准备评价', '资料与样例评价', '算子设计与实现评价', '精度调试评价',
    '算子调优评价', '泛化性评价', 'PyPTO Tensor与Pro模式对比', '数据文件与复现工具',
    'GE图模式接入验证汇总',
]
FIGURE_NOTES = {
    '01_performance_overview.png': '比值越高越好。CATLASS C++为Hybrid路径；PyPTO Pro仅作产品栈内部性能对照。',
    '02_efficiency_map.png': '代码规模为核心交付文件物理LOC，含注释与空行；开发耗时依据冻结体验报告。',
    '03_tuning_paths.png': '展示主要优化阶段及负结果；阶段数不等同于试跑次数，也不直接作为效率排名。',
    '04_experience_heatmap.png': '分项分沿用开发体验报告，总分按5% / 10% / 25% / 15% / 25% / 20%统一加权。',
    '05_implementation_fidelity.png': '实现代表性来自源码审计，非硬件测量；不乘入开发体验总分。',
    '06_code_composition.png': '静态代码责任分类反映维护负担，不等价于指令占比或运行时耗时占比。',
}


def clean(text):
    text = re.sub(r'<br\s*/?>', '；', text)
    return re.sub(r'\[([^\]]+)\]\(([^)]+)\)', r'\1', text).strip()


def plain(text):
    return clean(text).replace('**', '').replace('`', '')


def inline(text):
    text = re.sub(r'\*\*(.+?)\*\*', r'<b>\1</b>', escape(clean(text)))
    return re.sub(r'`([^`]+)`', r'<font color="#087E8B">\1</font>', text)


def parse(text):
    lines, blocks, index = text.splitlines(), [], 0
    while index < len(lines):
        line = lines[index].strip()
        if not line or line == '---' or line.startswith('# '):
            index += 1
            continue
        heading = re.match(r'^(#{2,4})\s+(.+)', line)
        if heading:
            title = heading.group(2).replace('0. 执行摘要', '执行摘要')
            blocks.append(('heading', len(heading.group(1)) - 1, title))
            index += 1
        elif line.startswith('```'):
            content = []
            index += 1
            while index < len(lines) and not lines[index].strip().startswith('```'):
                content.append(lines[index])
                index += 1
            blocks.append(('code', '\n'.join(content)))
            index += 1
        elif line.startswith('|'):
            rows = []
            while index < len(lines) and lines[index].strip().startswith('|'):
                cells = [cell.strip() for cell in lines[index].strip().strip('|').split('|')]
                if not all(re.fullmatch(r':?-{3,}:?', cell) for cell in cells):
                    rows.append(cells)
                index += 1
            assert len({len(row) for row in rows}) == 1
            blocks.append(('table', rows))
        elif line.startswith('!['):
            match = re.fullmatch(r'!\[(.*?)\]\((.*?)\)', line)
            blocks.append(('image', match.group(1), match.group(2)))
            index += 1
        elif line.startswith('>'):
            content = []
            while index < len(lines) and lines[index].strip().startswith('>'):
                content.append(lines[index].strip()[1:].strip())
                index += 1
            blocks.append(('quote', ' '.join(content)))
        elif re.match(r'^(?:- |\d+\. )', line):
            blocks.append(('bullet', re.sub(r'^(?:- |\d+\. )', '', line)))
            index += 1
        else:
            content = [line]
            index += 1
            while index < len(lines):
                following = lines[index].strip()
                if not following or re.match(r'^(#|\||!\[|>|```|- |\d+\. )', following):
                    break
                content.append(following)
                index += 1
            blocks.append(('paragraph', ' '.join(content)))
    return blocks


def ge_appendix():
    return parse('''
## 附录 C：GE 图模式接入验证补充

> 补充验证日期：2026-10-21至2026-10-22。本附录独立于2026-09-30性能冻结快照，不追溯修改性能或开发体验评分。

### C.1 方法与结果

在Ascend950PR_9589、CANN 9.2.0下，使用TorchAir GE fullgraph验证固定shape推理、y输出。各环境独立检查ATen GE基线、原实现eager和目标GE路径；主测(16,4096) bf16，关闭Dynamo错误回退。

| 实现 / 入口 | 结果 | 最深到达阶段 / 原因 |
|---|---|---|
| Builtin参照 | 通过 | 三组shape/dtype通过；GE图保留RmsNorm节点。 |
| Triton-Ascend | 当前接入未通过 | Dynamo追踪NPUDriver.get_current_device失败。 |
| CANNBot-DSL | 当前接入未通过 | Dynamo无法包裹自定义DType对象。 |
| CATLASS DSL | 当前接入未通过 | 追踪期from_dlpack桥接失败。 |
| PyPTO Tensor | 当前接入未通过 | 追踪期构造TileOpFormat对象失败。 |
| PyPTO Pro | 当前接入未通过 | pybind11扩展调用不可追踪。 |
| CATLASS C++ | 未验证 | 缺Meta/Fake及GE converter，接入条件未具备。 |
| Ascend C Basic / Tensor API | 未验证 | 原性能实现为CLI，缺少保持原kernel的框架/GE接入。 |

**判定边界：**已测自定义入口的ATen GE基线和原算子eager均通过；目标backend调用次数均为0，失败在Dynamo追踪期，尚未进入目标GE转换、编译、执行。不能据此断言这些语言本身永久不支持GE。

### C.2 工程含义与证据边界

- 算子能直接执行，不等于完成GE接入；后续通常需完善自定义算子注册、Fake/Meta、GE转换及后端调用，再验证是否保留原kernel。
- GE与aclgraph分别判定；本次GE结果不推导aclgraph能力。既有PyPTO Pro+wrapper的aclgraph通过结论独立保留。
- 高层AscendC::RmsNorm替代kernel的算子包演示，不作为Basic/Tensor API原性能实现的GE通过证据。

详细版本、异常和复现命令见《GE图模式验证结论.md》。原始证据位于integration-demos/ge-smoke/results/20261021_232825/；本附录只概括既有验证，不重新运行NPU测试。
''')


def widths(rows):
    count = len(rows[0])
    if count >= 7:
        return [35 * mm] + [139 * mm / (count - 1)] * (count - 1)
    if count == 5:
        return [30 * mm, 34 * mm, 35 * mm, 34 * mm, 41 * mm]
    if count == 4:
        return [30 * mm, 13 * mm, 66 * mm, 65 * mm] if '分数' in rows[0][1] else [30 * mm, 43 * mm, 49 * mm, 52 * mm]
    if count == 3:
        return [37 * mm, 46 * mm, 91 * mm]
    return [WIDTH / count] * count


class ReportPDF(BaseDocTemplate):
    def afterFlowable(self, flowable):
        if isinstance(flowable, Paragraph) and hasattr(flowable, 'report_level'):
            title = flowable.getPlainText()
            self.canv.bookmarkPage(flowable.report_anchor)
            self.canv.addOutlineEntry(title, flowable.report_anchor, level=flowable.report_level, closed=False)
            if flowable.report_level == 0:
                self.notify('TOCEntry', (0, title, self.page - 1, flowable.report_anchor))


def make_pdf(blocks, path, font):
    pdfmetrics.registerFont(TTFont('ReportCN', str(font), subfontIndex=0))
    pdfmetrics.registerFont(TTFont('ReportMono', str(font), subfontIndex=1))
    pdfmetrics.registerFontFamily('ReportCN', normal='ReportCN', bold='ReportCN', italic='ReportCN', boldItalic='ReportCN')
    base = dict(fontName='ReportCN', textColor=colors.HexColor(INK), wordWrap='CJK', splitLongWords=True)
    styles = {
        'body': ParagraphStyle('Body', fontSize=9.8, leading=15.5, spaceAfter=7, **base),
        'quote': ParagraphStyle('Quote', fontSize=9, leading=15, spaceAfter=13, borderPadding=9, backColor=colors.HexColor(PALE), **base),
        'h1': ParagraphStyle('H1', fontSize=19, leading=28, spaceAfter=17, keepWithNext=True, **base),
        'h2': ParagraphStyle('H2', fontSize=12.5, leading=20, spaceBefore=13, spaceAfter=9, keepWithNext=True, **base),
        'cell': ParagraphStyle('Cell', fontSize=8.1, leading=12.1, **base),
        'small': ParagraphStyle('Small', fontSize=7.2, leading=10.6, **base),
        'header': ParagraphStyle('Header', fontName='ReportCN', textColor=colors.white, wordWrap='CJK', fontSize=8, leading=12),
        'caption': ParagraphStyle('Caption', fontSize=9, leading=14, alignment=1, spaceBefore=7, spaceAfter=5, **base),
        'note': ParagraphStyle('Note', fontName='ReportCN', textColor=colors.HexColor(GRAY), wordWrap='CJK', fontSize=8, leading=12, spaceAfter=12),
        'code': ParagraphStyle('Code', fontName='ReportMono', textColor=colors.HexColor(INK), wordWrap='CJK', fontSize=8, leading=13, backColor=colors.HexColor(PALE), borderPadding=9, spaceAfter=12),
    }
    document = ReportPDF(str(path), pagesize=A4, title='Ascend 950 RMSNorm 七语言横向对比综合报告',
                         author='RMSNorm跨语言评测项目', leftMargin=18 * mm, rightMargin=18 * mm,
                         topMargin=21 * mm, bottomMargin=20 * mm, pageCompression=1)

    def cover(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(colors.HexColor(NAVY))
        canvas.rect(0, 135 * mm, 210 * mm, 162 * mm, fill=1, stroke=0)
        canvas.setFillColor(colors.HexColor(TEAL))
        canvas.rect(18 * mm, 258 * mm, 15 * mm, 2 * mm, fill=1, stroke=0)
        canvas.setFillColor(colors.HexColor('#BBCDDD'))
        canvas.setFont('ReportCN', 10)
        canvas.drawString(18 * mm, 247 * mm, '算子技术评测 / COMPARATIVE TECHNICAL REPORT')
        canvas.setFillColor(colors.white)
        for position, size, value in [(218, 34, 'Ascend 950'), (194, 45, 'RMSNorm'), (169, 19, '七种算子编程语言'), (157, 19, '横向对比综合报告')]:
            canvas.setFont('ReportCN', size)
            canvas.drawString(18 * mm, position * mm, value)
        for offset, number, label in [(0, '07', '语言家族'), (61, '08', '实现点'), (122, '06', '开发体验维度')]:
            canvas.setFillColor(colors.HexColor(TEAL))
            canvas.setFont('ReportCN', 28)
            canvas.drawString((18 + offset) * mm, 108 * mm, number)
            canvas.setFont('ReportCN', 10)
            canvas.setFillColor(colors.HexColor(GRAY))
            canvas.drawString((18 + offset) * mm, 98 * mm, label)
        canvas.setStrokeColor(colors.HexColor('#D5DEE8'))
        canvas.line(18 * mm, 87 * mm, 192 * mm, 87 * mm)
        canvas.setFont('ReportCN', 10)
        canvas.setFillColor(colors.HexColor(INK))
        for index, value in enumerate(['评测平台  Ascend950PR_9589 · CANN 9.2.0', '性能数据  2026-09-30 冻结快照', 'GE补充验证  2026-10-21 — 2026-10-22', f'文档版本  V1.0  |  排版生成 {date.today().isoformat()}']):
            canvas.drawString(18 * mm, (74 - index * 8) * mm, value)
        canvas.setFont('ReportCN', 8)
        canvas.setFillColor(colors.HexColor(GRAY))
        canvas.drawString(18 * mm, 23 * mm, '依据项目仓库材料编制 · 非厂商官方认证或产品能力承诺')
        canvas.restoreState()

    def body_page(canvas, doc):
        canvas.saveState()
        canvas.setFont('ReportCN', 8)
        canvas.setFillColor(colors.HexColor(GRAY))
        canvas.drawString(18 * mm, 284 * mm, 'ASCEND 950 / RMSNORM 跨语言评测')
        canvas.drawRightString(192 * mm, 284 * mm, '综合技术报告 V1.0')
        canvas.setStrokeColor(colors.HexColor('#CAD6E2'))
        canvas.line(18 * mm, 280 * mm, 192 * mm, 280 * mm)
        canvas.line(18 * mm, 16 * mm, 192 * mm, 16 * mm)
        canvas.drawString(18 * mm, 11 * mm, '性能冻结 2026-09-30 | GE补充 2026-10-22')
        canvas.drawRightString(192 * mm, 11 * mm, f'{doc.page - 1:02d}')
        canvas.restoreState()

    def frame():
        return Frame(18 * mm, 21 * mm, WIDTH, 253 * mm, leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)

    document.addPageTemplates([PageTemplate(id='Cover', frames=[frame()], onPage=cover), PageTemplate(id='Body', frames=[frame()], onPage=body_page)])
    story = [Spacer(1, 1), NextPageTemplate('Body'), PageBreak(), Paragraph('阅读说明与目录', styles['h1'])]
    story.append(Paragraph('正文依据项目README完整整理，保留数据、六张图表与分析框架；附录C独立补充GE验证。正式排版不代表厂商背书或独立第三方审计。', styles['quote']))
    if blocks[0][0] == 'quote':
        story.append(Paragraph(inline(blocks[0][1]), styles['note']))
    story.append(Paragraph('建议先阅读执行摘要和场景化选型，再并列考察性能、工程成本与实现代表性；部署接入相关结论另见附录C。', styles['body']))
    toc = TableOfContents()
    toc.levelStyles = [ParagraphStyle('TOC1', fontName='ReportCN', fontSize=10, leading=16, spaceBefore=7), ParagraphStyle('TOC2', fontName='ReportCN', fontSize=8.5, leading=13, leftIndent=12, spaceBefore=3)]
    toc.dotsMinLevel = 0
    story.extend([Spacer(1, 8), toc])
    figure_index = table_index = heading_index = 0
    for block in blocks:
        if block is blocks[0] and block[0] == 'quote':
            continue
        kind = block[0]
        if kind == 'heading':
            level, text = block[1:]
            if level == 1 or re.match(r'^6\.[135] ', text):
                story.append(PageBreak())
            heading_index += 1
            paragraph = Paragraph(inline(text), styles['h1' if level == 1 else 'h2'])
            paragraph.report_level = min(level - 1, 1)
            paragraph.report_anchor = f'section_{heading_index}'
            story.append(paragraph)
        elif kind == 'table':
            table_index += 1
            rows = block[1]
            cell_style = styles['small' if len(rows[0]) >= 7 else 'cell']
            values = [[Paragraph(inline(value), styles['header'] if row_index == 0 else cell_style) for value in row] for row_index, row in enumerate(rows)]
            table = Table(values, colWidths=widths(rows), repeatRows=1, hAlign='LEFT')
            table.spaceAfter = 12
            table.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(NAVY)), ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F3F6F9')]), ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('LINEBELOW', (0, 0), (-1, 0), 0.7, colors.HexColor(TEAL)), ('LINEBELOW', (0, 1), (-1, -1), 0.35, colors.HexColor('#DAE2EA')), ('LEFTPADDING', (0, 0), (-1, -1), 5), ('RIGHTPADDING', (0, 0), (-1, -1), 5), ('TOPPADDING', (0, 0), (-1, -1), 4), ('BOTTOMPADDING', (0, 0), (-1, -1), 4)]))
            caption = Paragraph(f'表 {table_index}  {TABLE_TITLES[table_index - 1]}', styles['note'])
            caption.keepWithNext = True
            story.extend([caption, table])
        elif kind == 'image':
            figure_index += 1
            title, filename = block[1:]
            with PILImage.open(HERE / filename) as image:
                image_width, image_height = image.size
            figure_width = WIDTH * (0.88 if filename == '04_experience_heatmap.png' else 1)
            story.append(KeepTogether([Image(str(HERE / filename), width=figure_width, height=figure_width * image_height / image_width), Paragraph(f'图 {figure_index}  {title}', styles['caption']), Paragraph(FIGURE_NOTES[filename], styles['note'])]))
        elif kind == 'code':
            story.append(Paragraph(escape(block[1]).replace('\n', '<br/>'), styles['code']))
        else:
            story.append(Paragraph(('• ' if kind == 'bullet' else '') + inline(block[1]), styles['quote' if kind == 'quote' else 'body']))
    document.multiBuild(story)


def word_inline(paragraph, text):
    for token in re.split(r'(\*\*.*?\*\*|`[^`]+`)', clean(text)):
        run = paragraph.add_run(token[2:-2] if token.startswith('**') else token[1:-1] if token.startswith('`') else token)
        if token.startswith('**'):
            run.bold = True
        if token.startswith('`'):
            run.font.color.rgb = RGBColor.from_string(TEAL[1:])


def shade(element, color):
    shading = OxmlElement('w:shd')
    shading.set(qn('w:fill'), color.lstrip('#'))
    element.append(shading)


def make_docx(blocks, path):
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Cm(21), Cm(29.7)
    section.top_margin, section.bottom_margin = Cm(2.1), Cm(2)
    section.left_margin = section.right_margin = Cm(1.8)
    section.header_distance = section.footer_distance = Cm(0.8)
    section.different_first_page_header_footer = True
    for name, size, bold, color in [('Normal', 10, False, INK), ('Title', 32, True, NAVY), ('Subtitle', 17, True, TEAL), ('Heading 1', 19, True, NAVY), ('Heading 2', 12.5, True, TEAL), ('Heading 3', 11, True, NAVY), ('Caption', 9, False, GRAY), ('List Bullet', 10, False, INK)]:
        style = document.styles[name]
        style.font.name, style.font.size, style.font.bold = 'Calibri', Pt(size), bold
        style.font.color.rgb = RGBColor.from_string(color[1:])
        style.element.get_or_add_rPr().get_or_add_rFonts().set(qn('w:eastAsia'), '微软雅黑')
        style.paragraph_format.space_after = Pt(7)
        style.paragraph_format.line_spacing = 1.3
    header = section.header.paragraphs[0]
    header.text = 'ASCEND 950 / RMSNORM 跨语言评测                                  综合技术报告 V1.0'
    for run in header.runs:
        run.font.size = Pt(8)
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    footer.add_run('性能冻结 2026-09-30 | GE补充 2026-10-22     ·     ')
    field = OxmlElement('w:fldSimple')
    field.set(qn('w:instr'), 'PAGE')
    footer._p.append(field)
    for run in footer.runs:
        run.font.size = Pt(8)
    document.core_properties.title = 'Ascend 950 RMSNorm 七语言横向对比综合报告'
    document.core_properties.author = 'RMSNorm跨语言评测项目'
    document.add_paragraph('\n\n')
    document.add_paragraph('算子技术评测 / COMPARATIVE TECHNICAL REPORT', style='Subtitle')
    document.add_paragraph('Ascend 950\nRMSNorm', style='Title')
    document.add_paragraph('七种算子编程语言\n横向对比综合报告', style='Subtitle')
    document.add_paragraph('\n')
    metrics = document.add_table(rows=1, cols=3)
    for cell, value in zip(metrics.rows[0].cells, ['07\n语言家族', '08\n实现点', '06\n开发体验维度']):
        shade(cell._tc.get_or_add_tcPr(), PALE)
        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
        run = cell.paragraphs[0].add_run(value)
        run.font.size = Pt(17)
        run.font.color.rgb = RGBColor.from_string(TEAL[1:])
    document.add_paragraph('\n评测平台：Ascend950PR_9589 / CANN 9.2.0\n性能数据：2026-09-30 冻结快照\nGE补充验证：2026-10-21至2026-10-22\n' + f'文档版本：V1.0 / 排版生成：{date.today().isoformat()}')
    document.add_paragraph('依据项目仓库材料编制；非厂商官方认证或产品能力承诺。', style='Caption')
    document.add_page_break()
    document.add_heading('阅读说明与目录', level=1)
    document.add_paragraph('正文完整保留原综合报告的数据、六张图表与分析框架；附录C独立补充GE验证。正式排版不表示厂商背书或独立第三方审计。')
    if blocks[0][0] == 'quote':
        document.add_paragraph(plain(blocks[0][1]), style='Caption')
    document.add_paragraph('本目录可点击跳转；Word导航窗格同时保留章节层级。')
    for index, heading in enumerate(block for block in blocks if block[0] == 'heading'):
        if heading[1] != 1:
            continue
        paragraph = document.add_paragraph()
        link = OxmlElement('w:hyperlink')
        link.set(qn('w:anchor'), f'section_{index}')
        run = OxmlElement('w:r')
        text = OxmlElement('w:t')
        text.text = plain(heading[2])
        run.append(text)
        link.append(run)
        paragraph._p.append(link)
    heading_index, figure_index, table_index = -1, 0, 0
    for block in blocks:
        if block is blocks[0] and block[0] == 'quote':
            continue
        kind = block[0]
        if kind == 'heading':
            heading_index += 1
            level, text = block[1:]
            if level == 1 or re.match(r'^6\.[135] ', text):
                document.add_page_break()
            paragraph = document.add_heading(plain(text), level=min(level, 3))
            start, end = OxmlElement('w:bookmarkStart'), OxmlElement('w:bookmarkEnd')
            start.set(qn('w:id'), str(heading_index))
            start.set(qn('w:name'), f'section_{heading_index}')
            end.set(qn('w:id'), str(heading_index))
            paragraph._p.insert(0, start)
            paragraph._p.append(end)
        elif kind == 'table':
            table_index += 1
            rows = block[1]
            caption = document.add_paragraph(f'表 {table_index}  {TABLE_TITLES[table_index - 1]}', style='Caption')
            caption.paragraph_format.keep_with_next = True
            table = document.add_table(rows=0, cols=len(rows[0]))
            table.alignment, table.autofit = WD_TABLE_ALIGNMENT.CENTER, False
            for column, width in zip(table.columns, widths(rows)):
                column.width = Cm(width / mm / 10)
            for row_index, values in enumerate(rows):
                row = table.add_row()
                row._tr.get_or_add_trPr().append(OxmlElement('w:cantSplit'))
                if row_index == 0:
                    row._tr.get_or_add_trPr().append(OxmlElement('w:tblHeader'))
                for cell, value, width in zip(row.cells, values, widths(rows)):
                    cell.width = Cm(width / mm / 10)
                    shade(cell._tc.get_or_add_tcPr(), NAVY if row_index == 0 else '#F3F6F9' if row_index % 2 == 0 else '#FFFFFF')
                    paragraph = cell.paragraphs[0]
                    paragraph.paragraph_format.space_before = Pt(4)
                    paragraph.paragraph_format.space_after = Pt(4)
                    paragraph.paragraph_format.line_spacing = 1.15
                    word_inline(paragraph, value)
                    for run in paragraph.runs:
                        run.font.size = Pt(7.5 if len(values) >= 7 else 8.5)
                        if row_index == 0:
                            run.bold = True
                            run.font.color.rgb = RGBColor(255, 255, 255)
            document.add_paragraph()
        elif kind == 'image':
            figure_index += 1
            title, filename = block[1:]
            paragraph = document.add_paragraph()
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            paragraph.paragraph_format.keep_with_next = True
            paragraph.add_run().add_picture(str(HERE / filename), width=Cm(15.3 if filename == '04_experience_heatmap.png' else 17.4))
            caption = document.add_paragraph(f'图 {figure_index}  {title}', style='Caption')
            caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
            caption.paragraph_format.keep_with_next = True
            document.add_paragraph(FIGURE_NOTES[filename], style='Caption')
        else:
            paragraph = document.add_paragraph(style='List Bullet' if kind == 'bullet' else None)
            word_inline(paragraph, block[1])
            if kind in ('quote', 'code'):
                shade(paragraph._p.get_or_add_pPr(), PALE)
                paragraph.paragraph_format.left_indent = Cm(0.2)
                for run in paragraph.runs:
                    run.font.size = Pt(9 if kind == 'quote' else 8)
    document.save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=HERE / '正式报告')
    parser.add_argument('--font', type=Path, default=HERE.parent / '横向对比帕累托图/wqy-microhei.ttc')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    blocks = parse((HERE / 'README.md').read_text(encoding='utf-8')) + ge_appendix()
    outputs = [args.output / f'{NAME}.docx', args.output / f'{NAME}.pdf']
    make_docx(blocks, outputs[0])
    make_pdf(blocks, outputs[1], args.font)
    sources = [HERE / 'README.md', HERE / 'GE图模式验证结论.md', HERE / 'comparison_data.json'] + [HERE / block[2] for block in blocks if block[0] == 'image']
    manifest = {'version': '1.0', 'generated': date.today().isoformat(), 'performance_snapshot': '2026-09-30', 'ge_supplement': '2026-10-21 / 2026-10-22', 'figures': sum(block[0] == 'image' for block in blocks), 'tables': sum(block[0] == 'table' for block in blocks), 'sources': {str(path.relative_to(HERE.parent)): sha256(path.read_bytes()).hexdigest() for path in sources}, 'outputs': {path.name: sha256(path.read_bytes()).hexdigest() for path in outputs}, 'notes': ['Word与PDF使用同一内容模型，独立排版，分页可能不同。', 'PDF嵌入中文字体；Word采用微软雅黑/Calibri。', '原始README及XLSX未修改。']}
    (args.output / '报告生成清单.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8')
    for path in outputs:
        print(path)
    print(f'图表：{manifest["figures"]}张图 / {manifest["tables"]}张表')


if __name__ == '__main__':
    main()
