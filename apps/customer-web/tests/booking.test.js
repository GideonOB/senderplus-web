import test from "node:test";
import assert from "node:assert/strict";
import { readBookingDraft, storeBookingDraft } from "../src/booking.js";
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
  storeBookingDraft(storage, "a", null);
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
