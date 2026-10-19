import asyncio
import io
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
from pydantic import ValidationError
from agent.image_recognition import prepare_image, recognize, ImageExtraction, MAX_BYTES, vision_client
from agent.image_catalog import (ConfirmedProduct, RealProduct, match_product, load_real_products,
    spec_value, valid_barcode, knowledge_documents, VERSION)
from retrieval.llm import LLMRecall, LLMResponseError, LLMUnavailable
from tools.agent_tools import ToolResult, ToolError, REGISTRY

def photo(fmt='PNG', size=(30,30)):
    out=io.BytesIO(); Image.new('RGB',size,'white').save(out,format=fmt); return out.getvalue()

def product(pid='REAL_TEST', capacity='240', barcode=''):
    # Test-only identities. Never load these into the real product catalog.
    return RealProduct(product_id=pid, title='测试奶瓶', category='奶瓶', brand='测试牌', model='ABC-1',
        brand_aliases=['TESTCO'], specs={'capacity_ml':capacity,'material':'PPSU'},
        required_specs=['capacity_ml','material'], barcode=barcode,
        documents=[{'title':'测试资料','text':'测试牌 ABC-1 PPSU 奶瓶。容量 '+capacity+'ml。',
                    'source_url':'https://example.com/test-only'}]).model_dump()

def extraction():
    return {'status':'readable','visible_text':'TESTCO ABC-1 240ml PPSU',
        'brand':{'value':'TESTCO','evidence':'TESTCO'},'model':{'value':'ABC-1','evidence':'ABC-1'},
        'specs':{'capacity_ml':{'value':'240','evidence':'240ml'},'material':{'value':'PPSU','evidence':'PPSU'}}}

class RecognitionTests(unittest.TestCase):
    def test_supported_and_resized_without_metadata(self):
        for fmt in ['JPEG','PNG','WEBP']:
            result=Image.open(io.BytesIO(prepare_image(photo(fmt,(2200,30)))))
            self.assertEqual(result.format,'JPEG');self.assertLessEqual(result.width,2048)
            self.assertFalse(result.getexif())
    def test_invalid_file_limits_and_animation(self):
        for raw in [b'',b'not an image',b'x'*(MAX_BYTES+1),photo('GIF'),photo()[:30]]:
            with self.assertRaises(ValueError):prepare_image(raw)
        with self.assertRaises(ValueError):prepare_image(photo(size=(5000,4001)))
        out=io.BytesIO();Image.new('RGB',(10,10),'white').save(out,format='PNG',save_all=True,
            append_images=[Image.new('RGB',(10,10),'red')])
        with self.assertRaises(ValueError):prepare_image(out.getvalue())
    def test_payload_and_visible_facts(self):
        seen=[]
        def transport(payload):
            seen.append(payload)
            return {'choices':[{'finish_reason':'stop','message':{'content':json.dumps(extraction())}}]}
        client=LLMRecall(provider='deepseek',model='test',api_key='test',transport=transport)
        result=recognize(photo(),client)
        self.assertEqual(result['extraction']['brand']['value'],'TESTCO')
        self.assertIn('data:image/jpeg;base64,',seen[0]['messages'][1]['content'][1]['image_url']['url'])
        self.assertEqual(seen[0]['thinking'],{'type':'disabled'})
    def test_invalid_evidence_unknown_specs_and_ambiguous_facts(self):
        for change in [{'brand':{'value':'NEW','evidence':'absent'}}, {'specs':{'price':{'value':'1','evidence':'TESTCO'}}}, {'status':'multiple'}]:
            with self.assertRaises(ValidationError):ImageExtraction.model_validate(extraction()|change)
    def test_invalid_json_and_truncation_fail_closed(self):
        for content,finish in [('bad','stop'),(json.dumps(extraction()),'length')]:
            client=LLMRecall(api_key='test',transport=lambda p:{'choices':[{'finish_reason':finish,'message':{'content':content}}]})
            with self.assertRaises(LLMResponseError):recognize(photo(),client)
    def test_no_key_never_calls_cloud(self):
        client=LLMRecall(api_key='',transport=lambda p:self.fail('must not call'))
        with self.assertRaises(LLMUnavailable):recognize(photo(),client)
    def test_independent_config_and_no_key_leak_to_custom_endpoint(self):
        base={'RECALL_LLM_API_KEY':'default-secret','RECALL_LLM_MODEL':'text-model'}
        with patch('agent.image_recognition.load_config',return_value=base):
            c=vision_client();self.assertEqual(c.api_key,'default-secret');self.assertEqual(c.model,'deepseek-flash')
        with patch('agent.image_recognition.load_config',return_value=base|{'VISION_LLM_URL':'https://example.com/chat'}):
            self.assertEqual(vision_client().api_key,'')

