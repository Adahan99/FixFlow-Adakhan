// Hand-written mirror of the backend OpenAPI schemas (/api/v1/openapi.json).
// Keep names and values identical to backend/app/models/enums.py and backend/app/schemas/*.

export type Role = "CUSTOMER" | "DISPATCHER" | "ORG_ADMIN" | "TECHNICIAN";

export type Priority = "LOW" | "NORMAL" | "HIGH";

export type RequestStatus =
  | "SUBMITTED"
  | "TRIAGED"
  | "SCHEDULED"
  | "ACCEPTED"
  | "IN_PROGRESS"
  | "BLOCKED"
  | "COMPLETED"
  | "CLOSED"
  | "CANCELED"
  | "REOPENED";

export type SlaStatus = "ON_TRACK" | "AT_RISK" | "OVERDUE";

export type AssignmentStatus =
  | "SCHEDULED"
  | "ACCEPTED"
  | "IN_PROGRESS"
  | "BLOCKED"
  | "COMPLETED"
  | "DECLINED"
  | "CANCELED";

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface UserOut {
  id: string;
  email: string;
  full_name: string;
}

export interface MembershipOut {
  membership_id: string;
  organization_id: string;
  organization_name: string;
  timezone: string;
  role: Role;
}

export interface TokenResponse {
  user: UserOut;
  memberships: MembershipOut[];
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface SlaOut {
  due_at: string | null;
  at_risk_at: string | null;
  status: SlaStatus | null;
  budget_minutes: number;
}

export interface RequestSummary {
  id: string;
  title: string;
  status: RequestStatus;
  priority: Priority;
  category_id: string;
  category_name: string;
  property_id: string;
  property_name: string;
  property_address: string;
  asset_id: string | null;
  customer_id: string | null;
  technician_profile_id: string | null;
  technician_name: string | null;
  visit_start: string | null;
  visit_end: string | null;
  sla: SlaOut;
  created_at: string;
}

export interface CategoryOut {
  id: string;
  name: string;
  description: string;
  standard_duration_minutes: number;
  is_active: boolean;
}

export interface PropertyOut {
  id: string;
  name: string;
  address: string;
  contact_instructions: string;
  is_active: boolean;
}

export interface AssetOut {
  id: string;
  property_id: string;
  code: string;
  name: string;
  asset_type: string;
  status: "ACTIVE" | "OUT_OF_SERVICE" | "RETIRED";
}

export interface Candidate {
  technician_profile_id: string;
  full_name: string;
  email: string;
  is_active: boolean;
  eligible: boolean;
  missing_skills: string[];
  has_conflict: boolean;
  load_minutes: number;
  reasons: string[];
}

export interface TimelineAssignment {
  id: string;
  service_request_id: string;
  request_title: string;
  request_status: RequestStatus;
  status: AssignmentStatus;
  start_at: string;
  end_at: string;
  issues: string[];
}

export interface TimelineTechnician {
  technician_profile_id: string;
  full_name: string;
  is_active: boolean;
  assignments: TimelineAssignment[];
  assigned_minutes: number;
  available_minutes: number;
  utilization_percent: number | null;
}

export interface Timeline {
  timezone: string;
  range_start: string;
  range_end: string;
  technicians: TimelineTechnician[];
}

export interface AuditEventOut {
  id: string;
  action: string;
  entity_type: string;
  entity_id: string | null;
  actor_id: string | null;
  request_id: string | null;
  created_at: string;
}
