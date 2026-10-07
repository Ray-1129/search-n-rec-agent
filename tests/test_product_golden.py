import json,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from evaluation.product_golden import build,validate,read,write,evidence_metrics,human_ndcg,sha
from evaluation.product_golden_runner import run,export_qrels,generate_answers
from tests.test_chunk_experiment import CharTokenizer

class Encoder:
    model=SimpleNamespace(max_seq_length=512,tokenizer=lambda texts,**kw:{'input_ids':[[0]*len(t) for t in texts] if isinstance(texts,list) else [0]*len(texts)})
    def encode_documents(self,texts):return np.array([[1.,1.+len(t)%5] for t in texts])
    def encode_query(self,q):return np.array([[1.,1.]])

class GoldenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory();cls.base=Path(cls.tmp.name)/'base';cls.manifest=build(cls.base)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def test_quotas_and_review_status(self):
        ds,qs,m=validate(self.base)
        self.assertEqual(len(ds),140);self.assertEqual(len(qs),60)
        self.assertEqual(sum(q['split']=='test' for q in qs),18)
        self.assertTrue(all(q['review']['status']=='pending' for q in qs))
        batch=[q for q in qs if q['question_id'] in m['calibration_question_ids']]
        self.assertEqual(len(batch),12);self.assertTrue(all(q['split']=='dev' for q in batch))
        self.assertEqual(len({q['question_type'] for q in batch}),5)
    def test_no_overwrite(self):
        with self.assertRaises(ValueError):build(self.base)
    def test_alternatives_and_required_groups(self):
        e=lambda d,a,b:dict(doc_id=d,start=a,end=b)
        q={'evidence_groups':[{'alternatives':[e('a',0,4),e('b',2,6)]},{'alternatives':[e('a',8,12)]}]}
        self.assertEqual(evidence_metrics(q,[e('b',2,6)])['evidence_recall'],.5)
        self.assertEqual(evidence_metrics(q,[e('b',2,4),e('b',4,6),e('a',8,12)])['complete_evidence'],1)
        self.assertEqual(evidence_metrics(q,[e('other',0,99)])['evidence_recall'],0)
        self.assertIsNone(evidence_metrics({'evidence_groups':[]},[])['evidence_recall'])
    def test_unjudged_is_not_irrelevant(self):
        pool=[{'chunk_id':'a'},{'chunk_id':'b'}];rev=dict(status='approved',reviewer='UNIT TEST ONLY',reviewed_at='2000-01-01')
        with self.assertRaises(ValueError):human_ndcg({},pool,pool,{'a':dict(grade=3,review=rev)})
        labels={'a':dict(grade=3,review=rev),'b':dict(grade=0,review=rev)}
        self.assertEqual(human_ndcg({},pool,pool,labels),1)
        self.assertLess(human_ndcg({},pool[::-1],pool,labels),1)
    def test_span_and_scope_rejected(self):
        import shutil
        with tempfile.TemporaryDirectory() as td:
            b=Path(td)/'b';shutil.copytree(self.base,b);qs=read(b/'questions.draft.jsonl')
            qs[0]['evidence_groups'][0]['alternatives'][0]['quote']='wrong';write(b/'questions.draft.jsonl',qs)
            with self.assertRaisesRegex(ValueError,'span'):validate(b)
    def test_draft_retrieval_and_rerank_same_pool(self):
        with tempfile.TemporaryDirectory() as td:
            a=run(self.base,[128],Path(td)/'base.json',allow_draft=True,enc=Encoder(),tok=CharTokenizer())
            b=run(self.base,[128],Path(td)/'rank.json',rerank=True,allow_draft=True,enc=Encoder(),tok=CharTokenizer(),scorer=SimpleNamespace(score_texts=lambda q,t,**kw:list(range(len(t)))))
            self.assertEqual(len(a['records']),42)
            for x,y in zip(a['records'],b['records']):
                self.assertEqual([c['chunk_id'] for c in x['candidates']],[c['chunk_id'] for c in y['candidates']])
                self.assertLessEqual(x['metrics']['budget_context_tokens'],1024)
                self.assertTrue(all(c['doc_id'].startswith(x['product_id']+':') for c in x['sources']))
            export_qrels(a,Path(td)/'qrels.jsonl');labels=read(Path(td)/'qrels.jsonl')
            self.assertTrue(all(x['grade'] is None and x['review']['status']=='pending' for x in labels))
    def test_draft_test_forbidden(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError,'draft test'):run(self.base,[128],Path(td)/'test.json',split='test',allow_draft=True,enc=Encoder(),tok=CharTokenizer())
        self.assertFalse((self.base/'test.started.json').exists())
    def test_no_formal_run_without_review(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises((ValueError,FileNotFoundError)):run(self.base,[128],Path(td)/'x.json',enc=Encoder(),tok=CharTokenizer())

    def reviewed_fixture(self,path):
        import shutil
        shutil.copytree(self.base,path)
        qs=read(path/'questions.draft.jsonl')
        for q in qs:q['review']=dict(status='approved',reviewer='UNIT TEST FIXTURE NOT A HUMAN LABEL',reviewed_at='2000-01-01')
        write(path/'questions.golden.jsonl',qs)
        (path/'golden.manifest.json').write_text(json.dumps({'questions_sha256':sha((path/'questions.golden.jsonl').read_bytes())}),encoding='utf-8')
        return qs
    def test_test_selection_consumed_once(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'reviewed';self.reviewed_fixture(path)
            m=json.loads((path/'manifest.json').read_text(encoding='utf-8'))
            selection=dict(questions_sha256=sha((path/'questions.golden.jsonl').read_bytes()),corpus_sha256=m['documents_sha256'],sizes=[128],rerank=False)
            (path/'selection.freeze.json').write_text(json.dumps(selection),encoding='utf-8')
            r=run(path,[128],Path(td)/'test.json',split='test',enc=Encoder(),tok=CharTokenizer())
            self.assertEqual(len(r['records']),18)
            with self.assertRaises(FileExistsError):run(path,[128],Path(td)/'test-again.json',split='test',enc=Encoder(),tok=CharTokenizer())
    def test_blind_answers_hide_chunk_config(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'reviewed';self.reviewed_fixture(path)
            r=run(path,[128],Path(td)/'dev.json',enc=Encoder(),tok=CharTokenizer());r['records']=r['records'][:1]
            def transport(payload):
                ev=json.loads(payload['messages'][1]['content'])['evidence']
                self.assertEqual(len(ev),4)
                answer={'status':'answered','claims':[{'text':'Unit test only','citations':[{'source_id':ev[0]['source_id'],'quote':ev[0]['text'][:10]}]}]}
                return {'choices':[{'finish_reason':'stop','message':{'content':json.dumps(answer)}}]}
            c=SimpleNamespace(check_configuration=lambda:None,model='unit-test',is_deepseek=False,transport=transport)
            generate_answers(path,r,Path(td)/'answers',c)
            blind=read(Path(td)/'answers/answers.blind.jsonl')[0]
            self.assertNotIn('size',blind);self.assertEqual(blind['answer']['claims'][0]['citations'][0]['source_id'],'E1')
            self.assertIsNone(blind['correct_complete'])

    def test_posthoc_qrels_without_rerunning_test(self):
        from evaluation.product_golden_runner import attach_qrels
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'reviewed';self.reviewed_fixture(path)
            r=run(path,[128],Path(td)/'dev.json',enc=Encoder(),tok=CharTokenizer())
            labels=[]
            for row in r['records']:
                for c in row['pool']:
                    labels.append(dict(questions_sha256=r['questions_sha256'],question_id=row['question_id'],size=128,chunk_id=c['chunk_id'],grade=0,review=dict(status='approved',reviewer='UNIT TEST ONLY',reviewed_at='2000-01-01')))
            res=attach_qrels(path,r,labels,Path(td)/'scored.json')
            self.assertTrue(all(x['metrics']['qrels_complete'] for x in res['records']))
            self.assertTrue(all(x['metrics']['ndcg_human'] is None for x in res['records']))

    def test_material_equivalent_sources_are_both_gold(self):
        _,qs,_=validate(self.base)
        q=next(q for q in qs if q['question_type']=='single_fact' and '材质' in q['question'])
        self.assertEqual({e['doc_id'].split(':')[-1] for e in q['evidence_groups'][0]['alternatives']},{'faq','material'})
