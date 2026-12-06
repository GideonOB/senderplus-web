import { Link, NavLink } from "react-router-dom";
import { useAuth } from "../authContext";
import SettingsMenu from "./SettingsMenu";

export default function CustomerLayout({ children }) {
  const { isAuthenticated } = useAuth();
  const links = isAuthenticated
    ? [["/home", "Home"], ["/deliveries", "My deliveries"], ["/addresses", "My addresses"], ["/track", "Track"], ["/support", "Support"], ["/profile", "Profile"]]
    : [["/track", "Track"], ["/support", "Help"], ["/login", "Log in"]];
  return (
    <div className="plush-shell min-h-screen pb-10">
      <header className="plush-nav customer-nav mx-auto mt-4 flex max-w-6xl flex-wrap items-center gap-3 px-4 py-2">
        <Link to={isAuthenticated ? "/home" : "/"}>
          <img src="/senderplus-logo.png" alt="Sender+ home" className="h-8 w-auto" />
        </Link>
        <nav className="flex flex-wrap items-center gap-1 text-sm" aria-label="Main navigation">
          {links.map(([path, label]) => <NavLink key={path} to={path} className="plush-nav-link customer-nav-link">{label}</NavLink>)}
          <SettingsMenu showLogout={isAuthenticated} />
        </nav>
      </header>
      <main className="mx-auto mt-4 max-w-6xl px-3 sm:px-5">
        <section className="plush-card min-w-0 space-y-5 p-4 sm:p-7">{children}</section>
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
    {data.previous && <button className="plush-nav-link" onClick={() => change(page - 1)}>Previous</button>}
    <span>Page {page}</span>
    {data.next && <button className="plush-nav-link" onClick={() => change(page + 1)}>Next</button>}
  </nav>;
}
