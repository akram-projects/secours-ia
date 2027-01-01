"""FastAPI routes and translation of session errors to public, redacted responses."""

from typing import Annotated

from fastapi import APIRouter, FastAPI, File, Form, Request, Response, UploadFile
from fastapi.exception_handlers import http_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from starlette.exceptions import HTTPException as HttpError
from starlette.formparsers import MultiPartException

from .config import Settings
from .health import readiness
from .models import (
    ApiError,
    Bilan,
    CreatedSession,
    DeclaredGesture,
    GestureInput,
    Health,
    Language,
    LocationInput,
    LocationView,
    Readiness,
    SessionView,
    StartSession,
    TranscriptionResult,
    Turn,
)
from .sessions import SessionCode, SessionError, SessionService
from .transcribe import (
    FixtureTranscriber,
    TranscribeCode,
    TranscribeError,
    Transcriber,
    transcribe_upload,
)

ERRORS: dict[SessionCode, tuple[int, str]] = {
    'language_unavailable': (422, 'Langue indisponible pour cette simulation.'),
    'session_not_found': (404, 'Session inconnue ou expirée'),
    'session_capacity': (503, 'Capacité de démonstration atteinte'),
    'stale_revision': (409, 'Révision obsolète. Rechargez la session.'),
    'invalid_action': (409, 'Action non autorisée dans cet état'),
    'turn_in_progress': (409, 'Une réponse est déjà en cours de traitement.'),
}

TRANSCRIBE_ERRORS: dict[TranscribeCode, tuple[int, str]] = {
    'unsupported_audio_format': (415, 'Format audio non pris en charge.'),
    'audio_too_large': (413, 'Fichier audio trop volumineux.'),
    'audio_too_long': (413, 'Enregistrement limité à 20 secondes.'),
    'transcript_too_long': (422, 'Transcription limitée à 500 caractères.'),
    'empty_audio': (422, 'Enregistrement audio vide ou aucune parole détectée.'),
    'invalid_audio': (422, 'Enregistrement audio illisible ou corrompu.'),
    'transcriber_timeout': (504, 'Délai de transcription dépassé.'),
    'transcriber_unavailable': (503, 'Service de transcription indisponible.'),
}


def is_api_path(path: str) -> bool:
    return path == '/api' or path.startswith('/api/')


