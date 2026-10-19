import asyncio
import unittest
from unittest.mock import patch
from pydantic import ValidationError
from agent.image_recognition import ImageExtraction
from agent.image_retrieval import CandidateRequest, eligible_products, search_candidates
from agent.image_catalog import load_real_products,public_product

class CandidateTests(unittest.TestCase):
 def setUp(self):self.products=load_real_products()
 def test_ten_products_unknown_fields_and_private_paths(self):
  self.assertEqual(len(self.products),30)
  self.assertEqual(sum(p['category']=='奶瓶' for p in self.products),10)
  self.assertEqual(sum(p['category']=='炒锅' for p in self.products),10)
  self.assertEqual(sum(p['category']=='奶锅' for p in self.products),10)
  self.assertEqual(self.products[0]['specs']['capacity_ml'],'120')
  self.assertEqual(self.products[1]['specs']['capacity_ml'],'125')
  for p in self.products:
   self.assertIsNone(p['price']);self.assertNotIn('photo_reference',public_product(p))
 def test_clear_without_text_and_no_guessed_identity(self):
  e=ImageExtraction(status='describable',visible_text='',appearance_description='蓝色瓶环')
  self.assertIsNone(e.model);self.assertEqual(e.specs,{})
  with self.assertRaises(ValidationError):ImageExtraction(status='describable',visible_text='',appearance_description='瓶',model={'value':'ABC','evidence':'ABC'})
 def test_hard_identity_and_specs_never_relaxed(self):
  for q in [CandidateRequest(description='瓶',model='UNKNOWN'),CandidateRequest(description='瓶',brand='贝亲'),CandidateRequest(description='瓶',specs={'capacity_ml':'999'}),CandidateRequest(description='瓶',barcode='123')]:
   self.assertEqual(search_candidates(q,self.products)['status'],'not_found')
  q=CandidateRequest(description='瓶',brand='新安怡',specs={'capacity_ml':'120'})
  self.assertEqual(len(eligible_products(q,self.products)),2)
 def test_ambiguous_image_stops_before_search(self):
  for status in ['multiple','unreadable','unrelated']:
   r=search_candidates(CandidateRequest(description='瓶',image_status=status),self.products,retriever=lambda *a,**k:self.fail('search forbidden'))
   self.assertEqual(r['status'],'insufficient')
 def test_aggregation_top_five_sources_and_no_exact(self):
  def retrieve(*args,**kwargs):
   rows=[]
   for i,p in enumerate(self.products):
    rows.append(dict(product_id=p['product_id'],field='appearance',text=p['appearance_description'],retrieval_score=1.0,rerank_score=10-i))
   return {'sources':rows[:8],'ranked_candidates':rows}
  r=search_candidates(CandidateRequest(description='蓝色瓶环'),self.products,retrieve)
  self.assertEqual(len(r['candidates']),5);self.assertEqual(r['status'],'candidates')
  self.assertEqual(r['candidates'][0]['evidence'][0]['source_type'],'provided_photo_observation')
  self.assertIsNone(r['candidates'][0]['evidence'][0]['source_url'])
 def test_selection_validates_id_and_calls_scoped_tool(self):
  from test_query_understanding import request
  from tools.agent_tools import ToolResult
  with patch('backend.image_search.REGISTRY.invoke',return_value=ToolResult(status='success',data={'sources':[]})) as call:
   status,data=asyncio.run(request('/agent/image/select',{'product_id':self.products[0]['product_id']}))
   self.assertEqual(status,200);self.assertEqual(data['status'],'user_selected');self.assertEqual(call.call_args.args[1]['product_id'],self.products[0]['product_id'])
  status,_=asyncio.run(request('/agent/image/select',{'product_id':'REAL_UNKNOWN'}));self.assertEqual(status,404)
 def test_candidates_api_and_bad_input(self):
  from test_query_understanding import request
  with patch('backend.image_search.search_candidates',return_value={'status':'candidates','message':'test','candidates':[]}):
   self.assertEqual(asyncio.run(request('/agent/image/candidates',{'description':'白色瓶环'}))[0],200)
  self.assertEqual(asyncio.run(request('/agent/image/candidates',{'description':''}))[0],422)

 def test_cross_product_vectors_respect_eligible_scope_and_stale_index(self):
  import tempfile,json
  from pathlib import Path
  from rag.vector_knowledge import build,retrieve
  from agent.image_catalog import knowledge_documents,VERSION
  from tests.test_enriched_rag import Encoder
  from tests.test_chunk_experiment import CharTokenizer
  from retrieval.vector_search import VectorUnavailable
  with tempfile.TemporaryDirectory() as directory:
   path=Path(directory);catalog=path/'catalog.json';db=path/'knowledge.sqlite3'
   products=self.products[:2];catalog.write_text(json.dumps(products),encoding='utf-8')
   build(products,path=db,encoder=Encoder(),tokenizer=CharTokenizer(),catalog_path=catalog,document_factory=knowledge_documents,generation_version=VERSION,synthetic=False)
   r=retrieve(None,'蓝色',use_rerank=False,path=db,query_encoder=Encoder(),catalog_path=catalog,generation_version=VERSION,synthetic=False,eligible_ids={products[1]['product_id']})
   self.assertTrue(r['sources']);self.assertTrue(all(x['product_id']==products[1]['product_id'] for x in r['candidates']))
   catalog.write_text('[]',encoding='utf-8')
   with self.assertRaises(VectorUnavailable):retrieve(None,'瓶',path=db,catalog_path=catalog,generation_version=VERSION,synthetic=False,eligible_ids={products[1]['product_id']})
 def test_two_visible_objects_cannot_be_labeled_ready(self):
  import json
  from agent.image_recognition import recognize
  from retrieval.llm import LLMRecall
  from test_image_search import photo,extraction
  data=extraction()|{'scene_object_count':2,'appearance_description':'两只瓶子'}
  c=LLMRecall(api_key='test',transport=lambda _: {'choices':[{'message':{'content':json.dumps(data)}}]})
  r=recognize(photo(),c)['extraction'];self.assertEqual(r['status'],'multiple');self.assertEqual(r['specs'],{})