class ExactMatchingTests(unittest.TestCase):
    def setUp(self):self.products=[product(),product('REAL_SECOND','160')]
    def info(self,**kwargs):return ConfirmedProduct(brand='TESTCO',model='ＡＢＣ－１',specs={'capacity_ml':'0.24L','material':'ppsu'},**kwargs)
    def test_normalization_same_variant(self):
        result=match_product(self.info(),self.products)
        self.assertEqual(result['status'],'exact');self.assertEqual(result['product']['product_id'],'REAL_TEST')
    def test_missing_spec_and_ambiguous_variant(self):
        i=ConfirmedProduct(brand='测试牌',model='ABC1')
        self.assertEqual(match_product(i,self.products)['status'],'ambiguous')
        self.assertEqual(match_product(i,[self.products[0]])['status'],'insufficient')
    def test_wrong_spec_unknown_model_no_similarity_exact(self):
        for i in [ConfirmedProduct(brand='TESTCO',model='ABC1',specs={'capacity_ml':'300'}),
                  ConfirmedProduct(brand='TESTCO',model='ABC2',specs={'capacity_ml':'240'}),
                  ConfirmedProduct(brand='TESTCO',model='ABC1',specs={'color':'red'})]:
            self.assertEqual(match_product(i,self.products)['status'],'not_found')
    def test_missing_identity_empty_catalog_invalid_barcode(self):
        self.assertEqual(match_product(ConfirmedProduct(),self.products)['status'],'insufficient')
        self.assertEqual(match_product(ConfirmedProduct(),[])['status'],'catalog_empty')
        self.assertEqual(match_product(ConfirmedProduct(barcode='123'),self.products)['status'],'insufficient')
    def test_gtin_identity_conflict_and_unknown_gtin(self):
        gtin='4006381333931';self.assertTrue(valid_barcode(gtin));self.assertFalse(valid_barcode(gtin[:-1]+'2'))
        p=product(barcode=gtin)
        self.assertEqual(match_product(ConfirmedProduct(barcode=gtin),[p])['status'],'exact')
        self.assertEqual(match_product(ConfirmedProduct(barcode=gtin,specs={'capacity_ml':'160'}),[p])['status'],'not_found')
        self.assertEqual(match_product(ConfirmedProduct(barcode=gtin,brand='wrong'),[p])['status'],'not_found')
        self.assertEqual(match_product(ConfirmedProduct(barcode=gtin),self.products)['status'],'not_found')
    def test_units_do_not_mix(self):
        self.assertEqual(spec_value('size_cm','180mm'),spec_value('size_cm','18cm'))
        self.assertNotEqual(spec_value('capacity_ml','240g'),spec_value('capacity_ml','240ml'))
        self.assertEqual(ConfirmedProduct(barcode='４００ ６３８１３３３９３１').barcode,'4006381333931')
        for specs in [{'capacity_ml':'240g'},{'pack_count':'1.5'},{'size_cm':'0'}]:
            with self.assertRaises(ValidationError):ConfirmedProduct(specs=specs)
    def test_catalog_validation_missing_source_duplicates_and_unknown_price(self):
        self.assertIsNone(self.products[0]['price'])
        with self.assertRaises(ValidationError):RealProduct.model_validate(self.products[0]|{'documents':[]})
        with self.assertRaises(ValidationError):RealProduct.model_validate(self.products[0]|{'required_specs':['color']})
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'catalog.json';path.write_text(json.dumps([self.products[0]]*2),encoding='utf-8')
            with self.assertRaises(ValueError):load_real_products(path)

async def upload(raw,field='file',extra=False,headers=None):
    from main import app
    boundary=b'ImageTestBoundary'
    body=b'--'+boundary+b'\r\nContent-Disposition: form-data; name="'+field.encode()+b'"; filename="photo.png"\r\nContent-Type: image/png\r\n\r\n'+raw+b'\r\n'
    if extra:body+=b'--'+boundary+b'\r\nContent-Disposition: form-data; name="x"\r\n\r\ny\r\n'
    body+=b'--'+boundary+b'--\r\n'; sent=[]
    async def receive():return {'type':'http.request','body':body,'more_body':False}
    async def send(message):sent.append(message)
    from test_query_understanding import test_account_fixture
    _, store, user, token, csrf = test_account_fixture()
    auth_headers = list(headers or [(b'content-type',b'multipart/form-data; boundary='+boundary)])
    auth_headers.extend([(b'cookie',('agent_session='+token).encode()),(b'x-csrf-token',csrf.encode())])
    from safety_helpers import mock_safety
    with mock_safety(), patch('backend.auth.get_store',return_value=store), patch('agent.accounts.get_store',return_value=store):
        await app({'type':'http','asgi':{'version':'3.0'},'http_version':'1.1','method':'POST','scheme':'http',
        'path':'/agent/image/recognize','raw_path':b'/agent/image/recognize','query_string':b'',
        'headers':auth_headers,
        'client':('127.0.0.1',1),'server':('test',80),'root_path':''},receive,send)
    status=next(m['status'] for m in sent if m['type']=='http.response.start')
    return status,json.loads(b''.join(m.get('body',b'') for m in sent if m['type']=='http.response.body'))

