import { useQuery } from "@tanstack/react-query";
import { api } from "../api/client";

export default function AuditPage() {
  const q = useQuery({
    queryKey: ["audit"],
    queryFn: async () => (await api.get("/audit")).data as any[],
  });
  const exportCsv = () => {
    const t = localStorage.getItem("fesem_token");
    fetch(`${(api.defaults as any).baseURL}/audit/export.csv`, {
      headers: { Authorization: `Bearer ${t}` },
    })
      .then((r) => r.blob())
      .then((b) => {
        const url = URL.createObjectURL(b);
        const a = document.createElement("a");
        a.href = url;
        a.download = "audit_log.csv";
        a.click();
      });
  };
  return (
    <>
      <div className="h1">Audit trail (ISO 17025 §8.4 — immutable)</div>
      <div style={{ marginBottom: 12 }}>
        <button onClick={exportCsv}>Export CSV (QA Officer)</button>
      </div>
      <div className="card">
        <table>
          <thead>
            <tr>
              <th>When</th><th>Role</th><th>Action</th>
              <th>Target</th><th>Payload</th>
            </tr>
          </thead>
          <tbody>
            {(q.data ?? []).map((a: any) => (
              <tr key={a.id}>
                <td>{new Date(a.occurred_at).toLocaleString()}</td>
                <td>{a.actor_role}</td>
                <td>{a.action}</td>
                <td>{a.target_table}/{a.target_id?.slice(0, 8)}</td>
                <td>
                  <code style={{ fontSize: 11 }}>
                    {JSON.stringify(a.payload).slice(0, 120)}
                  </code>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
