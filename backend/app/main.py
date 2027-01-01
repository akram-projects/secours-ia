"""Wire the simulator's adapters, workflow, sessions and HTTP interface."""

import asyncio
import logging
from collections.abc import AsyncIterator, Mapping
from contextlib import AsyncExitStack, asynccontextmanager, suppress
from ipaddress import ip_address

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import RequestResponseEndpoint
from starlette.routing import Match, Mount
from starlette.types import Scope

from .api import install_api, is_api_path
from .classifier import Classifier, FixtureClassifier, RemoteClassifier
from .config import ROOT, Settings
from .http_client import HttpAdapter
from .models import ApiError, Language
from .protocol import JsonRepository, Protocol, QdrantRepository, Repository, load_protocols
from .rate_limit import SlidingWindowLimiter
from .sessions import SessionService
from .transcribe import FasterWhisperTranscriber, FixtureTranscriber, Transcriber
from .workflow import Workflow

logger = logging.getLogger(__name__)


@asynccontextmanager
async def prepare_whisper(transcriber: FasterWhisperTranscriber) -> AsyncIterator[None]:
    """Keep the initial model download independent of text sessions and upload deadlines."""
    async def load() -> None:
        try:
            async with asyncio.timeout(600):
                await transcriber.warm_up()
        except Exception as exc:
            # Inference retries model loading. Text sessions remain available.
            logger.warning('Whisper warm-up failed (%s)', type(exc).__name__)

    task = asyncio.create_task(load())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


class WebMount(Mount):
    """Leave API routing to FastAPI, including 405 responses and their Allow header."""

    def matches(self, scope: Scope) -> tuple[Match, Scope]:
        if is_api_path(scope['path']):
            return Match.NONE, {}
        return super().matches(scope)


def create_app(
    settings: Settings | None = None,
    classifier: Classifier | None = None,
    repository: Repository | None = None,
    language_classifiers: Mapping[Language, Classifier] | None = None,
    transcriber: Transcriber | None = None,
) -> FastAPI:
    settings = settings or Settings.env()
    settings.validate()
    protocol, *others = load_protocols()
    create_default_classifier = classifier is None
    if classifier is None:
        classifier = (
            FixtureClassifier() if settings.classifier == 'fixture' else RemoteClassifier(settings)
        )
    if language_classifiers is None and create_default_classifier:
        languages = sorted({p.language for p in (protocol, *others)} - {'fr'})
        if settings.classifier == 'fixture':
            language_classifiers = {language: FixtureClassifier(language) for language in languages}
        else:
            language_classifiers = {
                language: RemoteClassifier(settings, language=language) for language in languages
            }
    if transcriber is None:
        transcriber = (
            FixtureTranscriber()
            if settings.transcriber == 'fixture'
            else FasterWhisperTranscriber(settings)
        )

    def build(p: Protocol) -> Repository:
        if settings.repository == 'json':
            return JsonRepository(p)
        return QdrantRepository(p, settings.qdrant_url, settings.qdrant_key)

    repository = repository or build(protocol)
    extra = tuple((p, build(p)) for p in others)
    workflow = Workflow(protocol, classifier, repository, settings.graph, extra, language_classifiers)
    sessions = SessionService(workflow, db_path=settings.session_db_path)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        sessions.release_stale_reservations()
        try:
            async with AsyncExitStack() as stack:
                if isinstance(transcriber, FasterWhisperTranscriber):
                    await stack.enter_async_context(prepare_whisper(transcriber))
                opened = set()
                for adapter in (*workflow.classifiers.values(), *workflow.repositories.values()):
                    if isinstance(adapter, HttpAdapter) and id(adapter) not in opened:
                        await stack.enter_async_context(adapter.lifespan())
                        opened.add(id(adapter))
                yield
        finally:
            sessions.close()

    app = FastAPI(title='SecoursIA (simulation)', version='0.2.0', lifespan=lifespan)
    limiter = SlidingWindowLimiter(
        general_rpm=settings.rate_limit_per_minute,
        session_create_rpm=settings.session_create_limit_per_minute,
    )

    def _client_key(request: Request) -> str:
        if settings.trust_proxy_headers:
            forwarded = request.headers.get('x-real-ip', '').strip()
            with suppress(ValueError):
                return str(ip_address(forwarded))
        return request.client.host if request.client else 'unknown'

    @app.middleware('http')
    async def headers(request: Request, call_next: RequestResponseEndpoint) -> Response:
        path = request.scope['path']
        api_request = is_api_path(path)
        bucket = 'session_create' if request.method == 'POST' and path == '/api/sessions' else 'api'
        if (
            api_request
            and path != '/api/health'
            and not limiter.allow(_client_key(request), bucket=bucket)
        ):
            problem = ApiError(
                code='rate_limited',
                detail='Trop de requêtes. Patientez quelques secondes.',
            )
            response: Response = JSONResponse(
                problem.model_dump(),
                status_code=429,
                headers={'Retry-After': '60'},
            )
        else:
            try:
                response = await call_next(request)
            except Exception as exc:
                if not api_request:
                    raise
                # Never log the raw URL (session token), submitted text or provider payload.
                logger.error('Unexpected API failure (%s)', type(exc).__name__)
                problem = ApiError(
                    code='internal_error', detail='Service temporairement indisponible.'
                )
                response = JSONResponse(problem.model_dump(), status_code=500)
        if api_request:
            response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Permissions-Policy'] = (
            'geolocation=(self), microphone=(self), camera=(), payment=(), usb=()'
        )
        return response

    install_api(app, settings, sessions, transcriber)
    web = ROOT.parent / 'frontend' / 'public'
    if not web.is_dir():
        web = ROOT / 'web'
    if web.is_dir():
        app.router.routes.append(WebMount('/', StaticFiles(directory=web, html=True), name='web'))
    return app


app = create_app()
