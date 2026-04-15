import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { listSessions, listCRM, listInstruments } from "../api/endpoints";
import { useAuth } from "../hooks/useAuth";

export default function DashboardPage() {
  const { user } = useAuth();
  const sessions = useQuery({ queryKey: ["sessions"], queryFn: () => listSessions() });
  const crms = useQuery({ queryKey: ["crm"], queryFn: () => listCRM(false) });
  const inst = useQuery({ queryKey: ["instruments"], queryFn: listInstruments });

  const today = new Date();
  const expiring = (crms.data ?? []).filter((c) => {
    const d = new Date(c.expiry_date);
    const days = (d.getTime() - today.getTime()) / (1000 * 3600 * 24);
    return days > 0 && days <= 60;
  });
  const expired = (crms.data ?? []).filter((c) => new Date(c.expiry_date) <= today);

  const open = (sessions.data ?? []).filter(
    (s) => !["CERTIFICATE_ISSUED", "CANCELLED"].includes(s.state),
  );
  const ncr = (sessions.data ?? []).filter((s) => s.state === "NCR_RAISED");

  return (
    <>
      <div className="h1">Dashboard</div>
      <div className="muted" style={{ marginBottom: 16 }}>
        Welcome, {user?.full_name}. Role: <b>{user?.role}</b>
      </div>

      <div className="row">
        <div className="card col">
          <div className="h2">Open calibrations</div>
          <div style={{ fontSize: 32, fontWeight: 700 }}>{open.length}</div>
          <Link to="/sessions">View all →</Link>
        </div>
        <div className="card col">
          <div className="h2">NCRs requiring action</div>
          <div style={{ fontSize: 32, fontWeight: 700, color: "var(--c-bad)" }}>
            {ncr.length}
          </div>
        </div>
        <div className="card col">
          <div className="h2">Instruments registered</div>
          <div style={{ fontSize: 32, fontWeight: 700 }}>{inst.data?.length ?? 0}</div>
          <Link to="/instruments">Manage →</Link>
        </div>
        <div className="card col">
          <div className="h2">CRMs</div>
          <div style={{ fontSize: 32, fontWeight: 700 }}>{crms.data?.length ?? 0}</div>
          <div className="muted">
            {expired.length > 0 && (
              <span className="badge bad">{expired.length} EXPIRED</span>
            )}{" "}
            {expiring.length > 0 && (
              <span className="badge warn">{expiring.length} ≤ 60 d</span>
            )}
          </div>
          <Link to="/crm">Manage →</Link>
        </div>
      </div>

      {ncr.length > 0 && (
        <div className="card" style={{ borderColor: "var(--c-bad)" }}>
          <div className="h2" style={{ color: "var(--c-bad)" }}>
            Non-conformances open (ISO 17025 §7.10)
          </div>
          <ul>
            {ncr.map((s) => (
              <li key={s.id}>
                <Link to={`/sessions/${s.id}`}>{s.session_code}</Link>
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  );
}
