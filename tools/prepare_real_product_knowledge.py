"""Validate the independent real catalog, then build product-scoped BGE chunks."""
import argparse
import json
import os
import shutil
from datetime import datetime, timezone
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
    staging = KNOWLEDGE_DB.with_name('knowledge.staging.sqlite3')
    meta = build(products, path=staging, catalog_path=CATALOG,
                 document_factory=knowledge_documents, generation_version=VERSION, synthetic=False)
    # Verify the staged index against this exact catalog before replacing live data.
    from rag.vector_knowledge import retrieve
    retrieve(products[0]['product_id'], '商品规格', path=staging, catalog_path=CATALOG,
             generation_version=VERSION, synthetic=False, use_rerank=False)
    if KNOWLEDGE_DB.exists():
        backup=KNOWLEDGE_DB.parent/'index_backups'
        backup.mkdir(exist_ok=True)
        stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        shutil.copy2(KNOWLEDGE_DB,backup/(stamp+'.sqlite3'))
        # The current catalog describes the NEW build, not necessarily the old DB.
        shutil.copy2(CATALOG,backup/(stamp+'.build-catalog.json'))
    os.replace(staging,KNOWLEDGE_DB)
    print(json.dumps(meta, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
