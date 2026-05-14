import asyncio
import logging
import time
import aiohttp
from dataclasses import dataclass
from flux.config import settings
from flux import database as db

log = logging.getLogger("flux.c2.atmosphere")


@dataclass
class AtmospherePacket:
    forecast_type: str = "CLEAR"
    intensity: float = 0.0
    duration_hours: float = 0.0
    stability_hours: float = 4.0
    received_at: float = 0.0

    @property
    def is_flood_risk(self) -> bool:
        return self.forecast_type == "FLOOD" and self.intensity > 0.4

    @property
    def is_high_wind(self) -> bool:
        return self.forecast_type == "HIGH_WIND" and self.intensity > 0.5

    @property
    def is_stale(self) -> bool:
        return (time.monotonic() - self.received_at) > (self.duration_hours * 3600 + 600)


class AtmosphereClient:
    def __init__(self) -> None:
        self.latest: AtmospherePacket = AtmospherePacket(received_at=time.monotonic())
        self._poll_interval_s: float = 60.0
        self._running: bool = False
        self._task: asyncio.Task | None = None

    def start(self) -> None:
        self._running = True
        self._task = asyncio.create_task(self._poll_loop())

    def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()

    async def _poll_loop(self) -> None:
        while self._running:
            await self._fetch()
            await asyncio.sleep(self._poll_interval_s)

    async def _fetch(self) -> None:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    f"{settings.atmosphere_endpoint}/api/forecast",
                    params={"node": settings.node_id},
                    timeout=aiohttp.ClientTimeout(total=5),
                ) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        await self._ingest(data)
        except Exception as e:
            log.debug("Atmosphere fetch failed (offline-ok): %s", e)

    async def _ingest(self, data: dict) -> None:
        pkt = AtmospherePacket(
            forecast_type=data.get("forecast_type", "CLEAR"),
            intensity=float(data.get("intensity", 0.0)),
            duration_hours=float(data.get("duration_hours", 0.0)),
            stability_hours=float(data.get("stability_hours", 4.0)),
            received_at=time.monotonic(),
        )
        self.latest = pkt
        await db.cache_atmosphere(data)
        log.info(
            "Atmosphere: %s intensity=%.2f dur=%.1fh stability=%.1fh",
            pkt.forecast_type,
            pkt.intensity,
            pkt.duration_hours,
            pkt.stability_hours,
        )

        if pkt.is_flood_risk or pkt.is_high_wind:
            await db.log_event(
                event_type="ATMOSPHERE",
                message=f"Adverse forecast received: {pkt.forecast_type} intensity={pkt.intensity:.2f}",
                severity="WARN",
                payload=data,
            )

    def ingest_direct(self, data: dict) -> None:
        asyncio.create_task(self._ingest(data))

    def snapshot(self) -> dict:
        p = self.latest
        return {
            "forecast_type": p.forecast_type,
            "intensity": round(p.intensity, 3),
            "duration_hours": p.duration_hours,
            "stability_hours": p.stability_hours,
            "is_flood_risk": p.is_flood_risk,
            "is_high_wind": p.is_high_wind,
            "is_stale": p.is_stale,
        }
