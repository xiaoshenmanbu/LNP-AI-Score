"""控制服务入口。"""

from __future__ import annotations

from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.hub import Hub
from app.api.routes import router as api_router
from app.api.ws import router as ws_router
from app.config import ROOT, load_config
from app.devices import build_devices
from app.devices.base import Robot
from app.orchestration.engine import Engine
from app.steps import build_steps


@asynccontextmanager
async def lifespan(app: FastAPI):
    config = load_config()
    devices = build_devices(config.devices)
    robot = devices.get("robot")
    if not isinstance(robot, Robot):
        raise RuntimeError("devices.yaml 需要一项 id 为 robot 的搬运机器人")
    engine = Engine(
        steps=build_steps(config.steps, devices),
        devices=devices,
        robot=robot,
        hub=Hub(),
    )
    app.state.engine = engine
    app.state.hub = engine.hub
    await engine.startup()
    yield
    await engine.shutdown()


app = FastAPI(title="智能实验流程控制", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(api_router)
app.include_router(ws_router)
_screen_dir = ROOT / "outputs" / "ai_screen"
_screen_dir.mkdir(parents=True, exist_ok=True)
app.mount("/screen-images", StaticFiles(directory=_screen_dir), name="screen-images")


def main() -> None:
    uvicorn.run(app, host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
