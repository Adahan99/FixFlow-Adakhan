import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fixflow_mobile/main.dart';

void main() {
  testWidgets('login screen starts with empty credentials and Sign In action', (
    tester,
  ) async {
    await tester.pumpWidget(const ProviderScope(child: FixFlowApp()));

    expect(find.text('FixFlow Technician'), findsOneWidget);
    expect(find.widgetWithText(ElevatedButton, 'Sign In'), findsOneWidget);

    final fields = tester
        .widgetList<TextField>(find.byType(TextField))
        .toList();
    expect(fields, hasLength(2));
    // No credentials may be baked into the client (SEC-03).
    for (final f in fields) {
      expect(f.controller!.text, isEmpty);
    }
    expect(
      tester.widget<TextField>(find.byType(TextField).last).obscureText,
      isTrue,
    );
  });
}
