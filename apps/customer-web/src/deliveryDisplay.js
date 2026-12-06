export const DELIVERY_STATUSES = {
  waiting_bus: "Waiting for package to reach bus station",
  en_route_campus: "En route to campus",
  at_campus_hub: "At campus hub",
  delivered: "Delivered to recipient",
  awaiting_pickup: "Awaiting pickup",
  out_for_delivery: "Out for doorstep delivery",
  doorstep_delivered: "Delivered to recipient (doorstep)",
};

export function publicTrackingPath(code) {
  return "/track?" + new URLSearchParams({ code });
}

export function formatGhs(value) {
  return new Intl.NumberFormat("en-GH", { style: "currency", currency: "GHS" }).format(Number(value));
}
