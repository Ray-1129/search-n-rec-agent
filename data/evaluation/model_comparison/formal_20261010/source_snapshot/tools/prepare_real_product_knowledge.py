"""Validate the independent real catalog, then build product-scoped BGE chunks."""
import argparse
import json
from agent.image_catalog import load_real_products, CATALOG, KNOWLEDGE_DB, VERSION, knowledge_documents

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--validate-only', action='store_true')
    args = parser.parse_args()
    products = load_real_products()
    if not products:
        parser.error('真实商品目录为空，请先按 docs/image_recognition.md 填写资料。')
    if args.validate_only:
        print(json.dumps({'products': len(products), 'status': 'valid'}, ensure_ascii=False))
        return
    from rag.vector_knowledge import build
    meta = build(products, path=KNOWLEDGE_DB, catalog_path=CATALOG,
                 document_factory=knowledge_documents, generation_version=VERSION, synthetic=False)
    print(json.dumps(meta, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
