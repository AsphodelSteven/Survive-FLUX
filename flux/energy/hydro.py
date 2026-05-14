import asyncio
import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from flux.config import settings

log = logging.getLogger("flux.energy.hydro")


class FlowRoute(str, Enum):
    POND = "pond"
    CREEK = "creek"


@dataclass
class HydroState:
    rpm: float = 0.0
    torque_nm: float = 0.0
    reservoir_pct: float = 50.0
    flow_route: FlowRoute = FlowRoute.POND
    sluice_open: bool = True
    power_output_w: float = 0.0
    screw_lift_active: bool = False
    manual_override_route: FlowRoute | None = None

    @property
    def is_overflowing(self) -> bool:
        return self.reservoir_pct >= settings.reservoir_overflow_pct

    @property
    def head_pressure_sufficient(self) -> bool:
        return self.reservoir_pct >= 20.0

    @property
    def rpm_critical(self) -> bool:
        return self.rpm >= settings.rpm_interlock_limit


class HydroController:
    def __init__(self) -> None:
        self.state = HydroState()
        self._last_route_change: float = 0.0
        self._route_hysteresis_s: float = 5.0

    def ingest_sensor(
        self,
        rpm: float,
        torque_nm: float,
        reservoir_pct: float,
        screw_lift_active: bool = False,
    ) -> None:
        self.state.rpm = rpm
        self.state.torque_nm = torque_nm
        self.state.reservoir_pct = reservoir_pct
        self.state.screw_lift_active = screw_lift_active
        self.state.power_output_w = self._calc_power(rpm, torque_nm)

    def _calc_power(self, rpm: float, torque_nm: float) -> float:
        omega = (rpm / 60.0) * 2.0 * 3.14159
        return omega * torque_nm

    def evaluate_diverter(self) -> FlowRoute:
        if self.state.manual_override_route is not None:
            return self.state.manual_override_route

        now = time.monotonic()
        if now - self._last_route_change < self._route_hysteresis_s:
            return self.state.flow_route

        if self.state.is_overflowing:
            target = FlowRoute.CREEK
        else:
            target = FlowRoute.POND

        if target != self.state.flow_route:
            log.info(
                "Diverter switch: %s -> %s (reservoir=%.1f%%)",
                self.state.flow_route.value,
                target.value,
                self.state.reservoir_pct,
            )
            self.state.flow_route = target
            self._last_route_change = now

        return self.state.flow_route

    def preemptive_flood_route(self) -> None:
        if self.state.flow_route != FlowRoute.CREEK:
            log.warning("Atmosphere: FLOOD predicted — preemptive CREEK routing")
            self.state.manual_override_route = FlowRoute.CREEK
            self.state.flow_route = FlowRoute.CREEK

    def clear_flood_override(self) -> None:
        self.state.manual_override_route = None

    def emergency_close_sluice(self) -> None:
        self.state.sluice_open = False
        log.critical("INTERLOCK: Sluice gate CLOSED (RPM=%.1f)", self.state.rpm)

    def restore_sluice(self) -> None:
        self.state.sluice_open = True

    def snapshot(self) -> dict:
        return {
            "rpm": round(self.state.rpm, 2),
            "torque_nm": round(self.state.torque_nm, 2),
            "reservoir_pct": round(self.state.reservoir_pct, 1),
            "flow_route": self.state.flow_route.value,
            "sluice_open": self.state.sluice_open,
            "power_output_w": round(self.state.power_output_w, 1),
            "screw_lift_active": self.state.screw_lift_active,
            "head_pressure_sufficient": self.state.head_pressure_sufficient,
            "rpm_critical": self.state.rpm_critical,
        }
