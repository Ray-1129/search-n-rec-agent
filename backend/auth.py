"""Same-origin cookie authentication and CSRF checks for personal API routes."""
import os
import secrets
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from starlette.concurrency import run_in_threadpool
from agent.accounts import CURRENT_USER, SESSION_SECONDS, get_store
from agent.user_memory import UserMemory

router = APIRouter(tags=['账户管理'])
COOKIE = 'agent_session'
CSRF_COOKIE = 'agent_csrf'
PUBLIC_SCRIPTS = {'/agent/account.js', '/agent/voice.js', '/agent/image.js', '/agent/comparison_replay.js'}


@router.get('/agent/account.js', include_in_schema=False)
def account_script():
    return FileResponse(Path(__file__).parent / 'static/account.js', media_type='text/javascript')


def secure(request):
    return request.url.scheme == 'https' or os.environ.get('AUTH_COOKIE_SECURE', '').lower() in {'1', 'true'}


def current_user(request):
    user = getattr(request.state, 'user', None)
    if not user:
        raise HTTPException(401, '请先登录。')
    return user


class AuthMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        request = Request(scope)
        path = request.url.path
        personal = ((path.startswith('/agent/') and path not in PUBLIC_SCRIPTS) or
                    path.startswith(('/account/', '/product/')) or path in {'/metrics', '/auth/me', '/auth/logout', '/recall', '/search', '/rag/ask'})
        user = None
        if personal or path in {'/', '/login', '/auth/csrf', '/auth/login', '/auth/register'}:
            user = await run_in_threadpool(get_store().session, request.cookies.get(COOKIE))
        scope.setdefault('state', {})['user'] = user
        if path == '/' and not user:
            return await RedirectResponse('/login', status_code=303)(scope, receive, send)
        if personal and not user:
            return await JSONResponse({'detail': '请先登录。'}, status_code=401)(scope, receive, send)
        mutation = request.method not in {'GET', 'HEAD', 'OPTIONS'}
        if mutation and (personal or path in {'/auth/register', '/auth/login'}):
            origin = request.headers.get('origin')
            expected = urlsplit(str(request.url))
            cross_origin = origin and urlsplit(origin)[:2] != expected[:2]
            csrf = request.headers.get('x-csrf-token', '')
            wanted = user['csrf'] if user else request.cookies.get(CSRF_COOKIE, '')
            if cross_origin or request.headers.get('sec-fetch-site') == 'cross-site' or not wanted or not secrets.compare_digest(csrf, wanted):
                return await JSONResponse({'detail': '请求校验失败，请刷新页面重试。'}, status_code=403)(scope, receive, send)
        binding = CURRENT_USER.set(user['id'] if user else None)
        async def private_send(message):
            if message['type'] == 'http.response.start' and (personal or path.startswith('/auth/') or path in {'/', '/login'}):
                message.setdefault('headers', []).append((b'cache-control', b'no-store'))
            await send(message)
        try:
            await self.app(scope, receive, private_send)
        finally:
            CURRENT_USER.reset(binding)


class Credentials(BaseModel):
    model_config = ConfigDict(extra='forbid')
    username: str = Field(min_length=3, max_length=32, strict=True)
    password: str = Field(min_length=8, max_length=128, strict=True, repr=False)

    @field_validator('username', mode='before')
    @classmethod
    def trim(cls, value):
        return value.strip() if isinstance(value, str) else value


class Registration(Credentials):
    password_confirm: str = Field(min_length=8, max_length=128, strict=True, repr=False)

    @model_validator(mode='after')
    def matching(self):
        if self.password != self.password_confirm:
            raise ValueError('两次输入的密码不一致')
        return self


def establish(request, response, user):
    store = get_store()
    store.logout(request.cookies.get(COOKIE))
    token, csrf = store.new_session(user['id'])
    response.set_cookie(COOKIE, token, max_age=SESSION_SECONDS, httponly=True, secure=secure(request), samesite='strict', path='/')
    response.delete_cookie(CSRF_COOKIE, path='/')
    return dict(user=user, csrf_token=csrf)


@router.get('/login', include_in_schema=False)
def login_page(request: Request):
    if getattr(request.state, 'user', None):
        return RedirectResponse('/', status_code=303)
    return FileResponse(Path(__file__).parent / 'static/login.html')


