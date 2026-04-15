import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { Link } from "react-router-dom";
import {
  createSession,
  listInstruments,
  listSessions,
} from "../api/endpoints";
import { sessionSchema, type SessionInput } from "../schemas/forms";

export default function SessionsPage() {
  const qc = useQueryClient();
  const sessions = useQuery({ queryKey: ["sessions"], queryFn: () => listSessions() });
  const instruments = useQuery({ queryKey: ["instruments"], queryFn: listInstruments });

  const form = useForm<SessionInput>({ resolver: zodResolver(sessionSchema) });
  const create = useMutation({
    mutationFn: createSession,
    onSuccess: () => {
      form.reset();
      qc.invalidateQueries({ queryKey: ["sessions"] });
    },
  });

  return (
    <>
      <div className="h1">Calibration sessions</div>

      <form className="card" onSubmit={form.handleSubmit((v) => create.mutate(v))}>
        <div className="h2">Start a new calibration (Step 1 — Check-in)</div>
        <div className="row">
          <div className="col field">
            <label>Session code</label>
            <input {...form.register("session_code")} placeholder="CAL-2026-001" />
            {form.formState.errors.session_code && (
              <div className="error">{form.formState.errors.session_code.message}</div>
            )}
          </div>
          <div className="col field">
            <label>Instrument</label>
            <select {...form.register("instrument_id")}>
              <option value="">— Select —</option>
              {(instruments.data ?? []).map((i) => (
                <option key={i.id} value={i.id}>
                  {i.asset_tag} — {i.make} {i.model}
                </option>
              ))}
            </select>
          </div>
          <div className="col field">
            <label>Magnification (nominal)</label>
            <input type="number" step="0.01" {...form.register("magnification")} />
          </div>
          <div className="col field">
            <label>kV</label>
            <input type="number" step="0.01" {...form.register("accelerating_voltage_kv")} />
          </div>
          <div className="col field">
            <label>WD [mm]</label>
            <input type="number" step="0.01" {...form.register("working_distance_mm")} />
          </div>
          <div className="col field">
            <label>Pixel size [nm]</label>
            <input type="number" step="0.000001" {...form.register("pixel_size_nm")} />
          </div>
        </div>
        <button disabled={create.isPending}>Start calibration</button>
      </form>

      <div className="card">
        <div className="h2">Sessions</div>
        <table>
          <thead>
            <tr>
              <th>Code</th><th>State</th><th>Started</th><th>Completed</th><th></th>
            </tr>
          </thead>
          <tbody>
            {(sessions.data ?? []).map((s) => (
              <tr key={s.id}>
                <td>{s.session_code}</td>
                <td><span className="badge info">{s.state}</span></td>
                <td>{new Date(s.started_at).toLocaleString()}</td>
                <td>{s.completed_at ? new Date(s.completed_at).toLocaleString() : "—"}</td>
                <td><Link to={`/sessions/${s.id}`}>open →</Link></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
