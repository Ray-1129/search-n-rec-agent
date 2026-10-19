"""Fetch explicitly selected official products; preserve source facts before import."""
import hashlib
import html
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import requests

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'data/real_products/expansion_v4'

def clean(value):
    return ' '.join(html.unescape(re.sub('<[^>]+>', ' ', value)).split())

def fetch(url):
    sku=url.rsplit('/',1)[1].removesuffix('.html')
    if (OUT/(sku+'.json')).exists():
        return json.loads((OUT/(sku+'.json')).read_text(encoding='utf-8'))
    response=requests.get(url,timeout=60);response.raise_for_status();source=response.text
    sku=url.rsplit('/',1)[1].removesuffix('.html')
    attrs={clean(k).rstrip(':'):clean(v) for k,v in re.findall(r'<span class="label">(.*?)</span>\s*<span class="value">(.*?)</span>',source,re.S)}
    title=clean(re.search(r'<h1[^>]*>(.*?)</h1>',source,re.S)[1])
    image=html.unescape(re.search(r'<meta property="og:image" content="([^"]+)"',source)[1])
    picture=requests.get(image,timeout=60);picture.raise_for_status()
    path=OUT/(sku+'.jpg');path.write_bytes(picture.content)
    # Retain exact verified facts, not page boilerplate or shopping claims.
    result=dict(model=sku,title=title,attributes=attrs,source_url=url,image_url=image,
                collected_at='2026-10-18',sha256=hashlib.sha256(picture.content).hexdigest(),
                page_sha256=hashlib.sha256(response.content).hexdigest())
    (OUT/(sku+'.json')).write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    return result

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    urls=json.loads((OUT/'urls.json').read_text(encoding='utf-8'))
    with ThreadPoolExecutor(max_workers=4) as pool:
        for r in pool.map(fetch,urls):print(r['model'],flush=True)

if __name__=='__main__':main()
