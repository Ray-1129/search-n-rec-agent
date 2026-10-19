import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from agent.accounts import AccountStore
from agent.image_flow import ImageIntent, FlowStore, compare_intent
from agent.image_recognition import recognize
from agent.image_retrieval import CandidateRequest, eligible_products, search_candidates
from agent.image_catalog import load_real_products
from retrieval.llm import LLMRecall, LLMResponseError, LLMUnavailable
from main import app
from test_image_search import photo
from safety_helpers import mock_safety

def target(number=1, category='奶瓶', status='describable'):
    return dict(target_id=f'target_{number}',position='左侧' if number==1 else '右侧',extraction=dict(
        status=status,visible_text='',appearance_description='透明瓶身' if category=='奶瓶' else '银色单柄锅',
        suggested_category=category,brand=None,model=None,barcode=None,specs={}))

def scene(*targets):
    return dict(targets=list(targets),extraction=targets[0]['extraction'],quality={'issues':[],'advice':''},provider='test',model_id='test')

def intent(**kwargs):
    return ImageIntent(relation='consistent',reason='语义一致',**kwargs).model_dump()

class ImageFlowTests(unittest.TestCase):
    def setUp(self):
        directory=self.enterContext(tempfile.TemporaryDirectory())
        self.store=AccountStore(Path(directory)/'accounts.sqlite3')
        for name in ['backend.auth.get_store','agent.accounts.get_store']:
            self.enterContext(patch(name,return_value=self.store))
        self.enterContext(mock_safety())
        self.client=self.enterContext(TestClient(app));self.other=self.enterContext(TestClient(app))
        for client,name in [(self.client,'Alice'),(self.other,'Bob')]:
            user=self.store.register(name,'test-password');token,csrf=self.store.new_session(user['id'])
            client.cookies.set('agent_session',token);client.headers['X-CSRF-Token']=csrf

    def upload(self, result=None, text='', meaning=None):
        with patch('backend.image_search.recognize',return_value=result or scene(target())), patch('agent.image_flow.compare_intent',return_value=meaning or intent()):
            response=self.client.post('/agent/image/recognize',files={'file':('photo.png',photo(),'image/png')},data={'text':text})
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    def resolve(self,state,action,**kwargs):
        return self.client.post('/agent/image/resolve',json=dict(analysis_id=state['analysis_id'],action=action,**kwargs))

    def confirm(self,state):
        e=state['extraction']
        correction=dict(description=e['appearance_description'],category=e['suggested_category'],
                        brand='',model='',barcode='',specs={},image_status='manual')
        response=self.resolve(state,'confirm',correction=correction)
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    def assert_blocked(self,state):
        with patch('backend.image_search.search_candidates') as retrieve,patch('backend.image_search.REGISTRY.invoke') as tool,patch('backend.image_search.match_product') as match:
            for path,body in [('candidates',dict(description='奶瓶',image_status='manual')),('match',{}),('select',dict(product_id='REAL_AVENT_SCY940_01'))]:
                for identity in [dict(analysis_id=state['analysis_id']),{}]:
                    r=self.client.post('/agent/image/'+path,json=body|identity)
                    self.assertIn(r.status_code,[409,410],r.text)
            retrieve.assert_not_called();tool.assert_not_called();match.assert_not_called()

    def test_clear_requires_confirmation_and_uses_server_fields(self):
        s=self.upload();self.assertEqual(s['next_action'],'confirm');self.assert_blocked(s)
        s=self.confirm(s)
        with patch('backend.image_search.search_candidates',return_value={'status':'candidates','candidates':[]}) as call:
            r=self.client.post('/agent/image/candidates',json=dict(analysis_id=s['analysis_id'],description='恶意替换为炒锅',category='炒锅'))
            self.assertEqual(r.status_code,200);self.assertEqual(call.call_args.args[0].category,'奶瓶')

    def test_multiple_target_then_confirm(self):
        s=self.upload(scene(target(),target(2,'奶锅')))
        self.assertEqual(s['next_action'],'select_target');self.assert_blocked(s)
        r=self.resolve(s,'select_target',target_id='target_2');self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()['extraction']['suggested_category'],'奶锅');self.confirm(r.json())

    def test_explicit_position_selects_unique_target(self):
        s=self.upload(scene(target(),target(2,'奶锅')),text='右边的奶锅',meaning=intent(target_id='target_2',category='奶锅'))
        self.assertEqual(s['selected_target'],'target_2');self.assertEqual(s['next_action'],'confirm')

    def test_uncertain_occluded_request_is_not_overridden_by_multiple_targets(self):
        meaning=ImageIntent(relation='uncertain',reason='指定锅被遮挡，需补充信息',needs_clarification=True).model_dump()
        s=self.upload(scene(target(1,'炒锅'),target(2,'锅具')),text='右后方遮挡的锅能辨认吗',meaning=meaning)
        self.assertEqual(s['next_action'],'resolve_conflict');self.assert_blocked(s)
        self.assertIn('遮挡',s['message'])

    def test_explicit_unreadable_target_never_falls_back_to_clear_neighbor(self):
        s=self.upload(scene(target(1,'炒锅'),target(2,'奶锅','unreadable')),text='右侧奶锅',
                      meaning=intent(target_id='target_2',category='奶锅'))
        self.assertEqual(s['next_action'],'retake');self.assert_blocked(s)

    def test_unreadable_blocks_all_search_and_manual_spoof(self):
        s=self.upload(scene(target(status='unreadable')))
        self.assertEqual(s['next_action'],'retake');self.assert_blocked(s)
        self.assertEqual(self.resolve(s,'use_image').status_code,409)
        self.assertEqual(self.resolve(s,'confirm',correction=dict(description='炒锅')).status_code,409)

    def test_conflict_text_discards_image_identity(self):
        meaning=ImageIntent(relation='conflict',reason='奶瓶与炒锅冲突',category='炒锅',description='不锈钢炒锅',requirements={'specs':{'material':'不锈钢'}}).model_dump()
        s=self.upload(text='不锈钢炒锅',meaning=meaning);self.assert_blocked(s)
        r=self.resolve(s,'use_text');self.assertEqual(r.status_code,200,r.text)
        s=self.confirm(r.json());self.assertEqual(s['confirmed']['category'],'炒锅')
        self.assertEqual(s['confirmed']['brand'],'');self.assertEqual(s['confirmed']['specs'],{'material':'不锈钢'})
        r=self.client.post('/agent/image/match',json={'analysis_id':s['analysis_id']});self.assertEqual(r.status_code,409)

    def test_conflict_image_discards_text_constraints(self):
        meaning=ImageIntent(relation='conflict',reason='冲突',category='炒锅',description='不锈钢炒锅',requirements={'specs':{'material':'不锈钢'}}).model_dump()
        s=self.upload(text='不锈钢炒锅',meaning=meaning)
        s=self.confirm(self.resolve(s,'use_image').json())
        self.assertEqual(s['confirmed']['category'],'奶瓶');self.assertEqual(s['confirmed']['specs'],{})

    def test_material_preferences_survive_confirmation(self):
        s=self.upload(scene(target(category='炒锅')),text='不锈钢炒锅',meaning=intent(category='炒锅',target_id='target_1',requirements={'specs':{'material':'不锈钢'}},excluded_materials=['碳钢']))
        s=self.confirm(s);self.assertEqual(s['confirmed']['specs']['material'],'不锈钢')
        self.assertEqual(s['confirmed']['excluded_materials'],['碳钢'])

    def test_unknown_requirement_needs_rewrite(self):
        s=self.upload(text='100元以下奶瓶',meaning=intent(category='奶瓶',needs_clarification=True))
        self.assertEqual(s['next_action'],'resolve_conflict');self.assert_blocked(s)
        self.assertEqual(self.resolve(s,'use_text').status_code,409)

    def test_reupload_invalidates_previous_id(self):
        old=self.upload();new=self.upload()
        self.assertNotEqual(old['analysis_id'],new['analysis_id'])
        self.assertEqual(self.resolve(old,'use_image').status_code,409)

    def test_changed_text_invalidation_and_explicit_exit(self):
        s=self.confirm(self.upload())
        self.assertEqual(self.resolve(s,'invalidate').status_code,200);self.assert_blocked(s)
        r=self.client.post('/agent/image/exit',json={'action':'exit_to_manual'});self.assertEqual(r.status_code,200)
        r=self.client.post('/agent/image/match',json={});self.assertEqual(r.status_code,200)
        self.assertEqual(self.resolve(s,'use_image').status_code,404)

    def test_cross_account_and_browser_cannot_access(self):
        s=self.upload()
        r=self.other.post('/agent/image/resolve',json=dict(analysis_id=s['analysis_id'],action='use_image'));self.assertEqual(r.status_code,404)
        user=self.store.session(self.client.cookies['agent_session'])
        token,csrf=self.store.new_session(user['id']);self.other.cookies.set('agent_session',token);self.other.headers['X-CSRF-Token']=csrf
        r=self.other.post('/agent/image/resolve',json=dict(analysis_id=s['analysis_id'],action='use_image'));self.assertEqual(r.status_code,404)

    def test_expiration_prevents_search_but_allows_exit(self):
        s=self.confirm(self.upload())
        with self.store.connect() as db:db.execute('UPDATE image_analyses SET expires=0')
        self.assert_blocked(s)
        self.assertEqual(self.client.post('/agent/image/exit',json={'action':'exit_to_manual'}).status_code,200)

    def test_failure_invalidates_old_ready_analysis(self):
        old=self.confirm(self.upload())
        with patch('backend.image_search.recognize',side_effect=LLMUnavailable('offline')):
            r=self.client.post('/agent/image/recognize',files={'file':('p.png',photo(),'image/png')})
        self.assertEqual(r.status_code,503);self.assert_blocked(old)

    def test_select_requires_current_candidate(self):
        s=self.confirm(self.upload())
        with patch('backend.image_search.REGISTRY.invoke') as tool:
            r=self.client.post('/agent/image/select',json=dict(analysis_id=s['analysis_id'],product_id='REAL_AVENT_SCY940_01'))
            self.assertEqual(r.status_code,409);tool.assert_not_called()

    def test_invalid_target_does_not_unlock(self):
        s=self.upload(scene(target(),target(2)))
        self.assertEqual(self.resolve(s,'select_target',target_id='target_999').status_code,422)
        self.assert_blocked(s)

