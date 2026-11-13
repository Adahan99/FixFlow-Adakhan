import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'core/theme.dart';
import 'screens/availability_screen.dart';
import 'screens/home_shell.dart';
import 'screens/job_detail_screen.dart';
import 'screens/login_screen.dart';
import 'screens/org_picker_screen.dart';
import 'screens/outbox_screen.dart';
import 'state/providers.dart';

final routerProvider = Provider<GoRouter>((ref) {
  final refresh = ValueNotifier<int>(0);
  ref.listen(authProvider, (_, _) => refresh.value++);
  ref.onDispose(refresh.dispose);
  return GoRouter(
    refreshListenable: refresh,
    redirect: (context, state) {
      final auth = ref.read(authProvider);
      final at = state.matchedLocation;
      if (auth.session == null) return at == '/login' ? null : '/login';
      if (auth.orgId == null) return at == '/org' ? null : '/org';
      return at == '/login' ? '/' : null;
    },
    routes: [
      GoRoute(path: '/login', builder: (_, _) => const LoginScreen()),
      GoRoute(path: '/org', builder: (_, _) => const OrgPickerScreen()),
      GoRoute(
        path: '/',
        builder: (_, _) => const HomeShell(),
        routes: [
          GoRoute(
            path: 'job/:id',
            builder: (_, s) => JobDetailScreen(jobId: s.pathParameters['id']!),
          ),
          GoRoute(path: 'outbox', builder: (_, _) => const OutboxScreen()),
          GoRoute(path: 'availability', builder: (_, _) => const AvailabilityScreen()),
        ],
      ),
    ],
  );
});

class FixFlowApp extends ConsumerWidget {
  const FixFlowApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final expired = ref.watch(authProvider.select((a) => a.expired));
    return MaterialApp.router(
      title: 'FixFlow',
      debugShowCheckedModeBanner: false,
      theme: buildTheme(Brightness.light),
      darkTheme: buildTheme(Brightness.dark),
      themeMode: ref.watch(themeModeProvider),
      routerConfig: ref.watch(routerProvider),
      // Session expired (AUTH-04): the re-login form covers the app; the screen underneath, the
      // outbox and every draft stay exactly as they were.
      builder: (context, child) => Stack(
        children: [
          ?child,
          if (expired)
            Positioned.fill(
              // Own Overlay: this sits above the Navigator, and text fields need one.
              child: Overlay(
                initialEntries: [OverlayEntry(builder: (_) => const ReLoginOverlay())],
              ),
            ),
        ],
      ),
    );
  }
}
