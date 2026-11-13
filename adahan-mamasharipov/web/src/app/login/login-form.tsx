"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Wrench } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm } from "react-hook-form";
import * as z from "zod";
import { FormField } from "@/components/app/form-field";
import { Button } from "@/components/ui/button";
import { Card, CardBody } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { safeNextPath } from "@/lib/next-path";
import type { SessionInfo } from "@/lib/types";

const schema = z.object({
  email: z.string().trim().min(1, "Enter your email").email("Enter a valid email address"),
  password: z.string().min(1, "Enter your password"),
});
type Values = z.infer<typeof schema>;

const DEMO = [
  ["Customer", "customer@apex.example.com"],
  ["Dispatcher", "dispatcher@apex.example.com"],
  ["Administrator", "admin@apex.example.com"],
  ["Two organizations", "cross@example.com"],
] as const;

export function LoginForm({ next, expired, showDemo }: { next: string; expired: boolean; showDemo: boolean }) {
  const router = useRouter();
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { email: "", password: "" } });

  async function onSubmit(values: Values) {
    setFormError(null);
    try {
      const res = await fetch("/api/session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(values),
      });
      if (!res.ok) {
        const body = (await res.json().catch(() => ({}))) as { error?: { message?: string } };
        setFormError(
          res.status === 429
            ? "Too many attempts. Wait a few minutes and try again."
            : (body.error?.message ?? "Sign-in failed. Check your email and password."),
        );
        return; // the typed values stay in the form
      }
      const session = (await res.json()) as SessionInfo;
      router.replace(safeNextPath(next, session.current.role));
      router.refresh();
    } catch {
      setFormError("The server cannot be reached. Check your connection and try again.");
    }
  }

  return (
    <main className="grid min-h-screen place-items-center px-4 py-10">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex items-center justify-center gap-2">
          <span className="grid size-9 place-items-center rounded-[8px] bg-accent text-accent-foreground">
            <Wrench className="size-5" aria-hidden />
          </span>
          <span className="text-xl font-semibold tracking-tight">FixFlow</span>
        </div>
        <Card>
          <CardBody className="space-y-4">
            <div>
              <h1 className="text-xl font-semibold">Sign in</h1>
              <p className="mt-1 text-sm text-muted">Use your work account to continue.</p>
            </div>
            {expired && (
              <p role="status" className="rounded-[6px] bg-warning-soft px-3 py-2 text-sm text-warning">
                Session expired. Sign in again to continue where you left off.
              </p>
            )}
            {/* method="post": before hydration a native submit must never put credentials in the URL. */}
            <form method="post" onSubmit={handleSubmit(onSubmit)} className="space-y-4" noValidate>
              <FormField label="Email" error={errors.email?.message} required>
                <Input type="email" autoComplete="username" autoFocus {...register("email")} />
              </FormField>
              <FormField label="Password" error={errors.password?.message} required>
                <Input type="password" autoComplete="current-password" {...register("password")} />
              </FormField>
              {formError && (
                <p role="alert" className="rounded-[6px] bg-danger-soft px-3 py-2 text-sm text-danger">
                  {formError}
                </p>
              )}
              <Button type="submit" variant="primary" className="w-full" loading={isSubmitting}>
                Sign in
              </Button>
            </form>
          </CardBody>
        </Card>
        {showDemo && (
          <Card className="mt-4">
            <CardBody className="space-y-2">
              <p className="text-xs font-medium uppercase tracking-wide text-muted">Demo accounts (development only)</p>
              <ul className="space-y-1">
                {DEMO.map(([label, email]) => (
                  <li key={email}>
                    <button
                      type="button"
                      className="flex w-full items-center justify-between gap-2 rounded-[6px] px-2 py-1.5 text-left text-sm hover:bg-surface-muted"
                      onClick={() => {
                        setValue("email", email);
                        setValue("password", "Demo-Pass-123!");
                      }}
                    >
                      <span>{label}</span>
                      <span className="truncate text-xs text-muted">{email}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </CardBody>
          </Card>
        )}
      </div>
    </main>
  );
}
