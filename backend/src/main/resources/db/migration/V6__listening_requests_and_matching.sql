CREATE TABLE echo.listening_categories (
  category_id VARCHAR(40) PRIMARY KEY,
  label VARCHAR(80) NOT NULL,
  qualification_code VARCHAR(40) NOT NULL UNIQUE,
  active BOOLEAN NOT NULL DEFAULT TRUE
);

INSERT INTO echo.listening_categories (category_id, label, qualification_code)
VALUES
  ('ANXIETY', 'Ansia', 'ANXIETY'),
  ('LONELINESS', 'Solitudine', 'LONELINESS');

CREATE TABLE echo.listening_requests (
  id UUID PRIMARY KEY,
  caller_reference VARCHAR(64) NOT NULL,
  caller_account_id UUID REFERENCES echo.accounts (id),
  caller_session_id UUID REFERENCES echo.sap_guest_sessions (id),
  caller_mode VARCHAR(16) NOT NULL CHECK (caller_mode IN ('ORDINARY', 'SAP_GUEST')),
  caller_is_minor BOOLEAN NOT NULL,
  description VARCHAR(500),
  desired_channel VARCHAR(8) NOT NULL CHECK (desired_channel IN ('CHAT', 'AUDIO')),
  status VARCHAR(24) NOT NULL CHECK (
    status IN ('CREATED', 'WAITING', 'IN_PROGRESS', 'AWAITING_FEEDBACK', 'COMPLETED', 'UNASSIGNED', 'CANCELLED')
  ),
  assigned_helper_id UUID REFERENCES echo.accounts (id),
  session_id UUID,
  created_at TIMESTAMPTZ NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL,
  overall_deadline TIMESTAMPTZ NOT NULL,
  proposal_deadline TIMESTAMPTZ,
  caller_last_seen_at TIMESTAMPTZ NOT NULL,
  decision_at TIMESTAMPTZ,
  CONSTRAINT ck_listening_requests_caller_mode CHECK (
    (caller_mode = 'ORDINARY' AND caller_account_id IS NOT NULL AND caller_session_id IS NULL)
    OR (caller_mode = 'SAP_GUEST' AND caller_account_id IS NULL AND caller_session_id IS NOT NULL)
  ),
  CONSTRAINT ck_listening_requests_sap_minor CHECK (
    caller_mode <> 'SAP_GUEST' OR caller_is_minor
  ),
  CONSTRAINT ck_listening_requests_assignment CHECK (
    (status = 'IN_PROGRESS' AND assigned_helper_id IS NOT NULL AND session_id IS NOT NULL)
    OR (status <> 'IN_PROGRESS')
  )
);

CREATE TABLE echo.listening_request_categories (
  request_id UUID NOT NULL REFERENCES echo.listening_requests (id) ON DELETE CASCADE,
  category_id VARCHAR(40) NOT NULL REFERENCES echo.listening_categories (category_id),
  PRIMARY KEY (request_id, category_id)
);

CREATE UNIQUE INDEX uq_listening_requests_active_caller
  ON echo.listening_requests (caller_reference)
  WHERE status IN ('CREATED', 'WAITING', 'IN_PROGRESS', 'AWAITING_FEEDBACK');

CREATE UNIQUE INDEX uq_listening_requests_active_helper
  ON echo.listening_requests (assigned_helper_id)
  WHERE status = 'IN_PROGRESS';

CREATE INDEX ix_listening_requests_overall_deadline
  ON echo.listening_requests (overall_deadline)
  WHERE status = 'WAITING';

CREATE INDEX ix_listening_requests_caller_liveness
  ON echo.listening_requests (caller_last_seen_at)
  WHERE status = 'WAITING';

CREATE TABLE echo.matching_proposals (
  id UUID PRIMARY KEY,
  request_id UUID NOT NULL REFERENCES echo.listening_requests (id) ON DELETE CASCADE,
  helper_id UUID NOT NULL REFERENCES echo.accounts (id),
  status VARCHAR(16) NOT NULL CHECK (status IN ('PENDING', 'ACCEPTED', 'REJECTED', 'WITHDRAWN')),
  created_at TIMESTAMPTZ NOT NULL,
  expires_at TIMESTAMPTZ NOT NULL,
  decided_at TIMESTAMPTZ,
  event_key UUID NOT NULL UNIQUE,
  CONSTRAINT uq_matching_proposals_request_helper UNIQUE (request_id, helper_id),
  CONSTRAINT ck_matching_proposals_expiry CHECK (expires_at > created_at)
);

CREATE INDEX ix_matching_proposals_helper_pending
  ON echo.matching_proposals (helper_id, expires_at)
  WHERE status = 'PENDING';

CREATE INDEX ix_matching_proposals_request_pending
  ON echo.matching_proposals (request_id, expires_at)
  WHERE status = 'PENDING';

CREATE TABLE echo.listening_sessions (
  id UUID PRIMARY KEY,
  request_id UUID NOT NULL UNIQUE REFERENCES echo.listening_requests (id),
  caller_reference VARCHAR(64) NOT NULL,
  helper_id UUID NOT NULL REFERENCES echo.accounts (id),
  caller_nickname VARCHAR(40) NOT NULL,
  helper_nickname VARCHAR(40) NOT NULL,
  caller_is_minor BOOLEAN NOT NULL,
  desired_channel VARCHAR(8) NOT NULL CHECK (desired_channel IN ('CHAT', 'AUDIO')),
  status VARCHAR(16) NOT NULL CHECK (status IN ('ACTIVE', 'TERMINATED', 'INTERRUPTED')),
  escalation_active BOOLEAN NOT NULL DEFAULT FALSE,
  started_at TIMESTAMPTZ NOT NULL,
  ended_at TIMESTAMPTZ
);

CREATE INDEX ix_listening_sessions_caller_active
  ON echo.listening_sessions (caller_reference, started_at DESC)
  WHERE status = 'ACTIVE';

CREATE INDEX ix_listening_sessions_helper_active
  ON echo.listening_sessions (helper_id, started_at DESC)
  WHERE status = 'ACTIVE';

ALTER TABLE echo.listening_requests
  ADD CONSTRAINT fk_listening_requests_session
  FOREIGN KEY (session_id) REFERENCES echo.listening_sessions (id)
  DEFERRABLE INITIALLY DEFERRED;
