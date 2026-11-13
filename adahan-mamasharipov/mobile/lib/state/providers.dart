import 'dart:async';
import 'dart:io';
import 'dart:typed_data';

import 'package:connectivity_plus/connectivity_plus.dart';
import 'package:material_ui/material_ui.dart' show ThemeMode;
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/config.dart';
import '../data/api_client.dart';
import '../data/local_db.dart';
import '../data/models.dart';
import '../data/repository.dart';
import '../data/session.dart';
import '../data/sync_service.dart';

// ---- infrastructure (overridden in main() and in tests) ----------------------------------

final sessionHolderProvider = Provider<SessionHolder>(
  (ref) => throw UnimplementedError('sessionHolderProvider must be overridden'),
);
final localDbProvider = Provider<LocalDb>(
  (ref) => throw UnimplementedError('localDbProvider must be overridden'),
);
final filesDirProvider = Provider<Directory>(
  (ref) => throw UnimplementedError('filesDirProvider must be overridden'),
);

final apiClientProvider = Provider<ApiClient>((ref) {
  return ApiClient(
    holder: ref.watch(sessionHolderProvider),
    onSessionExpired: () => Future.microtask(() => ref.read(authProvider.notifier).expire()),
    onReachability: (ok) => Future.microtask(() => ref.read(onlineProvider.notifier).report(ok)),
  );
});

final repositoryProvider = Provider<Repository>(
  (ref) => Repository(
    api: ref.watch(apiClientProvider),
    db: ref.watch(localDbProvider),
    holder: ref.watch(sessionHolderProvider),
    filesDir: ref.watch(filesDirProvider),
  ),
);

final syncServiceProvider = Provider<SyncService>(
  (ref) => SyncService(repo: ref.watch(repositoryProvider)),
);

// ---- auth ---------------------------------------------------------------------------------

class AuthState {
  const AuthState({this.session, this.expired = false});
  final Session? session;

  /// The refresh token was rejected: sign in again; the queue and cache stay on the device.
  final bool expired;

  bool get signedIn => session != null && !expired;
  Membership? get membership => session?.activeMembership;
  String get zone => membership?.timezone ?? 'UTC';
  String? get orgId => session?.activeOrganizationId;
}

class AuthNotifier extends Notifier<AuthState> {
  @override
  AuthState build() => AuthState(session: ref.read(sessionHolderProvider).current);

  SessionHolder get _holder => ref.read(sessionHolderProvider);

  Future<void> login(String serverUrl, String email, String password) async {
    final previous = _holder.current;
    final session = await ref.read(apiClientProvider).login(serverUrl, email, password);
    if (previous != null && previous.user.id != session.user.id) {
      await ref.read(repositoryProvider).wipeLocalData(); // never mix two people's queues
    }
    ref.read(localDbProvider).setSetting('server_url', serverUrl);
    // Re-login after an expired session keeps the organization the user was working in.
    final keepOrg =
        previous != null &&
        previous.user.id == session.user.id &&
        session.memberships.any((m) => m.organizationId == previous.activeOrganizationId);
    final next = keepOrg
        ? session.copyWith(activeOrganizationId: previous.activeOrganizationId)
        : session;
    await _holder.update(next);
    ref.read(onlineProvider.notifier).report(true);
    state = AuthState(session: next);
    unawaited(ref.read(outboxProvider.notifier).syncNow(force: true));
  }

  Future<void> selectOrganization(String orgId) async {
    final s = _holder.current;
    if (s == null) return;
    ref.read(localDbProvider).clearCacheExcept(orgId);
    await _holder.update(s.copyWith(activeOrganizationId: orgId));
    state = AuthState(session: _holder.current);
  }

  void expire() {
    if (_holder.current == null || state.expired) return;
    state = AuthState(session: _holder.current, expired: true);
  }

  /// Logs out. Unsent outbox entries are discarded together with the cache; the caller must have
  /// asked the user first (see ProfileScreen).
  Future<void> logout() async {
    await ref.read(apiClientProvider).logoutRemote();
    await ref.read(repositoryProvider).wipeLocalData();
    await _holder.update(null);
    ref.read(outboxProvider.notifier).refresh();
    state = const AuthState();
  }
}

final authProvider = NotifierProvider<AuthNotifier, AuthState>(AuthNotifier.new);

// ---- connectivity ---------------------------------------------------------------------------

/// True while the server is reachable. Driven by the real outcome of requests plus the OS
/// connectivity signal, so "Wi-Fi without internet" is still shown as offline.
class OnlineNotifier extends Notifier<bool> {
  @override
  bool build() => true;

  void report(bool reachable) {
    if (state == reachable) return;
    state = reachable;
    if (reachable) {
      Future.microtask(() => ref.read(outboxProvider.notifier).syncNow());
      ref.invalidate(jobsProvider);
      ref.invalidate(jobDetailProvider);
      ref.invalidate(inboxProvider);
      ref.invalidate(unreadCountProvider);
    }
  }

