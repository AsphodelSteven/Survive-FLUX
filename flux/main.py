import asyncio
import logging
import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, WebSocket
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from flux.state_machine import FluxMachine
from flux.api.routes import router
from flux.api.ws_handler import ws_endpoint, broadcast_loop

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("flux.main")

_machine: FluxMachine | None = None
_broadcast_task: asyncio.Task | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _machine, _broadcast_task
    _machine = FluxMachine()
    await _machine.start()
    _broadcast_task = asyncio.create_task(broadcast_loop())
    log.info("FLUX EMS online")
    yield
    if _broadcast_task:
        _broadcast_task.cancel()
    if _machine:
        await _machine.stop()
    log.info("FLUX EMS shutdown complete")


app = FastAPI(
    title="FLUX Industrial EMS",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"], # Your Vite port
    allow_credentials=True,
    allow_methods=["*"], # Allows POST, GET, etc.
    allow_headers=["*"],
)

app.include_router(router)


@app.websocket("/ws")
async def websocket_route(websocket: WebSocket):
    await ws_endpoint(websocket)


static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.isdir(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.get("/")
async def index():
    return FileResponse(os.path.join(static_dir, "index.html"))
