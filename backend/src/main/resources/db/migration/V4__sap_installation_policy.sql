CREATE TABLE echo.sap_installations (
  id UUID PRIMARY KEY,
  credential_digest VARCHAR(64) NOT NULL UNIQUE,
  inhibited_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE echo.sap_guest_sessions (
  id UUID PRIMARY KEY,
  installation_id UUID NOT NULL REFERENCES echo.sap_installations (id),
  token_digest VARCHAR(64) NOT NULL UNIQUE,
  csrf_token VARCHAR(64) NOT NULL,
  created_at TIMESTAMPTZ NOT NULL,
  expires_at TIMESTAMPTZ NOT NULL,
  revoked_at TIMESTAMPTZ,
  CONSTRAINT ck_sap_guest_sessions_expiry CHECK (expires_at > created_at),
  CONSTRAINT uq_sap_guest_sessions_id_installation UNIQUE (id, installation_id)
);

CREATE INDEX ix_sap_guest_sessions_installation_active
  ON echo.sap_guest_sessions (installation_id, expires_at DESC)
  WHERE revoked_at IS NULL;

CREATE TABLE echo.sap_admissions (
  id UUID PRIMARY KEY,
  installation_id UUID NOT NULL REFERENCES echo.sap_installations (id),
  idempotency_key_digest VARCHAR(64) NOT NULL,
  session_id UUID NOT NULL UNIQUE REFERENCES echo.sap_guest_sessions (id),
  admitted_at TIMESTAMPTZ NOT NULL,
  CONSTRAINT uq_sap_admissions_installation_idempotency
    UNIQUE (installation_id, idempotency_key_digest)
);

CREATE INDEX ix_sap_admissions_attempt_digest
  ON echo.sap_admissions (idempotency_key_digest);

CREATE INDEX ix_sap_admissions_installation_window
  ON echo.sap_admissions (installation_id, admitted_at DESC);

CREATE TABLE echo.sap_ended_sessions (
  session_id UUID PRIMARY KEY,
  installation_id UUID NOT NULL REFERENCES echo.sap_installations (id),
  assigned_helper_id UUID NOT NULL REFERENCES echo.accounts (id),
  ended_at TIMESTAMPTZ NOT NULL,
  CONSTRAINT fk_sap_ended_sessions_guest_installation
    FOREIGN KEY (session_id, installation_id)
    REFERENCES echo.sap_guest_sessions (id, installation_id)
);

CREATE TABLE echo.sap_abuse_reports (
  id UUID PRIMARY KEY,
  session_id UUID NOT NULL UNIQUE REFERENCES echo.sap_ended_sessions (session_id),
  installation_id UUID NOT NULL REFERENCES echo.sap_installations (id),
  reporter_id UUID NOT NULL REFERENCES echo.accounts (id),
  category VARCHAR(32) NOT NULL CHECK (category = 'SUSPECTED_MISUSE'),
  reported_at TIMESTAMPTZ NOT NULL
);
