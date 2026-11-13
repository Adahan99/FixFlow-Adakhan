import * as z from "zod";

export const MAX_PHOTOS = 3;
export const MAX_PHOTO_BYTES = 10 * 1024 * 1024;
export const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"];

/** Mirrors the server limits (REQ-01); the server stays the authority and re-validates. */
export const requestSchema = z
  .object({
    title: z.string().trim().min(5, "Title must be at least 5 characters").max(120, "Title must be at most 120 characters"),
    description: z
      .string()
      .trim()
      .min(20, "Description must be at least 20 characters")
      .max(3000, "Description must be at most 3000 characters"),
    category_id: z.string().min(1, "Choose a category"),
    property_id: z.string().min(1, "Choose a property"),
    asset_id: z.string().optional(),
    priority: z.enum(["LOW", "NORMAL", "HIGH"]),
    window_start: z.string().optional(),
    window_end: z.string().optional(),
  })
  .refine((v) => !v.window_start || !v.window_end || v.window_end > v.window_start, {
    path: ["window_end"],
    message: "The window must end after it starts",
  });

export type RequestFormValues = z.infer<typeof requestSchema>;

/** Client-side photo check (type and size); returns an error message or null. */
export function photoProblem(file: { type: string; size: number; name: string }): string | null {
  if (!PHOTO_TYPES.includes(file.type)) return `${file.name}: only JPEG, PNG or WebP images are allowed`;
  if (file.size > MAX_PHOTO_BYTES) return `${file.name}: larger than 10 MB`;
  return null;
}
