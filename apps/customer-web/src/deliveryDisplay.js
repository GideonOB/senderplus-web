export const DELIVERY_STATUSES = {
  waiting_bus: "Waiting for package to reach bus station",
  en_route_campus: "En route to campus",
  at_campus_hub: "At campus hub",
  delivered: "Delivered to recipient",
  awaiting_pickup: "Awaiting pickup",
  out_for_delivery: "Out for doorstep delivery",
  doorstep_delivered: "Delivered to recipient (doorstep)",
  booking_received: "Booking received",
  general_awaiting_pickup: "Awaiting pickup",
  in_transit: "Collected and in transit",
  general_out_for_delivery: "Out for delivery",
  general_delivered: "Delivered",
};

export const GENERAL_STEPS = ["booking_received", "general_awaiting_pickup", "in_transit", "general_out_for_delivery", "general_delivered"]
  .map(status => [status, DELIVERY_STATUSES[status]]);

export function publicTrackingPath(code) {
  return "/track?" + new URLSearchParams({ code });
}

export function formatGhs(value) {
  return new Intl.NumberFormat("en-GH", { style: "currency", currency: "GHS" }).format(Number(value));
}
