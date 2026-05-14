import logging
from dataclasses import dataclass
from flux.config import settings

log = logging.getLogger("flux.energy.gravity")

APEX_HEIGHT_M = 50.0
SLED_MASS_KG = 4000.0
G = 9.81
REGEN_EFFICIENCY = 0.82


@dataclass
class GravityState:
    sled_position_m: float = 0.0
    regen_output_w: float = 0.0
    brakes_engaged: bool = False
    descending: bool = False
    ascending: bool = False
    manual_brake_override: bool = False

    @property
    def at_apex(self) -> bool:
        return self.sled_position_m >= (APEX_HEIGHT_M * 0.97)

    @property
    def potential_joules(self) -> int:
        return int(SLED_MASS_KG * G * self.sled_position_m)

    @property
    def height_pct(self) -> float:
        return (self.sled_position_m / APEX_HEIGHT_M) * 100.0


class GravityController:
    def __init__(self) -> None:
        self.state = GravityState()

    def ingest_sensor(
        self,
        sled_position_m: float,
        regen_output_w: float,
        descending: bool = False,
        ascending: bool = False,
    ) -> None:
        self.state.sled_position_m = max(0.0, min(sled_position_m, APEX_HEIGHT_M))
        self.state.regen_output_w = regen_output_w
        self.state.descending = descending
        self.state.ascending = ascending

    def command_ascend(self) -> bool:
        if self.state.brakes_engaged and not self.state.manual_brake_override:
            log.warning("Ascend blocked: brakes engaged")
            return False
        if self.state.at_apex:
            return False
        self.state.ascending = True
        self.state.descending = False
        log.info("Gravity: commanding sled ASCEND (pos=%.1fm)", self.state.sled_position_m)
        return True

    def command_descend(self) -> bool:
        if self.state.brakes_engaged and not self.state.manual_brake_override:
            log.warning("Descend blocked: brakes engaged")
            return False
        if self.state.sled_position_m <= 0.1:
            log.warning("Gravity: sled at base, cannot descend")
            return False
        self.state.descending = True
        self.state.ascending = False
        log.info("Gravity: commanding sled DESCEND for peak shaving (pos=%.1fm)", self.state.sled_position_m)
        return True

    def engage_brakes(self) -> None:
        self.state.brakes_engaged = True
        self.state.descending = False
        self.state.ascending = False
        log.critical("INTERLOCK: Funicular brakes ENGAGED")

    def release_brakes(self) -> None:
        if not self.state.manual_brake_override:
            self.state.brakes_engaged = False

    def set_manual_brake(self, engaged: bool) -> None:
        self.state.manual_brake_override = engaged
        self.state.brakes_engaged = engaged
        log.info("Manual brake override: %s", "ENGAGED" if engaged else "RELEASED")

    def calc_regen_for_descent(self, descent_rate_ms: float = 0.5) -> float:
        force_n = SLED_MASS_KG * G
        power_w = force_n * descent_rate_ms * REGEN_EFFICIENCY
        return round(power_w, 1)

    def snapshot(self) -> dict:
        return {
            "sled_position_m": round(self.state.sled_position_m, 2),
            "height_pct": round(self.state.height_pct, 1),
            "at_apex": self.state.at_apex,
            "potential_joules": self.state.potential_joules,
            "regen_output_w": round(self.state.regen_output_w, 1),
            "brakes_engaged": self.state.brakes_engaged,
            "descending": self.state.descending,
            "ascending": self.state.ascending,
        }
