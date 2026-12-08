ALTER TABLE echo.accounts ADD COLUMN entity_code VARCHAR(40);
ALTER TABLE echo.accounts ALTER COLUMN age_category DROP NOT NULL;
ALTER TABLE echo.accounts DROP CONSTRAINT accounts_role_check;
ALTER TABLE echo.accounts ADD CONSTRAINT accounts_role_check
  CHECK (role IN ('CALLER', 'HELPER', 'SUPERVISOR', 'DELETED'));

CREATE TABLE echo.profiles (
  account_id UUID PRIMARY KEY REFERENCES echo.accounts (id),
  display_nickname VARCHAR(40) NOT NULL,
  locale VARCHAR(20) NOT NULL DEFAULT 'it',
  deleted_at TIMESTAMPTZ
);

CREATE TABLE echo.helper_qualifications (
  id UUID PRIMARY KEY,
  helper_id UUID NOT NULL REFERENCES echo.accounts (id),
  qualification_code VARCHAR(40) NOT NULL,
  active BOOLEAN NOT NULL,
  partner_verified BOOLEAN NOT NULL,
  accepts_minor_callers BOOLEAN NOT NULL,
  updated_at TIMESTAMPTZ NOT NULL,
  UNIQUE (helper_id, qualification_code)
);

CREATE INDEX ix_helper_qualifications_active
  ON echo.helper_qualifications (qualification_code, helper_id)
  WHERE active;

CREATE TABLE echo.qualification_proposals (
  id UUID PRIMARY KEY,
  helper_id UUID NOT NULL REFERENCES echo.accounts (id),
  qualification_code VARCHAR(40) NOT NULL,
  active BOOLEAN NOT NULL,
  accepts_minor_callers BOOLEAN NOT NULL,
  proposed_by UUID NOT NULL REFERENCES echo.accounts (id),
  proposal_status VARCHAR(16) NOT NULL
    CHECK (proposal_status IN ('COMMITTED', 'REVOKED')),
  proposed_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE echo.partner_verification_results (
  id UUID PRIMARY KEY,
  helper_id UUID NOT NULL REFERENCES echo.accounts (id),
  qualification_code VARCHAR(40) NOT NULL,
  result_status VARCHAR(16) NOT NULL
    CHECK (result_status IN ('VERIFIED', 'NOT_VERIFIED', 'ERROR')),
  recorded_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE echo.helper_availability (
  id UUID PRIMARY KEY,
  helper_id UUID NOT NULL REFERENCES echo.accounts (id),
  day_of_week VARCHAR(10) NOT NULL
    CHECK (day_of_week IN ('MONDAY', 'TUESDAY', 'WEDNESDAY', 'THURSDAY', 'FRIDAY', 'SATURDAY', 'SUNDAY')),
  start_time TIME NOT NULL,
  end_time TIME NOT NULL,
  time_zone VARCHAR(64) NOT NULL,
  CHECK (end_time > start_time),
  UNIQUE (helper_id, day_of_week, start_time, end_time, time_zone)
);

CREATE INDEX ix_helper_availability_helper
  ON echo.helper_availability (helper_id, day_of_week, start_time);
