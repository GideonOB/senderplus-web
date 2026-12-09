import test from "node:test";
import assert from "node:assert/strict";
import { businessSide, changeBookingField, convertLegacyDraft, generalPayload, readBookingDraft, removeBookingDraft, storeBookingDraft } from "../src/booking.js";
import { accountPhone, ghanaPhone } from "../src/phones.js";

function fakeStorage() {
  return Object.create({
    getItem(key) { return this[key] ?? null; },
    setItem(key, value) { this[key] = value; },
    removeItem(key) { delete this[key]; },
  });
}

test("booking drafts are account scoped, removable and expire after seven days", () => {
  const storage = fakeStorage();
  const draft = { data: { sender_name: "Ama" }, pending: { key: "original" }, hadPhoto: true };
  storeBookingDraft(storage, "a", draft, 1000);
  assert.equal(readBookingDraft(storage, "b", 1001), null);
  assert.equal(readBookingDraft(storage, "a", 1001).pending.key, "original");
  assert.equal(readBookingDraft(storage, "a", 1001).hadPhoto, true);
  assert.equal(readBookingDraft(storage, "a", 1000 + 7 * 24 * 60 * 60 * 1000), null);
  assert.equal(Object.keys(storage).length, 0);
  storeBookingDraft(storage, "a", draft);
  removeBookingDraft(storage, "a", draft);
  assert.equal(readBookingDraft(storage, "a"), null);
});

test("international account contacts and Ghana operational numbers do not truncate", () => {
  assert.equal(accountPhone("+44 20-7946-0123"), "+442079460123");
  assert.equal(ghanaPhone("024 123 4567"), "+233241234567");
  assert.equal(ghanaPhone("+233 (24) 123-4567"), "+233241234567");
  assert.equal(ghanaPhone("02412345678"), null);
  assert.equal(ghanaPhone("+442079460123"), null);
  assert.equal(accountPhone("+2330241234567"), null);
});

test("role suggestions follow the chosen side while preserving entered and deliberately cleared contacts", () => {
  const profile = { first_name: "Ama", last_name: "Mensah", phone_number: "0241234567", email: "ama@example.com" };
  let draft = { data: { sender_address: "A shop", recipient_name: "Existing recipient" } };
  const edit = (name, value) => { draft = changeBookingField(draft, name, value, profile); };
  edit("booking_role", "sender");
  assert.equal(draft.data.sender_phone, "+233241234567");
  edit("sender_name", "Shop assistant");
  edit("sender_email", "");
  edit("booking_role", "recipient");
  assert.equal(draft.data.recipient_name, "Existing recipient");
  assert.equal(draft.data.recipient_phone, "+233241234567");
  edit("booking_role", "third_party");
  assert.equal(draft.data.sender_name, "Shop assistant");
  assert.equal(draft.data.sender_address, "A shop");
  assert.equal(draft.data.sender_phone, undefined);
  assert.equal(draft.data.recipient_phone, undefined);
  edit("booking_role", "sender");
  assert.equal(draft.data.sender_email, "");
  assert.equal(changeBookingField({ data: {} }, "booking_role", "sender", { phone_number: "+442079460123" }).data.sender_phone, undefined);
});

test("purpose, party and weight switches submit only the active details and require fresh save consent", () => {
  let draft = { data: { booking_role: "recipient", purpose: "business", business_party: "both", sender_business_name: "Online shop",
    recipient_business_name: "Café", save_sender_business: true, recipient_business_profile: "saved", weight_known: "true", weight: "2.2", value: "0" } };
  const edit = (name, value) => { draft = changeBookingField(draft, name, value, {}); };
  edit("business_party", "recipient");
  let payload = generalPayload(draft.data);
  assert.equal(payload.sender_business_name, undefined);
  assert.equal(payload.save_sender_business, undefined);
  assert.equal(payload.recipient_business_profile, "saved");
  edit("purpose", "personal");
  edit("weight_known", "false");
  payload = generalPayload(draft.data);
  assert.deepEqual(payload, { service: "general", booking_role: "recipient", purpose: "personal", weight_known: "false", value: "0" });
  edit("purpose", "business");
  edit("business_party", "both");
  assert.equal(businessSide(draft.data, "sender"), true);
  assert.equal(generalPayload(draft.data).sender_business_name, "Online shop");
  assert.equal(generalPayload(draft.data).save_sender_business, undefined);
  edit("recipient_business_name", "Other seller");
  assert.equal(generalPayload(draft.data).recipient_business_profile, undefined);
  edit("weight_known", "true");
  assert.equal(generalPayload(draft.data).weight, "2.2");
});

test("old unsubmitted drafts keep locations and transport notes while requiring a fresh purpose", () => {
  const old = { key: "old-key", hadPhoto: true, data: { service: "bus_to_campus", booking_role: "third_party",
    campus: "University", hall: "Mensah Hall", transport_operator: "Bus operator", parcel_reference: "1234",
    expected_arrival: "Friday morning", sender_address: "Station", pickup_instructions: "Window 2", parcel_count: "2" } };
  const converted = convertLegacyDraft(old);
  assert.equal(converted.version, 2);
  assert.equal(converted.key, undefined);
  assert.equal(converted.hadPhoto, true);
  assert.equal(converted.data.purpose, undefined);
  assert.equal(converted.data.service, "general");
  assert.equal(converted.data.pickup_instructions, "Window 2 · Bus operator · Reference 1234 · Expected Friday morning");
  assert.equal(converted.data.delivery_instructions, "University · Mensah Hall");
  assert.equal(converted.data.sender_address, "Station");
  assert.equal(converted.data.campus, undefined);
  assert.equal(old.data.service, "bus_to_campus");
});

test("an old pending receipt takes priority and clearing it preserves a newer general draft", () => {
  const storage = fakeStorage();
  const old = { key: "old", data: { service: "doorstep" }, pending: { key: "old" } };
  const general = { version: 2, key: "new", data: { service: "general", purpose: "personal" } };
  storeBookingDraft(storage, "a", old);
  storeBookingDraft(storage, "a", general);
  assert.equal(readBookingDraft(storage, "a").key, "old");
  removeBookingDraft(storage, "a", old);
  assert.equal(readBookingDraft(storage, "a").key, "new");
  removeBookingDraft(storage, "a", { ...general, key: "stale-tab" });
  assert.equal(readBookingDraft(storage, "a").key, "new");
});
