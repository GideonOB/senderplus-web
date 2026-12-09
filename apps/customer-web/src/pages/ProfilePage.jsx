import React, { useEffect, useMemo, useRef, useState } from "react";
import { Link, useLocation } from "react-router-dom";
import { useAuth } from "../authContext";
import { apiFetch } from "../api";
import { accountPhone } from "../phones";
import femaleAvatar from "../assets/avatar2.png";
import maleAvatar from "../assets/avatar1.png";
import CustomerLayout from "../components/CustomerLayout";
import BusinessProfiles from "../components/BusinessProfiles";
import PackagePhoto from "../components/PackagePhoto";
import { useDeliveryRequest } from "../hooks/useDeliveryRequest";
import { photoPolicy } from "../photoPolicy";

const GHANA_REGIONS = [
  "Ahafo",
  "Ashanti",
  "Bono",
  "Bono East",
  "Central",
  "Eastern",
  "Greater Accra",
  "North East",
  "Northern",
  "Oti",
  "Savannah",
  "Upper East",
  "Upper West",
  "Volta",
  "Western",
  "Western North",
];

const ProfilePage = () => {
  const location = useLocation();
  const { token, userId, profile, refreshProfile, sendCode, changePassword, provider } = useAuth();
  const [form, setForm] = useState({
    first_name: "",
    last_name: "",
    gender: "",
    phone_number: "",
    street: "",
    city: "",
    region: "",
    ghana_post_gps: "",
  });
  const [pictureFile, setPictureFile] = useState(null);
  const [photoRevision, setPhotoRevision] = useState(0);
  const photoBusy = useRef(false);
  const { result: mediaPolicy } = useDeliveryRequest("/media-policy", { publicRequest: true });
  const photos = photoPolicy(mediaPolicy?.data);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [phoneError, setPhoneError] = useState("");
  const [isEditingProfile, setIsEditingProfile] = useState(false);
  const [isEditingPhoto, setIsEditingPhoto] = useState(false);

  const [passwordForm, setPasswordForm] = useState({
    current_password: "",
    new_password: "",
    code: "",
  });
  const [passwordBusy, setPasswordBusy] = useState(false);
  const [passwordMessage, setPasswordMessage] = useState(location.state?.passwordChanged ? "Password changed successfully." : "");
  const [passwordError, setPasswordError] = useState("");

  const hydrateForm = (data) => {
    setForm({
      first_name: data.first_name || "",
      last_name: data.last_name || "",
      gender: data.gender || "",
      phone_number: data.phone_number || "",
      street: data.street || "",
      city: data.city || "",
      region: data.region || "",
      ghana_post_gps: data.ghana_post_gps || "",
    });
  };

  useEffect(() => {
    const load = async () => {
      try {
        const data = await refreshProfile();
        if (data) hydrateForm(data);
      } catch {
        // keep fallback from cached profile
      }
    };

    load();
  }, [refreshProfile]);

  const displayName = `${form.first_name} ${form.last_name}`.trim() || "Customer";
  const localPicturePreview = useMemo(() => (pictureFile ? URL.createObjectURL(pictureFile) : ""), [pictureFile]);
  const addressText = useMemo(() => {
    const bits = [form.street, form.city, form.region].filter(Boolean);
    return bits.length ? bits.join(", ") : "Address not set";
  }, [form.street, form.city, form.region]);
  const fallbackAvatar = form.gender === "female" ? femaleAvatar : maleAvatar;

  useEffect(
    () => () => {
      if (localPicturePreview) URL.revokeObjectURL(localPicturePreview);
    },
    [localPicturePreview]
  );

  const onChange = (e) => {
    const { name, value } = e.target;
    setForm((prev) => ({ ...prev, [name]: value }));
    if (name === "phone_number") setPhoneError("");
  };

  const onSubmitProfile = async (e) => {
    e.preventDefault();
    setPhoneError("");
    const changedPhone = form.phone_number !== (profile?.phone_number || "");
    const phone = accountPhone(form.phone_number);
    if (changedPhone && !phone) {
      setPhoneError("Include a country code, or use a Ghana number beginning with 0.");
      e.currentTarget.elements.phone_number.focus();
      return;
    }
    setSaving(true);
    setError("");
    setMessage("");

    try {
      const payload = new FormData();
      Object.entries(form).forEach(([key, value]) => payload.append(key, value));
      if (changedPhone) payload.set("phone_number", phone);
      const addressFields = ["street", "city", "region"];
      if (addressFields.some((field) => form[field] !== (profile?.[field] || ""))) {
        payload.append("address", addressFields.map((field) => form[field]).filter(Boolean).join(", ").slice(0, 255));
      }

      const res = await apiFetch(
        "/auth/profile",
        {
          method: "PATCH",
          body: payload,
        },
        token
      );

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data?.detail || "Failed to update profile.");
      }

      const updatedProfile = await refreshProfile();
      if (updatedProfile) hydrateForm(updatedProfile);
      setIsEditingProfile(false);
      setMessage("Profile updated successfully.");
    } catch (err) {
      setError(err.message || "Update failed.");
    } finally {
      setSaving(false);
    }
  };

  async function saveProfilePhoto(remove = false) {
    if (photoBusy.current || (!remove && !pictureFile)) return;
    photoBusy.current = true;
    setSaving(true);
    setError("");
    setMessage("");
    try {
      const payload = new FormData();
      if (!remove) payload.append("profile_picture", pictureFile);
      const response = await apiFetch("/auth/profile/photo", {
        method: remove ? "DELETE" : "POST", body: remove ? undefined : payload,
        signal: AbortSignal.timeout(20000),
      }, token, userId);
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.profile_picture?.[0] || data.detail || "Could not update the profile photo.");
      }
      setPictureFile(null);
      setPhotoRevision(value => value + 1);
      setIsEditingPhoto(false);
      await refreshProfile();
      setMessage(remove ? "Profile photo removed." : "Profile photo updated.");
    } catch (failure) {
      setError(failure.name === "TimeoutError" || failure.name === "TypeError"
        ? "Photo request interrupted. Open your profile to check the result or try again."
        : failure.message);
    } finally {
      photoBusy.current = false;
      setSaving(false);
    }
  }

  const onCancelProfileEdit = () => {
    if (profile) hydrateForm(profile);
    setError("");
    setIsEditingProfile(false);
  };

  const onCancelPhotoEdit = () => {
    setPictureFile(null);
    setError("");
    setIsEditingPhoto(false);
  };

  const onPasswordFieldChange = (e) => {
    const { name, value } = e.target;
    setPasswordForm((prev) => ({ ...prev, [name]: value }));
  };

  const onSendPasswordCode = async () => {
    setPasswordBusy(true);
    setPasswordError("");
    setPasswordMessage("");

    try {
      await sendCode({ purpose: "password_change" });
      setPasswordMessage("Password change code sent. Check your email.");
    } catch (err) {
      setPasswordError(err.message || "Failed to send code.");
    } finally {
      setPasswordBusy(false);
    }
  };

  const onPasswordSubmit = async (e) => {
    e.preventDefault();
    setPasswordBusy(true);
    setPasswordError("");
    setPasswordMessage("");

    try {
      await changePassword(passwordForm);
      setPasswordForm({ current_password: "", new_password: "", code: "" });
      setPasswordMessage("Password changed successfully.");
    } catch (err) {
      setPasswordError(err.message || "Password update failed.");
    } finally {
      setPasswordBusy(false);
    }
  };

  return (
    <CustomerLayout>
        <div className="mb-8 flex flex-col gap-5 rounded-2xl border border-white/60 bg-white/45 p-5 md:flex-row md:items-center md:justify-between">
          <div className="flex items-center gap-4">
            <div className="flex flex-col items-center gap-2">
              {localPicturePreview || profile?.profile_photo_state !== "available"
                ? <img src={localPicturePreview || fallbackAvatar} alt={localPicturePreview ? "Selected profile photo preview" : `${displayName} profile`}
                    className="h-20 w-20 rounded-2xl border object-cover" />
                : <PackagePhoto key={photoRevision} state="available" accessPath="/auth/profile/photo" alt={`${displayName} profile photo`}
                    className="h-20 w-20 rounded-2xl border object-cover" />}
              {profile?.profile_photo_state === "unavailable" && !localPicturePreview && <p>The historical photo is unavailable.</p>}
              {!isEditingPhoto ? (
                <button
                  type="button"
                  onClick={() => {
                    setIsEditingPhoto(true);
                    setMessage("");
                    setError("");
                  }}
                  className="text-xs font-semibold text-slate-600 underline underline-offset-4 transition hover:text-slate-900"
                >
                  Edit Profile Photo
                </button>
              ) : (
                <div className="w-full max-w-52 space-y-2">
                  <input
                    id="profile_picture"
                    className="auth-input text-xs file:mr-2 file:rounded-lg file:border-0 file:bg-sky-100 file:px-2 file:py-1 file:text-sky-700"
                    type="file"
                    accept={photos.accept}
                    aria-label="Choose profile photo"
                    aria-describedby="profile-photo-help"
                    disabled={saving}
                    onChange={(event) => {
                      const selected = event.target.files?.[0] || null;
                      const failure = photos.error(selected);
                      setError(failure);
                      setPictureFile(failure ? null : selected);
                    }}
                  />
                  <p id="profile-photo-help" className="text-sm">{photos.description}</p>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => saveProfilePhoto()}
                      disabled={saving || !pictureFile}
                      className="rounded-xl bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white transition hover:bg-slate-800 disabled:opacity-70"
                    >
                      {saving ? "Processing photo…" : "Save photo"}
                    </button>
                    {profile?.profile_photo_state !== "none" && profile?.profile_photo_state && (
                      <button type="button" className="plush-nav-link" onClick={() => saveProfilePhoto(true)} disabled={saving}>Remove saved photo</button>
                    )}
                    <button
                      type="button"
                      onClick={onCancelPhotoEdit}
                      disabled={saving}
                      className="rounded-xl border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold text-slate-700 transition hover:bg-slate-50"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              )}
            </div>
            <div>
              <p className="auth-kicker">Customer profile</p>
              <h1 className="text-2xl font-bold text-slate-900">{displayName}</h1>
              <p className="text-sm text-slate-600">{form.gender === "female" ? "Female" : form.gender === "male" ? "Male" : "Gender not set"}</p>
              <p className="mt-1 text-sm text-slate-500">{addressText}</p>
            </div>
          </div>

        </div>

        {message && <div role="status" className="mb-3 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700">{message}</div>}
        {error && <div role="alert" className="mb-3 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{error}</div>}

        <div className="rounded-2xl border border-slate-200/80 bg-white/70 p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-xl font-semibold text-slate-900">Personal details</h2>
            {!isEditingProfile && (
              <button
                type="button"
                onClick={() => {
                  setIsEditingProfile(true);
                  setMessage("");
                  setError("");
                }}
                className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-sm font-semibold text-slate-700 transition hover:bg-slate-50"
              >
                Edit Profile
              </button>
            )}
          </div>

          {!isEditingProfile ? (
            <dl className="grid grid-cols-1 gap-4 text-sm md:grid-cols-2">
              <div>
                <dt className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-500">First name</dt>
                <dd className="mt-1 text-base text-slate-800">{form.first_name || "Not set"}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-500">Last name</dt>
                <dd className="mt-1 text-base text-slate-800">{form.last_name || "Not set"}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-500">Gender</dt>
                <dd className="mt-1 text-base text-slate-800">{form.gender === "female" ? "Female" : form.gender === "male" ? "Male" : "Gender not set"}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-500">Phone number</dt>
                <dd className="mt-1 text-base text-slate-800">{form.phone_number || "Not set"}</dd>
              </div>
              <div className="md:col-span-2">
                <dt className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-500">Street address</dt>
                <dd className="mt-1 text-base text-slate-800">{form.street || "Not set"}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-500">Town / City</dt>
                <dd className="mt-1 text-base text-slate-800">{form.city || "Not set"}</dd>
              </div>
              <div>
                <dt className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-500">Region</dt>
                <dd className="mt-1 text-base text-slate-800">{form.region || "Not set"}</dd>
              </div>
              <div className="md:col-span-2">
                <dt className="text-xs font-semibold uppercase tracking-[0.08em] text-slate-500">Digital Address / GhanaPostGPS</dt>
                <dd className="mt-1 text-base text-slate-800">{form.ghana_post_gps || "Not set"}</dd>
              </div>
            </dl>
          ) : (
            <form onSubmit={onSubmitProfile} className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-semibold uppercase tracking-[0.08em] text-slate-500" htmlFor="first_name">
                  First name
                </label>
                <input id="first_name" className="auth-input" name="first_name" value={form.first_name} onChange={onChange} required />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold uppercase tracking-[0.08em] text-slate-500" htmlFor="last_name">
                  Last name
                </label>
                <input id="last_name" className="auth-input" name="last_name" value={form.last_name} onChange={onChange} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold uppercase tracking-[0.08em] text-slate-500" htmlFor="gender">
                  Gender
                </label>
                <select id="gender" className="auth-input" name="gender" value={form.gender} onChange={onChange}>
                  <option value="">Prefer not to say</option>
                  <option value="male">Male</option>
                  <option value="female">Female</option>
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold uppercase tracking-[0.08em] text-slate-500" htmlFor="phone_number">
                  Phone number
                </label>
                <input id="phone_number" type="tel" autoComplete="tel" placeholder="+233241234567" className="auth-input" name="phone_number" value={form.phone_number} onChange={onChange} aria-invalid={Boolean(phoneError)} aria-describedby={phoneError ? "profile-phone-error" : undefined} />
                {phoneError && <p id="profile-phone-error" role="alert" className="text-sm text-rose-700">{phoneError}</p>}
              </div>
              <div className="md:col-span-2">
                <label className="mb-1 block text-xs font-semibold uppercase tracking-[0.08em] text-slate-500" htmlFor="street">
                  Street address
                </label>
                <input id="street" className="auth-input" name="street" value={form.street} onChange={onChange} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold uppercase tracking-[0.08em] text-slate-500" htmlFor="city">
                  Town / City
                </label>
                <input id="city" className="auth-input" name="city" value={form.city} onChange={onChange} />
              </div>
              <div>
                <label className="mb-1 block text-xs font-semibold uppercase tracking-[0.08em] text-slate-500" htmlFor="region">
                  Region
                </label>
                <select id="region" className="auth-input" name="region" value={form.region} onChange={onChange}>
                  <option value="">Choose region (optional)</option>
                  {GHANA_REGIONS.map((region) => (
                    <option key={region} value={region}>
                      {region}
                    </option>
                  ))}
                </select>
              </div>
              <div className="md:col-span-2">
                <label className="mb-1 block text-xs font-semibold uppercase tracking-[0.08em] text-slate-500" htmlFor="ghana_post_gps">
                  Digital Address / GhanaPostGPS (optional)
                </label>
                <input id="ghana_post_gps" className="auth-input" name="ghana_post_gps" value={form.ghana_post_gps} onChange={onChange} />
              </div>
              <div className="md:col-span-2 flex gap-2">
                <button type="submit" disabled={saving} className="auth-button">
                  {saving ? "Saving..." : "Save changes"}
                </button>
                <button
                  type="button"
                  onClick={onCancelProfileEdit}
                  disabled={saving}
                  className="rounded-xl border border-slate-200 bg-white px-4 py-2 font-medium text-slate-700 transition hover:bg-slate-50"
                >
                  Cancel
                </button>
              </div>
            </form>
          )}
        </div>

        <BusinessProfiles key={userId || profile?.username || profile?.email} />
        <Link to="/addresses" className="plush-nav-link mt-4 inline-block">My addresses</Link>
        <div className="mt-8 border-t border-slate-200/80 pt-6">
          <h2 className="text-xl font-semibold text-slate-900">Change password</h2>
          <p className="mt-1 text-sm text-slate-600">Request a one-time code before changing your password.</p>

          {passwordMessage && <div className="mb-3 mt-4 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-sm text-emerald-700">{passwordMessage}</div>}
          {passwordError && <div className="mb-3 mt-4 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">{passwordError}</div>}

          <div className="mb-4">
            <button
              type="button"
              onClick={onSendPasswordCode}
              disabled={passwordBusy}
              className="rounded-xl border border-slate-200 bg-white/75 px-4 py-2 font-medium text-slate-700 transition hover:bg-slate-50 disabled:opacity-70"
            >
              Send verification code
            </button>
          </div>

          <form onSubmit={onPasswordSubmit} className="grid grid-cols-1 gap-4">
            <div>
              <label className="mb-1 block text-xs font-semibold uppercase tracking-[0.08em] text-slate-500" htmlFor="current_password">
                Current password
              </label>
              <input
                id="current_password"
                className="auth-input"
                type="password"
                name="current_password"
                value={passwordForm.current_password}
                onChange={onPasswordFieldChange}
                placeholder="Current password"
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold uppercase tracking-[0.08em] text-slate-500" htmlFor="new_password">
                New password
              </label>
              <input
                id="new_password"
                className="auth-input"
                type="password"
                name="new_password"
                value={passwordForm.new_password}
                onChange={onPasswordFieldChange}
                placeholder="New password (min 8 chars)"
                required
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-semibold uppercase tracking-[0.08em] text-slate-500" htmlFor="password_code">
                Verification code
              </label>
              <input
                id="password_code"
                className="auth-input"
                type="text"
                name="code"
                value={passwordForm.code}
                onChange={onPasswordFieldChange}
                placeholder="Verification code from your email"
                maxLength={provider === "supabase" ? 10 : 6}
                required
              />
            </div>
            <button type="submit" disabled={passwordBusy} className="auth-button">
              {passwordBusy ? "Updating..." : "Update password"}
            </button>
          </form>
        </div>
    </CustomerLayout>
  );
};

export default ProfilePage;
