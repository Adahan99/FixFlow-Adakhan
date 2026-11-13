import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../data/live_service.dart';
import '../data/models.dart';
import 'providers.dart';

/// True while the app is in the foreground. Set by the lifecycle observer in the app shell; the
/// live stream and the fallback poll run only while this is true (API-06).
class ForegroundNotifier extends Notifier<bool> {
  @override
  bool build() => true;
  void set(bool value) => state = value;
}

final foregroundProvider = NotifierProvider<ForegroundNotifier, bool>(ForegroundNotifier.new);

/// A job assigned to this technician that the user has not been told about yet.
class AssignmentAnnouncement {
  const AssignmentAnnouncement({required this.title, required this.requestId});
  final String title;
  final String? requestId;
}

class AnnouncementNotifier extends Notifier<AssignmentAnnouncement?> {
  @override
  AssignmentAnnouncement? build() => null;
  void announce(AssignmentAnnouncement a) => state = a;
}

final announcementProvider = NotifierProvider<AnnouncementNotifier, AssignmentAnnouncement?>(
  AnnouncementNotifier.new,
);

bool isNewAssignment(AppNotification n) =>
    n.type == 'ASSIGNMENT' && n.title.startsWith('New assignment') && n.readAt == null;

/// "New assignment: 'Fix boiler'" -> "Fix boiler".
String assignmentTitle(AppNotification n) {
  final m = RegExp(r"'(.*)'").firstMatch(n.title);
  return m?.group(1) ?? n.title;
}

/// Re-reads everything the live stream can make stale and announces new assignments.
class LiveRefresher {
  LiveRefresher(this.ref);
  final Ref ref;
  final _seen = <String>{};
  bool _seeded = false;

  void refreshAll() {
    ref.invalidate(jobsProvider);
    ref.invalidate(jobDetailProvider);
    _refreshInbox();
  }

  void refreshJobsAndInbox() {
    ref.invalidate(jobsProvider);
    _refreshInbox();
  }

  void onChange(LiveEvent e) {
    switch (e.entity) {
      case 'notifications':
        _refreshInbox();
      case 'service_requests' || 'assignments':
        ref.invalidate(jobsProvider);
        _invalidateDetail(e.requestId);
        if (e.entity == 'assignments') _refreshInbox();
      case 'estimates' || 'material_usages' || 'work_notes' || 'evidence_files' || 'feedback':
        _invalidateDetail(e.requestId);
      default:
        refreshAll(); // unknown entity: re-read rather than risk stale data
    }
  }

  void _invalidateDetail(String? id) {
    if (id == null) {
      ref.invalidate(jobDetailProvider);
    } else {
      ref.invalidate(jobDetailProvider(id));
    }
  }

  void _refreshInbox() {
    ref.invalidate(inboxProvider);
    ref.invalidate(unreadCountProvider);
    unawaited(_announceNew());
  }

  Future<void> _announceNew() async {
    try {
      final items = (await ref.read(inboxProvider.future)).value;
      for (final n in items.where(isNewAssignment)) {
        if (_seen.add(n.id) && _seeded) {
          ref
              .read(announcementProvider.notifier)
              .announce(AssignmentAnnouncement(title: assignmentTitle(n), requestId: n.requestId));
        }
      }
      _seeded = true;
    } catch (_) {
      // offline or expired: the next event or poll tries again
    }
  }
}

/// The running live connection. Rebuilt (old one stopped) on logout, organization switch, session
/// expiry and when the app goes to the background; nothing runs while signed out.
final liveProvider = Provider<LiveService?>((ref) {
  final foreground = ref.watch(foregroundProvider);
  final signedIn = ref.watch(authProvider.select((a) => a.signedIn));
  final org = ref.watch(authProvider.select((a) => a.orgId));
  if (!foreground || !signedIn || org == null) return null;
  final refresher = LiveRefresher(ref);
  final service = LiveService(
    open: () => ref.read(apiClientProvider).openStream('/stream'),
    onChange: refresher.onChange,
    onRefreshAll: refresher.refreshAll,
    onPoll: refresher.refreshJobsAndInbox,
  )..start();
  ref.onDispose(service.stop);
  return service;
});
