import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useParams } from "react-router-dom";
import {
  assignSupervisor,
  calculateUncertainty,
  getSession,
  getUncertainty,
  issueCertificate,
  listCRM,
  listInstruments,
  raiseNCR,
  selectCRMForSession,
  submitMeasurements,
  uploadImage,
} from "../api/endpoints";
import Stepper from "../components/Stepper";
import { useAuth } from "../hooks/useAuth";

export default function SessionDetailPage() {
  const { id = "" } = useParams();
  const { user } = useAuth();
  const qc = useQueryClient();
  const session = useQuery({ queryKey: ["session", id], queryFn: () => getSession(id) });
  const crms = useQuery({ queryKey: ["crm", "valid"], queryFn: () => listCRM(true) });
  const instruments = useQuery({ queryKey: ["instruments"], queryFn: listInstruments });
  const budgets = useQuery({
    queryKey: ["uncertainty", id],
    queryFn: () => getUncertainty(id),
    enabled: !!session.data && [
      "UNCERTAINTY_CALCULATION", "SUPERVISOR_REVIEW", "CERTIFICATE_ISSUED",
    ].includes(session.data.state),
  });

  const refresh = () => qc.invalidateQueries();

  if (!session.data) return <div>Loading…</div>;
  const s = session.data;
  const inst = instruments.data?.find((i) => i.id === s.instrument_id);

  return (
    <>
      <div className="h1">{s.session_code}</div>
      <div className="muted">
        Instrument: {inst ? `${inst.asset_tag} ${inst.make} ${inst.model}` : "…"} ·
        Started {new Date(s.started_at).toLocaleString()}
      </div>
      <div style={{ marginTop: 12 }}>
        <Stepper state={s.state} />
      </div>

      {s.state === "CHECK_IN" && <CRMSelector sessionId={id} crms={crms.data ?? []} onDone={refresh} />}
      {s.state === "CRM_SELECTION" && <ImageUploader sessionId={id} onDone={refresh} />}
      {(s.state === "IMAGE_ACQUISITION" ||
        s.state === "MEASUREMENT_ENTRY" ||
        s.state === "NCR_RAISED") && (
        <MeasurementEntry sessionId={id} onDone={refresh} />
      )}
      {s.state === "MEASUREMENT_ENTRY" && (
        <UncertaintyEntry sessionId={id} onDone={refresh} />
      )}
      {s.state === "UNCERTAINTY_CALCULATION" && (
        <SupervisorAssign sessionId={id} operatorId={s.operator_id} onDone={refresh} />
      )}
      {s.state === "SUPERVISOR_REVIEW" && user?.role === "QA_OFFICER" && (
        <CertificateIssuer sessionId={id} onDone={refresh} />
      )}

      {budgets.data && budgets.data.length > 0 && (
        <BudgetTable budgets={budgets.data} />
      )}

      {s.state !== "CERTIFICATE_ISSUED" && s.state !== "CANCELLED" && (
        <NCRBlock sessionId={id} onDone={refresh} />
      )}
    </>
  );
}

// ---------------------------------------------------------------------------
function CRMSelector({
  sessionId, crms, onDone,
}: { sessionId: string; crms: any[]; onDone: () => void }) {
  const [crmId, setCrmId] = useState("");
  const m = useMutation({
    mutationFn: () => selectCRMForSession(sessionId, crmId),
    onSuccess: onDone,
  });
  return (
    <div className="card">
      <div className="h2">Step 2 — Select CRM</div>
      <div className="muted" style={{ marginBottom: 8 }}>
        Only valid (non-expired) CRMs are shown — ISO 16700 §6.4.
      </div>
      <select value={crmId} onChange={(e) => setCrmId(e.target.value)}>
        <option value="">— choose —</option>
        {crms.map((c) => (
          <option key={c.id} value={c.id}>
            {c.designation} — pitch {c.nominal_pitch_nm} nm
            (u={c.standard_uncertainty_nm}, exp {c.expiry_date})
          </option>
        ))}
      </select>
      <div style={{ marginTop: 10 }}>
        <button disabled={!crmId || m.isPending} onClick={() => m.mutate()}>
          Confirm CRM
        </button>
      </div>
      {m.isError && <div className="error">{(m.error as any)?.response?.data?.detail}</div>}
    </div>
  );
}

// ---------------------------------------------------------------------------
function ImageUploader({ sessionId, onDone }: { sessionId: string; onDone: () => void }) {
  const m = useMutation({
    mutationFn: (f: File) => uploadImage(sessionId, f),
    onSuccess: onDone,
  });
  return (
    <div className="card">
      <div className="h2">Step 3 — Acquire / upload image(s)</div>
      <input
        type="file"
        accept="image/*"
        onChange={(e) => e.target.files?.[0] && m.mutate(e.target.files[0])}
      />
      {m.isPending && <div className="muted">Uploading…</div>}
    </div>
  );
}

