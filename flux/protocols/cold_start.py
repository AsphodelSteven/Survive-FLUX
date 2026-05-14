import asyncio
import logging
from dataclasses import dataclass, field
from flux.config import settings
from flux import database as db

log = logging.getLogger("flux.protocols.cold_start")


@dataclass
class BootstrapState:
    active: bool = False
    capacitor_charged: bool = False
    scavenged_w: float = 0.0
    controller_protected: bool = False
    relay_kills_fired: bool = False


class ColdStartProtocol:
    def __init__(self) -> None:
        self.state = BootstrapState()

    async def evaluate(self, battery_pct: float, available_input_w: float) -> bool:
        if battery_pct <= settings.bootstrap_threshold_pct:
            if not self.state.active:
                await self._enter_bootstrap(battery_pct)
            await self._run_bootstrap_tick(available_input_w)
            return True
        else:
            if self.state.active:
                await self._exit_bootstrap(battery_pct)
            return False

    async def _enter_bootstrap(self, battery_pct: float) -> None:
        self.state.active = True
        self.state.controller_protected = False
        self.state.relay_kills_fired = False
        log.critical(
            "COLD START INITIATED — Battery %.1f%% <= %.1f%%",
            battery_pct,
            settings.bootstrap_threshold_pct,
        )
        await db.log_event(
            event_type="COLD_START",
            message=f"Bootstrap mode activated. Battery={battery_pct:.1f}%",
            severity="CRITICAL",
            payload={"battery_pct": battery_pct, "threshold": settings.bootstrap_threshold_pct},
        )

    async def _run_bootstrap_tick(self, available_input_w: float) -> None:
        if not self.state.relay_kills_fired:
            await self._fire_relay_kills()

        self.state.scavenged_w = available_input_w

        if available_input_w >= settings.bootstrap_reserve_w:
            if not self.state.controller_protected:
                self.state.controller_protected = True
                self.state.capacitor_charged = True
                log.info(
                    "Bootstrap: Controller + C2 protected (%.0fW reserved from %.0fW input)",
                    settings.bootstrap_reserve_w,
                    available_input_w,
                )

    async def _fire_relay_kills(self) -> None:
        self.state.relay_kills_fired = True
        log.critical("Bootstrap: RELAY KILL — all non-essential loads cut")
        await db.log_event(
            event_type="COLD_START",
            message="Relay kill fired — non-essential loads disconnected",
            severity="CRITICAL",
            payload={"action": "RELAY_KILL_ALL_NON_ESSENTIAL"},
        )

    async def _exit_bootstrap(self, battery_pct: float) -> None:
        self.state.active = False
        self.state.relay_kills_fired = False
        log.info("Bootstrap mode CLEARED — Battery=%.1f%%", battery_pct)
        await db.log_event(
            event_type="COLD_START",
            message=f"Bootstrap mode cleared. Battery recovered to {battery_pct:.1f}%",
            severity="INFO",
            payload={"battery_pct": battery_pct},
        )

    def snapshot(self) -> dict:
        return {
            "active": self.state.active,
            "capacitor_charged": self.state.capacitor_charged,
            "scavenged_w": round(self.state.scavenged_w, 1),
            "controller_protected": self.state.controller_protected,
            "relay_kills_fired": self.state.relay_kills_fired,
            "reserve_w": settings.bootstrap_reserve_w,
        }
