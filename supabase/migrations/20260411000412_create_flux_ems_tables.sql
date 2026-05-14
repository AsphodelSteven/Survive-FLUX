/*
  # FLUX EMS — Initial Database Schema

  ## Overview
  Creates all persistence tables for the FLUX Industrial Energy Management System.

  ## Tables

  ### flux_system_state
  Single-row table representing the live system state snapshot.
  - `node_id` (text): Unique identifier for this FLUX branch node
  - `state` (text): Current state machine state (BOOTSTRAP, CHARGING, STABLE, PEAK_SHAVING, EMERGENCY, MAINTENANCE)
  - `battery_pct` (float): Battery state of charge percentage
  - `flow_route` (text): Current sluice routing — 'pond' or 'creek'
  - `reservoir_pct` (float): Reservoir fill percentage
  - `gravity_at_apex` (boolean): Whether gravity weights are in apex (charged) position
  - `cold_start_active` (boolean): Whether bootstrap/cold-start mode is active
  - `c2_heartbeat_lost` (boolean): Whether C2 heartbeat has timed out
  - `active_load_tier` (int): Currently active load tier (0–3)
  - `storage_joules` (bigint): Total mechanical potential energy in joules
  - `updated_at` (timestamptz): Last state update timestamp

  ### flux_telemetry
  Time-series telemetry log posted every 2000ms.
  - `id` (uuid): Primary key
  - `node_id` (text): Source node identifier
  - `rpm` (float): Vortex turbine RPM
  - `torque_nm` (float): Turbine torque in Newton-meters
  - `flow_route` (text): Sluice route at time of snapshot
  - `reservoir_pct` (float): Reservoir fill percentage
  - `battery_pct` (float): Battery SOC
  - `storage_joules` (bigint): Mechanical storage in joules
  - `sled_position_m` (float): Funicular sled height in meters
  - `regen_output_w` (float): Regenerative braking output in watts
  - `solar_input_w` (float): Solar input in watts
  - `wind_input_w` (float): Wind input in watts
  - `load_draw_w` (float): Current load draw in watts
  - `state` (text): State machine state at time of snapshot
  - `recorded_at` (timestamptz): Server timestamp

  ### flux_events
  Audit log for state transitions, alerts, and protocol activations.
  - `id` (uuid): Primary key
  - `node_id` (text): Source node
  - `event_type` (text): Category (INTERLOCK, LOAD_SHED, STATE_CHANGE, COLD_START, C2_LOSS, ATMOSPHERE, MANUAL_OVERRIDE)
  - `severity` (text): 'INFO', 'WARN', 'CRITICAL'
  - `message` (text): Human-readable event description
  - `payload` (jsonb): Structured event data
  - `created_at` (timestamptz): Event timestamp

  ### flux_load_commands
  History of load shedding and restoration commands issued.
  - `id` (uuid): Primary key
  - `node_id` (text): Issuing node
  - `action` (text): Command action (SHUTDOWN_VITAL_FALSE, RESTORE_TIER)
  - `tier` (int): Affected load tier
  - `priority` (int): Command priority level
  - `reason` (text): Reason for command
  - `acknowledged` (boolean): Whether command was acknowledged by downstream
  - `created_at` (timestamptz): Command timestamp

  ### flux_atmosphere_cache
  Cached weather/atmosphere service packets for offline resilience.
  - `id` (uuid): Primary key
  - `node_id` (text): Subscribing node
  - `forecast_type` (text): 'HIGH_WIND', 'FLOOD', 'CLEAR', 'LOW_SOLAR'
  - `intensity` (float): Forecast intensity (0.0–1.0)
  - `duration_hours` (float): Predicted event duration
  - `stability_hours` (float): Predicted stable period after event
  - `raw_packet` (jsonb): Full atmosphere service packet
  - `received_at` (timestamptz): When packet was received
  - `expires_at` (timestamptz): Packet expiry time

  ## Security
  - RLS enabled on all tables
  - Service role has full access for the backend daemon
  - No public access
*/

