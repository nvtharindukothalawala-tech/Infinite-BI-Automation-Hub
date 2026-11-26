import { z } from "zod";

const count = z.number().int().nonnegative();

export const infrastructureSchema = z.object({
  status: z.string().min(1),
  environment: z.string(),
  timestamp: z.string(),
  timezone: z.string(),

  database: z.object({
    available: z.boolean(),
  }),

  delivery_database: z.object({
    available: z.boolean(),
  }),

  directories: z.object({
    incoming: z.boolean(),
    archive: z.boolean(),
    reports: z.boolean(),
    images: z.boolean(),
    logs: z.boolean(),
  }),

  incoming: z.object({
    file_count: count,
  }),

  reports: z.object({
    image_count: count,
  }),

  safety: z.object({
    distribution_enabled: z.literal(false),
    batch_execution_enabled: z.literal(false),
    automatic_whatsapp_sending: z.literal(false),
  }),
});

export type InfrastructureStatus = z.infer<
  typeof infrastructureSchema
>;
