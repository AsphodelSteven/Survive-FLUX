import logging
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional
from flux.state_machine import get_machine
from flux import database as db

log = logging.getLogger("flux.api.routes")
router = APIRouter(prefix="/api")


class SensorPayload(BaseModel):
    battery_pct: Optional[float] = None
    rpm: Optional[float] = None
    torque_nm: Optional[float] = None
    reservoir_pct: Optional[float] = None
    sled_position_m: Optional[float] = None
    regen_output_w: Optional[float] = None
    solar_input_w: Optional[float] = None
    wind_input_w: Optional[float] = None
    load_draw_w: Optional[float] = None


class ManualOverride(BaseModel):
    action: str
    value: Optional[bool] = None
    route: Optional[str] = None


class AtmosphereIngest(BaseModel):
    forecast_type: str = "CLEAR"
    intensity: float = 0.0
    duration_hours: float = 0.0
    stability_hours: float = 4.0


@router.get("/status")
async def get_status():
    m = get_machine()
    if not m:
        raise HTTPException(503, "FLUX machine not initialized")
    return m.full_snapshot()


@router.post("/sensors")
async def ingest_sensors(payload: SensorPayload):
    m = get_machine()
    if not m:
        raise HTTPException(503, "FLUX machine not initialized")
    m.ingest_sensors(**payload.model_dump(exclude_none=True))
    return {"ok": True}


@router.post("/override")
async def manual_override(override: ManualOverride):
    m = get_machine()
    if not m:
        raise HTTPException(503, "FLUX machine not initialized")

    action = override.action.upper()

    if action == "SLUICE_OPEN":
        m.hydro.restore_sluice()
    elif action == "SLUICE_CLOSE":
        m.hydro.emergency_close_sluice()
    elif action == "BRAKE_ENGAGE":
        m.gravity.set_manual_brake(True)
    elif action == "BRAKE_RELEASE":
        m.gravity.set_manual_brake(False)
    elif action == "GRAVITY_ASCEND":
        m.gravity.command_ascend()
    elif action == "GRAVITY_DESCEND":
        m.gravity.command_descend()
    elif action == "ROUTE_POND":
        m.hydro.state.manual_override_route = None
        from flux.energy.hydro import FlowRoute
        m.hydro.state.flow_route = FlowRoute.POND
    elif action == "ROUTE_CREEK":
        m.hydro.preemptive_flood_route()
    elif action == "MAINTENANCE_ON":
        m.set_maintenance(True)
    elif action == "MAINTENANCE_OFF":
        m.set_maintenance(False)
    elif action == "HEARTBEAT":
        m.interlocks.heartbeat_received()
    else:
        raise HTTPException(400, f"Unknown override action: {action}")

    await db.log_event(
        "MANUAL_OVERRIDE",
        f"Override applied: {action}",
        "WARN",
        {"action": action, "value": override.value, "route": override.route},
    )
    return {"ok": True, "action": action}


@router.post("/atmosphere")
async def ingest_atmosphere(pkt: AtmosphereIngest):
    m = get_machine()
    if not m:
        raise HTTPException(503, "FLUX machine not initialized")
    m.atmosphere.ingest_direct(pkt.model_dump())
    return {"ok": True}


@router.get("/telemetry")
async def get_telemetry(limit: int = 60):
    return await db.get_recent_telemetry(min(limit, 500))


@router.get("/events")
async def get_events(limit: int = 50):
    return await db.get_recent_events(min(limit, 200))


@router.post("/telemetry")
async def receive_c2_telemetry(data: dict):
    m = get_machine()
    if m:
        m.interlocks.heartbeat_received()
    return {"ok": True}
