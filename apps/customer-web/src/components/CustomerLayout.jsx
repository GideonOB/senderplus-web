import { useState } from "react";
import { Link, NavLink, useLocation } from "react-router-dom";
import { useAuth } from "../authContext";
import SettingsMenu from "./SettingsMenu";

export default function CustomerLayout({ children, workspace = false }) {
  const { isAuthenticated } = useAuth();
  const { pathname } = useLocation();
  const [menuPath, setMenuPath] = useState(null);
  const open = pathname === menuPath;
  const links = isAuthenticated
    ? [["/home", "Home"], ["/deliveries", "My deliveries"], ["/addresses", "My addresses"], ["/track", "Track"], ["/support", "Support"], ["/profile", "Profile"]]
    : [["/track", "Track"], ["/support", "Help"], ["/login", "Log in"]];
  return (
    <div className="plush-shell customer-shell min-h-screen pb-10">
      <header className="customer-nav"><div className="nav-inner">
        <Link to={isAuthenticated ? "/home" : "/"}>
          <img src="/senderplus-logo.png" alt="Sender+ home" className="nav-brand" width="782" height="303" />
        </Link>
        <button type="button" className="mobile-menu" aria-controls="customer-menu" aria-expanded={open}
          onClick={() => setMenuPath(open ? null : pathname)}>Menu <span aria-hidden="true">{open ? "−" : "+"}</span></button>
        <nav id="customer-menu" data-open={open} aria-label="Main navigation">
          {links.map(([path, label]) => <NavLink key={path} to={path} className="plush-nav-link customer-nav-link">{label}</NavLink>)}
        </nav>
        <div className="nav-settings"><SettingsMenu showLogout={isAuthenticated} /></div>
      </div></header>
      <main className="customer-main">
        {workspace ? children : <section className="plush-card min-w-0 space-y-5 p-4 sm:p-7">{children}</section>}
      </main>
    </div>
  );
}

export function RequestError({ children, retry }) {
  return (
    <div className="space-y-2">
      <p role="alert" className="customer-error rounded-lg border px-3 py-2">{children}</p>
      {retry && <button type="button" className="plush-nav-link" onClick={retry}>Retry</button>}
    </div>
  );
}

export function Pages({ data, page, change }) {
  if (!data?.next && !data?.previous) return null;
  return <nav aria-label="Pages" className="flex flex-wrap items-center gap-3">
    {data.previous && <button type="button" className="plush-nav-link" onClick={() => change(page - 1)}>Previous</button>}
    <span>Page {page}</span>
    {data.next && <button type="button" className="plush-nav-link" onClick={() => change(page + 1)}>Next</button>}
  </nav>;
}
