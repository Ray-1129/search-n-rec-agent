"""Persistent deduplicated SQLite chunk vectors, exact product-filtered FAISS search."""
import hashlib,json,sqlite3,os,tempfile,math
from contextlib import closing
from functools import lru_cache
from pathlib import Path
import numpy as np
from retrieval.catalog import ROOT,PRODUCTS,load_products,fingerprint
from retrieval.vector_search import TextEncoder,normalized,faiss_module,VectorUnavailable,MODEL_ID,MODEL_REVISION,QUERY_INSTRUCTION
from evaluation.chunk_experiment import chunk_document,load_tokenizer
from rag.enrichment import documents,VERSION
from ranking.reranker import get_reranker,RerankerUnavailable
DB=ROOT/'data/rag/knowledge.sqlite3'

def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    return h.hexdigest()

def build(products,path=DB,encoder=None,tokenizer=None,size=256,*,catalog_path=PRODUCTS,document_factory=documents,generation_version=VERSION,synthetic=True):
    if not products or len({p['product_id'] for p in products})!=len(products):raise ValueError('Unique nonempty products required')
    encoder=encoder or TextEncoder();tokenizer=tokenizer or load_tokenizer()
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent,suffix='.sqlite3');os.close(fd)
    cached={}
    if path.exists():
        with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as old:
            manifest=json.loads(old.execute('SELECT value FROM meta WHERE key="manifest"').fetchone()[0])
            if manifest['embedding_model']==MODEL_ID and manifest['embedding_revision']==MODEL_REVISION:
                cached=dict(old.execute('SELECT id,vector FROM content WHERE vector IS NOT NULL'))
    con=sqlite3.connect(tmp)
    try:
        con.executescript('CREATE TABLE content(id TEXT PRIMARY KEY,text TEXT NOT NULL,vector BLOB); CREATE TABLE chunks(source_id TEXT PRIMARY KEY,product_id TEXT,field TEXT,content_id TEXT,start INTEGER,end INTEGER,tokens INTEGER); CREATE INDEX product_chunks ON chunks(product_id); CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT);')
        count=0
        for p in products:
            for doc in document_factory(p):
                for i,c in enumerate(chunk_document(dict(doc,doc_id=p['product_id']+':'+doc['field']),tokenizer,size)):
                    cid=hashlib.sha256(c['text'].encode()).hexdigest()
                    con.execute('INSERT OR IGNORE INTO content VALUES(?,?,?)',(cid,c['text'],cached.get(cid)))
                    con.execute('INSERT INTO chunks VALUES(?,?,?,?,?,?,?)',(p['product_id']+':knowledge:'+doc['field']+':'+str(i),p['product_id'],doc['field'],cid,c['start'],c['end'],c['tokens']))
                    count+=1
        con.commit(); rows=con.execute('SELECT id,text FROM content WHERE vector IS NULL ORDER BY id').fetchall()
        print(json.dumps({'stage':'embedding','products':len(products),'chunks':count,'unique_texts':len(rows)}),flush=True)
        dimension=512
        for start in range(0,len(rows),128):
            batch=rows[start:start+128]; texts=[x[1] for x in batch]
            if any(len(x)>encoder.model.max_seq_length for x in encoder.model.tokenizer(texts,truncation=False)['input_ids']):raise ValueError('Embedding input exceeds model limit')
            vectors=normalized(encoder.encode_documents(texts),len(batch));dimension=vectors.shape[1]
            con.executemany('UPDATE content SET vector=? WHERE id=?',[(v.tobytes(),r[0]) for v,r in zip(vectors,batch)])
            if start%1024==0:print(json.dumps({'encoded':min(start+128,len(rows)),'total':len(rows)}),flush=True)
        meta=dict(format_version=1,generation_version=generation_version,products=len(products),chunks=count,unique_texts=con.execute('SELECT count(*) FROM content').fetchone()[0],dimension=dimension,chunk_size=size,overlap=0,embedding_model=MODEL_ID,embedding_revision=MODEL_REVISION,catalog_fingerprint=fingerprint(products) if synthetic else digest(catalog_path),catalog_file_sha256=digest(catalog_path),synthetic=synthetic)
        con.execute('INSERT INTO meta VALUES(?,?)',('manifest',json.dumps(meta)));con.commit();con.close();os.replace(tmp,path)
        return meta
    finally:
        con.close()
        if os.path.exists(tmp):os.unlink(tmp)