@router.get('/auth/csrf')
def csrf_token(request: Request, response: Response):
    user = getattr(request.state, 'user', None)
    if user:
        return {'csrf_token': user['csrf']}
    csrf = secrets.token_urlsafe(32)
    response.set_cookie(CSRF_COOKIE, csrf, max_age=3600, httponly=True, secure=secure(request), samesite='strict', path='/')
    return {'csrf_token': csrf}


@router.post('/auth/register', status_code=201)
def register(data: Registration, request: Request, response: Response):
    try:
        user = get_store().register(data.username, data.password)
    except sqlite3.IntegrityError:
        raise HTTPException(409, '用户名已存在。') from None
    return establish(request, response, user)


@router.post('/auth/login')
def login(data: Credentials, request: Request, response: Response):
    try:
        user = get_store().login(data.username, data.password, request.client.host if request.client else 'unknown')
    except OverflowError:
        raise HTTPException(429, '尝试次数过多，请15分钟后再试。', headers={'Retry-After': '900'}) from None
    if not user:
        raise HTTPException(401, '用户名或密码错误。')
    return establish(request, response, user)


@router.get('/auth/me')
def me(request: Request):
    user = current_user(request)
    return dict(user={'id': user['id'], 'username': user['username']}, csrf_token=user['csrf'])


@router.post('/auth/logout')
def logout(request: Request, response: Response):
    get_store().logout(request.cookies.get(COOKIE))
    response.delete_cookie(COOKIE, path='/')
    response.delete_cookie(CSRF_COOKIE, path='/')
    return {'ok': True}


class ProfileInput(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)
    preferred_price: tuple[float, float] | None = None
    preferred_material: list[str] = Field(default_factory=list, max_length=20)
    recent_categories: list[str] = Field(default_factory=list, max_length=20)
    preferred_brands: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode='after')
    def valid(self):
        UserMemory(user_id='validation', **self.model_dump(exclude={'preferred_brands'}))
        if any(not x.strip() or len(x) > 80 for x in self.preferred_material + self.recent_categories + self.preferred_brands):
            raise ValueError('偏好文字不能超过80个字符')
        return self


@router.get('/account/profile')
def profile(request: Request):
    return get_store().profile(current_user(request)['id'])


@router.put('/account/profile')
def save_profile(data: ProfileInput, request: Request):
    return get_store().save_profile(current_user(request)['id'], data.model_dump(mode='json'))


class MemoryInput(BaseModel):
    model_config = ConfigDict(extra='forbid')
    content: str = Field(min_length=1, max_length=1000, strict=True)

    @field_validator('content')
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError('记忆不能为空')
        return value.strip()


@router.get('/account/memories')
def memories(request: Request):
    return {'items': get_store().memories(current_user(request)['id'])}


@router.post('/account/memories', status_code=201)
def add_memory(data: MemoryInput, request: Request):
    try:
        return get_store().add_memory(current_user(request)['id'], data.content)
    except OverflowError as exc:
        raise HTTPException(409, str(exc)) from None


@router.delete('/account/memories/{memory_id}')
def delete_memory(memory_id: str, request: Request):
    try:
        get_store().delete_memory(current_user(request)['id'], memory_id)
    except KeyError:
        raise HTTPException(404, '资源不存在。') from None
    return {'ok': True}


@router.get('/account/chats')
def chats(request: Request):
    return {'items': get_store().chats(current_user(request)['id'])}


def dynamic_store():
    from agent.dynamic_memory import MemoryStore
    return MemoryStore(get_store())


@router.get('/account/inferred-memories')
def inferred_memories(request: Request):
    return {'items': dynamic_store().preferences(current_user(request)['id'], include_inactive=True)}


@router.post('/account/inferred-memories/{memory_id}/confirm')
def confirm_inferred(memory_id: str, request: Request):
    try:
        dynamic_store().confirm(current_user(request)['id'], memory_id)
    except KeyError:
        raise HTTPException(404, '资源不存在。') from None
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from None
    return {'ok': True}


@router.delete('/account/inferred-memories/{memory_id}')
def delete_inferred(memory_id: str, request: Request):
    try:
        dynamic_store().delete(current_user(request)['id'], memory_id)
    except KeyError:
        raise HTTPException(404, '资源不存在。') from None
    return {'ok': True}


class LearningSettings(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    enabled: bool


@router.get('/account/memory-settings')
def memory_settings(request: Request):
    return {'enabled': bool(dynamic_store().settings(current_user(request)['id'])['enabled'])}


@router.put('/account/memory-settings')
def set_memory_settings(data: LearningSettings, request: Request):
    return dynamic_store().set_enabled(current_user(request)['id'], data.enabled)