class ImageAPITests(unittest.TestCase):
    def setUp(self):
        from test_query_understanding import request
        asyncio.run(request('/agent/image/exit', {'action':'exit_to_manual'}))
    tearDown = setUp
    def test_upload_and_schema(self):
        with patch('backend.image_search.recognize',return_value={'extraction':extraction()}) as fn:
            status,data=asyncio.run(upload(photo()));self.assertEqual(status,200);self.assertIn('extraction',data)
            self.assertEqual(fn.call_args.args[0],photo())
            self.assertEqual(asyncio.run(upload(photo(),field='wrong'))[0],422)
            self.assertEqual(asyncio.run(upload(photo(),extra=True))[0],422)
    def test_limits_and_bad_image(self):
        self.assertEqual(asyncio.run(upload(b'bad'))[0],422)
        self.assertEqual(asyncio.run(upload(b'x'*(MAX_BYTES+1)))[0],422)
        self.assertEqual(asyncio.run(upload(b'x'*(MAX_BYTES+65537)))[0],413)
    def test_cloud_failure_and_missing_key(self):
        for exception,status in [(LLMUnavailable(),503),(LLMResponseError('test network'),502)]:
            with patch('backend.image_search.recognize',side_effect=exception):
                self.assertEqual(asyncio.run(upload(photo()))[0],status)
    def test_match_no_identity_no_knowledge_and_exact_dispatch(self):
        from test_query_understanding import request
        with patch('backend.image_search.load_real_products'):
            # Patch catalog loader at the matcher location, not API status endpoint.
            with patch('agent.image_catalog.load_real_products',return_value=[product()]), patch.object(REGISTRY,'invoke') as tool:
                self.assertEqual(asyncio.run(request('/agent/image/match',{}))[1]['status'],'insufficient');tool.assert_not_called()
                tool.return_value=ToolResult(status='failed',error=ToolError(code='model_unavailable',message='未准备索引'))
                status,result=asyncio.run(request('/agent/image/match',{'brand':'测试牌','model':'ABC1','specs':{'capacity_ml':'240','material':'PPSU'}}))
                self.assertEqual(status,200);self.assertEqual(result['status'],'exact')
                self.assertEqual(result['knowledge']['status'],'failed')
                self.assertEqual(tool.call_args.args[0],'search_product_knowledge')
                self.assertEqual(tool.call_args.args[1]['product_id'],'REAL_TEST')
    def test_invalid_match_input(self):
        from test_query_understanding import request
        for info in [{'specs':{'price':'20'}},{'brand':3},{'url':'https://bad'}]:
            self.assertEqual(asyncio.run(request('/agent/image/match',info))[0],422)

class RealKnowledgeTests(unittest.TestCase):
    def test_product_scope_source_and_stale_catalog(self):
        from rag.vector_knowledge import build,retrieve
        from retrieval.vector_search import VectorUnavailable
        from tests.test_enriched_rag import Encoder
        from tests.test_chunk_experiment import CharTokenizer
        with tempfile.TemporaryDirectory() as directory:
            catalog=Path(directory)/'catalog.json';db=Path(directory)/'knowledge.sqlite3'
            products=[product(),product('REAL_SECOND','160')];catalog.write_text(json.dumps(products),encoding='utf-8')
            meta=build(products,path=db,encoder=Encoder(),tokenizer=CharTokenizer(),catalog_path=catalog,
                document_factory=knowledge_documents,generation_version=VERSION,synthetic=False)
            self.assertFalse(meta['synthetic'])
            r=retrieve('REAL_SECOND','容量',use_rerank=False,path=db,query_encoder=Encoder(),catalog_path=catalog,generation_version=VERSION,synthetic=False)
            self.assertTrue(all(s['product_id']=='REAL_SECOND' and not s['synthetic'] for s in r['sources']))
            catalog.write_text('[]',encoding='utf-8')
            with self.assertRaises(VectorUnavailable):retrieve('REAL_SECOND','容量',path=db,catalog_path=catalog,generation_version=VERSION,synthetic=False)
    def test_tool_attaches_source_and_not_synthetic_warning(self):
        p=product()
        raw={'sources':[{'field':'document_0'}],'candidates':[{'field':'document_0'}],'pipeline':[],'index':{}}
        with patch('agent.image_catalog.load_real_products',return_value=[p]),patch('rag.vector_knowledge.retrieve',return_value=raw):
            result=REGISTRY.invoke('search_product_knowledge',{'product_id':p['product_id'],'question':'规格'})
        self.assertEqual(result.status,'success');self.assertEqual(result.warnings,[])
        self.assertEqual(result.data['sources'][0]['source_url'],p['documents'][0]['source_url'])

if __name__=='__main__':unittest.main()
