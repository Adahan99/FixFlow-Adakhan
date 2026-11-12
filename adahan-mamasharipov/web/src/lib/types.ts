export type Role = "CUSTOMER" | "DISPATCHER" | "ADMIN" | "TECHNICIAN";

export type RequestPriority = "LOW" | "NORMAL" | "HIGH";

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

export type SLAStatus = "ON_TRACK" | "AT_RISK" | "OVERDUE";

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
}

export interface ServiceRequest {
  id: string;
  organization_id: string;
  customer_id: string;
  category_id: string;
  property_id: string;
  asset_id?: string | null;
  title: string;
  description: string;
  priority: RequestPriority;
  status: RequestStatus;
  sla_status: SLAStatus;
  sla_budget_hours: number;
  sla_deadline?: string | null;
  triage_notes?: string | null;
  duplicate_of_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface AuthState {
  user: User | null;
  token: string | null;
  activeOrgId: string | null;
  activeRole: Role | null;
}

