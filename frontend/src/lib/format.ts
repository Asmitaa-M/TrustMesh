export const inr = (n: number | null | undefined) => `₹${Number(n ?? 0).toLocaleString("en-IN")}`;
export const short = (s?: string | null, a = 8, b = 6) => (!s ? "—" : s.length <= a + b + 3 ? s : `${s.slice(0, a)}…${s.slice(-b)}`);
export const fmtTime = (iso?: string | null) => (iso ? new Date(iso).toLocaleString(undefined, { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit" }) : "—");
export function countdown(iso: string, now = Date.now()) {
  const s = Math.floor((new Date(iso).getTime() - now) / 1000);
  if (s <= 0) return "expired";
  const d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600), m = Math.floor((s % 3600) / 60);
  return d > 0 ? `${d}d ${h}h` : h > 0 ? `${h}h ${m}m` : `${m}m ${s % 60}s`;
}
export const ACTIONS: { id: string; label: string; sensitive: boolean }[] = [
  { id: "search_hotels", label: "Search hotels", sensitive: false },
  { id: "read_hotel_info", label: "Read hotel information", sensitive: false },
  { id: "compare_prices", label: "Compare prices", sensitive: false },
  { id: "request_booking", label: "Request bookings", sensitive: true },
  { id: "request_payment", label: "Request payment", sensitive: true },
  { id: "access_data", label: "Access specific information", sensitive: true },
];
export const actionLabel = (id: string) => ACTIONS.find((a) => a.id === id)?.label ?? id;
export const SERVICE_CAPS = ["provide_hotel_info", "return_available_rooms", "provide_quotation", "accept_booking"];

const CAP_LABEL: Record<string, string> = { provide_hotel_info: "Provide hotel information", return_available_rooms: "Return available rooms", provide_quotation: "Provide price quotations", accept_booking: "Accept authorized booking requests" };
export const capLabel = (c: string) => CAP_LABEL[c] ?? actionLabel(c);
