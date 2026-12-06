export function ghanaPhone(value) {
  const number = value.trim().replace(/[\s()-]/g, "");
  if (/^0[1-9][0-9]{8}$/.test(number)) return "+233" + number.slice(1);
  return /^\+233[1-9][0-9]{8}$/.test(number) ? number : null;
}

export function accountPhone(value) {
  const number = value.trim().replace(/[\s()-]/g, "");
  if (number.startsWith("0") || number.startsWith("+233")) return ghanaPhone(number);
  return /^\+[1-9][0-9]{6,14}$/.test(number) ? number : null;
}
