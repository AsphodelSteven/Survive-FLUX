import logging
from dataclasses import dataclass
from flux.energy.hydro import HydroController
from flux.energy.gravity import GravityController

log = logging.getLogger("flux.energy.pea")

JOULES_PER_WH = 3600


@dataclass
class PEAReport:
    gravity_available: bool
    hydro_available: bool
    gravity_joules: int
    hydro_joules: int
    total_joules: int
    recommendation: str
    peak_shaving_viable: bool


class PotentialEnergyAudit:
    def __init__(self, hydro: HydroController, gravity: GravityController) -> None:
        self.hydro = hydro
        self.gravity = gravity

    def audit(self) -> PEAReport:
        gravity_ok = self.gravity.state.at_apex or self.gravity.state.sled_position_m > 10.0
        hydro_ok = self.hydro.state.head_pressure_sufficient

        gravity_j = self.gravity.state.potential_joules
        hydro_j = self._estimate_hydro_joules()
        total_j = gravity_j + hydro_j

        viable = (gravity_ok or hydro_ok) and total_j > (JOULES_PER_WH * 100)

        if gravity_ok and hydro_ok:
            rec = "DUAL: Deploy gravity descent + open pond head pressure"
        elif gravity_ok:
            rec = "GRAVITY: Release funicular sled for regen descent"
        elif hydro_ok:
            rec = "HYDRO: Open head pressure valves for turbine drive"
        else:
            rec = "CHEMICAL: No mechanical reserves — draw from battery storage"

        report = PEAReport(
            gravity_available=gravity_ok,
            hydro_available=hydro_ok,
            gravity_joules=gravity_j,
            hydro_joules=hydro_j,
            total_joules=total_j,
            recommendation=rec,
            peak_shaving_viable=viable,
        )

        log.info(
            "PEA: gravity=%s hydro=%s total_j=%d viable=%s",
            gravity_ok,
            hydro_ok,
            total_j,
            viable,
        )
        return report

    def _estimate_hydro_joules(self) -> int:
        reservoir_pct = self.hydro.state.reservoir_pct
        if reservoir_pct < 20.0:
            return 0
        head_m = (reservoir_pct / 100.0) * 8.0
        flow_m3s = 0.05
        density = 1000.0
        g = 9.81
        power_w = density * g * flow_m3s * head_m * 0.78
        duration_s = (reservoir_pct / 100.0) * 3600.0
        return int(power_w * duration_s)

    def should_use_chemical(self, demand_w: float) -> bool:
        report = self.audit()
        if report.peak_shaving_viable:
            return False
        log.warning("PEA: Mechanical reserves insufficient (%.0fW demand) — authorizing chemical draw", demand_w)
        return True

    def snapshot(self) -> dict:
        r = self.audit()
        return {
            "gravity_available": r.gravity_available,
            "hydro_available": r.hydro_available,
            "gravity_joules": r.gravity_joules,
            "hydro_joules": r.hydro_joules,
            "total_joules": r.total_joules,
            "total_kwh": round(r.total_joules / JOULES_PER_WH / 1000, 3),
            "recommendation": r.recommendation,
            "peak_shaving_viable": r.peak_shaving_viable,
        }
