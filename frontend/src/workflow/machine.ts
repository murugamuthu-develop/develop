/**
 * XState machine mirroring the backend ISO 16700 §5 workflow exactly.
 * The frontend uses this to know which UI step to render and to disable
 * any "Next" button that would request an illegal transition.
 */
import { createMachine } from "xstate";

export const calibrationMachine = createMachine({
  id: "calibration",
  initial: "CHECK_IN",
  states: {
    CHECK_IN: {
      on: { NEXT: "CRM_SELECTION", CANCEL: "CANCELLED" },
    },
    CRM_SELECTION: {
      on: { NEXT: "IMAGE_ACQUISITION", CANCEL: "CANCELLED" },
    },
    IMAGE_ACQUISITION: {
      on: { NEXT: "MEASUREMENT_ENTRY", CANCEL: "CANCELLED" },
    },
    MEASUREMENT_ENTRY: {
      on: {
        NEXT: "UNCERTAINTY_CALCULATION",
        NCR: "NCR_RAISED",
        CANCEL: "CANCELLED",
      },
    },
    UNCERTAINTY_CALCULATION: {
      on: {
        NEXT: "SUPERVISOR_REVIEW",
        NCR: "NCR_RAISED",
        CANCEL: "CANCELLED",
      },
    },
    SUPERVISOR_REVIEW: {
      on: {
        NEXT: "CERTIFICATE_ISSUED",
        NCR: "NCR_RAISED",
        CANCEL: "CANCELLED",
      },
    },
    CERTIFICATE_ISSUED: { type: "final" },
    NCR_RAISED: {
      on: { RESOLVE: "MEASUREMENT_ENTRY", CANCEL: "CANCELLED" },
    },
    CANCELLED: { type: "final" },
  },
});

export const STEP_ORDER = [
  "CHECK_IN",
  "CRM_SELECTION",
  "IMAGE_ACQUISITION",
  "MEASUREMENT_ENTRY",
  "UNCERTAINTY_CALCULATION",
  "SUPERVISOR_REVIEW",
  "CERTIFICATE_ISSUED",
] as const;

export const STEP_LABELS: Record<string, string> = {
  CHECK_IN: "1. Check-in",
  CRM_SELECTION: "2. CRM",
  IMAGE_ACQUISITION: "3. Images",
  MEASUREMENT_ENTRY: "4. Readings",
  UNCERTAINTY_CALCULATION: "5. Uncertainty",
  SUPERVISOR_REVIEW: "6. Review",
  CERTIFICATE_ISSUED: "7. Certificate",
  NCR_RAISED: "NCR",
  CANCELLED: "Cancelled",
};