class ImageModelTests(unittest.TestCase):
    def test_invalid_logo_fact_is_removed_without_losing_target(self):
        e=target()['extraction']|{'brand':{'value':'双立人','evidence':'双人图案'}}
        data={'type':'json_object','quality':{'issues':[],'advice':''},'targets':[{'position':'中央','extraction':e}]}
        client=LLMRecall(api_key='test',transport=lambda p:{'choices':[{'message':{'content':json.dumps(data)}}]})
        r=recognize(photo(),client)['extraction'];self.assertIsNone(r['brand']);self.assertIn('brand',r['observations'][0])

    def test_scene_does_not_count_background_objects(self):
        e=target()['extraction']|{'scene_object_count':5}
        data={'quality':{'issues':[],'advice':''},'targets':[{'position':'中央','extraction':e}]}
        client=LLMRecall(api_key='test',transport=lambda p:{'choices':[{'message':{'content':json.dumps(data)}}]})
        r=recognize(photo(),client);self.assertEqual(len(r['targets']),1);self.assertEqual(r['extraction']['status'],'describable')

    def test_brand_is_not_model_and_observation_preserved(self):
        e=target()['extraction']|{'status':'readable','visible_text':'PHILIPS AVENT','brand':{'value':'PHILIPS','evidence':'PHILIPS'},'model':{'value':'AVENT','evidence':'AVENT'}}
        client=LLMRecall(api_key='test',transport=lambda p:{'choices':[{'message':{'content':json.dumps(e)}}]})
        r=recognize(photo(),client)['extraction'];self.assertIsNone(r['model']);self.assertIn('AVENT',r['observations'][0])

    def test_intent_payload_has_no_image_and_validates_target(self):
        seen=[]
        def call(payload):
            seen.append(payload)
            return {'choices':[{'message':{'content':json.dumps(intent(target_id='invented'))}}]}
        client=LLMRecall(api_key='test',transport=call)
        with self.assertRaises(LLMResponseError):compare_intent('右侧奶锅',[target()],client)
        self.assertNotIn('image_url',json.dumps(seen))

    def test_kitchen_category_material_and_unknown_category(self):
        products=load_real_products()
        result=eligible_products(CandidateRequest(description='不锈钢炒锅',category='wok',specs={'material':'不锈钢'}),products)
        self.assertEqual(len(result),6);self.assertTrue(all(p['category']=='炒锅' for p in result))
        self.assertNotIn('REAL_ZWILLING_66048_300_0',{p['product_id'] for p in result})
        self.assertEqual(search_candidates(CandidateRequest(description='咖啡机',category='咖啡机'),products)['status'],'unsupported_category')

    def test_store_compare_and_swap_rejects_stale_completion(self):
        with tempfile.TemporaryDirectory() as directory:
            store=FlowStore(AccountStore(Path(directory)/'accounts.sqlite3'))
            old=store.begin('a','browser');store.begin('a','browser')
            from fastapi import HTTPException
            with self.assertRaises(HTTPException):store.save('a','browser',old)
