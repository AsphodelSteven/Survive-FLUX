import asyncio
import logging
import time
from flux.config import settings
from flux.energy.hydro import HydroController
from flux.energy.gravity import GravityController
from flux import database as db

log = logging.getLogger("flux.protocols.interlocks")


class InterlockController:
    def __init__(self, hydro: HydroController, gravity: GravityController) -> None:
        self.hydro = hydro
        self.gravity = gravity
        self._last_heartbeat: float = time.monotonic()
        self._interlocks_fired: bool = False
        self._c2_loss_logged: bool = False

    def heartbeat_received(self) -> None:
        self._last_heartbeat = time.monotonic()
        if self._c2_loss_logged:
            log.info("C2 heartbeat restored")
            self._c2_loss_logged = False

    @property
    def c2_heartbeat_lost(self) -> bool:
        elapsed = time.monotonic() - self._last_heartbeat
        return elapsed > settings.c2_heartbeat_timeout_s

    async def evaluate(self) -> bool:
        triggered = False

        if self.hydro.state.rpm_critical:
            log.critical(
                "INTERLOCK TRIGGER: RPM=%.1f >= limit=%.1f",
                self.hydro.state.rpm,
                settings.rpm_interlock_limit,
            )
            await self._fire_interlocks(
                reason=f"RPM overspeed {self.hydro.state.rpm:.0f} >= {settings.rpm_interlock_limit:.0f}",
                payload={"rpm": self.hydro.state.rpm},
            )
            triggered = True

        if self.c2_heartbeat_lost:
            if not self._c2_loss_logged:
                log.critical(
                    "INTERLOCK TRIGGER: C2 heartbeat lost > %ds",
                    settings.c2_heartbeat_timeout_s,
                )
                await self._fire_interlocks(
                    reason=f"C2 heartbeat lost for >{settings.c2_heartbeat_timeout_s}s",
                    payload={"timeout_s": settings.c2_heartbeat_timeout_s},
                )
                self._c2_loss_logged = True
            triggered = True

        if not triggered and self._interlocks_fired:
            await self._clear_interlocks()

        return triggered

    async def _fire_interlocks(self, reason: str, payload: dict) -> None:
        if self._interlocks_fired:
            return
        self._interlocks_fired = True
        self.hydro.emergency_close_sluice()
        self.gravity.engage_brakes()
        await db.log_event(
            event_type="INTERLOCK",
            message=f"Safety interlocks FIRED: {reason}",
            severity="CRITICAL",
            payload={**payload, "reason": reason},
        )

    async def _clear_interlocks(self) -> None:
        self._interlocks_fired = False
        self.hydro.restore_sluice()
        self.gravity.release_brakes()
        log.info("Interlocks cleared — resuming normal operation")
        await db.log_event(
            event_type="INTERLOCK",
            message="Safety interlocks cleared",
            severity="INFO",
            payload={},
        )

    def snapshot(self) -> dict:
        heartbeat_age = round(time.monotonic() - self._last_heartbeat, 1)
        return {
            "interlocks_fired": self._interlocks_fired,
            "c2_heartbeat_lost": self.c2_heartbeat_lost,
            "heartbeat_age_s": heartbeat_age,
            "rpm_critical": self.hydro.state.rpm_critical,
            "sluice_open": self.hydro.state.sluice_open,
            "brakes_engaged": self.gravity.state.brakes_engaged,
        }