  /// One cheap request; its outcome flips the state through the ApiClient reachability hook.
  Future<void> probe() async {
    if (!ref.read(authProvider).signedIn) return;
    try {
      await ref.read(repositoryProvider).unreadCount();
    } on ApiException {
      // still offline (or expired): the hooks already recorded it
    }
  }
}

final onlineProvider = NotifierProvider<OnlineNotifier, bool>(OnlineNotifier.new);

/// Watches the OS connectivity and re-probes the server while offline. Watched once by the app.
final connectivityWatcherProvider = Provider<void>((ref) {
  final sub = Connectivity().onConnectivityChanged.listen((results) {
    final none = results.every((r) => r == ConnectivityResult.none);
    if (none) {
      ref.read(onlineProvider.notifier).report(false);
    } else {
      // A successful request flips us back online, which triggers the sync and the refetch.
      ref.read(onlineProvider.notifier).probe();
    }
  });
  final timer = Timer.periodic(const Duration(seconds: 20), (_) {
    if (!ref.read(authProvider).signedIn) return;
    if (ref.read(onlineProvider)) {
      ref.read(outboxProvider.notifier).syncNow();
    } else {
      ref.read(onlineProvider.notifier).probe();
    }
  });
  ref.onDispose(() {
    sub.cancel();
    timer.cancel();
  });
});

// ---- outbox -----------------------------------------------------------------------------------

class OutboxNotifier extends Notifier<List<OutboxEntry>> {
  @override
  List<OutboxEntry> build() {
    final org = ref.watch(authProvider.select((a) => a.orgId));
    return ref.watch(localDbProvider).outbox(orgId: org);
  }

  Repository get _repo => ref.read(repositoryProvider);

  void refresh() => ref.invalidateSelf();

  OutboxEntry addNote(String requestId, String body) {
    final e = _repo.queueNote(requestId, body);
    refresh();
    return e;
  }

  Future<OutboxEntry> addPhoto(String requestId, String path) async {
    final e = await _repo.queuePhoto(requestId, path);
    refresh();
    return e;
  }

  Future<void> retry(OutboxEntry e) async {
    _repo.db.requeue(e.id);
    refresh();
    await syncNow(force: true);
  }

  Future<void> discard(OutboxEntry e) async {
    await _repo.discard(e);
    refresh();
  }

  /// Runs a sync pass; confirmed items refresh the lists that show them.
  Future<SyncReport?> syncNow({bool force = false}) async {
    final auth = ref.read(authProvider);
    final org = auth.orgId;
    if (!auth.signedIn || org == null) return null;
    final report = await ref.read(syncServiceProvider).run(organizationId: org, force: force);
    refresh();
    if (report.sent > 0 || report.conflicts > 0) {
      ref.invalidate(jobsProvider);
      ref.invalidate(jobDetailProvider);
    }
    return report;
  }
}

final outboxProvider = NotifierProvider<OutboxNotifier, List<OutboxEntry>>(OutboxNotifier.new);

// ---- server data ------------------------------------------------------------------------------

final jobsProvider = FutureProvider<Loaded<List<RequestSummary>>>((ref) {
  ref.watch(authProvider.select((a) => a.orgId));
  return ref.watch(repositoryProvider).jobs();
});

final jobDetailProvider = FutureProvider.family<Loaded<RequestDetail>, String>((ref, id) {
  ref.watch(authProvider.select((a) => a.orgId));
  return ref.watch(repositoryProvider).jobDetail(id);
});

final inboxProvider = FutureProvider<Loaded<List<AppNotification>>>((ref) {
  ref.watch(authProvider.select((a) => a.orgId));
  return ref.watch(repositoryProvider).notifications();
});

final availabilityProvider = FutureProvider((ref) {
  ref.watch(authProvider.select((a) => a.orgId));
  return ref.watch(repositoryProvider).availability();
});

final unreadCountProvider = FutureProvider<int>((ref) {
  ref.watch(authProvider.select((a) => a.orgId));
  return ref.watch(repositoryProvider).unreadCount();
});

/// Authenticated photo bytes, kept in memory for the session.
final fileBytesProvider = FutureProvider.family<Uint8List, String>((ref, fileId) async {
  return Uint8List.fromList(await ref.watch(repositoryProvider).fileBytes(fileId));
});

/// Default server shown on the login screen: last used one, else the build-time default.
String initialServerUrl(LocalDb db) => db.setting('server_url') ?? defaultServerUrl;

// ---- theme ------------------------------------------------------------------------------------

class ThemeModeNotifier extends Notifier<ThemeMode> {
  @override
  ThemeMode build() => switch (ref.read(localDbProvider).setting('theme')) {
    'light' => ThemeMode.light,
    'dark' => ThemeMode.dark,
    _ => ThemeMode.system,
  };

  void set(ThemeMode mode) {
    ref.read(localDbProvider).setSetting('theme', mode.name);
    state = mode;
  }
}

final themeModeProvider = NotifierProvider<ThemeModeNotifier, ThemeMode>(ThemeModeNotifier.new);
