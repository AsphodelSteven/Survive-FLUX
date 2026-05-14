import os
from pydantic_settings import BaseSettings
from pydantic import Field


class FluxConfig(BaseSettings):
    node_id: str = Field(default="flux-01", env="FLUX_NODE_ID")
    node_type: str = "substation"

    supabase_url: str = Field(default="", env="VITE_SUPABASE_URL")
    supabase_key: str = Field(default="", env="VITE_SUPABASE_ANON_KEY")

    c2_endpoint: str = Field(default="http://vigil.local:8080", env="C2_ENDPOINT")
    atmosphere_endpoint: str = Field(default="http://atmosphere.local:9090", env="ATMOSPHERE_ENDPOINT")

    telemetry_interval_ms: int = 2000
    c2_heartbeat_timeout_s: int = 60

    bootstrap_threshold_pct: float = 5.0
    bootstrap_reserve_w: float = 500.0

    tier3_resume_battery_pct: float = 35.0
    tier3_resume_stability_hours: float = 4.0

    reservoir_overflow_pct: float = 95.0

    rpm_interlock_limit: float = 1200.0

    host: str = Field(default="0.0.0.0", env="FLUX_HOST")
    port: int = Field(default=8000, env="FLUX_PORT")

    class Config:
        env_file = ".env"
        extra = "ignore"


settings = FluxConfig()

LOAD_TIER_POWER_W = {
    0: 0,
    1: 200,
    2: 1500,
    3: 5000,
}

LOAD_TIER_LABELS = {
    0: "Controller + C2 (Vital)",
    1: "Critical Infrastructure",
    2: "Essential Loads",
    3: "Luxury Loads",
}
