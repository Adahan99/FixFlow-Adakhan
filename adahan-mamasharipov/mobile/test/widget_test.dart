import 'package:flutter_test/flutter_test.dart';
import 'package:fixflow_mobile/main.dart';

void main() {
  testWidgets('FixFlow app launches login screen test', (WidgetTester tester) async {
    await tester.pumpWidget(const FixFlowApp());
    expect(find.text('FixFlow Technician'), findsOneWidget);
    expect(find.text('Sign In'), findsOneWidget);
  });
}

