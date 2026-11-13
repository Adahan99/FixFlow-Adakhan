"use client";

import { cloneElement, isValidElement, useId } from "react";

/** Label above, hint, inline error and optional character counter; wires aria attributes. */
export function FormField({
  label,
  hint,
  error,
  count,
  required,
  children,
}: {
  label: string;
  hint?: string;
  error?: string;
  count?: { value: number; max: number; min?: number };
  required?: boolean;
  children: React.ReactElement<Record<string, unknown>>;
}) {
  const id = useId();
  const describedBy = [hint && `${id}-hint`, error && `${id}-error`].filter(Boolean).join(" ") || undefined;
  const control = isValidElement(children)
    ? cloneElement(children, { id, "aria-invalid": error ? true : undefined, "aria-describedby": describedBy })
    : children;
  const over = count ? count.value > count.max : false;
  return (
    <div className="space-y-1.5">
      <div className="flex items-baseline justify-between gap-2">
        <label htmlFor={id} className="text-sm font-medium">
          {label}
          {required && (
            <span className="ml-0.5 text-danger" aria-hidden>
              *
            </span>
          )}
        </label>
        {count && (
          <span className={`num text-xs ${over ? "text-danger" : "text-muted"}`} aria-live="polite">
            {count.value}/{count.max}
          </span>
        )}
      </div>
      {control}
      {hint && !error && (
        <p id={`${id}-hint`} className="text-xs text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} role="alert" className="text-xs text-danger">
          {error}
        </p>
      )}
    </div>
  );
}