// ---------------------------------------------------------------------------
function ReadingsGrid({
  axis, values, onChange,
}: { axis: "X" | "Y"; values: string[]; onChange: (v: string[]) => void }) {
  const setN = (n: number) => {
    const next = Array.from({ length: n }, (_, i) => values[i] ?? "");
    onChange(next);
  };
  return (
    <div>
      <div className="row" style={{ alignItems: "center", marginBottom: 6 }}>
        <b>Axis {axis}</b>
        <div className="muted">readings (3–30):</div>
        <input
          type="number" min={3} max={30} value={values.length}
          style={{ width: 80 }}
          onChange={(e) => setN(Math.max(3, Math.min(30, +e.target.value || 3)))}
        />
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(6, 1fr)", gap: 6 }}>
        {values.map((v, i) => (
          <input
            key={i} type="number" step="0.000001" placeholder={`#${i + 1}`}
            value={v}
            onChange={(e) => {
              const cp = [...values];
              cp[i] = e.target.value;
              onChange(cp);
            }}
          />
        ))}
      </div>
    </div>
  );
}

function MeasurementEntry({ sessionId, onDone }: { sessionId: string; onDone: () => void }) {
  const [x, setX] = useState<string[]>(Array(5).fill(""));
  const [y, setY] = useState<string[]>(Array(5).fill(""));
  const m = useMutation({
    mutationFn: () =>
      submitMeasurements(sessionId, {
        x: { axis: "X", measured_values_nm: x.map(Number) },
        y: { axis: "Y", measured_values_nm: y.map(Number) },
      }),
    onSuccess: onDone,
  });
  const valid =
    x.every((v) => +v > 0) && y.every((v) => +v > 0) &&
    x.length >= 3 && y.length >= 3 && x.length <= 30 && y.length <= 30;
  return (
    <div className="card">
      <div className="h2">Step 4 — Measurement entry (X &amp; Y, 3–30 each)</div>
      <ReadingsGrid axis="X" values={x} onChange={setX} />
      <div style={{ height: 10 }} />
      <ReadingsGrid axis="Y" values={y} onChange={setY} />
      <div style={{ marginTop: 12 }}>
        <button disabled={!valid || m.isPending} onClick={() => m.mutate()}>
          Save measurements
        </button>
      </div>
      {m.isError && <div className="error">{(m.error as any)?.response?.data?.detail}</div>}
    </div>
  );
}

// ---------------------------------------------------------------------------
function UncertaintyEntry({ sessionId, onDone }: { sessionId: string; onDone: () => void }) {
  const [d, setD] = useState({ u_distortion_nm: "", u_drift_nm: "", u_stage_nm: "", u_repeatability_extra_nm: "0" });
  const m = useMutation({
    mutationFn: () =>
      calculateUncertainty(sessionId, {
        u_distortion_nm: +d.u_distortion_nm,
        u_drift_nm: +d.u_drift_nm,
        u_stage_nm: +d.u_stage_nm,
        u_repeatability_extra_nm: +d.u_repeatability_extra_nm,
      }),
    onSuccess: onDone,
  });
  const allPresent =
    d.u_distortion_nm !== "" && d.u_drift_nm !== "" && d.u_stage_nm !== "";
  return (
    <div className="card">
      <div className="h2">Step 5 — Uncertainty contributions (Type B, half-widths in nm)</div>
      <div className="muted" style={{ marginBottom: 8 }}>
        All five contributions are required (CRM, repeatability, distortion, drift,
        stage) — ISO 16700 §7. Type A &amp; CRM(u) are filled automatically.
      </div>
      <div className="row">
        <div className="col field">
          <label>Image distortion</label>
          <input type="number" step="0.0001" value={d.u_distortion_nm}
            onChange={(e) => setD({ ...d, u_distortion_nm: e.target.value })} />
        </div>
        <div className="col field">
          <label>Beam / specimen drift</label>
          <input type="number" step="0.0001" value={d.u_drift_nm}
            onChange={(e) => setD({ ...d, u_drift_nm: e.target.value })} />
        </div>
        <div className="col field">
          <label>Stage positioning error</label>
          <input type="number" step="0.0001" value={d.u_stage_nm}
            onChange={(e) => setD({ ...d, u_stage_nm: e.target.value })} />
        </div>
        <div className="col field">
          <label>Extra repeatability study</label>
          <input type="number" step="0.0001" value={d.u_repeatability_extra_nm}
            onChange={(e) => setD({ ...d, u_repeatability_extra_nm: e.target.value })} />
        </div>
      </div>
      <button disabled={!allPresent || m.isPending} onClick={() => m.mutate()}>
        Calculate uncertainty (GUM)
      </button>
      {m.isError && <div className="error">{(m.error as any)?.response?.data?.detail}</div>}
    </div>
  );
}

