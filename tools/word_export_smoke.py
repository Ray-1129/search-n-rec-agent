"""Generate clearly marked local QA documents without running search or models."""
from copy import deepcopy
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw
from agent.recommendation_content import document_content
from agent.recommendation_document import build_document
from agent.product_media import normalize_image
from retrieval.catalog import load_products


def main():
    output = Path('tmp/recommendation_word_qa')
    output.mkdir(parents=True, exist_ok=True)
    products = [p for p in load_products() if p['category'] == '辅食奶锅'][:10]
    image = Image.new('RGB', (640, 360), '#edf1f4')
    draw = ImageDraw.Draw(image)
    draw.rectangle((12, 12, 628, 348), outline='#a6b3ba', width=3)
    draw.text((120, 170), 'TEST FIXTURE - NOT A PRODUCT PHOTO', fill='#293d46')
    raw = BytesIO()
    image.save(raw, 'PNG')
    photo = normalize_image(raw.getvalue())
    for name, n, use_image in [('with_image', 5, True), ('missing_images', 10, False), ('long_text', 5, False)]:
        chosen = deepcopy(products[:n])
        if name == 'long_text':
            chosen[0]['title'] = '排版验收 长名称测试 stainless steel milk pan ' * 6
            chosen[0]['price'] = None
        content = document_content({'results': chosen, 'intent': {'category':'辅食奶锅'}},
                                   '排版验收样例 推荐一个 milk pan 对比品牌价格和规格')
        if name == 'long_text':
            content['products'][0]['recommendation_reasons'] = ['这是用于排版验收的长说明，不是对商品功能或质量的承诺。' * 12]
        loader = lambda pid: photo if use_image and pid == chosen[0]['product_id'] else None
        path = output / (name + '.docx')
        path.write_bytes(build_document(content, image_loader=loader))
        print(path.resolve())


if __name__ == '__main__':
    main()
