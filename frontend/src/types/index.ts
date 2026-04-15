export type UserRole = "OPERATOR" | "SUPERVISOR" | "QA_OFFICER";

export type WorkflowState =
  | "CHECK_IN"
  | "CRM_SELECTION"
  | "IMAGE_ACQUISITION"
  | "MEASUREMENT_ENTRY"
  | "UNCERTAINTY_CALCULATION"
  | "SUPERVISOR_REVIEW"
  | "CERTIFICATE_ISSUED"
  | "NCR_RAISED"
  | "CANCELLED";

export interface User {
  id: string;
  username: string;
  full_name: string;
  email: string;
  role: UserRole;
  qualification_ref: string | null;
  is_active: boolean;
}

export interface Instrument {
  id: string;
  asset_tag: string;
  make: string;
  model: string;
  serial_number: string;
  location: string;
  accelerating_voltage_kv: string | null;
  detector_type: string | null;
  install_date: string | null;
  last_maintenance: string | null;
  next_maintenance: string | null;
  is_active: boolean;
}

export interface CRM {
  id: string;
  designation: string;
  issuing_body: string;
  certificate_number: string;
  si_traceability_chain: string;
  nominal_pitch_nm: string;
  standard_uncertainty_nm: string;
  coverage_factor_k: string;
  issued_date: string;
  expiry_date: string;
  distribution: "NORMAL" | "RECTANGULAR" | "TRIANGULAR" | "U_SHAPED";
  document_uri: string | null;
  sha256: string | null;
}

export interface Session {
  id: string;
  session_code: string;
  instrument_id: string;
  crm_id: string | null;
  operator_id: string;
  supervisor_id: string | null;
  state: WorkflowState;
  magnification: string | null;
  accelerating_voltage_kv: string | null;
  working_distance_mm: string | null;
  pixel_size_nm: string | null;
  started_at: string;
  completed_at: string | null;
}

export interface UncertaintyBudget {
  id: string;
  axis: "X" | "Y";
  mean_nm: string;
  n_readings: number;
  sample_stddev_nm: string;
  type_a_u_nm: string;
  type_a_dof: number;
  u_crm_nm: string;
  u_repeatability_nm: string;
  u_distortion_nm: string;
  u_drift_nm: string;
  u_stage_nm: string;
  combined_u_nm: string;
  effective_dof: string;
  coverage_factor_k: string;
  expanded_u_nm: string;
  relative_expanded_u: string;
  deviation_nm: string;
  en_ratio: string | null;
  pass_fail: boolean;
  calculator_version: string;
}

export interface Certificate {
  certificate_id: string;
  certificate_number: string;
  pdf_object_uri: string;
  pdf_sha256: string;
  valid_until: string;
}