// ---------------------------------------------------------------------------
function SupervisorAssign({
  sessionId, operatorId, onDone,
}: { sessionId: string; operatorId: string; onDone: () => void }) {
  const [supervisorId, setSupervisorId] = useState("");
  const m = useMutation({
    mutationFn: () => assignSupervisor(sessionId, supervisorId),
    onSuccess: onDone,
  });
  // For simplicity we let the user paste a UUID; in production this would
  // be a typeahead populated from /auth/users?role=SUPERVISOR.
  return (
    <div className="card">
      <div className="h2">Step 6 — Supervisor review (independence enforced)</div>
      <div className="muted" style={{ marginBottom: 8 }}>
        ISO 17025 §7.7: the reviewing supervisor must not be the operator.
      </div>
      <input
        placeholder="Supervisor user UUID"
        value={supervisorId}
        onChange={(e) => setSupervisorId(e.target.value)}
      />
      <div style={{ marginTop: 10 }}>
        <button
          disabled={
            !supervisorId || supervisorId === operatorId || m.isPending
          }
          onClick={() => m.mutate()}
        >
          Submit for review
        </button>
      </div>
      {supervisorId === operatorId && supervisorId !== "" && (
        <div className="error">
          Supervisor cannot be the operator (ISO 17025 §7.7).
        </div>
      )}
      {m.isError && <div className="error">{(m.error as any)?.response?.data?.detail}</div>}
    </div>
  );
}

// ---------------------------------------------------------------------------
function CertificateIssuer({
  sessionId, onDone,
}: { sessionId: string; onDone: () => void }) {
  const m = useMutation({
    mutationFn: () => issueCertificate(sessionId),
    onSuccess: onDone,
  });
  return (
    <div className="card">
      <div className="h2">Step 7 — Issue calibration certificate</div>
      <div className="muted" style={{ marginBottom: 8 }}>
        QA Officer only. Generates an ISO 17025-compliant PDF, stores it with
        SHA-256 in the audit trail, and seals the workflow.
      </div>
      <button onClick={() => m.mutate()} disabled={m.isPending}>
        {m.isPending ? "Generating…" : "Issue certificate"}
      </button>
      {m.data && (
        <div style={{ marginTop: 10 }}>
          <div>Certificate № <b>{m.data.certificate_number}</b></div>
          <div className="muted">SHA-256: {m.data.pdf_sha256}</div>
        </div>
      )}
      {m.isError && <div className="error">{(m.error as any)?.response?.data?.detail}</div>}
    </div>
  );
}

// ---------------------------------------------------------------------------
function BudgetTable({ budgets }: { budgets: any[] }) {
  return (
    <div className="card">
      <div className="h2">Uncertainty budget (per axis)</div>
      <table>
        <thead>
          <tr>
            <th>Axis</th><th>n</th><th>Mean (nm)</th><th>s (nm)</th>
            <th>Type A u</th><th>u_c (nm)</th><th>v_eff</th><th>k</th>
            <th>U (nm)</th><th>Rel U</th><th>E_n</th><th>Result</th>
          </tr>
        </thead>
        <tbody>
          {budgets.map((b) => (
            <tr key={b.id}>
              <td>{b.axis}</td>
              <td>{b.n_readings}</td>
              <td>{(+b.mean_nm).toFixed(4)}</td>
              <td>{(+b.sample_stddev_nm).toFixed(4)}</td>
              <td>{(+b.type_a_u_nm).toFixed(4)}</td>
              <td>{(+b.combined_u_nm).toFixed(4)}</td>
              <td>{(+b.effective_dof).toFixed(2)}</td>
              <td>{(+b.coverage_factor_k).toFixed(3)}</td>
              <td><b>{(+b.expanded_u_nm).toFixed(4)}</b></td>
              <td>{((+b.relative_expanded_u) * 100).toFixed(4)} %</td>
              <td>{b.en_ratio ? (+b.en_ratio).toFixed(3) : "—"}</td>
              <td>
                {b.pass_fail
                  ? <span className="badge ok">PASS</span>
                  : <span className="badge bad">FAIL</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ---------------------------------------------------------------------------
function NCRBlock({ sessionId, onDone }: { sessionId: string; onDone: () => void }) {
  const [open, setOpen] = useState(false);
  const [desc, setDesc] = useState("");
  const m = useMutation({
    mutationFn: () => raiseNCR(sessionId, desc),
    onSuccess: () => { setOpen(false); setDesc(""); onDone(); },
  });
  return (
    <div className="card" style={{ borderColor: "var(--c-bad)" }}>
      <div className="h2" style={{ color: "var(--c-bad)" }}>Non-conformance</div>
      {!open ? (
        <button className="danger" onClick={() => setOpen(true)}>
          Raise NCR (ISO 17025 §7.10)
        </button>
      ) : (
        <>
          <textarea
            rows={3} value={desc} onChange={(e) => setDesc(e.target.value)}
            placeholder="Describe the non-conformance (≥ 10 chars)"
          />
          <div style={{ marginTop: 8, display: "flex", gap: 8 }}>
            <button
              className="danger"
              disabled={desc.length < 10 || m.isPending}
              onClick={() => m.mutate()}
            >Submit NCR</button>
            <button className="secondary" onClick={() => setOpen(false)}>Cancel</button>
          </div>
        </>
      )}
    </div>
  );
}
