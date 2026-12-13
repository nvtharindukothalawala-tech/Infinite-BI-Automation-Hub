import { z } from "zod";

export const accountIdSchema = z.string().regex(/^[a-f0-9]{8}-[a-f0-9]{4}-4[a-f0-9]{3}-[89ab][a-f0-9]{3}-[a-f0-9]{12}$/).refine(value => !/\s/.test(value));
export const reportGroupIdSchema = z.string().max(100).regex(/^[0-9]+(?:-[0-9]+)?@g\.us$/).refine(value => !/\s/.test(value));
export const reportPrepareInput = z.object({
  report_date: z.iso.date(), batch_id: z.string().min(1).max(160),
  group_id: reportGroupIdSchema, caption: z.string().trim().min(1).max(500),
  approved: z.literal(true), source_confirmed: z.literal(true),
}).strict();
export const reportPrepareResult = z.object({
  id: accountIdSchema, group_id: reportGroupIdSchema, batch_id: z.string().min(1).max(160),
  preparation_status: z.enum(["READY_FOR_REVIEW", "ALREADY_SENT", "REVIEW_REQUIRED"]),
  delivery_enabled: z.literal(false), actual_sent: z.literal(false),
}).strict();

export const reportPrepareUiResult = reportPrepareResult.extend({ delivery_configured: z.boolean().optional() });

export const reportSendResult = z.object({
  id: accountIdSchema, group_id: reportGroupIdSchema, batch_id: z.string().min(1).max(160),
  delivery_status: z.enum(["SENT", "ALREADY_SENT", "REVIEW_REQUIRED"]),
  actual_sent: z.boolean(),
}).strict().refine(value => value.actual_sent === (value.delivery_status === "SENT"));
