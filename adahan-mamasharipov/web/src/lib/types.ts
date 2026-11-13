// Single set of API types, generated from the backend OpenAPI schema (`bun run gen:api`).
import type { components } from "@/lib/api-types";

type S = components["schemas"];

export type Role = S["Role"];
export type RequestStatus = S["RequestStatus"];
export type Priority = S["Priority"];
export type RequestSummary = S["RequestSummary"];
export type RequestDetail = S["RequestDetail"];
export type RequestCreate = S["RequestCreate"];
export type AllowedAction = S["AllowedAction"];
export type SlaOut = S["SlaOut"];
export type MembershipOut = S["MembershipOut"];
export type UserOut = S["UserOut"];
export type TokenResponse = S["TokenResponse"];
export type NoteOut = S["NoteOut"];
export type FileOut = S["FileOut"];
export type EstimateOut = S["EstimateOut"];
export type EstimateBrief = S["EstimateBrief"];
export type EstimateIn = S["EstimateIn"];
export type Candidate = S["Candidate"];
export type Timeline = S["Timeline"];
export type TimelineTechnician = S["TimelineTechnician"];
export type TimelineAssignment = S["TimelineAssignment"];
export type NotificationOut = S["NotificationOut"];
export type PropertyOut = S["PropertyOut"];
export type AssetOut = S["AssetOut"];
export type AssetDetail = S["AssetDetail"];
export type CategoryOut = S["CategoryOut"];
export type SkillOut = S["SkillOut"];
export type TechnicianOut = S["TechnicianOut"];
export type TimeOffOut = S["TimeOffOut"];
export type MemberOut = S["MemberOut"];
export type HolidayOut = S["HolidayOut"];
export type InventoryItemOut = S["InventoryItemOut"];
export type PlanOut = S["PlanOut"];
export type AuditEventOut = S["AuditEventOut"];
export type SummaryReport = S["SummaryReport"];
export type DailyReport = S["DailyReport"];
export type DistributionReport = S["DistributionReport"];
export type UtilizationReport = S["UtilizationReport"];
export type FinancialsReport = S["FinancialsReport"];
export type AssignmentStatus = S["AssignmentStatus"];
export type OrganizationOut = S["OrganizationOut"];

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

/** Browser-visible session, returned by `GET /api/session` (no tokens). */
export interface SessionInfo {
  user: UserOut;
  memberships: MembershipOut[];
  current: MembershipOut;
}
