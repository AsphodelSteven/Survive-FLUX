import asyncio
import logging
import aiohttp
from flux.config import settings
from flux import database as db

log = logging.getLogger("flux.c2.sync")


class C2Sync:
    def __init__(self, interlocks) -> None:
        self.interlocks = interlocks
        self._running: bool = False
        self._task: asyncio.Task | None = None
        self._consecutive_failures: int = 0
        self._max_failures_log: int = 5

    def start(self) -> None:
        self._running = True
        self._task = asyncio.create_task(self._sync_loop())

    def stop(self) -> None:
        self._running = False
        if self._task:
            self._task.cancel()

    async def _sync_loop(self) -> None:
        interval_s = settings.telemetry_interval_ms / 1000.0
        while self._running:
            await asyncio.sleep(interval_s)
            await self._post_heartbeat()

    async def _post_heartbeat(self) -> None:
        from flux.state_machine import get_machine
        machine = get_machine()
        if machine is None:
            return

        snap = machine.full_snapshot()
        packet = {
            "node_id": settings.node_id,
            "type": settings.node_type,
            "status": "online",
            "metrics": {
                "rpm": snap["hydro"]["rpm"],
                "flow_route": snap["hydro"]["flow_route"],
                "storage_joules": snap["pea"]["total_joules"],
                "battery_pct": snap["battery_pct"],
                "state": snap["state"],
                "load_tier": snap["load"]["active_tier"],
            },
        }

        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    f"{settings.c2_endpoint}/api/telemetry",
                    json=packet,
                    timeout=aiohttp.ClientTimeout(total=3),
                ) as resp:
                    if resp.status == 200:
                        self.interlocks.heartbeat_received()
                        self._consecutive_failures = 0
                    else:
                        await self._handle_failure(f"HTTP {resp.status}")
        except Exception as e:
            await self._handle_failure(str(e))

        await db.insert_telemetry({
            "rpm": snap["hydro"]["rpm"],
            "torque_nm": snap["hydro"]["torque_nm"],
            "flow_route": snap["hydro"]["flow_route"],
            "reservoir_pct": snap["hydro"]["reservoir_pct"],
            "battery_pct": snap["battery_pct"],
            "storage_joules": snap["pea"]["total_joules"],
            "sled_position_m": snap["gravity"]["sled_position_m"],
            "regen_output_w": snap["gravity"]["regen_output_w"],
            "solar_input_w": snap.get("solar_input_w", 0.0),
            "wind_input_w": snap.get("wind_input_w", 0.0),
            "load_draw_w": snap.get("load_draw_w", 0.0),
            "state": snap["state"],
        })

    async def _handle_failure(self, reason: str) -> None:
        self._consecutive_failures += 1
        if self._consecutive_failures <= self._max_failures_log:
            log.warning("C2 sync failed (%d): %s", self._consecutive_failures, reason)
