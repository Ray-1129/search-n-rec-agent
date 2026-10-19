"""Live Task 4 acceptance, isolated accounts/tasks; never mocks models or safety.

Run: python -m tools.task4_smoke --output tmp/task4-live.json
"""
import argparse
import json
import os
import tempfile
from pathlib import Path
from time import perf_counter
from unittest.mock import patch


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', default='tmp/task4-live.json')
    args = parser.parse_args()
    from fastapi.testclient import TestClient
    from main import app
    from agent.accounts import get_store
    from agent.checkpoint import TaskStore
    results = []
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {
            'ACCOUNT_DB_PATH': str(Path(folder)/'accounts.sqlite3')}):
        get_store.cache_clear()
        try:
            with patch('backend.agent_search._tasks', TaskStore(Path(folder)/'tasks.sqlite3')), TestClient(app) as client:
                def call(method, path, body=None):
                    started = perf_counter()
                    response = client.request(method, path, **({'json':body} if body is not None else {}))
                    data = response.json()
                    row = dict(path=path, http_status=response.status_code, status=data.get('status'),
                               seconds=round(perf_counter()-started,2), results=len(data.get('results',[])))
                    if response.status_code >= 400:
                        row['detail'] = data.get('detail')
                    if data.get('error'):
                        row['error'] = data['error']
                    results.append(row)
                    print(json.dumps(row,ensure_ascii=True),flush=True)
                    return data
                client.headers['X-CSRF-Token'] = client.get('/auth/csrf').json()['csrf_token']
                response = client.post('/auth/register',json=dict(username='task4-smoke',password='task4-smoke-password',password_confirm='task4-smoke-password'))
                response.raise_for_status()
                client.headers['X-CSRF-Token'] = response.json()['csrf_token']
                call('POST','/agent/search',dict(query='想买点东西'))
                recommendation = call('POST','/agent/recommend',dict(query='200元以内的无涂层不锈钢奶锅',top_k=5))
                conversation = call('POST','/agent/chat',dict(message='想买点东西',top_k=5))
                if conversation.get('chat_id'):
                    conversation = call('POST','/agent/chat',dict(message='200元以内的无涂层不锈钢奶锅',chat_id=conversation['chat_id']))
                    if conversation.get('status') == 'completed':
                        conversation = call('POST','/agent/chat',dict(message='预算改成150元',chat_id=conversation['chat_id']))
                product_id = next((p['product_id'] for p in recommendation.get('results',[])), 'SIM0017601')
                call('GET','/product/'+product_id)
                call('POST','/agent/chat',dict(message='材质是什么',product_id=product_id))
                call('GET','/metrics')
        finally:
            get_store.cache_clear()
    expected = ['clarify','completed','clarify','completed','completed',None,'answered',None]
    passed = (len(results) == len(expected)
              and all(r['http_status'] == 200 and r['status'] == status for r, status in zip(results, expected))
              and all(r['results'] > 0 for r in results if r['status'] == 'completed'))
    report = dict(passed=passed, mock_models=False, isolated_accounts=True, checks=results)
    path = Path(args.output)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return int(not passed)


if __name__ == '__main__':
    raise SystemExit(main())
