import { useState } from "react";

import { API_BASE_URL } from "../api";
import { useDeliveryRequest } from "../hooks/useDeliveryRequest";

export default function PackagePhoto({
  photoUrl, state, accessPath, alt = "Uploaded package",
  className = "max-h-80 w-full max-w-md rounded-2xl border border-slate-200 object-contain",
}) {
  const { result, retry } = useDeliveryRequest(state === "available" ? accessPath : null);
  const [failedUrl, setFailedUrl] = useState(null);
  const [renewed, setRenewed] = useState(false);

  if (state === "unavailable") return <p className="text-sm text-slate-600">The historical photo is unavailable.</p>;
  if (state === "available" && !result) return <p role="status">Loading private photo…</p>;
  // Older API responses may still carry a URL during a coordinated rollout.
  const url = state === "available" ? result?.data?.url : photoUrl;
  const source = url && (/^https?:\/\//i.test(url) ? url : `${API_BASE_URL}${url}`);

  if ((!source && state === "available") || (source && failedUrl === source)) {
    return <div className="space-y-2 text-sm">
      <p role="alert" className="text-slate-600">{[401, 403, 404].includes(result?.status)
        ? "This photo is unavailable to your account." : "The package photo could not be loaded."}</p>
      <button type="button" onClick={() => { setFailedUrl(null); setRenewed(false); retry(); }} className="plush-nav-link">Retry photo</button>
    </div>;
  }
  if (!source) return <p className="text-sm text-slate-600">No photo was uploaded for this package.</p>;

  function failed() {
    if (state === "available" && !renewed) {
      setRenewed(true);
      retry();
      return;
    }
    setFailedUrl(source);
  }

  return <img src={source} alt={alt} referrerPolicy="no-referrer" onError={failed} className={className} />;
}
