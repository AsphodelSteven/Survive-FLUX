import asyncio
import logging
from datetime import datetime
from typing import Any
from supabase import create_client, Client
from flux.config import settings

log = logging.getLogger("flux.database")

_client: Client | None = None


def get_client() -> Client:
    global _client
    if _client is None:
        _client = create_client(settings.supabase_url, settings.supabase_key)
    return _client


async def upsert_system_state(state_data: dict) -> None:
    try:
        db = get_client()
        state_data["node_id"] = settings.node_id
        state_data["updated_at"] = datetime.utcnow().isoformat()
        db.table("flux_system_state").upsert(state_data).execute()
    except Exception as e:
        log.warning("DB upsert_system_state failed: %s", e)


async def insert_telemetry(telemetry: dict) -> None:
    try:
        db = get_client()
        telemetry["node_id"] = settings.node_id
        telemetry["recorded_at"] = datetime.utcnow().isoformat()
        db.table("flux_telemetry").insert(telemetry).execute()
    except Exception as e:
        log.warning("DB insert_telemetry failed: %s", e)


async def log_event(
    event_type: str,
    message: str,
    severity: str = "INFO",
    payload: dict | None = None,
) -> None:
    try:
        db = get_client()
        db.table("flux_events").insert({
            "node_id": settings.node_id,
            "event_type": event_type,
            "severity": severity,
            "message": message,
            "payload": payload or {},
            "created_at": datetime.utcnow().isoformat(),
        }).execute()
    except Exception as e:
        log.warning("DB log_event failed: %s", e)


async def insert_load_command(
    action: str,
    tier: int,
    priority: int,
    reason: str,
) -> None:
    try:
        db = get_client()
        db.table("flux_load_commands").insert({
            "node_id": settings.node_id,
            "action": action,
            "tier": tier,
            "priority": priority,
            "reason": reason,
            "acknowledged": False,
            "created_at": datetime.utcnow().isoformat(),
        }).execute()
    except Exception as e:
        log.warning("DB insert_load_command failed: %s", e)


async def cache_atmosphere(packet: dict) -> None:
    try:
        db = get_client()
        db.table("flux_atmosphere_cache").insert({
            "node_id": settings.node_id,
            "forecast_type": packet.get("forecast_type", "CLEAR"),
            "intensity": packet.get("intensity", 0.0),
            "duration_hours": packet.get("duration_hours", 0.0),
            "stability_hours": packet.get("stability_hours", 0.0),
            "raw_packet": packet,
            "received_at": datetime.utcnow().isoformat(),
        }).execute()
    except Exception as e:
        log.warning("DB cache_atmosphere failed: %s", e)


async def get_recent_telemetry(limit: int = 60) -> list[dict]:
    try:
        db = get_client()
        result = (
            db.table("flux_telemetry")
            .select("*")
            .eq("node_id", settings.node_id)
            .order("recorded_at", desc=True)
            .limit(limit)
            .execute()
        )
        return result.data or []
    except Exception as e:
        log.warning("DB get_recent_telemetry failed: %s", e)
        return []


async def get_recent_events(limit: int = 50) -> list[dict]:
    try:
        db = get_client()
        result = (
            db.table("flux_events")
            .select("*")
            .eq("node_id", settings.node_id)
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )
        return result.data or []
    except Exception as e:
        log.warning("DB get_recent_events failed: %s", e)
        return []
