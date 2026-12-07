CREATE TABLE echo.accounts (
  id UUID PRIMARY KEY,
  identity_digest VARCHAR(64) NOT NULL UNIQUE,
  role VARCHAR(16) NOT NULL CHECK (role IN ('CALLER', 'HELPER', 'SUPERVISOR')),
  age_category VARCHAR(16) NOT NULL CHECK (age_category IN ('MINOR', 'ADULT')),
  identity_format VARCHAR(32) NOT NULL,
  identity_key_version VARCHAR(32) NOT NULL,
  identity_nonce VARCHAR(32) NOT NULL,
  identity_ciphertext TEXT NOT NULL,
  consent_format VARCHAR(32) NOT NULL,
  consent_key_version VARCHAR(32) NOT NULL,
  consent_nonce VARCHAR(32) NOT NULL,
  consent_ciphertext TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE echo.authenticated_sessions (
  id UUID PRIMARY KEY,
  account_id UUID NOT NULL REFERENCES echo.accounts (id),
  token_digest VARCHAR(64) NOT NULL UNIQUE,
  csrf_token VARCHAR(64) NOT NULL,
  role VARCHAR(16) NOT NULL CHECK (role IN ('CALLER', 'HELPER', 'SUPERVISOR')),
  age_category VARCHAR(16) NOT NULL CHECK (age_category IN ('MINOR', 'ADULT')),
  mode VARCHAR(16) NOT NULL CHECK (mode = 'ORDINARY'),
  created_at TIMESTAMPTZ NOT NULL,
  expires_at TIMESTAMPTZ NOT NULL,
  revoked_at TIMESTAMPTZ,
  CONSTRAINT ck_authenticated_sessions_expiry CHECK (expires_at > created_at)
);

CREATE INDEX ix_authenticated_sessions_account_active
  ON echo.authenticated_sessions (account_id, expires_at DESC)
  WHERE revoked_at IS NULL;

CREATE TABLE echo.pending_access (
  id UUID PRIMARY KEY,
  subject_digest VARCHAR(64) NOT NULL,
  binding_digest VARCHAR(64) NOT NULL,
  role VARCHAR(16) NOT NULL CHECK (role IN ('CALLER', 'HELPER', 'SUPERVISOR')),
  age_category VARCHAR(16) NOT NULL CHECK (age_category = 'MINOR'),
  identity_format VARCHAR(32) NOT NULL,
  identity_key_version VARCHAR(32) NOT NULL,
  identity_nonce VARCHAR(32) NOT NULL,
  identity_ciphertext TEXT NOT NULL,
  consent_format VARCHAR(32) NOT NULL,
  consent_key_version VARCHAR(32) NOT NULL,
  consent_nonce VARCHAR(32) NOT NULL,
  consent_ciphertext TEXT NOT NULL,
  expires_at TIMESTAMPTZ NOT NULL,
  consumed_at TIMESTAMPTZ
);

CREATE INDEX ix_pending_access_expiry ON echo.pending_access (expires_at);
