-- =============================================================================
--  FESEM Calibration System - PostgreSQL Schema
--  ISO 16700:2016, ISO/IEC 17025:2017, JCGM 100:2008 (GUM) compliant
-- =============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "citext";

-- -----------------------------------------------------------------------------
--  ENUMERATIONS
-- -----------------------------------------------------------------------------
CREATE TYPE user_role          AS ENUM ('OPERATOR', 'SUPERVISOR', 'QA_OFFICER');
CREATE TYPE workflow_state     AS ENUM (
    'CHECK_IN', 'CRM_SELECTION', 'IMAGE_ACQUISITION', 'MEASUREMENT_ENTRY',
    'UNCERTAINTY_CALCULATION', 'SUPERVISOR_REVIEW', 'CERTIFICATE_ISSUED',
    'NCR_RAISED', 'CANCELLED'
);
CREATE TYPE measurement_axis   AS ENUM ('X', 'Y');
CREATE TYPE distribution_type  AS ENUM ('NORMAL', 'RECTANGULAR', 'TRIANGULAR', 'U_SHAPED');
CREATE TYPE ncr_status         AS ENUM ('OPEN', 'CORRECTIVE_ACTION', 'CLOSED');

-- -----------------------------------------------------------------------------
--  USERS  (RBAC) + qualifications (ISO 17025 §6.2 personnel competence)
-- -----------------------------------------------------------------------------
CREATE TABLE users (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    username          CITEXT UNIQUE NOT NULL,
    full_name         TEXT NOT NULL,
    email             CITEXT UNIQUE NOT NULL,
    password_hash     TEXT NOT NULL,
    role              user_role NOT NULL,
    qualification_ref TEXT,                 -- training cert. number
    qualified_until   DATE,                 -- competence expiry
    is_active         BOOLEAN NOT NULL DEFAULT TRUE,
    created_at        TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- -----------------------------------------------------------------------------
--  INSTRUMENTS (ISO 16700 §4)
-- -----------------------------------------------------------------------------
CREATE TABLE instruments (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    asset_tag           TEXT UNIQUE NOT NULL,
    make                TEXT NOT NULL,
    model               TEXT NOT NULL,
    serial_number       TEXT NOT NULL,
    location            TEXT NOT NULL,
    accelerating_voltage_kv NUMERIC(6,2),   -- nominal kV
    detector_type       TEXT,
    install_date        DATE,
    last_maintenance    DATE,
    next_maintenance    DATE,
    is_active           BOOLEAN NOT NULL DEFAULT TRUE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (make, model, serial_number)
);

-- Maintenance log
CREATE TABLE instrument_maintenance (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    instrument_id   UUID NOT NULL REFERENCES instruments(id) ON DELETE CASCADE,
    performed_at    TIMESTAMPTZ NOT NULL,
    performed_by    TEXT NOT NULL,
    description     TEXT NOT NULL,
    next_due        DATE
);

-- -----------------------------------------------------------------------------
--  CERTIFIED REFERENCE MATERIALS (ISO 16700 §6, ISO 17025 §6.5 traceability)
-- -----------------------------------------------------------------------------
CREATE TABLE crm (
    id                       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    designation              TEXT UNIQUE NOT NULL,        -- e.g. NIST RM 8820
    issuing_body             TEXT NOT NULL,               -- NIST, PTB, NPL, ...
    certificate_number       TEXT NOT NULL,
    si_traceability_chain    TEXT NOT NULL,               -- e.g. "RM 8820 -> SI metre"
    nominal_pitch_nm         NUMERIC(20,6) NOT NULL,      -- certified value
    standard_uncertainty_nm  NUMERIC(20,6) NOT NULL,      -- u(CRM) from cert
    coverage_factor_k        NUMERIC(6,3) NOT NULL DEFAULT 2,
    issued_date              DATE NOT NULL,
    expiry_date              DATE NOT NULL,
    distribution             distribution_type NOT NULL DEFAULT 'NORMAL',
    document_uri             TEXT,                        -- S3 URI of cert PDF
    sha256                   CHAR(64),
    created_at               TIMESTAMPTZ NOT NULL DEFAULT now(),
    CHECK (expiry_date > issued_date),
    CHECK (standard_uncertainty_nm >= 0),
    CHECK (nominal_pitch_nm > 0)
);

-- -----------------------------------------------------------------------------
--  CALIBRATION SESSIONS  (state machine, ISO 16700 §5)
-- -----------------------------------------------------------------------------
CREATE TABLE calibration_sessions (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_code      TEXT UNIQUE NOT NULL,                       -- human ref
    instrument_id     UUID NOT NULL REFERENCES instruments(id),
    crm_id            UUID REFERENCES crm(id),
    operator_id       UUID NOT NULL REFERENCES users(id),
    supervisor_id     UUID REFERENCES users(id),
    state             workflow_state NOT NULL DEFAULT 'CHECK_IN',
    magnification     NUMERIC(12,2),                              -- nominal
    accelerating_voltage_kv NUMERIC(6,2),
    working_distance_mm     NUMERIC(8,3),
    pixel_size_nm           NUMERIC(20,6),
    started_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at      TIMESTAMPTZ,
    -- ISO 17025 §7.7 Supervisor independence
    CONSTRAINT supervisor_must_differ
        CHECK (supervisor_id IS NULL OR supervisor_id <> operator_id)
);
CREATE INDEX ix_session_state ON calibration_sessions(state);
CREATE INDEX ix_session_instrument ON calibration_sessions(instrument_id);

-- -----------------------------------------------------------------------------
--  CAPTURED IMAGES
-- -----------------------------------------------------------------------------
CREATE TABLE session_images (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id      UUID NOT NULL REFERENCES calibration_sessions(id) ON DELETE CASCADE,
    filename        TEXT NOT NULL,
    object_uri      TEXT NOT NULL,                                -- s3://...
    sha256          CHAR(64) NOT NULL,
    captured_at     TIMESTAMPTZ NOT NULL,
    metadata        JSONB NOT NULL DEFAULT '{}'::jsonb,           -- EDX/SEM tags
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- -----------------------------------------------------------------------------
--  MEASUREMENTS  (3..30 readings per axis - GUM Type A statistics)
-- -----------------------------------------------------------------------------
CREATE TABLE measurements (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id      UUID NOT NULL REFERENCES calibration_sessions(id) ON DELETE CASCADE,
    image_id        UUID REFERENCES session_images(id) ON DELETE SET NULL,
    axis            measurement_axis NOT NULL,
    sequence_no     INT NOT NULL,                                 -- 1..30
    measured_value_nm NUMERIC(20,6) NOT NULL,
    indicated_value_nm NUMERIC(20,6),                             -- as displayed
    note            TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (session_id, axis, sequence_no),
    CHECK (sequence_no BETWEEN 1 AND 30),
    CHECK (measured_value_nm > 0)
);

-- Enforce 3..30 readings per axis is checked at workflow-transition time.

-- -----------------------------------------------------------------------------
--  UNCERTAINTY BUDGET  (GUM JCGM 100:2008)
-- -----------------------------------------------------------------------------
CREATE TABLE uncertainty_budgets (
    id                       UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id               UUID NOT NULL REFERENCES calibration_sessions(id) ON DELETE CASCADE,
    axis                     measurement_axis NOT NULL,
    -- Mean of measurements
    mean_nm                  NUMERIC(20,6) NOT NULL,
    -- Type A: experimental standard deviation of the mean s/sqrt(n)
    n_readings               INT NOT NULL,
    sample_stddev_nm         NUMERIC(20,6) NOT NULL,
    type_a_u_nm              NUMERIC(20,6) NOT NULL,
    type_a_dof               INT NOT NULL,                        -- n-1
    -- Type B contributions (all standard uncertainties, k=1)
    u_crm_nm                 NUMERIC(20,6) NOT NULL,
    u_repeatability_nm       NUMERIC(20,6) NOT NULL,              -- if separate
    u_distortion_nm          NUMERIC(20,6) NOT NULL,
    u_drift_nm               NUMERIC(20,6) NOT NULL,
    u_stage_nm               NUMERIC(20,6) NOT NULL,
    -- Optional extra contributions stored as JSONB list of {name, u, dof, dist}
    extra_contributions      JSONB NOT NULL DEFAULT '[]'::jsonb,
    -- Combined / expanded
    combined_u_nm            NUMERIC(20,6) NOT NULL,              -- u_c
    effective_dof            NUMERIC(20,6) NOT NULL,              -- v_eff Welch-Satterthwaite
    coverage_factor_k        NUMERIC(6,3) NOT NULL,               -- k from t-table @ 95.45%
    expanded_u_nm            NUMERIC(20,6) NOT NULL,              -- U = k * u_c
    relative_expanded_u      NUMERIC(20,6) NOT NULL,              -- U / mean
    -- Result vs CRM nominal
    deviation_nm             NUMERIC(20,6) NOT NULL,
    en_ratio                 NUMERIC(20,6),                       -- |dev| / sqrt(U^2 + U_crm^2)
    pass_fail                BOOLEAN NOT NULL,
    -- Provenance
    calculated_at            TIMESTAMPTZ NOT NULL DEFAULT now(),
    calculator_version       TEXT NOT NULL,
    UNIQUE (session_id, axis),
    CHECK (n_readings BETWEEN 3 AND 30),
    CHECK (combined_u_nm >= 0),
    CHECK (expanded_u_nm >= combined_u_nm)
);

-- -----------------------------------------------------------------------------
--  CERTIFICATES (ISO 16700 §8, ISO 17025 §7.8)
-- -----------------------------------------------------------------------------
CREATE TABLE certificates (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id          UUID UNIQUE NOT NULL REFERENCES calibration_sessions(id),
    certificate_number  TEXT UNIQUE NOT NULL,
    issued_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    issued_by           UUID NOT NULL REFERENCES users(id),       -- QA Officer
    valid_until         DATE NOT NULL,
    pdf_object_uri      TEXT NOT NULL,
    pdf_sha256          CHAR(64) NOT NULL,
    revoked             BOOLEAN NOT NULL DEFAULT FALSE,
    revoked_reason      TEXT,
    revoked_at          TIMESTAMPTZ
);

-- -----------------------------------------------------------------------------
--  NON-CONFORMANCE REPORTS (ISO 17025 §7.10, §8.7)
-- -----------------------------------------------------------------------------
CREATE TABLE ncrs (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id          UUID NOT NULL REFERENCES calibration_sessions(id),
    raised_by           UUID NOT NULL REFERENCES users(id),
    raised_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
    description         TEXT NOT NULL,
    root_cause          TEXT,
    corrective_action   TEXT,
    closed_by           UUID REFERENCES users(id),
    closed_at           TIMESTAMPTZ,
    status              ncr_status NOT NULL DEFAULT 'OPEN'
);

-- -----------------------------------------------------------------------------
--  AUDIT TRAIL  (ISO 17025 §8.4 - immutable)
-- -----------------------------------------------------------------------------
CREATE TABLE audit_log (
    id              BIGSERIAL PRIMARY KEY,
    occurred_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    actor_id        UUID REFERENCES users(id),
    actor_role      user_role,
    action          TEXT NOT NULL,                                -- "session.transition"
    target_table    TEXT,
    target_id       TEXT,
    payload         JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address      INET,
    user_agent      TEXT
);
CREATE INDEX ix_audit_target ON audit_log (target_table, target_id);
CREATE INDEX ix_audit_actor  ON audit_log (actor_id);

-- Block UPDATE / DELETE on audit_log to keep it append-only.
CREATE OR REPLACE FUNCTION audit_log_immutable() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'audit_log is append-only (ISO 17025 8.4)';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_audit_no_update BEFORE UPDATE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION audit_log_immutable();
CREATE TRIGGER trg_audit_no_delete BEFORE DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION audit_log_immutable();

-- -----------------------------------------------------------------------------
--  WORKFLOW STATE LOG  (every transition is recorded)
-- -----------------------------------------------------------------------------
CREATE TABLE workflow_transitions (
    id              BIGSERIAL PRIMARY KEY,
    session_id      UUID NOT NULL REFERENCES calibration_sessions(id) ON DELETE CASCADE,
    from_state      workflow_state,
    to_state        workflow_state NOT NULL,
    actor_id        UUID NOT NULL REFERENCES users(id),
    occurred_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    note            TEXT
);
CREATE INDEX ix_wf_session ON workflow_transitions(session_id);
