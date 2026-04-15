/**
 * Zod validation schemas for all data-entry forms.
 * Each schema enforces the same rules the backend will, so violations are
 * caught client-side before an API call (defence-in-depth, ISO 17025 §7.5).
 */
import { z } from "zod";

// ---------- Login ----------
export const loginSchema = z.object({
  username: z.string().min(3, "Username required"),
  password: z.string().min(8, "Password must be ≥ 8 characters"),
});
export type LoginInput = z.infer<typeof loginSchema>;

// ---------- Instrument registration ----------
export const instrumentSchema = z.object({
  asset_tag: z.string().min(2).max(64),
  make: z.string().min(1),
  model: z.string().min(1),
  serial_number: z.string().min(1),
  location: z.string().min(1),
  accelerating_voltage_kv: z.coerce.number().positive().optional(),
  detector_type: z.string().optional(),
  install_date: z.string().optional(),
  last_maintenance: z.string().optional(),
  next_maintenance: z.string().optional(),
});
export type InstrumentInput = z.infer<typeof instrumentSchema>;

// ---------- CRM registration ----------
export const crmSchema = z
  .object({
    designation: z.string().min(1, "e.g. NIST RM 8820"),
    issuing_body: z.string().min(1),
    certificate_number: z.string().min(1),
    si_traceability_chain: z
      .string()
      .min(5, "SI traceability chain is required (ISO 16700 §6)"),
    nominal_pitch_nm: z.coerce.number().positive(),
    standard_uncertainty_nm: z.coerce.number().nonnegative(),
    coverage_factor_k: z.coerce.number().min(1).default(2),
    issued_date: z.string().min(1),
    expiry_date: z.string().min(1),
    distribution: z.enum(["NORMAL", "RECTANGULAR", "TRIANGULAR", "U_SHAPED"]),
  })
  .refine((d) => new Date(d.expiry_date) > new Date(d.issued_date), {
    path: ["expiry_date"],
    message: "Expiry must be after issue date",
  })
  .refine((d) => new Date(d.expiry_date) > new Date(), {
    path: ["expiry_date"],
    message: "CRM is already expired - cannot register (ISO 16700 §6.4)",
  });
export type CRMInput = z.infer<typeof crmSchema>;

// ---------- Session creation ----------
export const sessionSchema = z.object({
  session_code: z
    .string()
    .min(3)
    .regex(/^[A-Z0-9-]+$/i, "Letters, numbers and dashes only"),
  instrument_id: z.string().uuid(),
  magnification: z.coerce.number().positive().optional(),
  accelerating_voltage_kv: z.coerce.number().positive().optional(),
  working_distance_mm: z.coerce.number().positive().optional(),
  pixel_size_nm: z.coerce.number().positive().optional(),
});
export type SessionInput = z.infer<typeof sessionSchema>;

// ---------- Measurement entry ----------
const numericReadingArray = z
  .array(z.coerce.number().positive())
  .min(3, "Minimum 3 readings (GUM Type A)")
  .max(30, "Maximum 30 readings");

export const measurementSchema = z.object({
  x_readings: numericReadingArray,
  y_readings: numericReadingArray,
});
export type MeasurementInput = z.infer<typeof measurementSchema>;

// ---------- Uncertainty contributions ----------
export const uncertaintySchema = z.object({
  u_distortion_nm: z.coerce.number().nonnegative({
    message: "Required - cannot skip (ISO 16700 §7)",
  }),
  u_drift_nm: z.coerce.number().nonnegative(),
  u_stage_nm: z.coerce.number().nonnegative(),
  u_repeatability_extra_nm: z.coerce.number().nonnegative().default(0),
});
export type UncertaintyInput = z.infer<typeof uncertaintySchema>;

// ---------- NCR ----------
export const ncrSchema = z.object({
  description: z.string().min(10, "Describe the non-conformance fully"),
});
export type NCRInput = z.infer<typeof ncrSchema>;

// ---------- User creation ----------
export const userSchema = z.object({
  username: z.string().min(3).max(64),
  full_name: z.string().min(2),
  email: z.string().email(),
  password: z
    .string()
    .min(10, "Min 10 chars")
    .regex(/[A-Z]/, "Needs an uppercase letter")
    .regex(/[a-z]/, "Needs a lowercase letter")
    .regex(/[0-9]/, "Needs a digit"),
  role: z.enum(["OPERATOR", "SUPERVISOR", "QA_OFFICER"]),
  qualification_ref: z.string().optional(),
});
export type UserInput = z.infer<typeof userSchema>;
