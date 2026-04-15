import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { createCRM, listCRM } from "../api/endpoints";
import { useAuth } from "../hooks/useAuth";
import { crmSchema, type CRMInput } from "../schemas/forms";

function expiryBadge(date: string) {
  const days = Math.floor((new Date(date).getTime() - Date.now()) / 86400000);
  if (days <= 0) return <span className="badge bad">Expired</span>;
  if (days <= 60) return <span className="badge warn">{days} d</span>;
  return <span className="badge ok">Valid</span>;
}

export default function CRMPage() {
  const { user } = useAuth();
  const qc = useQueryClient();
  const list = useQuery({ queryKey: ["crm", "all"], queryFn: () => listCRM(false) });

  const form = useForm<CRMInput>({
    resolver: zodResolver(crmSchema),
    defaultValues: { distribution: "NORMAL", coverage_factor_k: 2 },
  });
  const create = useMutation({
    mutationFn: createCRM,
    onSuccess: () => {
      form.reset({ distribution: "NORMAL", coverage_factor_k: 2 } as any);
      qc.invalidateQueries({ queryKey: ["crm"] });
    },
  });

  return (
    <>
      <div className="h1">Certified Reference Materials (ISO 16700 §6)</div>

      {user?.role === "QA_OFFICER" && (
        <form className="card" onSubmit={form.handleSubmit((v) => create.mutate(v))}>
          <div className="h2">Register a new CRM</div>
          <div className="row">
            <div className="col field">
              <label>Designation</label>
              <input {...form.register("designation")} placeholder="NIST RM 8820" />
              {form.formState.errors.designation && (
                <div className="error">{form.formState.errors.designation.message}</div>
              )}
            </div>
            <div className="col field">
              <label>Issuing body</label>
              <input {...form.register("issuing_body")} placeholder="NIST" />
            </div>
            <div className="col field">
              <label>Certificate number</label>
              <input {...form.register("certificate_number")} />
            </div>
          </div>
          <div className="field">
            <label>SI traceability chain</label>
            <textarea
              rows={2}
              {...form.register("si_traceability_chain")}
              placeholder="NIST RM 8820 → SI metre via 633 nm laser interferometer"
            />
            {form.formState.errors.si_traceability_chain && (
              <div className="error">
                {form.formState.errors.si_traceability_chain.message}
              </div>
            )}
          </div>
          <div className="row">
            <div className="col field">
              <label>Nominal pitch [nm]</label>
              <input type="number" step="0.000001"
                {...form.register("nominal_pitch_nm")} />
            </div>
            <div className="col field">
              <label>u(CRM) k=1 [nm]</label>
              <input type="number" step="0.000001"
                {...form.register("standard_uncertainty_nm")} />
            </div>
            <div className="col field">
              <label>k (cert.)</label>
              <input type="number" step="0.001"
                {...form.register("coverage_factor_k")} />
            </div>
            <div className="col field">
              <label>Distribution</label>
              <select {...form.register("distribution")}>
                <option value="NORMAL">Normal</option>
                <option value="RECTANGULAR">Rectangular</option>
                <option value="TRIANGULAR">Triangular</option>
                <option value="U_SHAPED">U-shaped</option>
              </select>
            </div>
          </div>
          <div className="row">
            <div className="col field">
              <label>Issued date</label>
              <input type="date" {...form.register("issued_date")} />
            </div>
            <div className="col field">
              <label>Expiry date</label>
              <input type="date" {...form.register("expiry_date")} />
              {form.formState.errors.expiry_date && (
                <div className="error">{form.formState.errors.expiry_date.message}</div>
              )}
            </div>
          </div>
          <button disabled={create.isPending}>Register CRM</button>
        </form>
      )}

      <div className="card">
        <div className="h2">Registered CRMs</div>
        <table>
          <thead>
            <tr>
              <th>Designation</th><th>Issuer</th><th>Cert. №</th>
              <th>Pitch (nm)</th><th>u (nm)</th><th>k</th>
              <th>Expires</th><th></th>
            </tr>
          </thead>
          <tbody>
            {(list.data ?? []).map((c) => (
              <tr key={c.id}>
                <td>{c.designation}</td>
                <td>{c.issuing_body}</td>
                <td>{c.certificate_number}</td>
                <td>{c.nominal_pitch_nm}</td>
                <td>{c.standard_uncertainty_nm}</td>
                <td>{c.coverage_factor_k}</td>
                <td>{c.expiry_date}</td>
                <td>{expiryBadge(c.expiry_date)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
