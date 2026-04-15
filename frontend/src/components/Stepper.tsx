import { STEP_LABELS, STEP_ORDER } from "../workflow/machine";
import type { WorkflowState } from "../types";

export default function Stepper({ state }: { state: WorkflowState }) {
  if (state === "CANCELLED") {
    return <div className="stepper"><span className="badge bad">Cancelled</span></div>;
  }
  if (state === "NCR_RAISED") {
    return <div className="stepper"><span className="badge warn">NCR — corrective action needed</span></div>;
  }
  const idx = STEP_ORDER.indexOf(state as any);
  return (
    <div className="stepper">
      {STEP_ORDER.map((s, i) => (
        <div
          key={s}
          className={"step " + (i < idx ? "done" : i === idx ? "active" : "")}
          title={s}
        >
          {STEP_LABELS[s]}
        </div>
      ))}
    </div>
  );
}
