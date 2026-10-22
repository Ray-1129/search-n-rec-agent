"""Authenticated download of the current user's saved recommendation snapshot."""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Request, Response

from agent.access import project
from agent.recommendation_content import document_content
from agent.recommendation_document import DOCX_TYPE, build_document
from backend import agent_search
from backend.auth import current_user
from backend.safety import output_check
from backend.schemas import ERROR_RESPONSES
from agent.checkpoint import digest
from agent.safety import POLICY_VERSION

router = APIRouter(tags=['推荐清单导出'])


def check_document_content(item, content):
    signature = digest({'policy': POLICY_VERSION, 'document': content})
    if item.get('recommendation_export_checked') == signature:
        return False
    text = []
    def collect(value):
        if isinstance(value, str):
            text.append({'text': value})
        elif isinstance(value, dict):
            for part in value.values():
                collect(part)
        elif isinstance(value, list):
            for part in value:
                collect(part)
    collect(content)
    output_check({'content': text})
    item['recommendation_export_checked'] = signature
    return True


@router.post('/agent/tasks/{task_id}/recommendations.docx', response_class=Response,
             summary='下载本次推荐商品的Word清单', responses={**ERROR_RESPONSES,
             200: {'content': {DOCX_TYPE: {'schema': {'type': 'string', 'format': 'binary'}}}},
             422: {'description': '任务没有推荐商品'}})
def download_recommendations(task_id: Annotated[str, Path(pattern=r'^[0-9a-f]{32}$')], http: Request):
    try:
        item = agent_search._tasks.get(task_id)
    except KeyError:
        raise HTTPException(404, '任务不存在。') from None
    agent_search.require_owner(item, current_user(http)['id'])
    if item['execution_status'] != 'completed':
        raise HTTPException(409, '任务尚未完成，无法导出推荐清单。')
    response = item.get('response')
    if not response or response.get('status') != 'completed':
        raise HTTPException(409, '任务没有完整的推荐结果，请先重新搜索。')
    if not response.get('results'):
        raise HTTPException(422, '本次没有可以导出的推荐商品。')
    clean = project(document_content(response, response.get('query') or item['request']['query']))
    # New tasks are checked before saving; historical tasks are checked once.
    if check_document_content(item, clean):
        agent_search._tasks.save(item)
    try:
        data = build_document(clean)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None
    return Response(data, media_type=DOCX_TYPE, headers={
        'Content-Disposition': f'attachment; filename="recommendations-{task_id[:8]}.docx"',
        'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})
