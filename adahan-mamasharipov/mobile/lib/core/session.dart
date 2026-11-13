/// Organization membership from `TokenResponse.memberships` (backend `MembershipOut`).
class Membership {
  const Membership({
    required this.organizationId,
    required this.organizationName,
    required this.timezone,
    required this.role,
  });

  factory Membership.fromJson(Map<String, dynamic> json) => Membership(
    organizationId: json['organization_id'] as String,
    organizationName: json['organization_name'] as String,
    timezone: json['timezone'] as String,
    role: json['role'] as String,
  );

  final String organizationId;
  final String organizationName;
  final String timezone;
  final String role;
}

/// The Android app is for technicians only (ROLE-01); other memberships are ignored.
List<Membership> technicianMemberships(Map<String, dynamic> loginResponse) {
  final raw = loginResponse['memberships'] as List<dynamic>? ?? const [];
  return raw
      .map((m) => Membership.fromJson(m as Map<String, dynamic>))
      .where((m) => m.role == 'TECHNICIAN')
      .toList();
}
