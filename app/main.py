from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from pathlib import Path
from typing import Annotated

from fastapi import BackgroundTasks, Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .config import Settings
from .database import Database
from .services import ModelClient, ModelUnavailable, UpdaterClient, asks_for_status, parse_note_command, system_status


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: str | None = None


class NoteRequest(BaseModel):
    content: str = Field(min_length=1, max_length=4000)


class LoginRequest(BaseModel):
    password: str = Field(min_length=1, max_length=500)


class DeployRequest(BaseModel):
    tag: str = Field(min_length=1, max_length=100)


def _sign(value: str, secret: str) -> str:
    return hmac.new(secret.encode(), value.encode(), hashlib.sha256).hexdigest()


def _new_session(secret: str) -> str:
    issued_at = str(int(time.time()))
    return f"{issued_at}.{_sign(issued_at, secret)}"


def _valid_session(session: str | None, secret: str) -> bool:
    if not session or "." not in session:
        return False
    issued_at, signature = session.split(".", 1)
    try:
        fresh = int(time.time()) - int(issued_at) < 8 * 60 * 60
    except ValueError:
        return False
    return fresh and hmac.compare_digest(signature, _sign(issued_at, secret))


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    database = Database(settings.data_dir)
    model = ModelClient(settings)
    updater = UpdaterClient(settings)
    app = FastAPI(title="Local Assistant", version="0.1.0")
    static_dir = Path(__file__).resolve().parent.parent / "static"
    app.mount("/static", StaticFiles(directory=static_dir), name="static")

    def require_admin(admin_session: Annotated[str | None, Cookie()] = None) -> None:
        if not _valid_session(admin_session, settings.session_secret):
            raise HTTPException(status_code=401, detail="Admin authentication required")

    @app.get("/", include_in_schema=False)
    async def home() -> FileResponse:
        return FileResponse(static_dir / "index.html")

    @app.get("/game", include_in_schema=False)
    async def game() -> FileResponse:
        return FileResponse(static_dir / "game.html")

    @app.get("/api/health")
    async def health() -> dict:
        return {"status": "ok", "model_ready": await model.healthy()}

    @app.get("/api/conversations")
    async def conversations() -> list[dict]:
        return database.list_conversations()

    @app.get("/api/conversations/{conversation_id}")
    async def conversation(conversation_id: str) -> dict:
        return {"id": conversation_id, "messages": database.messages_for(conversation_id)}

    @app.post("/api/chat")
    async def chat(payload: ChatRequest) -> dict:
        conversation_id = payload.conversation_id or database.create_conversation(payload.message)
        try:
            database.add_message(conversation_id, "user", payload.message)
        except KeyError:
            raise HTTPException(status_code=404, detail="Conversation not found")

        note = parse_note_command(payload.message)
        if note:
            saved = database.save_note(note)
            answer = f"Saved note: {saved['content']}"
            tool = "memory"
        elif asks_for_status(payload.message):
            status = system_status(settings)
            answer = "Pi status: " + json.dumps(status, separators=(",", ": "))
            tool = "system_status"
        else:
            try:
                answer = await model.complete(database.messages_for(conversation_id))
                tool = None
            except ModelUnavailable as error:
                answer = str(error)
                tool = "model_unavailable"
        database.add_message(conversation_id, "assistant", answer)
        return {"conversation_id": conversation_id, "content": answer, "tool": tool}

    @app.get("/api/notes")
    async def notes(query: str = "") -> list[dict]:
        return database.search_notes(query)

    @app.post("/api/notes")
    async def add_note(payload: NoteRequest) -> dict:
        return database.save_note(payload.content)

    @app.delete("/api/notes/{note_id}")
    async def delete_note(note_id: str) -> Response:
        if not database.delete_note(note_id):
            raise HTTPException(status_code=404, detail="Note not found")
        return Response(status_code=204)

    @app.get("/api/system/status")
    async def status() -> dict:
        return {**system_status(settings), "model_ready": await model.healthy()}

    @app.post("/api/admin/login")
    async def login(payload: LoginRequest, response: Response) -> dict:
        if not hmac.compare_digest(payload.password, settings.admin_password):
            raise HTTPException(status_code=401, detail="Incorrect password")
        response.set_cookie("admin_session", _new_session(settings.session_secret), httponly=True, samesite="strict", max_age=8 * 60 * 60)
        return {"authenticated": True}

    @app.post("/api/admin/logout")
    async def logout(response: Response) -> Response:
        response.delete_cookie("admin_session")
        response.status_code = 204
        return response

    @app.get("/api/admin/export", dependencies=[Depends(require_admin)])
    async def export_data(background_tasks: BackgroundTasks) -> FileResponse:
        if not database.path.exists():
            raise HTTPException(status_code=404, detail="No database exists yet")
        temporary = settings.data_dir / f"export-{int(time.time())}.db"
        database.backup_to(temporary)
        background_tasks.add_task(temporary.unlink, missing_ok=True)
        return FileResponse(temporary, media_type="application/x-sqlite3", filename="local-assistant-backup.db", background=background_tasks)

    @app.post("/api/admin/restore", dependencies=[Depends(require_admin)])
    async def restore_data(request: Request) -> dict:
        content = await request.body()
        if not content or len(content) > 100 * 1024 * 1024:
            raise HTTPException(status_code=400, detail="Backup must be between 1 byte and 100 MB")
        temporary = settings.data_dir / "restore-upload.db"
        temporary.write_bytes(content)
        try:
            database.restore_from(temporary)
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from error
        finally:
            temporary.unlink(missing_ok=True)
        return {"restored": True}

    @app.get("/api/deploy/status", dependencies=[Depends(require_admin)])
    async def deploy_status() -> dict:
        return await updater.request("GET", "/status")

    @app.post("/api/deploy/check", dependencies=[Depends(require_admin)])
    async def deploy_check() -> dict:
        return await updater.request("POST", "/check")

    @app.post("/api/deploy/apply", dependencies=[Depends(require_admin)])
    async def deploy_apply(payload: DeployRequest) -> dict:
        return await updater.request("POST", "/apply", payload.model_dump())

    @app.post("/api/deploy/rollback", dependencies=[Depends(require_admin)])
    async def deploy_rollback() -> dict:
        return await updater.request("POST", "/rollback")

    @app.get("/api/deploy/logs", dependencies=[Depends(require_admin)])
    async def deploy_logs() -> dict:
        return await updater.request("GET", "/logs")

    @app.post("/api/deploy/restart", dependencies=[Depends(require_admin)])
    async def deploy_restart() -> dict:
        return await updater.request("POST", "/restart")

    return app


app = create_app()
