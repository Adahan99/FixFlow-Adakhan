import 'package:fixflow_mobile/core/session.dart';
import 'package:flutter_test/flutter_test.dart';

Map<String, dynamic> membership(String org, String role) => {
  'membership_id': 'm-$org-$role',
  'organization_id': org,
  'organization_name': 'Org $org',
  'timezone': 'Asia/Bishkek',
  'role': role,
};

void main() {
  test('only technician memberships are offered in the Android app', () {
    final result = technicianMemberships({
      'memberships': [
        membership('a', 'CUSTOMER'),
        membership('b', 'TECHNICIAN'),
        membership('c', 'DISPATCHER'),
      ],
    });

    expect(result, hasLength(1));
    expect(result.single.organizationId, 'b');
    expect(result.single.timezone, 'Asia/Bishkek');
  });

  test('an account without technician memberships yields an empty list', () {
    expect(technicianMemberships({'memberships': <dynamic>[]}), isEmpty);
    expect(technicianMemberships(<String, dynamic>{}), isEmpty);
  });
}