def install_api(
    app: FastAPI,
    settings: Settings,
    sessions: SessionService,
    transcriber: Transcriber | None = None,
) -> None:
    transcriber = transcriber or FixtureTranscriber()
    router = APIRouter(prefix='/api', responses={500: {'model': ApiError}})

    @app.exception_handler(HttpError)
    async def http_error(request: Request, exc: HttpError) -> Response:
        if not is_api_path(request.scope['path']):
            return await http_exception_handler(request, exc)
        code, detail = {
            404: ('route_not_found', 'Route API inconnue.'),
            405: ('method_not_allowed', 'Méthode non autorisée.'),
        }.get(exc.status_code, ('http_error', 'Requête impossible à traiter.'))
        return JSONResponse(
            ApiError(code=code, detail=detail).model_dump(),
            status_code=exc.status_code,
            headers=exc.headers,
        )

    @app.exception_handler(SessionError)
    async def session_error(request: Request, exc: SessionError) -> JSONResponse:
        status, detail = ERRORS[exc.code]
        return JSONResponse(ApiError(code=exc.code, detail=detail).model_dump(), status_code=status)

    @app.exception_handler(TranscribeError)
    async def transcribe_error(request: Request, exc: TranscribeError) -> JSONResponse:
        status, detail = TRANSCRIBE_ERRORS[exc.code]
        return JSONResponse(ApiError(code=exc.code, detail=detail).model_dump(), status_code=status)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError) -> JSONResponse:
        # FastAPI's default validation payload can echo the submitted description.
        error = ApiError(
            code='invalid_request', detail='Requête invalide. Vérifiez les champs envoyés.'
        )
        return JSONResponse(error.model_dump(), status_code=422)

    @router.get('/health')
    async def health() -> Health:
        return Health(
            languages=tuple(sessions.workflow.classifiers),
            transcription=settings.transcriber == 'faster_whisper',
            classifier=settings.classifier,
            graph=settings.graph,
            repository=settings.repository,
        )

    @router.get('/health/ready', responses={503: {'model': Readiness}})
    async def ready(response: Response) -> Readiness:
        result = await readiness(sessions.workflow)
        if result.status != 'ready':
            response.status_code = 503
        return result

    @router.post(
        '/sessions', status_code=201, responses={422: {'model': ApiError}, 503: {'model': ApiError}}
    )
    async def start(body: StartSession | None = None) -> CreatedSession:
        return sessions.create(body.language if body else 'fr')

    @router.get('/sessions/{token}', responses={404: {'model': ApiError}})
    async def get(token: str) -> SessionView:
        return sessions.get(token)

    @router.post(
        '/sessions/{token}/turn',
        responses={
            404: {'model': ApiError},
            409: {'model': ApiError},
            422: {'model': ApiError},
        },
    )
    async def turn(token: str, body: Turn) -> SessionView:
        return await sessions.turn(token, body)

    @router.put(
        '/sessions/{token}/location',
        responses={
            404: {'model': ApiError},
            409: {'model': ApiError},
            422: {'model': ApiError},
        },
    )
    async def put_location(token: str, body: LocationInput) -> LocationView:
        return sessions.set_location(token, body)

    @router.get('/sessions/{token}/location', responses={404: {'model': ApiError}})
    async def get_location(token: str) -> LocationView:
        return sessions.get_location(token)

    @router.post(
        '/sessions/{token}/gestures',
        status_code=201,
        responses={
            404: {'model': ApiError},
            409: {'model': ApiError},
            422: {'model': ApiError},
        },
    )
    async def post_gesture(token: str, body: GestureInput) -> DeclaredGesture:
        return sessions.declare_gesture(token, body)

    @router.get('/sessions/{token}/bilan', responses={404: {'model': ApiError}})
    async def get_bilan(token: str) -> Bilan:
        return sessions.get_bilan(token)

    @router.delete('/sessions/{token}', status_code=204, responses={409: {'model': ApiError}})
    async def delete(token: str, only_if_empty: bool = False) -> Response:
        sessions.delete(token, only_if_empty=only_if_empty)
        return Response(status_code=204)

    class AudioRoute(APIRoute):
        """Bound the entire multipart stream before FastAPI spools files to disk."""

        def get_route_handler(self):
            handler = super().get_route_handler()

            async def limited(request: Request) -> Response:
                # Allow multipart headers and the language field in addition to the file.
                remaining = settings.whisper_max_audio_bytes + 64 * 1024

                async def receive():
                    nonlocal remaining
                    message = await request.receive()
                    remaining -= len(message.get('body', b''))
                    if remaining < 0:
                        # Starlette closes partial uploads on a multipart error.
                        raise MultiPartException('Upload too large')
                    return message

                try:
                    return await handler(Request(request.scope, receive))
                except HttpError as exc:
                    if remaining < 0:
                        raise TranscribeError('audio_too_large') from exc
                    raise

            return limited

    uploads = APIRouter(route_class=AudioRoute)

    @uploads.post(
        '/transcriptions',
        responses={
            413: {'model': ApiError},
            415: {'model': ApiError},
            422: {'model': ApiError},
            503: {'model': ApiError},
            504: {'model': ApiError},
        },
    )
    async def transcribe(
        audio: Annotated[UploadFile, File(...)],
        language: Annotated[Language, Form()] = 'fr',
    ) -> TranscriptionResult:
        return await transcribe_upload(
            transcriber,
            audio,
            language,
            max_audio_bytes=settings.whisper_max_audio_bytes,
        )

    @uploads.post('/transcribe', deprecated=True)
    async def legacy_transcribe(
        file: Annotated[UploadFile, File(...)],
        language: Annotated[Language, Form()] = 'fr',
    ) -> TranscriptionResult:
        return await transcribe(file, language)

    router.include_router(uploads)
    app.include_router(router)
