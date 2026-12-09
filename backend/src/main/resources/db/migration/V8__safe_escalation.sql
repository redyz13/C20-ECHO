CREATE TABLE echo.escalations (
  id UUID PRIMARY KEY,
  session_id UUID NOT NULL REFERENCES echo.listening_sessions(id),
  helper_id UUID NOT NULL REFERENCES echo.accounts(id),
  supervisor_id UUID REFERENCES echo.accounts(id),
  status VARCHAR(24) NOT NULL CHECK (status IN
    ('PENDING_CONFIRMATION', 'ACTIVE', 'HANDOVER_PENDING', 'HANDOVER_CONFIRMED', 'RESOLVED', 'FALLBACK')),
  updated_at TIMESTAMPTZ NOT NULL,
  confirmation_due TIMESTAMPTZ,
  handover_id UUID,
  handover_status VARCHAR(12) CHECK (handover_status IN ('PENDING', 'CONFIRMED', 'ERROR')),
  handover_due TIMESTAMPTZ,
  handover_updated_at TIMESTAMPTZ,
  outcome VARCHAR(32),
  ended_at TIMESTAMPTZ,
  audit_logged_at TIMESTAMPTZ
);

CREATE UNIQUE INDEX uq_escalation_open_session ON echo.escalations(session_id)
  WHERE ended_at IS NULL;
CREATE UNIQUE INDEX uq_escalation_busy_supervisor ON echo.escalations(supervisor_id)
  WHERE ended_at IS NULL AND supervisor_id IS NOT NULL;
CREATE INDEX ix_escalation_supervisor ON echo.escalations(supervisor_id, updated_at DESC);

CREATE TABLE echo.escalation_assignments (
  escalation_id UUID NOT NULL REFERENCES echo.escalations(id),
  supervisor_id UUID NOT NULL REFERENCES echo.accounts(id),
  PRIMARY KEY (escalation_id, supervisor_id)
);

CREATE TABLE echo.fallback_reports (
  id UUID PRIMARY KEY,
  escalation_id UUID NOT NULL UNIQUE REFERENCES echo.escalations(id),
  entity_code VARCHAR(40) NOT NULL,
  recorded_at TIMESTAMPTZ NOT NULL,
  format_version VARCHAR(32) NOT NULL,
  key_version VARCHAR(32) NOT NULL,
  nonce VARCHAR(32) NOT NULL,
  ciphertext TEXT NOT NULL,
  reviewed BOOLEAN NOT NULL DEFAULT FALSE
);

ALTER TABLE echo.audit_events ADD COLUMN completed_at TIMESTAMPTZ;
ALTER TABLE echo.audit_events ADD COLUMN secondary_actor_reference VARCHAR(64);
ALTER TABLE echo.audit_events ADD COLUMN outcome VARCHAR(32);
