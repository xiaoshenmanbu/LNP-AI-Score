"""启动、中止和查询。页面只发这几个动作，不直接碰设备。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.errors import BusyError, GateError
from app.orchestration.engine import Engine

router = APIRouter(prefix="/api")


class TopNRequest(BaseModel):
    top_n: int = Field(ge=1)


def _engine(request: Request) -> Engine:
    return request.app.state.engine


@router.get("/health")
async def health() -> dict:
    return {"ok": True}


@router.get("/pipeline")
async def pipeline(request: Request):
    return _engine(request).view()


@router.post("/pipeline/run")
async def run_all(request: Request) -> dict:
    await _start(request, None, auto=True)
    return {"ok": True}


@router.post("/pipeline/stop")
async def stop_all(request: Request) -> dict:
    await _engine(request).stop()
    return {"ok": True}


@router.post("/steps/{step_id}/top-n")
async def update_top_n(step_id: str, body: TopNRequest, request: Request) -> dict:
    engine = _engine(request)
    try:
        await engine.set_top_n(step_id, body.top_n)
    except GateError as exc:
        await _reject(engine, exc)
    return {"ok": True}


@router.post("/steps/{step_id}/start")
async def start_step(step_id: str, request: Request) -> dict:
    await _start(request, step_id, auto=False)
    return {"ok": True}


@router.post("/steps/{step_id}/abort")
async def abort_step(step_id: str, request: Request) -> dict:
    engine = _engine(request)
    if engine.state != "running" or engine.current_id != step_id:
        await _reject(engine, GateError("该步骤未在运行"))
    await engine.stop()
    return {"ok": True}


async def _start(request: Request, step_id: str | None, auto: bool) -> None:
    engine = _engine(request)
    try:
        await engine.start(step_id, auto=auto)
    except (GateError, BusyError) as exc:
        await _reject(engine, exc)


async def _reject(engine: Engine, exc: Exception) -> None:
    engine.log(str(exc), "err")
    await engine.emit()
    raise HTTPException(status_code=409, detail=str(exc))