@lru_cache(maxsize=1)
def encoder():return TextEncoder()
@lru_cache(maxsize=2)
def catalog_hash(stamp):return digest(PRODUCTS)

def retrieve(product_id,question,candidate_k=20,top_k=4,use_rerank=True,path=DB,query_encoder=None,scorer=None,*,catalog_path=PRODUCTS,generation_version=VERSION,synthetic=True,eligible_ids=None):
    if not 1<=top_k<=8 or not top_k<=candidate_k<=50:raise ValueError('Require top_k <= candidate_k <= 50')
    path=Path(path)
    if not path.exists():raise VectorUnavailable('Run python -m tools.prepare_product_knowledge')
    with closing(sqlite3.connect(path.as_uri()+'?mode=ro',uri=True)) as con:
        meta=json.loads(con.execute('SELECT value FROM meta WHERE key="manifest"').fetchone()[0])
        stamp=Path(catalog_path).stat()
        catalog_digest=catalog_hash((stamp.st_mtime_ns,stamp.st_size)) if Path(catalog_path)==PRODUCTS else digest(catalog_path)
        if meta['embedding_model']!=MODEL_ID or meta['embedding_revision']!=MODEL_REVISION or meta['generation_version']!=generation_version or meta['catalog_file_sha256']!=catalog_digest or meta.get('synthetic',True)!=synthetic:
            raise VectorUnavailable('Stale knowledge index; rebuild required')
        rows=con.execute('SELECT c.source_id,c.product_id,c.field,c.start,c.end,c.tokens,t.id,t.text,t.vector FROM chunks c JOIN content t ON c.content_id=t.id WHERE c.product_id=? ORDER BY c.source_id',(product_id,)).fetchall()
        if eligible_ids is not None:
            rows=con.execute('SELECT c.source_id,c.product_id,c.field,c.start,c.end,c.tokens,t.id,t.text,t.vector FROM chunks c JOIN content t ON c.content_id=t.id ORDER BY c.source_id').fetchall()
            rows=[r for r in rows if r[1] in eligible_ids]
    if not rows:raise KeyError(product_id)
    enc=query_encoder or encoder()
    if len(enc.model.tokenizer(QUERY_INSTRUCTION+question,truncation=False)['input_ids'])>enc.model.max_seq_length:raise VectorUnavailable('Question exceeds embedding token limit; shorten it')
    vectors=np.stack([np.frombuffer(r[8],dtype=np.float32) for r in rows])
    faiss=faiss_module();index=faiss.IndexFlatIP(vectors.shape[1]);index.add(vectors)
    scores,ids=index.search(normalized(enc.encode_query(question),1),len(rows))
    ordered=sorted(zip(ids[0].tolist(),scores[0].tolist()),key=lambda x:(-x[1],rows[x[0]][0]))[:candidate_k]
    candidates=[]
    for rank,(i,score) in enumerate(ordered,1):
        r=rows[i];candidates.append(dict(source_id=r[0],product_id=r[1],field=r[2],start=r[3],end=r[4],tokens=r[5],content_sha256=r[6],text=r[7],source_path=str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),source_type='deterministic_synthetic' if synthetic else 'provided_product_document',synthetic=synthetic,retrieval_score=float(score),retrieval_rank=rank))
    result=candidates[:top_k]
    if use_rerank:
        values=(scorer or get_reranker()).score_texts(question,[c['text'] for c in candidates],strict=True)
        if len(values)!=len(candidates) or any(not math.isfinite(float(x)) for x in values):raise RerankerUnavailable('Invalid chunk rerank scores')
        result=[dict(candidates[i],rerank_score=float(values[i]),rerank_rank=j+1) for j,i in enumerate(sorted(range(len(values)),key=lambda i:(-float(values[i]),i))[:top_k])]
    ranked_candidates=sorted([dict(c,rerank_score=float(v)) for c,v in zip(candidates,values)],key=lambda c:(-c['rerank_score'],c['source_id'])) if use_rerank else candidates
    response=dict(sources=result,candidates=candidates,pipeline=[dict(stage='Product scope',product_id=product_id,available_chunks=len(rows)),dict(stage='Vector retrieval',model=MODEL_ID,requested=candidate_k,returned=len(candidates)),dict(stage='Rerank',enabled=use_rerank,model='BAAI/bge-reranker-base' if use_rerank else None,returned=len(result))],index=meta)

    if eligible_ids is not None:response['ranked_candidates']=ranked_candidates
    return response
