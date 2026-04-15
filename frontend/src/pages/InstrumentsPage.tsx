import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { createInstrument, listInstruments } from "../api/endpoints";
import { useAuth } from "../hooks/useAuth";
import { instrumentSchema, type InstrumentInput } from "../schemas/forms";

export default function InstrumentsPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["instruments"], queryFn: listInstruments });

  const form = useForm<InstrumentInput>({ resolver: zodResolver(instrumentSchema) });
  const create = useMutation({
    mutationFn: createInstrument,
    onSuccess: () => {
      form.reset();
      qc.invalidateQueries({ queryKey: ["instruments"] });
    },
  });

  const canRegister = user?.role === "QA_OFFICER" || user?.role === "SUPERVISOR";

  return (
    <>
      <div className="h1">Instruments (ISO 16700 §4)</div>

      {canRegister && (
        <form className="card" onSubmit={form.handleSubmit((v) => create.mutate(v))}>
          <div className="h2">Register an instrument</div>
          <div className="row">
            <div className="col field">
              <label>Asset tag</label>
              <input {...form.register("asset_tag")} />
            </div>
            <div className="col field">
              <label>Make</label>
              <input {...form.register("make")} />
            </div>
            <div className="col field">
              <label>Model</label>
              <input {...form.register("model")} />
            </div>
            <div className="col field">
              <label>Serial number</label>
              <input {...form.register("serial_number")} />
            </div>
          </div>
          <div className="row">
            <div className="col field">
              <label>Location</label>
              <input {...form.register("location")} />
            </div>
            <div className="col field">
              <label>Detector</label>
              <input {...form.register("detector_type")} />
            </div>
            <div className="col field">
              <label>Accel. voltage [kV]</label>
              <input type="number" step="0.01" {...form.register("accelerating_voltage_kv")} />
            </div>
          </div>
          <button disabled={create.isPending}>Register</button>
          {create.isError && <div className="error">{(create.error as any)?.message}</div>}
        </form>
      )}

      <div className="card">
        <div className="h2">Registered instruments</div>
        <table>
          <thead>
            <tr>
              <th>Asset</th><th>Make / Model</th><th>Serial</th>
              <th>Detector</th><th>Location</th><th>Last maintenance</th>
            </tr>
          </thead>
          <tbody>
            {(list.data ?? []).map((i) => (
              <tr key={i.id}>
                <td>{i.asset_tag}</td>
                <td>{i.make} {i.model}</td>
                <td>{i.serial_number}</td>
                <td>{i.detector_type ?? "—"}</td>
                <td>{i.location}</td>
                <td>{i.last_maintenance ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
