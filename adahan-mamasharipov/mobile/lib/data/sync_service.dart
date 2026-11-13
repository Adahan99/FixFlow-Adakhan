import 'dart:math';

import 'api_client.dart';
import 'local_db.dart';
import 'repository.dart';

/// Result of one sync pass, for the UI and tests.
class SyncReport {
  const SyncReport({
    this.sent = 0,
    this.conflicts = 0,
    this.failed = 0,
    this.stoppedOffline = false,
  });
  final int sent;
  final int conflicts;
  final int failed;
  final bool stoppedOffline;
}

/// Drains the outbox in creation order (MOB-06). Run on app start, on reconnect and on demand.
class SyncService {
  SyncService({required this.repo, DateTime Function()? clock}) : _clock = clock ?? DateTime.now;

  final Repository repo;
  final DateTime Function() _clock;
  bool _running = false;

  LocalDb get _db => repo.db;

  /// Backoff after a network/server error: 5s, 10s, 20s ... capped at 5 minutes.
  static Duration backoff(int attempts) =>
      Duration(seconds: min(300, 5 * pow(2, max(0, attempts - 1)).toInt()));

  /// Call once at start: a row stuck in SENDING means the process died mid-request.
  void recoverAfterRestart() => _db.resetSending();

  /// [force] ignores the backoff timer (manual "Sync now" / reconnect).
  Future<SyncReport> run({required String organizationId, bool force = false}) async {
    if (_running) return const SyncReport();
    _running = true;
    var sent = 0, conflicts = 0, failed = 0;
    try {
      for (final e in _db.outbox(orgId: organizationId)) {
        if (e.status != OutboxStatus.pending) continue;
        final due = e.nextAttemptAt;
        if (!force && due != null && due.isAfter(_clock())) continue;
        _db.setStatus(e.id, OutboxStatus.sending, countAttempt: true);
        try {
          await repo.sendEntry(e);
          await repo.discard(e);
          sent++;
        } on ApiException catch (err) {
          switch (err.kind) {
            case ApiErrorKind.network:
            case ApiErrorKind.server:
            case ApiErrorKind.unauthorized:
              _db.setStatus(
                e.id,
                OutboxStatus.pending,
                error: err.message,
                nextAttemptAt: _clock().add(backoff(e.attempts + 1)),
              );
              if (err.kind != ApiErrorKind.server) {
                return SyncReport(
                  sent: sent,
                  conflicts: conflicts,
                  failed: failed,
                  stoppedOffline: true,
                );
              }
            case ApiErrorKind.forbidden:
            case ApiErrorKind.notFound:
            case ApiErrorKind.conflict:
              // Reassigned, closed or access lost: keep the draft, never drop or publish it.
              _db.setStatus(e.id, OutboxStatus.conflict, error: err.message);
              conflicts++;
            case ApiErrorKind.validation:
            case ApiErrorKind.other:
              _db.setStatus(e.id, OutboxStatus.failed, error: err.message);
              failed++;
          }
        }
      }
      return SyncReport(sent: sent, conflicts: conflicts, failed: failed);
    } finally {
      _running = false;
    }
  }
}
