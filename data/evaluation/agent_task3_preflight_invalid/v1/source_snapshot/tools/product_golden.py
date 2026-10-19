"""python -m tools.product_golden --help"""
import argparse,json
from pathlib import Path
from evaluation.product_golden import BASE,build,validate,approved,read,write,sha
from evaluation.product_golden_runner import run,export_qrels,generate_answers,summarize_answers,dataset_hash,attach_qrels

def main():
    p=argparse.ArgumentParser();p.add_argument('--base',type=Path,default=BASE);sp=p.add_subparsers(dest='command',required=True)
    for name in ('build','validate','publish'):sp.add_parser(name)
    r=sp.add_parser('retrieve');r.add_argument('--sizes',nargs='+',type=int,default=[128,192,256,384,510]);r.add_argument('--split',choices=['dev','test'],default='dev');r.add_argument('--rerank',action='store_true');r.add_argument('--allow-draft',action='store_true');r.add_argument('--qrels',type=Path);r.add_argument('--output',type=Path,required=True)
    q=sp.add_parser('qrels');q.add_argument('--report',type=Path,required=True);q.add_argument('--output',type=Path,required=True)
    scoring=sp.add_parser('score-qrels');scoring.add_argument('--report',type=Path,required=True);scoring.add_argument('--qrels',type=Path,required=True);scoring.add_argument('--output',type=Path,required=True)
    a=sp.add_parser('answers');a.add_argument('--report',type=Path,required=True);a.add_argument('--output-dir',type=Path,required=True)
    j=sp.add_parser('judge-summary');j.add_argument('--directory',type=Path,required=True)
    f=sp.add_parser('freeze');f.add_argument('--size',type=int,required=True);f.add_argument('--rerank',action='store_true');f.add_argument('--dev-report',type=Path,required=True);f.add_argument('--answer-reviews',type=Path,required=True)
    args=p.parse_args();base=args.base
    if args.command=='build':print(json.dumps(build(base),ensure_ascii=False));return
    if args.command=='validate':
        docs,qs,m=validate(base);print(json.dumps({'questions':len(qs),'reviewed':sum(approved(q['review']) for q in qs),'documents':len(docs),'status':'draft'},ensure_ascii=False));return
    if args.command=='publish':
        docs,qs,m=validate(base)
        if not all(approved(q['review']) for q in qs):raise ValueError('All 60 questions need human approval; never synthesize reviewer identities')
        path=base/'questions.golden.jsonl'
        if path.exists():raise ValueError('Golden version already published; create a new dataset version for corrections')
        write(path,qs)
        (base/'golden.manifest.json').write_text(json.dumps({'questions_sha256':sha(path.read_bytes()),'corpus_sha256':m['documents_sha256']},indent=2),encoding='utf-8')
        validate(base,True);print('Published human-reviewed golden dataset');return
    if args.command=='retrieve':
        result=run(base,args.sizes,args.output,args.split,args.rerank,args.allow_draft,args.qrels);print(json.dumps(result['summaries'],ensure_ascii=False));return
    if args.command=='qrels':export_qrels(json.loads(args.report.read_text(encoding='utf-8')),args.output);return
    if args.command=='score-qrels':attach_qrels(base,json.loads(args.report.read_text(encoding='utf-8')),read(args.qrels),args.output);return
    if args.command=='answers':generate_answers(base,json.loads(args.report.read_text(encoding='utf-8')),args.output_dir);return
    if args.command=='judge-summary':print(json.dumps(summarize_answers(base,args.directory),ensure_ascii=False));return
    if args.command=='freeze':
        _,qs,m=validate(base,True);report=json.loads(args.dev_report.read_text(encoding='utf-8'));summary=summarize_answers(base,args.answer_reviews)
        if report['split']!='dev' or report['questions_sha256']!=dataset_hash(base,True) or report['corpus_sha256']!=m['documents_sha256'] or report['rerank']!=args.rerank:raise ValueError('Matching reviewed development report required')
        rows=[r for r in report['records'] if r['size']==args.size]
        if {r['question_id'] for r in rows}!={q['question_id'] for q in qs if q['split']=='dev'}:raise ValueError('Complete dev evaluation required')
        if any(not r['metrics'].get('qrels_complete') for r in rows):raise ValueError('Complete human qrels required before freeze')
        if not any(s['size']==args.size and s['rerank']==args.rerank and s['n']==42 for s in summary):raise ValueError('42 reviewed dev answers required')
        maps=read(args.answer_reviews/'private_map.jsonl')
        if {r['question_id'] for r in maps if r['size']==args.size and r['rerank']==args.rerank}!={q['question_id'] for q in qs if q['split']=='dev'}:raise ValueError('Answer review must cover exactly the dev questions')
        selection=dict(sizes=[args.size],rerank=args.rerank,questions_sha256=dataset_hash(base,True),corpus_sha256=m['documents_sha256'],dev_report_sha256=sha(args.dev_report.read_bytes()),answer_summary=summary)
        with (base/'selection.freeze.json').open('x',encoding='utf-8') as out:json.dump(selection,out,ensure_ascii=False,indent=2)
        print('Selection frozen; test evaluation allowed once')
if __name__=='__main__':main()
