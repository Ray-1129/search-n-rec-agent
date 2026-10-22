"""In-memory Word builder for an already selected, checked recommendation list."""
from datetime import datetime, timezone
from io import BytesIO

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from agent.recommendation_content import SPEC_NAMES, price_text, shown
from agent.product_media import image_for

DOCX_TYPE = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
MAX_DOCUMENT_BYTES = 10 * 1024 * 1024


def build_document(content, image_loader=image_for, generated_at=None):
    products = content['products'][:10]
    if not products:
        raise ValueError('没有可以导出的推荐商品。')
    document = Document()
    section = document.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.top_margin = section.bottom_margin = Inches(.7)
    section.left_margin = section.right_margin = Inches(.75)
    for name in ('Normal', 'Title', 'Heading 1', 'Heading 2', 'List Bullet'):
        style = document.styles[name]
        style.font.name = 'Microsoft YaHei'
        style.element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'), 'Microsoft YaHei')
        style.font.color.rgb = RGBColor(0, 0, 0)
        for border in list(style.element.iter(qn('w:pBdr'))):
            border.getparent().remove(border)
    normal = document.styles['Normal']
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.15
    document.styles['Title'].font.size = Pt(24)
    document.styles['Heading 1'].font.size = Pt(15)
    document.styles['Heading 1'].paragraph_format.space_before = Pt(14)
    document.add_paragraph('商品推荐清单', 'Title')
    document.add_paragraph('本清单整理本次搜索返回的商品，保留推荐顺序，方便比较品牌、价格及规格。')
    document.add_paragraph('本次需求  ' + str(content['query']))
    timestamp = generated_at or datetime.now(timezone.utc)
    document.add_paragraph(f"生成时间  {timestamp.strftime('%Y-%m-%d %H:%M UTC')}    商品数量  {len(products)}")
    if any(p.get('is_synthetic') in (True, 'True', 'true', '1') or p.get('synthetic') is True
           or str(p['product_id']).startswith('SIM') for p in products):
        document.add_paragraph('本清单包含项目模拟商品；相关价格与规格仅用于项目演示，不代表实际在售商品。')

    table = document.add_table(rows=1, cols=4)
    table.autofit = False
    widths = (.45, 4.05, 1.15, 1.35)
    for col, width in zip(table.columns, widths):
        col.width = Inches(width)
    for cell, text in zip(table.rows[0].cells, ('序号', '商品名称', '品牌', '价格')):
        cell.text = text
    repeat = OxmlElement('w:tblHeader')
    table.rows[0]._tr.get_or_add_trPr().append(repeat)
    for i, product in enumerate(products, 1):
        for cell, text in zip(table.add_row().cells, (str(i), product.get('title') or product['product_id'],
                                                      product.get('brand') or '暂无品牌', price_text(product))):
            cell.text = text
    from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    for ri, row in enumerate(table.rows):
        for ci, cell in enumerate(row.cells):
            cell.width = Inches(widths[ci])
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            properties = cell._tc.get_or_add_tcPr()
            shading = OxmlElement('w:shd')
            shading.set(qn('w:fill'), 'E9EEF4' if ri == 0 else ('F7F8FA' if ri % 2 == 0 else 'FFFFFF'))
            properties.append(shading)
            margins = OxmlElement('w:tcMar')
            for name in ('top', 'left', 'bottom', 'right'):
                item = OxmlElement('w:' + name)
                item.set(qn('w:w'), '90')
                item.set(qn('w:type'), 'dxa')
                margins.append(item)
            properties.append(margins)
            borders = OxmlElement('w:tcBorders')
            for side in ('top', 'left', 'bottom', 'right'):
                border = OxmlElement('w:' + side)
                for key, value in (('val', 'single'), ('sz', '4'), ('color', 'D9D9D9')):
                    border.set(qn('w:' + key), value)
                borders.append(border)
            properties.append(borders)
            for paragraph in cell.paragraphs:
                paragraph.paragraph_format.space_after = Pt(2)
                paragraph.paragraph_format.keep_with_next = ri == 0
                if ci in (0, 3):
                    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                for run in paragraph.runs:
                    run.font.size = Pt(10)
                    run.bold = ri == 0
    document.add_paragraph('价格为本次推荐结果中的记录；未提供的价格或图片按缺失展示。')
    for i, product in enumerate(products, 1):
        document.add_heading(f"{i}  {product.get('title') or product['product_id']}", level=1)
        metadata = document.add_paragraph(f"商品 ID  {product['product_id']}    品牌  {product.get('brand') or '暂无品牌'}    价格  {price_text(product)}")
        metadata.paragraph_format.keep_with_next = True
        raw = image_loader(product['product_id'])
        if raw:
            from PIL import Image
            with Image.open(BytesIO(raw)) as image:
                ratio = image.width / image.height
            width = min(2.6, 1.4 * ratio)
            picture = document.add_paragraph()
            picture.add_run().add_picture(BytesIO(raw), width=Inches(width))
            picture.paragraph_format.keep_with_next = True
        else:
            document.add_paragraph('暂无商品图片').paragraph_format.keep_with_next = True
        attrs = product.get('attributes') or product.get('specs') or {}
        specifications = [f"{label}  {shown(attrs[key])}" for key, label in SPEC_NAMES.items() if attrs.get(key) is not None]
        document.add_paragraph('关键规格  ' + ('；'.join(specifications[:7]) or '暂无规格资料')).paragraph_format.keep_with_next = True
        reason_list = (product.get('recommendation_reasons') or [])[:3]
        for index, reason in enumerate(reason_list):
            paragraph = document.add_paragraph(reason, style='List Bullet')
            paragraph.paragraph_format.keep_with_next = index < len(reason_list) - 1
    footer = section.footer.paragraphs[0]
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.add_run('商品推荐清单  ·  ')
    page = OxmlElement('w:fldSimple')
    page.set(qn('w:instr'), 'PAGE')
    footer._p.append(page)
    data = BytesIO()
    document.save(data)
    if len(data.getvalue()) > MAX_DOCUMENT_BYTES:
        raise ValueError('文档超过10 MiB，请减少图片大小后重试。')
    return data.getvalue()
