/*
  # FLUX EMS — Anon Key Access Policies

  ## Overview
  Adds anon-role RLS policies for all FLUX tables so the EMS backend can
  operate using the public anon key on a closed local-area network deployment.
  The system is offline-first and not internet-exposed, so anon access is
  acceptable and intentional for embedded LAN use.

  ## Changes
  - Adds SELECT, INSERT, UPDATE policies for `anon` role on all five FLUX tables
  - Does not remove existing service_role policies
*/

CREATE POLICY "Anon reads system state"
  ON flux_system_state FOR SELECT
  TO anon
  USING (true);

CREATE POLICY "Anon upserts system state"
  ON flux_system_state FOR INSERT
  TO anon
  WITH CHECK (true);

CREATE POLICY "Anon updates system state"
  ON flux_system_state FOR UPDATE
  TO anon
  USING (true)
  WITH CHECK (true);

CREATE POLICY "Anon inserts telemetry"
  ON flux_telemetry FOR INSERT
  TO anon
  WITH CHECK (true);

CREATE POLICY "Anon reads telemetry"
  ON flux_telemetry FOR SELECT
  TO anon
  USING (true);

CREATE POLICY "Anon inserts events"
  ON flux_events FOR INSERT
  TO anon
  WITH CHECK (true);

CREATE POLICY "Anon reads events"
  ON flux_events FOR SELECT
  TO anon
  USING (true);

CREATE POLICY "Anon inserts load commands"
  ON flux_load_commands FOR INSERT
  TO anon
  WITH CHECK (true);

CREATE POLICY "Anon reads load commands"
  ON flux_load_commands FOR SELECT
  TO anon
  USING (true);

CREATE POLICY "Anon updates load commands"
  ON flux_load_commands FOR UPDATE
  TO anon
  USING (true)
  WITH CHECK (true);

CREATE POLICY "Anon inserts atmosphere cache"
  ON flux_atmosphere_cache FOR INSERT
  TO anon
  WITH CHECK (true);

CREATE POLICY "Anon reads atmosphere cache"
  ON flux_atmosphere_cache FOR SELECT
  TO anon
  USING (true);
