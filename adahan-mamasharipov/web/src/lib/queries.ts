"use client";

import { useOrgQuery } from "@/components/providers";
import { api } from "@/lib/api";
import type {
  AssetOut,
  CategoryOut,
  Page,
  PropertyOut,
  SkillOut,
  TechnicianOut,
} from "@/lib/types";

/** Reference data used by selects. Lists are capped at 100 by the API; these are small sets. */
export function useCategories(includeInactive = false) {
  return useOrgQuery(["categories", includeInactive], () =>
    api<Page<CategoryOut>>("/categories", { query: { page_size: 100, include_inactive: includeInactive } }),
  );
}

export function useProperties() {
  return useOrgQuery(["properties"], () => api<Page<PropertyOut>>("/properties", { query: { page_size: 100 } }));
}

export function useAssets(propertyId?: string) {
  return useOrgQuery(
    ["assets", propertyId ?? "none"],
    () => api<Page<AssetOut>>("/assets", { query: { property_id: propertyId, page_size: 100 } }),
    { enabled: Boolean(propertyId) },
  );
}

export function useTechnicians(activeOnly = true, enabled = true) {
  return useOrgQuery(
    ["technicians", activeOnly],
    () => api<Page<TechnicianOut>>("/technicians", { query: { page_size: 100, is_active: activeOnly ? true : undefined } }),
    { enabled },
  );
}

export function useSkills() {
  return useOrgQuery(["skills"], () => api<Page<SkillOut>>("/skills", { query: { page_size: 100 } }));
}
