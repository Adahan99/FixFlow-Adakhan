"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ImagePlus, X } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { toast } from "sonner";
import { FormField } from "@/components/app/form-field";
import { useSession } from "@/components/providers";
import { Button } from "@/components/ui/button";
import { Card, CardBody } from "@/components/ui/card";
import { Input, Select, Textarea } from "@/components/ui/input";
import { api, ApiError, describeError, fieldErrors } from "@/lib/api";
import { zonedLocalToUtcIso } from "@/lib/format";
import { useAssets, useCategories, useProperties } from "@/lib/queries";
import { MAX_PHOTOS, photoProblem, requestSchema, type RequestFormValues } from "@/lib/request-schema";
import type { RequestDetail } from "@/lib/types";

const DRAFT_KEY = "ff_new_request_draft";

interface Photo {
  file: File;
  url: string;
}

export function NewRequestForm() {
  const router = useRouter();
  const client = useQueryClient();
  const { orgId, timezone } = useSession();
  const categories = useCategories();
  const properties = useProperties();
  const [photos, setPhotos] = useState<Photo[]>([]);
  const [photoError, setPhotoError] = useState<string | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  const form = useForm<RequestFormValues>({
    resolver: zodResolver(requestSchema),
    defaultValues: { title: "", description: "", category_id: "", property_id: "", asset_id: "", priority: "NORMAL", window_start: "", window_end: "" },
  });
  const { register, handleSubmit, control, setError, reset, formState } = form;
  const { errors } = formState;
  const values = useWatch({ control });
  const assets = useAssets(values.property_id || undefined);

  // Keep what was typed across a session expiry / reload (WEB-05): restore once, save on change.
  useEffect(() => {
    try {
      const saved = sessionStorage.getItem(`${DRAFT_KEY}:${orgId}`);
      if (saved) reset(JSON.parse(saved) as RequestFormValues);
    } catch {
      // Unreadable draft: start with an empty form.
    }
  }, [orgId, reset]);
  useEffect(() => {
    try {
      sessionStorage.setItem(`${DRAFT_KEY}:${orgId}`, JSON.stringify(values));
    } catch {
      // Storage unavailable: the draft just is not persisted.
    }
  }, [values, orgId]);
  useEffect(() => () => photos.forEach((p) => URL.revokeObjectURL(p.url)), [photos]);

  function addFiles(list: FileList | null) {
    if (!list) return;
    setPhotoError(null);
    const next = [...photos];
    for (const file of Array.from(list)) {
      const problem = photoProblem(file);
      if (problem) return setPhotoError(problem);
      if (next.length >= MAX_PHOTOS) return setPhotoError(`You can attach up to ${MAX_PHOTOS} photos`);
      next.push({ file, url: URL.createObjectURL(file) });
    }
    setPhotos(next);
    if (fileInput.current) fileInput.current.value = "";
  }

  const create = useMutation({
    mutationFn: async (v: RequestFormValues) => {
      const request = await api<RequestDetail>("/requests", {
        method: "POST",
        body: {
          title: v.title.trim(),
          description: v.description.trim(),
          category_id: v.category_id,
          property_id: v.property_id,
          asset_id: v.asset_id || null,
          priority: v.priority,
          desired_window_start: v.window_start ? zonedLocalToUtcIso(v.window_start, timezone) : null,
          desired_window_end: v.window_end ? zonedLocalToUtcIso(v.window_end, timezone) : null,
        },
      });
      const failed: string[] = [];
      for (const photo of photos) {
        const body = new FormData();
        body.set("file", photo.file);
        body.set("kind", "REQUEST_IMAGE");
        body.set("client_command_id", crypto.randomUUID());
        try {
          await api(`/requests/${request.id}/files`, { method: "POST", body });
        } catch {
          failed.push(photo.file.name);
        }
      }
      return { request, failed };
    },
    onSuccess: ({ request, failed }) => {
      try {
        sessionStorage.removeItem(`${DRAFT_KEY}:${orgId}`);
      } catch {
        // Nothing to clean up when storage is unavailable.
      }
      void client.invalidateQueries({ queryKey: [orgId, "requests"] });
      toast.success("Request submitted");
      if (failed.length) toast.warning(`Some photos were not uploaded: ${failed.join(", ")}. Add them on the request page.`);
      router.push(`/customer/requests/${request.id}`);
    },
    onError: (error) => {
      // Server field errors go to the fields; the typed input stays in place.
      const mapped = fieldErrors(error);
      let placed = false;
      for (const [name, message] of Object.entries(mapped)) {
        const field = name === "desired_window_start" || name === "desired_window_end" ? name.replace("desired_", "") : name;
        if (field in values || field === "window_start" || field === "window_end") {
          setError(field as keyof RequestFormValues, { message });
          placed = true;
        }
      }
      if (!placed || !(error instanceof ApiError && error.status === 422)) toast.error(describeError(error));
    },
  });

  return (
    <form onSubmit={handleSubmit((v) => create.mutate(v))} noValidate className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
      <Card>
        <CardBody className="space-y-5">
          <FormField label="Title" required error={errors.title?.message} count={{ value: values.title?.length ?? 0, max: 120 }}>
            <Input {...register("title")} placeholder="e.g. Chiller on the roof stopped cooling" maxLength={200} />
          </FormField>
          <FormField
            label="Description"
            required
            error={errors.description?.message}
            hint="What happens, since when, and anything that helps a technician prepare."
            count={{ value: values.description?.length ?? 0, max: 3000 }}
          >
            <Textarea {...register("description")} rows={6} />
          </FormField>
          <div className="grid gap-5 sm:grid-cols-2">
            <FormField label="Category" required error={errors.category_id?.message}>
              <Select {...register("category_id")}>
                <option value="">Select a category</option>
                {categories.data?.items.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </Select>
            </FormField>
            <FormField label="Priority" error={errors.priority?.message}>
              <Select {...register("priority")}>
                <option value="LOW">Low</option>
                <option value="NORMAL">Normal</option>
                <option value="HIGH">High</option>
              </Select>
            </FormField>
            <FormField label="Property" required error={errors.property_id?.message}>
              <Select
                {...register("property_id", { onChange: () => form.setValue("asset_id", "") })}
              >
                <option value="">Select a property</option>
                {properties.data?.items.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </Select>
            </FormField>
            <FormField label="Equipment" hint="Optional; only equipment of the chosen property." error={errors.asset_id?.message}>
              <Select {...register("asset_id")} disabled={!values.property_id}>
                <option value="">No specific equipment</option>
                {assets.data?.items
                  .filter((a) => a.status !== "RETIRED")
                  .map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.code} · {a.name}
                    </option>
                  ))}
              </Select>
            </FormField>
            <FormField label="Preferred visit from" hint={`Optional, ${timezone} time.`} error={errors.window_start?.message}>
              <Input type="datetime-local" {...register("window_start")} />
            </FormField>
            <FormField label="Preferred visit until" error={errors.window_end?.message}>
              <Input type="datetime-local" {...register("window_end")} />
            </FormField>
          </div>
        </CardBody>
      </Card>

      <div className="space-y-4">
        <Card>
          <CardBody className="space-y-3">
            <div>
              <h2 className="text-sm font-semibold">Photos</h2>
              <p className="text-xs text-muted">Up to {MAX_PHOTOS} images, JPEG/PNG/WebP, 10 MB each.</p>
            </div>
            <ul className="grid grid-cols-3 gap-2">
              {photos.map((p, i) => (
                <li key={p.url} className="relative aspect-square overflow-hidden rounded-[6px] border border-border">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={p.url} alt={`Attached photo ${i + 1}: ${p.file.name}`} className="size-full object-cover" />
                  <button
                    type="button"
                    aria-label={`Remove photo ${p.file.name}`}
                    onClick={() => setPhotos((all) => all.filter((x) => x !== p))}
                    className="absolute right-1 top-1 grid size-6 place-items-center rounded-full bg-black/60 text-white"
                  >
                    <X className="size-3.5" aria-hidden />
                  </button>
                </li>
              ))}
            </ul>
            <input
              ref={fileInput}
              type="file"
              accept="image/jpeg,image/png,image/webp"
              multiple
              className="sr-only"
              aria-label="Add photos"
              onChange={(e) => addFiles(e.target.files)}
            />
            <Button onClick={() => fileInput.current?.click()} disabled={photos.length >= MAX_PHOTOS} className="w-full">
              <ImagePlus className="size-4" aria-hidden /> Add photos
            </Button>
            {photoError && (
              <p role="alert" className="text-xs text-danger">
                {photoError}
              </p>
            )}
          </CardBody>
        </Card>
        <Button type="submit" variant="primary" className="w-full" loading={create.isPending}>
          Submit request
        </Button>
        <Button className="w-full" onClick={() => router.push("/customer")} disabled={create.isPending}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
