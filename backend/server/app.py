"""The web application: FastAPI routes over `StreamService`.

What the libraries do, so this file does not have to:
    FastAPI      routing, validation, the OpenAPI document and `/docs`, WebSocket, server-sent
                 events (`EventSourceResponse`), the request body limit (`max_body_size`)
    Starlette    CORS (`CORSMiddleware`), static files without path traversal (`StaticFiles`)
    Pydantic     the typed models in `models.py`
    uvicorn      the server (`__main__.py`)

What is here is the project's own: the endpoints, the API key check, the error shape, and the
WebSocket protocol. See `docs/stream-contract.md`.
"""
import asyncio
import queue
import secrets
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import AsyncIterable, Optional, Tuple

from fastapi import APIRouter, Depends, FastAPI, Query, Request, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from anticipatory import speech

from . import models
from .events import ServiceError, VERSION, error_body
from .service import StreamService

LOCAL_ORIGINS = r"^https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?$"
MAX_REPLAY_DELAY_MS = 2000
WS_IDLE_SECONDS = 300.0
VOICE_MAX_SECONDS = 120.0           # one spoken session; the audio is 16 kHz, 16-bit, mono
ERRORS = {code: {"model": models.ErrorBody} for code in (400, 401, 404, 409, 413)}


@dataclass(frozen=True)
class Settings:
    api_key: Optional[str] = None
    cors_origins: Tuple[str, ...] = ()                 # exact origins, or ("*",) for any
    cors_origin_regex: Optional[str] = LOCAL_ORIGINS   # default: a page served from this machine
    static_dir: Optional[Path] = None
    ws_idle_seconds: float = WS_IDLE_SECONDS
    voice_max_seconds: float = VOICE_MAX_SECONDS


def _key_matches(supplied: Optional[str], expected: str) -> bool:
    return supplied is not None and secrets.compare_digest(supplied.encode(), expected.encode())


def _supplied_key(headers, query) -> Optional[str]:
    """`X-API-Key`, `Authorization: Bearer ...`, or `?api_key=` (browsers cannot set headers on
    EventSource or WebSocket, so the query form exists for them)."""
    bearer = headers.get("authorization", "")
    return (headers.get("x-api-key") or (bearer[7:] if bearer.lower().startswith("bearer ") else None)
            or query.get("api_key"))


