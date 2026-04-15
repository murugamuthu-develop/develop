import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";

export default function Layout() {
  const { user, signOut } = useAuth();
  const nav = useNavigate();
  const out = () => {
    signOut();
    nav("/login");
  };
  return (
    <div className="layout">
      <aside className="sidebar">
        <div style={{ fontWeight: 700, fontSize: 16, marginBottom: 18 }}>
          FESEM Cal.
          <div className="muted" style={{ color: "#cbd6ea", fontSize: 11 }}>
            ISO 16700 / 17025
          </div>
        </div>
        <NavLink end to="/" className={({ isActive }) => (isActive ? "active" : "")}>
          Dashboard
        </NavLink>
        <NavLink to="/sessions" className={({ isActive }) => (isActive ? "active" : "")}>
          Calibrations
        </NavLink>
        <NavLink to="/instruments" className={({ isActive }) => (isActive ? "active" : "")}>
          Instruments
        </NavLink>
        <NavLink to="/crm" className={({ isActive }) => (isActive ? "active" : "")}>
          Reference Materials
        </NavLink>
        {(user?.role === "QA_OFFICER" || user?.role === "SUPERVISOR") && (
          <NavLink to="/audit" className={({ isActive }) => (isActive ? "active" : "")}>
            Audit Trail
          </NavLink>
        )}
        {user?.role === "QA_OFFICER" && (
          <NavLink to="/users" className={({ isActive }) => (isActive ? "active" : "")}>
            Users
          </NavLink>
        )}
        <div style={{ marginTop: 28, borderTop: "1px solid #ffffff22", paddingTop: 12 }}>
          <div style={{ fontSize: 12 }}>{user?.full_name}</div>
          <div className="muted" style={{ color: "#cbd6ea", fontSize: 11 }}>
            {user?.role}
          </div>
          <button className="secondary" style={{ marginTop: 10, width: "100%" }} onClick={out}>
            Sign out
          </button>
        </div>
      </aside>
      <main className="main">
        <Outlet />
      </main>
    </div>
  );
}
