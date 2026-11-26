import { z } from "zod";

export const deliveryStatusSchema = z.enum([
  "BLOCKED",
  "PENDING",
  "PREPARED",
  "SENT",
]);

export const deliveryRecordSchema = z.object({
  delivery_key: z.string().min(1),
  report_date: z.iso.date(),
  run_id: z.number().int().positive(),
  batch_id: z.string().min(1),
  filename: z.string().min(1),
  sha256: z.string().regex(/^[a-f0-9]{64}$/i),
  report_status: z.string(),
  delivery_status: deliveryStatusSchema,
  distribution_enabled: z.literal(false),
  created_at_utc: z.string(),
  updated_at_utc: z.string(),
  prepared_at_utc: z.string().nullable(),
  sent_at_utc: z.string().nullable(),
  notification_status: z.string().nullable(),
  delivery_actions_enabled: z.literal(false),
});

const count = z.number().int().nonnegative();

export const deliveryHistorySchema = z.object({
  total: count,
  summary: z.object({
    blocked: count,
    pending: count,
    prepared: count,
    sent: count,
  }),
  deliveries: z.array(deliveryRecordSchema),
  delivery_actions_enabled: z.literal(false),
  automatic_whatsapp_sending: z.literal(false),
}).refine(
  (data) => {
    if (data.total !== data.deliveries.length) {
      return false;
    }

    const keys = data.deliveries.map(
      (record) => record.delivery_key
    );

    if (new Set(keys).size !== keys.length) {
      return false;
    }

    return (
      data.summary.blocked === data.deliveries.filter(
        (item) => item.delivery_status === "BLOCKED"
      ).length &&
      data.summary.pending === data.deliveries.filter(
        (item) => item.delivery_status === "PENDING"
      ).length &&
      data.summary.prepared === data.deliveries.filter(
        (item) => item.delivery_status === "PREPARED"
      ).length &&
      data.summary.sent === data.deliveries.filter(
        (item) => item.delivery_status === "SENT"
      ).length
    );
  },
  "Delivery history reconciliation failed",
);

export type DeliveryStatus = z.infer<
  typeof deliveryStatusSchema
>;

export type DeliveryRecord = z.infer<
  typeof deliveryRecordSchema
>;

export type DeliveryHistory = z.infer<
  typeof deliveryHistorySchema
>;