def create_app(service: Optional[StreamService] = None, settings: Settings = Settings()) -> FastAPI:
    service = service or StreamService()
    app = FastAPI(title="Anticipatory commerce stream interface", version=str(VERSION),
                  max_body_size=max(service.limits.max_body_bytes, service.limits.max_upload_bytes),
                  description="Feed a shopping request to the agent one word at a time and watch "
                              "its trace. Contract: docs/stream-contract.md.")

    # -- errors in the project's one shape: {"error": {"code", "message"}} ---------------------

    def fail(status: int, code: str, message: str) -> JSONResponse:
        return JSONResponse(error_body(code, message), status_code=status)

    @app.exception_handler(ServiceError)
    async def on_service_error(_: Request, err: ServiceError):
        return fail(err.status, err.code, err.message)

    @app.exception_handler(RequestValidationError)
    async def on_invalid(_: Request, err: RequestValidationError):
        first = err.errors()[0] if err.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", ()) if p != "body")
        return fail(400, "bad_request", f"{where}: {first.get('msg', 'invalid request')}".strip(": "))

    @app.exception_handler(StarletteHTTPException)
    async def on_http_error(_: Request, err: StarletteHTTPException):
        codes = {404: "not_found", 405: "method_not_allowed", 413: "body_too_large"}
        return fail(err.status_code, codes.get(err.status_code, "http_error"), str(err.detail))

    @app.exception_handler(Exception)
    async def on_crash(_: Request, __: Exception):
        return fail(500, "internal", "internal error")              # never leak internals

    # -- middleware: CORS and headers ---------------------------------------------------------

    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins),
                       allow_origin_regex=None if "*" in settings.cors_origins else settings.cors_origin_regex,
                       allow_methods=["GET", "POST", "OPTIONS"],
                       allow_headers=["Content-Type", "X-API-Key", "Authorization"], max_age=600)

    @app.middleware("http")
    async def headers(request: Request, call_next):
        # the framework limit is the upload's; every other endpoint keeps the small one
        if request.url.path != "/api/upload" and int(request.headers.get("content-length") or 0) > service.limits.max_body_bytes:
            return fail(413, "body_too_large", f"a body is limited to {service.limits.max_body_bytes // 1024} KB")
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    # -- the API key --------------------------------------------------------------------------

    async def require_key(request: Request) -> None:
        if settings.api_key and not _key_matches(_supplied_key(request.headers, request.query_params),
                                                 settings.api_key):
            raise ServiceError(401, "unauthorized", "missing or wrong API key")

    public = APIRouter(prefix="/api")
    api = APIRouter(prefix="/api", dependencies=[Depends(require_key)], responses=ERRORS)

    @public.get("/health", response_model=models.Health, tags=["meta"])
    def health():
        return {"status": "ok"}

    @api.get("/info", response_model=models.Info, tags=["meta"])
    def info():
        return dict(service.info(), auth_required=bool(settings.api_key))

    # -- live, stateless: the words so far in, the event for the last word out -----------------

    @api.post("/step", response_model=models.WordEvent, tags=["live"],
              summary="The event for the last of the words so far")
    def step(body: models.RunRequest):
        return service.step(body.words, body.agent, body.request_id, body.max_wasted_searches)

    @api.post("/answer", response_model=models.FinalEvent, tags=["live"],
              summary="The final answer for a finished request")
    def answer(body: models.RunRequest):
        return service.answer(body.words, body.agent, body.request_id, body.max_wasted_searches)

    @api.post("/run", response_model=models.RunResult, tags=["live"],
              summary="Every event of a whole request at once")
    def run(body: models.RunRequest):
        return {"events": service.run(body.words, body.agent, body.request_id, body.max_wasted_searches)}

    @api.post("/feedback", response_model=models.FeedbackResult, tags=["live"],
              summary="Tell the agent this product was what the shopper wanted")
    def feedback(body: models.FeedbackRequest):
        return service.feedback(body.words, body.product_id)

    # -- replay as server-sent events ---------------------------------------------------------

    def replay_events(text: Optional[str] = Query(None), example: Optional[str] = Query(None),
                      agent: str = Query("hybrid"),
                      max_wasted_searches: Optional[int] = Query(None, ge=0, le=10)):
        """Validate and compute before streaming starts, so a bad request is a plain JSON error."""
        return list(service.replay(text=text, example=example, agent=agent,
                                   max_wasted_searches=max_wasted_searches))

    @api.get("/catalogue", response_model=models.CataloguePage, tags=["examples"],
             summary="Search the shop's products by typing (every word typed must start a word of the product)")
    def catalogue(q: str = "", limit: int = 50, offset: int = 0):
        return service.catalogue(q, limit, offset)

    @api.post("/upload", response_model=models.UploadResult, tags=["examples"],
              summary="Keep a test file (dev.jsonl format) so it can be listed, replayed and scored")
    def upload(body: models.UploadRequest):
        return service.upload(body.name, body.data)

    @api.get("/replay", response_class=EventSourceResponse, tags=["replay"],
             summary="Stream a whole request, paced, as server-sent events")
    async def replay(events=Depends(replay_events),
                     delay_ms: int = Query(400, description="pause after the start and each word; capped at 2000")
                     ) -> AsyncIterable[ServerSentEvent]:
        delay = max(0, min(delay_ms, MAX_REPLAY_DELAY_MS)) / 1000.0
        for event in events:
            yield ServerSentEvent(data=event, event=event["type"],
                                  id=str(event["seq"]) if "seq" in event else None)
            if delay and event["type"] in ("start", "word"):
                await asyncio.sleep(delay)
        yield ServerSentEvent(data={"type": "done", "version": VERSION}, event="done")

    # -- examples and results -----------------------------------------------------------------

    @api.get("/examples", response_model=models.ExamplesPage, tags=["examples"])
    def examples(set: str = "dev", tag: Optional[str] = None, limit: int = 50, offset: int = 0):
        return service.examples(set, tag, limit, offset)

    @api.get("/examples/{example_id}", response_model=models.ExampleDetail, tags=["examples"])
    def example(example_id: str):
        return service.example_detail(example_id)

    @api.get("/results/{set_name}", response_model=models.Results, tags=["examples"])
    def results(set_name: str):
        return service.results(set_name)

    app.include_router(public)
    app.include_router(api)

    # -- live, pushed: one WebSocket per request ----------------------------------------------

    async def send_error(ws: WebSocket, err: ServiceError) -> None:
        await ws.send_json(err.body() | {"type": "error", "version": VERSION})

    @app.websocket("/api/ws")
    async def live(ws: WebSocket):
        """Send `{"word": "beige"}` per word and `{"finish": true}` at the end; the server pushes a
        `start` event on connect, a `word` event per word and a `final` event, then closes."""
        if settings.api_key and not _key_matches(_supplied_key(ws.headers, ws.query_params),
                                                 settings.api_key):
            await ws.close(code=1008)        # closed before accept: the handshake gets HTTP 403
            return
        await ws.accept()
        try:
            limit = ws.query_params.get("max_wasted_searches")
            try:
                limit = int(limit) if limit not in (None, "") else None
            except ValueError:
                raise ServiceError(400, "bad_search_limit", "max_wasted_searches must be a whole number from 0 to 10")
            run = service.new_run(ws.query_params.get("agent", "hybrid"), ws.query_params.get("request_id"),
                                  max_wasted_searches=limit)
        except ServiceError as err:
            await send_error(ws, err)
            await ws.close(code=1008)
            return
        try:
            await ws.send_json(run.start_event())
            while True:
                try:
                    message = await asyncio.wait_for(ws.receive_json(), settings.ws_idle_seconds)
                except asyncio.TimeoutError:
                    await ws.close(code=1001)                       # going away: idle too long
                    return
                except ValueError:
                    await send_error(ws, ServiceError(400, "bad_json", "send JSON text messages"))
                    continue
                try:
                    if not isinstance(message, dict):
                        raise ServiceError(400, "bad_request", "each message must be a JSON object")
                    if message.get("finish"):
                        await ws.send_json(await run_in_threadpool(run.finish))
                        await ws.close(code=1000)
                        return
                    await ws.send_json(await run_in_threadpool(run.push, message.get("word")))
                except ServiceError as err:
                    await send_error(ws, err)
                    if err.status in (409, 413):                    # the run cannot continue
                        await ws.close(code=1008)
                        return
        except WebSocketDisconnect:
            return

    # -- speech: the browser streams audio, the server answers with the words it heard ---------------

    @app.websocket("/api/voice")
    async def voice(ws: WebSocket):
        """Send 16 kHz, 16-bit, mono PCM audio as binary messages and `{"stop": true}` when done. The server
        pushes `ready`, then `partial` (the transcript so far), `word` (a word that can no longer change, with
        a `note` when a brand name was put back by sound) and `over` (ten seconds of silence ended the request) or `idle` (nothing was said for ten seconds).
        The words are for the page to send to `/api/ws`; this endpoint decides nothing about products."""
        if settings.api_key and not _key_matches(_supplied_key(ws.headers, ws.query_params),
                                                 settings.api_key):
            await ws.close(code=1008)
            return
        await ws.accept()
        try:
            recognizer = await run_in_threadpool(speech.load_recognizer)
        except speech.VoiceUnavailable as err:
            await ws.send_json({"type": "error", "version": VERSION,
                                "error": {"code": "voice_unavailable", "message": str(err)}})
            await ws.close(code=1008)
            return
        loop, audio, events = asyncio.get_running_loop(), queue.Queue(), asyncio.Queue()
        brand_ear = ws.query_params.get("brand_ear", "1") != "0"

        last_partial = [""]

        def partial(text: str) -> None:
            if text != last_partial[0]:                       # only when it changes
                last_partial[0] = text
                loop.call_soon_threadsafe(events.put_nowait, {"type": "partial", "text": text})

        def work() -> None:
            try:
                for word, note, over in speech.spoken_words(iter(audio.get, None), recognizer, brand_ear, on_partial=partial):
                    kind = {"type": "idle" if over == "idle" else "over"} if over else {"type": "word", "word": word, "note": note}
                    loop.call_soon_threadsafe(events.put_nowait, kind)
            finally:
                loop.call_soon_threadsafe(events.put_nowait, None)

        threading.Thread(target=work, daemon=True).start()

        async def push() -> None:
            while (event := await events.get()) is not None:
                await ws.send_json(dict(event, version=VERSION))

        sender = asyncio.create_task(push())
        try:
            await ws.send_json({"type": "ready", "version": VERSION, "sample_rate": speech.SAMPLE_RATE})
            received = 0.0
            while True:
                try:
                    message = await asyncio.wait_for(ws.receive(), settings.ws_idle_seconds)
                except asyncio.TimeoutError:
                    break
                if message.get("type") == "websocket.disconnect":
                    break
                if message.get("bytes") is not None:
                    received += len(message["bytes"]) / (2 * speech.SAMPLE_RATE)
                    if received > settings.voice_max_seconds:
                        await ws.send_json({"type": "error", "version": VERSION, "error": {
                            "code": "voice_too_long", "message": f"one spoken session is at most {settings.voice_max_seconds:.0f} seconds"}})
                        break
                    audio.put(message["bytes"])
                elif message.get("text") and '"stop"' in message["text"]:
                    break
        finally:
            audio.put(None)                                     # lets the recogniser finish its last words
            try:
                await asyncio.wait_for(sender, 10)
            except (asyncio.TimeoutError, Exception):
                sender.cancel()
            try:
                await ws.close(code=1000)
            except Exception:
                pass

    # -- the UI, if a folder is given: after the API so it cannot shadow it -------------------

    if settings.static_dir is not None:
        app.mount("/", StaticFiles(directory=str(settings.static_dir), html=True), name="ui")
    return app
