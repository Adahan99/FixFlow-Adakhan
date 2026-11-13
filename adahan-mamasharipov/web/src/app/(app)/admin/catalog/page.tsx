"use client";

import { Plus } from "lucide-react";
import { useState } from "react";
import { Pill } from "@/components/app/badges";
import { FormField } from "@/components/app/form-field";
import { PageHeader } from "@/components/app/page-header";
import { EmptyState, QueryBoundary } from "@/components/app/states";
import { Button } from "@/components/ui/button";
import { Card, CardBody, CardHeader } from "@/components/ui/card";
import { Dialog, DialogContent, DialogFooter } from "@/components/ui/dialog";
import { Input, Textarea } from "@/components/ui/input";
import { api, fieldErrors } from "@/lib/api";
import { formatDuration } from "@/lib/format";
import { useSave } from "@/lib/mutations";
import { useCategories, useSkills } from "@/lib/queries";
import type { CategoryOut, SkillOut } from "@/lib/types";

function CategoryDialog({ category, skills, onClose }: { category: CategoryOut | null; skills: SkillOut[]; onClose: () => void }) {
  const [name, setName] = useState(category?.name ?? "");
  const [description, setDescription] = useState(category?.description ?? "");
  const [minutes, setMinutes] = useState(String(category?.standard_duration_minutes ?? 60));
  const [required, setRequired] = useState<string[]>(category?.required_skills?.map((s) => s.id) ?? []);
  const [active, setActive] = useState(category?.is_active ?? true);
  const [errors, setErrors] = useState<Record<string, string>>({});
  const save = useSave({
    fn: () => {
      const body = {
        name: name.trim(),
        description: description.trim(),
        standard_duration_minutes: Number(minutes),
        required_skill_ids: required,
      };
      return category ? api(`/categories/${category.id}`, { method: "PATCH", body: { ...body, is_active: active } }) : api("/categories", { body });
    },
    success: category ? "Category updated" : "Category created",
    onDone: onClose,
    onFail: (e) => {
      const mapped = fieldErrors(e);
      if (Object.keys(mapped).length) {
        setErrors(mapped);
        return true;
      }
    },
  });
  const valid = name.trim().length >= 2 && Number.isInteger(Number(minutes)) && Number(minutes) >= 15;
  return (
    <Dialog open onOpenChange={(o) => !o && !save.isPending && onClose()}>
      <DialogContent title={category ? "Edit category" : "New category"}>
        <form
          className="space-y-4"
          onSubmit={(e) => {
            e.preventDefault();
            if (valid && !save.isPending) save.mutate(undefined);
          }}
        >
          <FormField label="Name" required error={errors.name}>
            <Input value={name} onChange={(e) => setName(e.target.value)} />
          </FormField>
          <FormField label="Description" error={errors.description}>
            <Textarea rows={2} value={description} onChange={(e) => setDescription(e.target.value)} />
          </FormField>
          <FormField label="Standard visit duration (minutes)" hint="At least 15; used to propose visit windows." error={errors.standard_duration_minutes}>
            <Input inputMode="numeric" value={minutes} onChange={(e) => setMinutes(e.target.value)} />
          </FormField>
          <fieldset className="space-y-1.5">
            <legend className="text-sm font-medium">Required skills</legend>
            {skills.length === 0 && <p className="text-xs text-muted">Create skills first.</p>}
            {skills.map((s) => (
              <label key={s.id} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={required.includes(s.id)}
                  onChange={(e) => setRequired((all) => (e.target.checked ? [...all, s.id] : all.filter((x) => x !== s.id)))}
                />
                {s.name}
              </label>
            ))}
          </fieldset>
          {category && (
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} /> Active (new requests can use it)
            </label>
          )}
          <DialogFooter>
            <Button onClick={onClose} disabled={save.isPending}>
              Cancel
            </Button>
            <Button type="submit" variant="primary" loading={save.isPending} disabled={!valid}>
              Save
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function SkillsCard() {
  const skills = useSkills();
  const [name, setName] = useState("");
  const create = useSave({
    fn: () => api("/skills", { body: { name: name.trim() } }),
    success: "Skill added",
    onDone: () => setName(""),
  });
  return (
    <Card>
      <CardHeader title="Skills" />
      <CardBody className="space-y-4">
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (name.trim() && !create.isPending) create.mutate(undefined);
          }}
        >
          <Input aria-label="New skill name" placeholder="e.g. HVAC" value={name} onChange={(e) => setName(e.target.value)} maxLength={100} />
          <Button type="submit" variant="primary" loading={create.isPending} disabled={!name.trim()}>
            Add
          </Button>
        </form>
        <QueryBoundary query={skills} isEmpty={(d) => d.items.length === 0} empty={<EmptyState title="No skills yet" description="Skills describe what a technician can do." />}>
          {(d) => (
            <ul className="flex flex-wrap gap-2">
              {d.items.map((s) => (
                <li key={s.id}>
                  <Pill tone="neutral">{s.name}</Pill>
                </li>
              ))}
            </ul>
          )}
        </QueryBoundary>
      </CardBody>
    </Card>
  );
}

export default function CatalogPage() {
  const categories = useCategories(true);
  const skills = useSkills();
  const [editing, setEditing] = useState<CategoryOut | "new" | null>(null);
  return (
    <>
      <PageHeader title="Categories & skills" description="Request categories, the skills they need and the standard visit length." />
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader
            title="Categories"
            action={
              <Button size="sm" variant="primary" onClick={() => setEditing("new")}>
                <Plus className="size-4" aria-hidden /> New
              </Button>
            }
          />
          <QueryBoundary query={categories} isEmpty={(d) => d.items.length === 0} empty={<EmptyState title="No categories yet" />}>
            {(d) => (
              <ul className="divide-y divide-border">
                {d.items.map((c) => (
                  <li key={c.id}>
                    <button type="button" onClick={() => setEditing(c)} className="flex w-full items-start justify-between gap-3 px-4 py-3 text-left hover:bg-surface-muted">
                      <span className="min-w-0">
                        <span className="block truncate text-sm font-medium">{c.name}</span>
                        <span className="num block text-xs text-muted">
                          {formatDuration(c.standard_duration_minutes)} · {c.required_skills?.map((s) => s.name).join(", ") || "no required skills"}
                        </span>
                      </span>
                      <Pill tone={c.is_active ? "success" : "neutral"}>{c.is_active ? "Active" : "Inactive"}</Pill>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </QueryBoundary>
        </Card>
        <SkillsCard />
      </div>
      {editing && <CategoryDialog category={editing === "new" ? null : editing} skills={skills.data?.items ?? []} onClose={() => setEditing(null)} />}
    </>
  );
}
