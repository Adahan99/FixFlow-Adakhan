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
import 'state/live.dart';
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

class FixFlowApp extends ConsumerStatefulWidget {
  const FixFlowApp({super.key});

  @override
  ConsumerState<FixFlowApp> createState() => _FixFlowAppState();
}

class _FixFlowAppState extends ConsumerState<FixFlowApp> with WidgetsBindingObserver {
  final _messenger = GlobalKey<ScaffoldMessengerState>();

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  // Foreground only (API-06): stream and polling stop in the background; coming back re-reads.
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final foreground = state == AppLifecycleState.resumed;
    final was = ref.read(foregroundProvider);
    ref.read(foregroundProvider.notifier).set(foreground);
    if (foreground && !was && ref.read(authProvider).signedIn) {
      ref.invalidate(jobsProvider);
      ref.invalidate(jobDetailProvider);
      ref.invalidate(inboxProvider);
      ref.invalidate(unreadCountProvider);
      ref.read(outboxProvider.notifier).syncNow();
    }
  }

  @override
  Widget build(BuildContext context) {
    ref.watch(liveProvider); // keeps the live connection alive while signed in and in front
    ref.listen(announcementProvider, (_, a) {
      if (a == null) return;
      _messenger.currentState
        ?..hideCurrentSnackBar()
        ..showSnackBar(
          SnackBar(
            content: Text('New job assigned: ${a.title}'),
            duration: const Duration(seconds: 8),
            action: a.requestId == null
                ? null
                : SnackBarAction(
                    label: 'Open',
                    onPressed: () => ref.read(routerProvider).go('/job/${a.requestId}'),
                  ),
          ),
        );
    });
    final expired = ref.watch(authProvider.select((a) => a.expired));
    return MaterialApp.router(
      title: 'FixFlow',
      scaffoldMessengerKey: _messenger,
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
