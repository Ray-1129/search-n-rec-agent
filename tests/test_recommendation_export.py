"""Real middleware and OOXML checks; fake users/tasks exist only in temp stores."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from fastapi.testclient import TestClient
from PIL import Image
from docx import Document

from agent.accounts import AccountStore
from agent.access import ACCESS, AccessContext
from agent.checkpoint import TaskStore
from agent.recommendation_content import reasons, document_content
from agent.recommendation_document import build_document, DOCX_TYPE, MAX_DOCUMENT_BYTES
from agent.product_media import image_for, normalize_image, fetch_image
from main import app
from safety_helpers import mock_safety, allowed


def product(i=1):
    return dict(product_id=f'SIM{i:07}', title=f'示例奶锅 {i}', category='辅食奶锅', brand='测试品牌',
                price=90.0 + i, currency='CNY', attributes={'material':'304不锈钢', 'coating':False, 'size':'16cm'},
                is_synthetic=True, ctr=.9, cost_price=10, ranking_features={'ctr':.9})


def content(n=5):
    return document_content(dict(results=[product(i) for i in range(1, n+1)],
                                 intent={'price_max':100,'coating':False}), '100元以内的无涂层奶锅')


def png():
    stream = BytesIO()
    Image.new('RGB', (240, 120), '#dce6e1').save(stream, 'PNG')
    return stream.getvalue()


class RecommendationDocumentTests(unittest.TestCase):
    def test_grounded_reasons_no_claims_and_shared_legacy_fallback(self):
        p = product()
        r = reasons(p, {'price_max':100,'material':'不锈钢','coating':False})
        self.assertEqual(len(r), 3)
        self.assertIn('预算', r[0])
        self.assertTrue(any('无涂层' in text for text in r))
        self.assertFalse(any('电磁炉' in text or '防漏' in text for text in r))
        p['attributes'] = {}
        r = reasons(p, {'material':'不锈钢','coating':False})
        self.assertFalse(any('无涂层' in text for text in r))
        p['price'] = 200
        self.assertFalse(any('预算' in text for text in reasons(p, {'price_max':100})))
        for invalid in (0, 'false'):
            p['attributes'] = {'coating':invalid}
            self.assertFalse(any('涂层' in text for text in reasons(p, {'coating':False})))
        p['attributes'] = {'material':'PPSU'}
        self.assertTrue(any('排除' in text for text in reasons(p, {'excluded_materials':['玻璃']})))
        p['preference_reasons'] = ['偏好304不锈钢']
        self.assertIn('偏好304不锈钢', reasons(p)[-1])

    def test_five_ten_and_short_order_missing_price_no_internal_fields(self):
        for n in (2,5,10,12):
            with self.subTest(n=n):
                data = content(n)
                data['products'][0]['price'] = None
                raw = build_document(data, image_loader=lambda _: None)
                self.assertLess(len(raw), MAX_DOCUMENT_BYTES)
                doc = Document(BytesIO(raw))
                text = '\n'.join(p.text for p in doc.paragraphs)
                self.assertIn('暂无价格', text)
                self.assertIn('暂无商品图片', text)
                self.assertIn('模拟商品', text)
                self.assertNotIn('ctr', text)
                self.assertNotIn('cost_price', str(data))
                headings = [p.text for p in doc.paragraphs if p.style.name == 'Heading 1']
                self.assertEqual(len(headings), min(n,10))
                self.assertTrue(headings[0].startswith('1  示例奶锅 1'))
                self.assertEqual(len(doc.tables[0].rows), min(n,10)+1)
        with self.assertRaises(ValueError):
            build_document(content(0))

    def test_embedded_images_are_bound_and_long_text_survives(self):
        data = content(2)
        data['query'] = 'stainless steel 奶锅，不要涂层'
        data['products'][0]['title'] = '中英文 Long title 商品名称 ' * 15
        raw = build_document(data, image_loader=lambda pid: normalize_image(png()) if pid=='SIM0000001' else None)
        with ZipFile(BytesIO(raw)) as archive:
            self.assertEqual(len([n for n in archive.namelist() if n.startswith('word/media/')]), 1)
        self.assertEqual(len(Document(BytesIO(raw)).inline_shapes), 1)
        self.assertFalse(Document(BytesIO(raw)).styles['Title'].element.xpath('.//w:pBdr'))

    def test_local_media_traversal_corrupt_missing_and_timeout(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'media'
            root.mkdir()
            (root/'ok.png').write_bytes(png())
            (root/'bad.png').write_bytes(b'corrupt')
            (root/'index.json').write_text(json.dumps({'SIM1':'ok.png','SIM2':'bad.png','SIM3':'../outside.png'}))
            self.assertIsNotNone(image_for('SIM1',root))
            self.assertIsNone(image_for('SIM2',root))
            self.assertIsNone(image_for('SIM3',root))
            self.assertIsNone(image_for('SIM4',root))
            with patch('agent.image_catalog.load_real_products', return_value=[{'product_id':'REAL_a','image_source_url':'https://example.com/a.png'}]), \
                    patch('agent.product_media.fetch_image', side_effect=TimeoutError):
                self.assertIsNone(image_for('REAL_a',root,Path(folder)/'cache'))

    def test_remote_host_rules_and_limits(self):
        for url in ('http://example.com/a','https://user:password@example.com/a','https://example.com:444/a'):
            with self.assertRaises(ValueError):
                fetch_image(url)
        with patch('agent.product_media.socket.getaddrinfo',return_value=[(2,1,6,'',('127.0.0.1',443))]):
            with self.assertRaisesRegex(ValueError,'Non-public'):
                fetch_image('https://example.com/a')
        with self.assertRaises(ValueError):
            normalize_image(b'x'*(3*1024*1024+1))


class RecommendationExportAPITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.accounts = AccountStore(root/'accounts.sqlite3')
        self.tasks = TaskStore(root/'tasks.sqlite3')
        self.enterContext(patch('backend.auth.get_store',return_value=self.accounts))
        self.enterContext(patch('backend.agent_search._tasks',self.tasks))
        self.enterContext(mock_safety())
        self.enterContext(patch('agent.recommendation_document.image_for',return_value=None))
        self.a,self.user = self.client('alice')
        self.b,_ = self.client('bob')
        self.guest = TestClient(app)
        self.addCleanup(self.guest.close)
        self.ident = 'd'*32
        self.item,_ = self.tasks.create({'query':'100元以内无涂层奶锅','user_id':self.user['id']},{},self.ident)
        self.item.update(execution_status='completed',response=dict(status='completed',results=[product()],intent={'price_max':100,'coating':False}))
        self.tasks.save(self.item)
        self.url = f'/agent/tasks/{self.ident}/recommendations.docx'

    def client(self,name):
        user = self.accounts.register(name,'test-password')
        token,csrf = self.accounts.new_session(user['id'])
        client = TestClient(app)
        self.addCleanup(client.close)
        client.cookies.set('agent_session',token)
        client.headers['X-CSRF-Token'] = csrf
        return client,user

    def test_download_through_middleware_and_repeated_no_generation(self):
        with patch('backend.safety.classify',side_effect=allowed) as safety, \
                patch('backend.agent_search.execute_search',side_effect=AssertionError('No search')), \
                patch('backend.agent_search.run_task',side_effect=AssertionError('No task rerun')):
            response = self.a.post(self.url,json={})
            self.assertEqual(response.status_code,200,response.text[:100] if response.status_code!=200 else '')
            self.assertIn(DOCX_TYPE,response.headers['content-type'])
            self.assertIn('no-store',response.headers['cache-control'])
            self.assertIn('attachment',response.headers['content-disposition'])
            doc = Document(BytesIO(response.content))
            self.assertIn('暂无商品图片','\n'.join(p.text for p in doc.paragraphs))
            calls = safety.call_count
            self.assertGreater(calls,0)  # Historical task is reviewed once.
            self.assertEqual(self.a.post(self.url,json={}).status_code,200)
            self.assertEqual(safety.call_count,calls)

    def test_ownership_csrf_and_invalid_tasks(self):
        self.assertEqual(self.guest.post(self.url,json={}).status_code,401)
        self.assertEqual(self.b.post(self.url,json={}).status_code,404)
        self.assertEqual(self.a.post(self.url,json={},headers={'X-CSRF-Token':'wrong'}).status_code,403)
        self.assertEqual(self.a.post(self.url,content='{}',headers={'Content-Type':'text/plain'}).status_code,415)
        self.assertEqual(self.a.post(self.url.replace(self.ident,'bad'),json={}).status_code,422)
        for status in ('running','failed','blocked','clarify'):
            self.item['execution_status'] = status
            self.tasks.save(self.item)
            self.assertEqual(self.a.post(self.url,json={}).status_code,409)
        self.item.update(execution_status='completed',response={'status':'completed','results':[]})
        self.tasks.save(self.item)
        self.assertEqual(self.a.post(self.url,json={}).status_code,422)

    def test_newly_finalized_result_needs_no_additional_model_review(self):
        from backend.agent_search import finalize_response
        binding = ACCESS.set(AccessContext(user_id=self.user['id'],request_id='fixture'))
        try:
            self.item['response'] = finalize_response(self.item['response'],self.item)
        finally:
            ACCESS.reset(binding)
        self.tasks.save(self.item)
        with patch('backend.safety.classify',side_effect=AssertionError('No additional model call')):
            self.assertEqual(self.a.post(self.url,json={}).status_code,200)
            self.assertEqual(self.a.post(self.url,json={}).status_code,200)

    def test_output_rejection_and_binary_limit(self):
        with patch('backend.recommendation_export.output_check',side_effect=PermissionError):
            self.assertEqual(self.a.post(self.url,json={}).status_code,403)
        with patch('backend.recommendation_export.build_document',return_value=b'x'*(4_000_001)):
            response = self.a.post(self.url,json={})
            self.assertEqual(response.status_code,200)
            self.assertEqual(len(response.content),4_000_001)
        with patch('backend.recommendation_export.build_document',return_value=b'x'*(MAX_DOCUMENT_BYTES+1)):
            self.assertEqual(self.a.post(self.url,json={}).status_code,503)


if __name__ == '__main__':
    unittest.main()
