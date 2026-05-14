import uvicorn
from flux.config import settings

if __name__ == "__main__":
    uvicorn.run(
        "flux.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
        log_level="info",
        ws_ping_interval=20,
        ws_ping_timeout=30,
    )
