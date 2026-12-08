CREATE TABLE echo.session_feedback (
  session_id UUID PRIMARY KEY REFERENCES echo.listening_sessions(id),
  caller_account_id UUID REFERENCES echo.accounts(id),
  helper_id UUID NOT NULL REFERENCES echo.accounts(id),
  rating SMALLINT NOT NULL CHECK (rating BETWEEN 1 AND 5),
  issue VARCHAR(32) NOT NULL CHECK (issue IN ('NONE', 'TECHNICAL_PROBLEM', 'NON_AGREED_DISCONNECTION')),
  recorded_at TIMESTAMPTZ NOT NULL
);

CREATE INDEX ix_feedback_affinity ON echo.session_feedback(caller_account_id, helper_id);
CREATE INDEX ix_feedback_interruption ON echo.session_feedback(helper_id, recorded_at)
  WHERE issue = 'NON_AGREED_DISCONNECTION';

CREATE TABLE echo.interruption_alerts (
  id UUID PRIMARY KEY,
  helper_id UUID NOT NULL REFERENCES echo.accounts(id),
  supervisor_id UUID NOT NULL REFERENCES echo.accounts(id),
  report_count INTEGER NOT NULL CHECK (report_count > 0),
  created_at TIMESTAMPTZ NOT NULL,
  acknowledged_at TIMESTAMPTZ
);

CREATE INDEX ix_alerts_supervisor ON echo.interruption_alerts(supervisor_id, created_at);
