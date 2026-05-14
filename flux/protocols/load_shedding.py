import asyncio
import logging
import aiohttp
from flux.config import settings, LOAD_TIER_LABELS
from flux import database as db

log = logging.getLogger("flux.protocols.load_shedding")


class LoadSheddingController:
    def __init__(self) -> None:
        self.active_tier: int = 3
        self._pending_tier3_restore: bool = False

    async def evaluate(
        self,
        battery_pct: float,
        stability_hours: float,
        cold_start_active: bool,
    ) -> int:
        if cold_start_active:
            await self._set_tier(0, "COLD_START active — vital only")
            return self.active_tier

        if battery_pct < 5.0:
            await self._set_tier(0, f"Battery critical {battery_pct:.1f}%")
        elif battery_pct < 15.0:
            await self._set_tier(1, f"Battery low {battery_pct:.1f}%")
        elif battery_pct < 25.0:
            await self._set_tier(2, f"Battery depleted {battery_pct:.1f}%")
        else:
            if (
                battery_pct >= settings.tier3_resume_battery_pct
                and stability_hours >= settings.tier3_resume_stability_hours
                and self.active_tier < 3
            ):
                await self._restore_tier3(battery_pct, stability_hours)
            elif self.active_tier < 3:
                log.debug(
                    "Tier-3 locked: battery=%.1f%% (need %.1f%%), stability=%.1fh (need %.1fh)",
                    battery_pct,
                    settings.tier3_resume_battery_pct,
                    stability_hours,
                    settings.tier3_resume_stability_hours,
                )

        return self.active_tier

    async def _set_tier(self, tier: int, reason: str) -> None:
        if tier == self.active_tier:
            return
        prev = self.active_tier
        self.active_tier = tier
        label = LOAD_TIER_LABELS[tier]
        log.warning("Load shed: Tier %d -> Tier %d [%s] — %s", prev, tier, label, reason)

        cmd = {
            "action": "SHUTDOWN_VITAL_FALSE",
            "priority": 3 - tier,
            "tier": tier,
            "node_id": settings.node_id,
            "reason": reason,
        }
        await db.insert_load_command(
            action=cmd["action"],
            tier=tier,
            priority=cmd["priority"],
            reason=reason,
        )
        await db.log_event(
            event_type="LOAD_SHED",
            message=f"Active tier set to {tier}: {label}",
            severity="WARN" if tier > 0 else "CRITICAL",
            payload=cmd,
        )
        await self._broadcast_c2_command(cmd)

    async def _restore_tier3(self, battery_pct: float, stability_hours: float) -> None:
        reason = f"Battery={battery_pct:.1f}% stability={stability_hours:.1f}h — hysteresis cleared"
        log.info("Load restore: Tier-3 LUXURY loads resuming — %s", reason)
        self.active_tier = 3
        await db.insert_load_command(
            action="RESTORE_TIER",
            tier=3,
            priority=1,
            reason=reason,
        )
        await db.log_event(
            event_type="LOAD_SHED",
            message="Tier-3 luxury loads restored",
            severity="INFO",
            payload={"battery_pct": battery_pct, "stability_hours": stability_hours},
        )

    async def _broadcast_c2_command(self, cmd: dict) -> None:
        try:
            async with aiohttp.ClientSession() as session:
                await session.post(
                    f"{settings.c2_endpoint}/api/load-command",
                    json=cmd,
                    timeout=aiohttp.ClientTimeout(total=3),
                )
        except Exception as e:
            log.debug("C2 load command broadcast failed (offline-ok): %s", e)

    def snapshot(self) -> dict:
        return {
            "active_tier": self.active_tier,
            "tier_label": LOAD_TIER_LABELS[self.active_tier],
        }
