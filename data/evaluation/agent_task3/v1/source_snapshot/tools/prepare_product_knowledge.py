"""Build all synthetic product knowledge and local embedding database."""
import argparse,json
from rag.vector_knowledge import build,DB
from retrieval.catalog import load_products

def main():
    p=argparse.ArgumentParser();p.add_argument('--chunk-size',type=int,default=256);a=p.parse_args()
    meta=build(load_products(),size=a.chunk_size)
    (DB.parent/'manifest.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(meta,ensure_ascii=False))
if __name__=='__main__':main()
