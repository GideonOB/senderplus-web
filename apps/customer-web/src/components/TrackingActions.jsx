import { useState } from "react";
import { publicTrackingPath } from "../deliveryDisplay";

export default function TrackingActions({ code, print = false }) {
  const url = new URL(publicTrackingPath(code), window.location.origin).href;
  const [manual, setManual] = useState("");
  const [notice, setNotice] = useState("");

  async function copy(value, message) {
    try {
      await navigator.clipboard.writeText(value);
      setManual("");
      setNotice(message);
    } catch {
      setManual(value);
      setNotice("Select and copy the text below.");
    }
  }

  async function share() {
    try {
      if (navigator.share) return await navigator.share({ title: "Sender+ tracking", url });
    } catch (error) {
      if (error.name === "AbortError") return;
    }
    await copy(url, "Public tracking link copied.");
  }

  return <div className="space-y-2 print:hidden">
    <div className="flex flex-wrap gap-2">
      <button type="button" className="plush-nav-link" onClick={() => copy(code, "Tracking code copied.")}>Copy tracking code</button>
      <button type="button" className="plush-nav-link" onClick={() => copy(url, "Public tracking link copied.")}>Copy public tracking link</button>
      <button type="button" className="plush-nav-link" onClick={share}>Share tracking</button>
      {print && <button type="button" className="plush-nav-link" onClick={() => window.print()}>Print confirmation</button>}
    </div>
    {notice && <p role="status">{notice}</p>}
    {manual && <label className="block">Copy manually<input className="auth-input" value={manual} readOnly onFocus={event => event.target.select()} /></label>}
  </div>;
}
