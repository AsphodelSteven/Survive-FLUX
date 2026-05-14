import asyncio
import logging
import time
from enum import Enum
from flux.config import settings
from flux.energy.hydro import HydroController
from flux.energy.gravity import GravityController
from flux.energy.pea import PotentialEnergyAudit
from flux.protocols.cold_start import ColdStartProtocol
from flux.protocols.load_shedding import LoadSheddingController
from flux.protocols.interlocks import InterlockController
from flux.c2.atmosphere import AtmosphereClient
from flux.c2.sync import C2Sync
from flux import database as db

log = logging.getLogger("flux.state_machine")

_machine_instance: "FluxMachine | None" = None


def get_machine() -> "FluxMachine | None":
    return _machine_instance


class SystemState(str, Enum):
    BOOTSTRAP = "BOOTSTRAP"
    CHARGING = "CHARGING"
    STABLE = "STABLE"
    PEAK_SHAVING = "PEAK_SHAVING"
    EMERGENCY = "EMERGENCY"
    MAINTENANCE = "MAINTENANCE"


class FluxMachine:
    def __init__(self) -> None:
        self.hydro = HydroController()
        self.gravity = GravityController()
        self.pea = PotentialEnergyAudit(self.hydro, self.gravity)
        self.cold_start = ColdStartProtocol()
        self.load_shed = LoadSheddingController()
        self.atmosphere = AtmosphereClient()
        self.interlocks = InterlockController(self.hydro, self.gravity)
        self.c2 = C2Sync(self.interlocks)

        self.state: SystemState = SystemState.STABLE
        self.battery_pct: float = 60.0
        self.solar_input_w: float = 0.0
        self.wind_input_w: float = 0.0
        self.load_draw_w: float = 1500.0

        self._maintenance_mode: bool = False
        self._running: bool = False
        self._tick_task: asyncio.Task | None = None
        self._tick_interval_s: float = 1.0

    async def start(self) -> None:
        global _machine_instance
        _machine_instance = self
        self.atmosphere.start()
        self.c2.start()
        self._running = True
        self._tick_task = asyncio.create_task(self._tick_loop())
        log.info("FluxMachine started — node=%s", settings.node_id)
        await db.log_event("STATE_CHANGE", "FLUX EMS started", "INFO", {"node_id": settings.node_id})
        await db.upsert_system_state(self._state_dict())

    async def stop(self) -> None:
        self._running = False
        self.atmosphere.stop()
        self.c2.stop()
        if self._tick_task:
            self._tick_task.cancel()

    async def _tick_loop(self) -> None:
        while self._running:
            try:
                await self._tick()
            except Exception as e:
                log.error("Tick error: %s", e)
            await asyncio.sleep(self._tick_interval_s)

    async def _tick(self) -> None:
        if self._maintenance_mode:
            self.state = SystemState.MAINTENANCE
            return

        interlock_triggered = await self.interlocks.evaluate()

        if interlock_triggered:
            prev = self.state
            self.state = SystemState.EMERGENCY
            if prev != SystemState.EMERGENCY:
                await db.log_event("STATE_CHANGE", "EMERGENCY: interlocks active", "CRITICAL", {})
            return

        bootstrap_active = await self.cold_start.evaluate(
            self.battery_pct,
            self.solar_input_w + self.wind_input_w + self.hydro.state.power_output_w,
        )

        if bootstrap_active:
            self.state = SystemState.BOOTSTRAP
            self.load_shed.active_tier = 0
        else:
            await self._route_hydro()
            await self._handle_atmosphere()
            await self._manage_gravity()
            await self._determine_state()

        atmosphere_snap = self.atmosphere.snapshot()
        stability_hours = atmosphere_snap["stability_hours"] if not atmosphere_snap["is_stale"] else 0.0
        await self.load_shed.evaluate(self.battery_pct, stability_hours, bootstrap_active)

        await db.upsert_system_state(self._state_dict())

    async def _route_hydro(self) -> None:
        route = self.hydro.evaluate_diverter()
        log.debug("Hydro route: %s", route.value)

    async def _handle_atmosphere(self) -> None:
        atm = self.atmosphere.latest
        if atm.is_flood_risk or atm.is_high_wind:
            self.hydro.preemptive_flood_route()
        else:
            self.hydro.clear_flood_override()

    async def _manage_gravity(self) -> None:
        net_input_w = self.solar_input_w + self.wind_input_w
        surplus_w = net_input_w - self.load_draw_w

        if surplus_w > 500 and not self.gravity.state.at_apex:
            self.gravity.command_ascend()

        if self.state in (SystemState.PEAK_SHAVING, SystemState.STABLE):
            night_or_zero = net_input_w < 50.0
            high_demand = self.load_draw_w > (net_input_w * 1.5)
            if (night_or_zero or high_demand) and not self.gravity.state.at_apex is False:
                pea = self.pea.audit()
                if pea.peak_shaving_viable:
                    self.gravity.command_descend()

    async def _determine_state(self) -> None:
        net_input = self.solar_input_w + self.wind_input_w + self.hydro.state.power_output_w
        surplus = net_input - self.load_draw_w

        prev = self.state
        if surplus > 200:
            self.state = SystemState.CHARGING
        elif surplus < -200 or self.battery_pct < 30.0:
            self.state = SystemState.PEAK_SHAVING
        else:
            self.state = SystemState.STABLE

        if prev != self.state:
            log.info("State: %s -> %s", prev.value, self.state.value)
            await db.log_event(
                "STATE_CHANGE",
                f"State transition: {prev.value} -> {self.state.value}",
                "INFO",
                {"prev": prev.value, "next": self.state.value, "battery_pct": self.battery_pct},
            )

    def ingest_sensors(
        self,
        battery_pct: float | None = None,
        rpm: float | None = None,
        torque_nm: float | None = None,
        reservoir_pct: float | None = None,
        sled_position_m: float | None = None,
        regen_output_w: float | None = None,
        solar_input_w: float | None = None,
        wind_input_w: float | None = None,
        load_draw_w: float | None = None,
    ) -> None:
        if battery_pct is not None:
            self.battery_pct = max(0.0, min(100.0, battery_pct))
        if solar_input_w is not None:
            self.solar_input_w = max(0.0, solar_input_w)
        if wind_input_w is not None:
            self.wind_input_w = max(0.0, wind_input_w)
        if load_draw_w is not None:
            self.load_draw_w = max(0.0, load_draw_w)

        if rpm is not None or torque_nm is not None or reservoir_pct is not None:
            self.hydro.ingest_sensor(
                rpm=rpm if rpm is not None else self.hydro.state.rpm,
                torque_nm=torque_nm if torque_nm is not None else self.hydro.state.torque_nm,
                reservoir_pct=reservoir_pct if reservoir_pct is not None else self.hydro.state.reservoir_pct,
            )

        if sled_position_m is not None or regen_output_w is not None:
            self.gravity.ingest_sensor(
                sled_position_m=sled_position_m if sled_position_m is not None else self.gravity.state.sled_position_m,
                regen_output_w=regen_output_w if regen_output_w is not None else self.gravity.state.regen_output_w,
                descending=self.gravity.state.descending,
                ascending=self.gravity.state.ascending,
            )

    def set_maintenance(self, enabled: bool) -> None:
        self._maintenance_mode = enabled
        log.info("Maintenance mode: %s", "ON" if enabled else "OFF")

    def _state_dict(self) -> dict:
        return {
            "node_id": settings.node_id,
            "state": self.state.value,
            "battery_pct": self.battery_pct,
            "flow_route": self.hydro.state.flow_route.value,
            "reservoir_pct": self.hydro.state.reservoir_pct,
            "gravity_at_apex": self.gravity.state.at_apex,
            "cold_start_active": self.cold_start.state.active,
            "c2_heartbeat_lost": self.interlocks.c2_heartbeat_lost,
            "active_load_tier": self.load_shed.active_tier,
            "storage_joules": self.gravity.state.potential_joules,
        }

    def full_snapshot(self) -> dict:
        return {
            "node_id": settings.node_id,
            "state": self.state.value,
            "battery_pct": round(self.battery_pct, 1),
            "solar_input_w": round(self.solar_input_w, 1),
            "wind_input_w": round(self.wind_input_w, 1),
            "load_draw_w": round(self.load_draw_w, 1),
            "hydro": self.hydro.snapshot(),
            "gravity": self.gravity.snapshot(),
            "pea": self.pea.snapshot(),
            "cold_start": self.cold_start.snapshot(),
            "load": self.load_shed.snapshot(),
            "interlocks": self.interlocks.snapshot(),
            "atmosphere": self.atmosphere.snapshot(),
            "maintenance_mode": self._maintenance_mode,
        }
