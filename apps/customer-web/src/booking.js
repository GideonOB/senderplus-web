import { ghanaPhone } from "./phones.js";

export const SERVICES = {
  general: "General delivery",
  bus_to_campus: "Bus station to campus",
  doorstep: "Doorstep delivery",
};

export const ROLES = {
  sender: "I’m the sender",
  recipient: "I’m the recipient",
  third_party: "I’m arranging for someone else",
};

export const PURPOSES = { personal: "Personal delivery", business: "Business delivery" };
export const BUSINESS_PARTIES = { sender: "The sender", recipient: "The recipient", both: "Both" };

export const CONTENTS = {
  documents: "Documents or books",
  clothing: "Clothes or shoes",
  food: "Foodstuffs",
  electronics: "Electronics or household items",
  luggage: "Bags or luggage",
  other: "Other",
};

export const SIZES = {
  envelope: "Envelope or document folder",
  small: "Small box (shoebox)",
  medium: "Medium parcel (backpack)",
  large: "Large parcel (suitcase)",
  bulky: "Bulky (larger than a suitcase)",
  unsure: "Not sure",
};

export function businessSide(data, side) {
  return data.purpose === "business" && [side, "both"].includes(data.business_party);
}

const GENERAL_FIELDS = [
  "booking_role", "purpose", "sender_name", "sender_phone", "sender_email", "sender_address",
  "recipient_name", "recipient_phone", "recipient_email", "recipient_address",
  "pickup_area", "pickup_region", "pickup_gps", "pickup_instructions",
  "delivery_area", "delivery_region", "delivery_gps", "delivery_instructions",
  "package_name", "package_type", "description", "weight_known", "packed_size", "parcel_count", "value", "dimensions", "handling",
];

export function generalPayload(data) {
  const fields = [...GENERAL_FIELDS];
  if (data.weight_known === "true") fields.push("weight");
  if (data.purpose === "business") fields.push("business_party");
  for (const side of ["sender", "recipient"]) {
    if (businessSide(data, side)) {
      fields.push(`${side}_business_name`, `${side}_business_profile`, `save_${side}_business`);
    }
  }
  const values = { service: "general" };
  for (const name of fields) {
    if (data[name] != null && data[name] !== "" && data[name] !== false) values[name] = data[name];
  }
  return values;
}

export function changeBookingField(draft, name, value, profile) {
  const data = { ...draft.data, [name]: value };
  const contactSources = { ...draft.contactSources };
  if (/^(sender|recipient)_(name|email|phone)$/.test(name)) contactSources[name] = "entered";
  if (name === "booking_role") {
    for (const [field, source] of Object.entries(contactSources)) {
      if (source === "profile") {
        delete data[field];
        delete contactSources[field];
      }
    }
    if (value === "sender" || value === "recipient") {
      const suggestions = {
        name: [profile.first_name, profile.last_name].filter(Boolean).join(" "),
        email: profile.email, phone: ghanaPhone(profile.phone_number || ""),
      };
      for (const [key, suggestion] of Object.entries(suggestions)) {
        const field = `${value}_${key}`;
        if (suggestion && !data[field] && !contactSources[field]) {
          data[field] = suggestion;
          contactSources[field] = "profile";
        }
      }
    }
  }
  for (const side of ["sender", "recipient"]) {
    if (!businessSide(data, side) || name === `${side}_business_name`) delete data[`save_${side}_business`];
    if (name === `${side}_business_name`) delete data[`${side}_business_profile`];
  }
  return { ...draft, data, contactSources };
}

export function convertLegacyDraft(draft) {
  const data = { ...draft.data };
  const notes = (...parts) => parts.filter(Boolean).join(" · ");
  data.pickup_instructions = notes(data.pickup_instructions, data.transport_operator,
    data.parcel_reference && `Reference ${data.parcel_reference}`, data.expected_arrival && `Expected ${data.expected_arrival}`);
  data.delivery_instructions = notes(data.delivery_instructions, data.campus, data.hall);
  // A new, unsubmitted draft needs a fresh choice of purpose and a new request key.
  return { version: 2, data: generalPayload(data), hadPhoto: draft.hadPhoto, pending: null };
}

const LEGACY_PREFIX = "senderplus:booking:v1:";
const GENERAL_PREFIX = "senderplus:booking:v2:";
const DRAFT_LIFETIME = 7 * 24 * 60 * 60 * 1000;

export function readBookingDraft(storage, account, now = Date.now()) {
  for (const key of Object.keys(storage)) {
    if (!key.startsWith(LEGACY_PREFIX) && !key.startsWith(GENERAL_PREFIX)) continue;
    try {
      const draft = JSON.parse(storage.getItem(key));
      if (!draft?.expires || draft.expires <= now || !draft.data) storage.removeItem(key);
    } catch {
      storage.removeItem(key);
    }
  }
  const legacy = JSON.parse(storage.getItem(LEGACY_PREFIX + account));
  const general = JSON.parse(storage.getItem(GENERAL_PREFIX + account));
  return legacy?.pending ? legacy : general || legacy;
}

export function storeBookingDraft(storage, account, draft, now = Date.now()) {
  const key = (draft.version === 2 ? GENERAL_PREFIX : LEGACY_PREFIX) + account;
  storage.setItem(key, JSON.stringify({ ...draft, expires: now + DRAFT_LIFETIME }));
}

export function removeBookingDraft(storage, account, draft) {
  const key = (draft.version === 2 ? GENERAL_PREFIX : LEGACY_PREFIX) + account;
  const current = JSON.parse(storage.getItem(key));
  if (current && current.key === draft.key) storage.removeItem(key);
}

export async function bookingPhotoIdentity(file) {
  if (!file) return null;
  const bytes = new Uint8Array(await crypto.subtle.digest("SHA-256", await file.arrayBuffer()));
  return { name: file.name, hash: Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("") };
}

export const REGIONS = ["Ahafo", "Ashanti", "Bono", "Bono East", "Central", "Eastern", "Greater Accra", "North East",
  "Northern", "Oti", "Savannah", "Upper East", "Upper West", "Volta", "Western", "Western North"];
