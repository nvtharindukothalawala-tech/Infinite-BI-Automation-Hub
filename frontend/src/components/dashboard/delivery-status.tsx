import type {
  DeliveryStatus,
} from "@/lib/schemas/deliveries";

const styles: Record<DeliveryStatus, string> = {
  BLOCKED:
    "border-red-200 bg-red-50 text-red-700",

  PENDING:
    "border-amber-200 bg-amber-50 text-amber-700",

  PREPARED:
    "border-blue-200 bg-blue-50 text-blue-700",

  SENT:
    "border-emerald-200 bg-emerald-50 text-emerald-700",
};

export function DeliveryStatusIndicator({
  status,
}: {
  status: DeliveryStatus;
}) {
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2.5 py-1 text-[10px] font-semibold ${styles[status]}`}
    >
      {status}
    </span>
  );
}
