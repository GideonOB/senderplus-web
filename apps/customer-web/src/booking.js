export const SERVICES = {
  bus_to_campus: "Bus station to campus",
  doorstep: "Doorstep delivery",
};

export const ROLES = {
  sender: "Sender",
  recipient: "Recipient",
  third_party: "Booking for someone else",
};

export const CONTENTS = {
  documents: "Documents or books",
  clothing: "Clothes or shoes",
  food: "Foodstuffs",
  electronics: "Electronics or household items",
  luggage: "Bags or luggage",
  other: "Other",
};

export const SIZES = {
  envelope: "Envelope",
  small: "Small box (shoebox)",
  medium: "Medium parcel (backpack)",
  large: "Large parcel (suitcase)",
  bulky: "Bulky or oversized",
  unsure: "Not sure",
};

const DRAFT_PREFIX = "senderplus:booking:v1:";
const DRAFT_LIFETIME = 7 * 24 * 60 * 60 * 1000;

export function readBookingDraft(storage, account, now = Date.now()) {
  for (const key of Object.keys(storage)) {
    if (!key.startsWith(DRAFT_PREFIX)) continue;
    try {
      const draft = JSON.parse(storage.getItem(key));
      if (!draft?.expires || draft.expires <= now) storage.removeItem(key);
    } catch {
      storage.removeItem(key);
    }
  }
  const raw = storage.getItem(DRAFT_PREFIX + account);
  return raw ? JSON.parse(raw) : null;
}

export function storeBookingDraft(storage, account, draft, now = Date.now()) {
  const key = DRAFT_PREFIX + account;
  if (draft) storage.setItem(key, JSON.stringify({ ...draft, expires: now + DRAFT_LIFETIME }));
  else storage.removeItem(key);
}

export async function bookingPhotoIdentity(file) {
  if (!file) return null;
  const bytes = new Uint8Array(await crypto.subtle.digest("SHA-256", await file.arrayBuffer()));
  return { name: file.name, hash: Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("") };
}

export const REGIONS = ["Ahafo", "Ashanti", "Bono", "Bono East", "Central", "Eastern", "Greater Accra", "North East",
  "Northern", "Oti", "Savannah", "Upper East", "Upper West", "Volta", "Western", "Western North"];
