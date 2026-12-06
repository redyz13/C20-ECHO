CREATE TABLE echo.notifications (
  id UUID PRIMARY KEY,
  recipient_id VARCHAR(200) NOT NULL,
  event_key UUID NOT NULL,
  notification_type VARCHAR(40) NOT NULL,
  resource_id VARCHAR(128),
  created_at TIMESTAMPTZ NOT NULL,
  withdrawn_at TIMESTAMPTZ,
  CONSTRAINT uq_notifications_recipient_event UNIQUE (recipient_id, event_key)
);

CREATE INDEX ix_notifications_active_recipient_created
  ON echo.notifications (recipient_id, created_at DESC)
  WHERE withdrawn_at IS NULL;

CREATE TABLE echo.audit_events (
  id UUID PRIMARY KEY,
  actor_reference VARCHAR(64) NOT NULL,
  operation VARCHAR(40) NOT NULL,
  resource_type VARCHAR(40) NOT NULL,
  resource_id UUID NOT NULL,
  recorded_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX ix_audit_events_recorded_at
  ON echo.audit_events (recorded_at DESC);
