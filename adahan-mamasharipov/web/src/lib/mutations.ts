"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { useSession } from "@/components/providers";
import { describeError } from "@/lib/api";

/**
 * Mutation with the project-wide behaviour (WEB-05): success toast, error toast with a readable
 * message, and invalidation of the active organization's queries so no reload is ever needed.
 */
export function useSave<TVars, TRes = unknown>({
  fn,
  success,
  onDone,
  onFail,
}: {
  fn: (vars: TVars) => Promise<TRes>;
  success?: string | ((res: TRes, vars: TVars) => string);
  onDone?: (res: TRes, vars: TVars) => void;
  /** Return true when the error was handled (e.g. mapped to a form field) and needs no toast. */
  onFail?: (error: unknown) => boolean | void;
}) {
  const { orgId } = useSession();
  const client = useQueryClient();
  return useMutation({
    mutationFn: fn,
    onSuccess: (res, vars) => {
      if (success) toast.success(typeof success === "function" ? success(res, vars) : success);
      void client.invalidateQueries({ queryKey: [orgId] });
      onDone?.(res, vars);
    },
    onError: (error) => {
      if (onFail?.(error)) return;
      toast.error(describeError(error));
    },
  });
}
