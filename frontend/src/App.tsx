import { ReactNode, useEffect, useState } from "react";
import { Navigate, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "./auth";
import { Role } from "./api";
import Login from "./pages/Login";
import ChangePassword from "./pages/ChangePassword";
import Dashboard from "./pages/Dashboard";
import Devices from "./pages/Devices";
import Customers from "./pages/Customers";
import Inventory from "./pages/Inventory";
import Tickets from "./pages/Tickets";
import Deploy from "./pages/Deploy";
import Audit from "./pages/Audit";
import Backups from "./pages/Backups";
import Users from "./pages/Users";
import Settings from "./pages/Settings";

const NAV: { to: string; label: string; min: Role }[] = [
  { to: "/", label: "Dashboard", min: "viewer" },
  { to: "/devices", label: "Devices", min: "viewer" },
  { to: "/customers", label: "Customers", min: "viewer" },
  { to: "/inventory", label: "Inventory", min: "viewer" },
  { to: "/tickets", label: "Tickets", min: "viewer" },
  { to: "/deploy", label: "Deploy", min: "operator" },
  { to: "/backups", label: "Config Backups", min: "operator" },
  { to: "/audit", label: "Audit Log", min: "viewer" },
  { to: "/users", label: "Users & Security", min: "admin" },
  { to: "/settings", label: "Settings", min: "viewer" },
];

function Guard({ min, children }: { min: Role; children: ReactNode }) {
  const { can } = useAuth();
  return can(min) ? <>{children}</> : <Navigate to="/" replace />;
}

export default function App() {
  const { user, loading, setupRequired, logout, can } = useAuth();
  const location = useLocation();
  const [menuOpen, setMenuOpen] = useState(false);

  // On phones the sidebar is a drawer: close it after navigating, and on Escape.
  useEffect(() => { setMenuOpen(false); }, [location.pathname]);
  useEffect(() => {
    if (!menuOpen) return;
    const h = (e: KeyboardEvent) => e.key === "Escape" && setMenuOpen(false);
    window.addEventListener("keydown", h);
    document.body.classList.add("no-scroll");
    return () => { window.removeEventListener("keydown", h); document.body.classList.remove("no-scroll"); };
  }, [menuOpen]);

  if (loading) return <div className="splash">Loading…</div>;
  if (setupRequired || !user) return <Login />;
  if (user.must_change_password) return <ChangePassword forced />;

  const current = NAV.find((n) => (n.to === "/" ? location.pathname === "/" : location.pathname.startsWith(n.to)));

  return (
    <div className={`shell${menuOpen ? " menu-open" : ""}`}>
      <header className="topbar">
        <button className="icon menu-btn" onClick={() => setMenuOpen(true)} aria-label="Open menu" aria-expanded={menuOpen}>
          <span /><span /><span />
        </button>
        <span className="topbar-title">{current?.label ?? (location.pathname === "/password" ? "Change password" : "RCPT")}</span>
        <span className="logo sm">R</span>
      </header>
      <div className="scrim" onClick={() => setMenuOpen(false)} aria-hidden="true" />
      <aside aria-label="Main navigation">
        <div className="brand">
          <span className="logo">R</span><div><strong>RCPT</strong><small>Network Orchestrator</small></div>
          <button className="icon close-menu" onClick={() => setMenuOpen(false)} aria-label="Close menu">×</button>
        </div>
        <nav>
          {NAV.filter((n) => can(n.min)).map((n) => (
            <NavLink key={n.to} to={n.to} end={n.to === "/"}>{n.label}</NavLink>
          ))}
        </nav>
        <div className="me">
          <div><strong>{user.username}</strong><small>{user.role}</small></div>
          <NavLink to="/password" className="link">Change password</NavLink>
          <button className="ghost" onClick={logout}>Sign out</button>
        </div>
      </aside>
      <main>
        <Routes>
          <Route path="/" element={<Dashboard />} />
          <Route path="/devices" element={<Devices />} />
          <Route path="/customers" element={<Customers />} />
          <Route path="/inventory" element={<Inventory />} />
          <Route path="/tickets" element={<Tickets />} />
          <Route path="/deploy" element={<Guard min="operator"><Deploy /></Guard>} />
          <Route path="/backups" element={<Guard min="operator"><Backups /></Guard>} />
          <Route path="/audit" element={<Audit />} />
          <Route path="/users" element={<Guard min="admin"><Users /></Guard>} />
          <Route path="/settings" element={<Settings />} />
          <Route path="/password" element={<ChangePassword />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </main>
    </div>
  );
}