CREATE TABLE IF NOT EXISTS flux_system_state (
  node_id text PRIMARY KEY,
  state text NOT NULL DEFAULT 'STABLE',
  battery_pct float NOT NULL DEFAULT 50.0,
  flow_route text NOT NULL DEFAULT 'pond',
  reservoir_pct float NOT NULL DEFAULT 0.0,
  gravity_at_apex boolean NOT NULL DEFAULT false,
  cold_start_active boolean NOT NULL DEFAULT false,
  c2_heartbeat_lost boolean NOT NULL DEFAULT false,
  active_load_tier int NOT NULL DEFAULT 3,
  storage_joules bigint NOT NULL DEFAULT 0,
  updated_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE flux_system_state ENABLE ROW LEVEL SECURITY;

CREATE POLICY "Service role manages system state"
  ON flux_system_state FOR SELECT
  TO service_role
  USING (true);

CREATE POLICY "Service role inserts system state"
  ON flux_system_state FOR INSERT
  TO service_role
  WITH CHECK (true);

CREATE POLICY "Service role updates system state"
  ON flux_system_state FOR UPDATE
  TO service_role
  USING (true)
  WITH CHECK (true);

CREATE TABLE IF NOT EXISTS flux_telemetry (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  node_id text NOT NULL,
  rpm float NOT NULL DEFAULT 0.0,
  torque_nm float NOT NULL DEFAULT 0.0,
  flow_route text NOT NULL DEFAULT 'pond',
  reservoir_pct float NOT NULL DEFAULT 0.0,
  battery_pct float NOT NULL DEFAULT 0.0,
  storage_joules bigint NOT NULL DEFAULT 0,
  sled_position_m float NOT NULL DEFAULT 0.0,
  regen_output_w float NOT NULL DEFAULT 0.0,
  solar_input_w float NOT NULL DEFAULT 0.0,
  wind_input_w float NOT NULL DEFAULT 0.0,
  load_draw_w float NOT NULL DEFAULT 0.0,
  state text NOT NULL DEFAULT 'STABLE',
  recorded_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE flux_telemetry ENABLE ROW LEVEL SECURITY;

CREATE INDEX IF NOT EXISTS idx_flux_telemetry_node_time ON flux_telemetry (node_id, recorded_at DESC);

CREATE POLICY "Service role reads telemetry"
  ON flux_telemetry FOR SELECT
  TO service_role
  USING (true);

CREATE POLICY "Service role inserts telemetry"
  ON flux_telemetry FOR INSERT
  TO service_role
  WITH CHECK (true);

CREATE TABLE IF NOT EXISTS flux_events (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  node_id text NOT NULL,
  event_type text NOT NULL,
  severity text NOT NULL DEFAULT 'INFO',
  message text NOT NULL DEFAULT '',
  payload jsonb NOT NULL DEFAULT '{}',
  created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE flux_events ENABLE ROW LEVEL SECURITY;

CREATE INDEX IF NOT EXISTS idx_flux_events_node_time ON flux_events (node_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_flux_events_severity ON flux_events (severity, created_at DESC);

CREATE POLICY "Service role reads events"
  ON flux_events FOR SELECT
  TO service_role
  USING (true);

CREATE POLICY "Service role inserts events"
  ON flux_events FOR INSERT
  TO service_role
  WITH CHECK (true);

CREATE TABLE IF NOT EXISTS flux_load_commands (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  node_id text NOT NULL,
  action text NOT NULL,
  tier int NOT NULL DEFAULT 3,
  priority int NOT NULL DEFAULT 1,
  reason text NOT NULL DEFAULT '',
  acknowledged boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE flux_load_commands ENABLE ROW LEVEL SECURITY;

CREATE INDEX IF NOT EXISTS idx_flux_load_commands_node ON flux_load_commands (node_id, created_at DESC);

CREATE POLICY "Service role reads load commands"
  ON flux_load_commands FOR SELECT
  TO service_role
  USING (true);

CREATE POLICY "Service role inserts load commands"
  ON flux_load_commands FOR INSERT
  TO service_role
  WITH CHECK (true);

CREATE POLICY "Service role updates load commands"
  ON flux_load_commands FOR UPDATE
  TO service_role
  USING (true)
  WITH CHECK (true);

CREATE TABLE IF NOT EXISTS flux_atmosphere_cache (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  node_id text NOT NULL,
  forecast_type text NOT NULL,
  intensity float NOT NULL DEFAULT 0.0,
  duration_hours float NOT NULL DEFAULT 0.0,
  stability_hours float NOT NULL DEFAULT 0.0,
  raw_packet jsonb NOT NULL DEFAULT '{}',
  received_at timestamptz NOT NULL DEFAULT now(),
  expires_at timestamptz NOT NULL DEFAULT (now() + interval '6 hours')
);

ALTER TABLE flux_atmosphere_cache ENABLE ROW LEVEL SECURITY;

CREATE INDEX IF NOT EXISTS idx_flux_atmosphere_node ON flux_atmosphere_cache (node_id, received_at DESC);

CREATE POLICY "Service role reads atmosphere cache"
  ON flux_atmosphere_cache FOR SELECT
  TO service_role
  USING (true);

CREATE POLICY "Service role inserts atmosphere cache"
  ON flux_atmosphere_cache FOR INSERT
  TO service_role
  WITH CHECK (true);
