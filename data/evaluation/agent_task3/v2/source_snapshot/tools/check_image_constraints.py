"""Frozen hard-constraint checks via authenticated real candidate HTTP endpoint.

Expected IDs are independently enumerated from official facts, not calculated by
the filtering implementation. No mocked retrieval/safety services.
"""
import os
for _key,_value in [('OPENBLAS_NUM_THREADS','1'),('OMP_NUM_THREADS','2'),('MKL_NUM_THREADS','2')]:
    os.environ.setdefault(_key,_value)
import json
import tempfile
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from agent.accounts import AccountStore
from agent.image_catalog import CATALOG, VERSION
from main import app
import hashlib

W='REAL_ZWILLING_';D='REAL_DEMEYERE_';A='REAL_AVENT_'
CASES=[
 ('C01','炒锅',{'material':'不锈钢'},[],['REAL_WMF_7115006064',W+'40998_032_0',D+'40850_206_0',D+'40850_604_0',D+'40850_207_0',W+'65121_300_0']),
 ('C02','炒锅',{'material':'不锈钢','size_cm':'30'},[],[D+'40850_604_0',W+'65121_300_0']),
 ('C03','炒锅',{'material':'铝','size_cm':'30'},[],[W+'1037129',W+'1037133']),
 ('C04','炒锅',{'material':'铸铁'},[],['REAL_STAUB_40511_344_0']),
 ('C05','炒锅',{},['不锈钢'],[W+'66048_300_0',W+'1037129',W+'1037133','REAL_STAUB_40511_344_0']),
 ('C06','奶锅',{'material':'不锈钢','size_cm':'16'},[],[W+'65125_160_0',W+'66465_160_0',W+'1034503',W+'40915_160_0']),
 ('C07','奶锅',{'material':'不锈钢','size_cm':'18'},[],[D+'1029682',W+'40915_180_0']),
 ('C08','奶锅',{'material':'铝','size_cm':'18'},[],[W+'1035051']),
 ('C09','奶锅',{'size_cm':'14'},[],[W+'66655_140_0',W+'40915_140_0']),
 ('C10','奶锅',{'size_cm':'20'},[],[W+'65125_200_0']),
 ('C11','奶瓶',{'capacity_ml':'260','pack_count':'2','material':'PPSU'},[],[A+'SCY943_02']),
 ('C12','奶瓶',{'capacity_ml':'240','pack_count':'2','material':'玻璃'},[],[A+'SCY933_02']),
 ('C13','炒锅',{'material':'铸铁','size_cm':'26'},[],[]),
 ('C14','奶锅',{'size_cm':'14','material':'铝'},[],[]),
 ('C15','奶锅',{'material':'不锈钢'},[],[W+'65125_160_0',W+'66465_160_0',W+'66655_140_0',D+'1029682',W+'1034503',W+'65125_200_0',W+'40915_140_0',W+'40915_160_0',W+'40915_180_0']),
 ('C16','炒锅',{'size_cm':'32','capacity_ml':'3500'},[],[W+'40998_032_0',D+'40850_207_0']),
]

def main():
    root=Path('data/evaluation/image_multimodal_v2/constraints');root.mkdir(parents=True,exist_ok=True)
    output=root/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.json')
    report=dict(index_version=VERSION,catalog_sha256=hashlib.sha256(CATALOG.read_bytes()).hexdigest(),kind='explicit_structured_constraints_not_semantic_accuracy',cases=[])
    with tempfile.TemporaryDirectory() as temp,ExitStack() as stack:
        store=AccountStore(Path(temp)/'accounts.sqlite3')
        for name in ['backend.auth.get_store','agent.accounts.get_store']:stack.enter_context(patch(name,return_value=store))
        client=stack.enter_context(TestClient(app,raise_server_exceptions=False))
        user=store.register('ConstraintAcceptance','temporary-constraint-evaluation')
        token,csrf=store.new_session(user['id']);client.cookies.set('agent_session',token);client.headers['X-CSRF-Token']=csrf
        for cid,category,specs,excluded,expected in CASES:
            request=dict(description='寻找'+category+'，规格要求：'+json.dumps(specs,ensure_ascii=False),category=category,specs=specs,excluded_materials=excluded,image_status='manual')
            response=client.post('/agent/image/candidates',json=request);result=response.json()
            ids=[c['product']['product_id'] for c in result.get('candidates',[])]
            # Non-empty positives prevent vacuous 100% precision; impossible requests must reject.
            passed=response.status_code==200 and set(ids)<=set(expected) and bool(ids)==bool(expected)
            report['cases'].append(dict(id=cid,request=request,expected_eligible_ids=expected,http_status=response.status_code,response=result,candidate_ids=ids,passed=passed))
            report.update(passed=sum(c['passed'] for c in report['cases']),executed=len(report['cases']),returned=sum(len(c['candidate_ids']) for c in report['cases']),violations=sum(len(set(c['candidate_ids'])-set(c['expected_eligible_ids'])) for c in report['cases']))
            output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
            print(cid,passed,flush=True)
    print(output,flush=True)

if __name__=='__main__':main()
