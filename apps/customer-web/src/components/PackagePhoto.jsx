import { useState } from "react";

import { API_BASE_URL } from "../api";

export default function PackagePhoto({ photoUrl }) {
  const [failedUrl, setFailedUrl] = useState(null);
  if (!photoUrl) return <p className="text-sm text-slate-600">No photo was uploaded for this package.</p>;

  const source = /^https?:\/\//i.test(photoUrl) ? photoUrl : `${API_BASE_URL}${photoUrl}`;
  if (failedUrl === source) {
    return (
      <div className="space-y-2 text-sm">
        <p role="alert" className="text-slate-600">The package photo could not be loaded.</p>
        <button type="button" onClick={() => setFailedUrl(null)} className="plush-nav-link">Retry photo</button>
      </div>
    );
  }

  return (
    <img
      src={source}
      alt="Uploaded package"
      referrerPolicy="no-referrer"
      onError={() => setFailedUrl(source)}
      className="max-h-80 w-full max-w-md rounded-2xl border border-slate-200 object-contain"
    />
  );
}
