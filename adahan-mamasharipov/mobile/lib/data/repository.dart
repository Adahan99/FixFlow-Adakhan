import 'dart:io';

import 'package:path/path.dart' as p;
import 'package:uuid/uuid.dart';

import 'api_client.dart';
import 'local_db.dart';
import 'models.dart';
import 'session.dart';

const _uuid = Uuid();

String newCommandId() => _uuid.v4();

/// COMM-05: JPEG / PNG / WebP up to 10 MiB.
const allowedPhotoExtensions = {'.jpg', '.jpeg', '.png', '.webp'};
const maxPhotoBytes = 10 * 1024 * 1024;

class PhotoRejected implements Exception {
  const PhotoRejected(this.message);
  final String message;
  @override
  String toString() => message;
}

/// Data returned to screens: [fromCache] is true when the network was unreachable and the last
/// synced copy is shown instead (MOB-03/04).
class Loaded<T> {
  const Loaded(this.value, {required this.fromCache, required this.syncedAt});
  final T value;
  final bool fromCache;
  final DateTime? syncedAt;
}

/// All reads and writes the screens need. Reads fall back to the local cache only on network
/// errors; every other error (403, 404, 5xx) is surfaced, never hidden behind stale data.
class Repository {
  Repository({required this.api, required this.db, required this.holder, required this.filesDir});

  final ApiClient api;
  final LocalDb db;
  final SessionHolder holder;

  /// Persistent directory where queued photos are copied (MOB-05).
  final Directory filesDir;

  String get _org => holder.current?.activeOrganizationId ?? '';

  // ---- jobs -----------------------------------------------------------------------------

  Future<Loaded<List<RequestSummary>>> jobs() async {
    try {
      final page =
          await api.get('/requests', query: {'page_size': 100, 'sort_by': 'created_at'})
              as Map<String, dynamic>;
      final items = page['items'] as List<dynamic>;
      db.putCache(_org, 'jobs', items);
      return Loaded(_parseJobs(items), fromCache: false, syncedAt: DateTime.now());
    } on ApiException catch (e) {
      if (!e.isNetwork) rethrow;
      final cached = db.getCache(_org, 'jobs');
      if (cached == null) rethrow;
      return Loaded(
        _parseJobs(cached.json as List<dynamic>),
        fromCache: true,
        syncedAt: cached.syncedAt,
      );
    }
  }

  List<RequestSummary> _parseJobs(List<dynamic> items) =>
      items.map((j) => RequestSummary.fromJson(j as Map<String, dynamic>)).toList();

  Future<Loaded<RequestDetail>> jobDetail(String id) async {
    try {
      final json = await api.get('/requests/$id') as Map<String, dynamic>;
      if ((json['estimates'] as List<dynamic>? ?? const []).isNotEmpty) {
        try {
          // Full estimates (lines, labor); the brief list in the detail stays the fallback.
          json['estimates_full'] = await api.get('/requests/$id/estimates');
        } on ApiException catch (e) {
          if (e.isNetwork) rethrow;
        }
      }
      db.putCache(_org, 'job:$id', json);
      return Loaded(RequestDetail.fromJson(json), fromCache: false, syncedAt: DateTime.now());
    } on ApiException catch (e) {
      if (!e.isNetwork) rethrow;
      final cached = db.getCache(_org, 'job:$id');
      if (cached == null) rethrow;
      return Loaded(
        RequestDetail.fromJson(cached.json as Map<String, dynamic>),
        fromCache: true,
        syncedAt: cached.syncedAt,
      );
    }
  }

  /// True when the job's detail is cached, i.e. offline notes/photos are allowed (MOB-05).
  bool hasCachedDetail(String id) => db.getCache(_org, 'job:$id') != null;

  DateTime? get lastSyncedAt => db.lastSyncedAt(_org);

  // ---- online-only actions (MOB-08) -------------------------------------------------------

  /// "On my way": tells the customer the technician is heading to the visit (needs a connection).
  Future<void> announceEnRoute(String id, int etaMinutes) async {
    await api.post('/requests/$id/en-route', body: {'eta_minutes': etaMinutes});
  }

  Future<void> transition(
    String id,
    RequestStatus to, {
    String? reason,
    String? summary,
    bool materialsConfirmed = false,
  }) async {
    await api.post(
      '/requests/$id/transitions',
      body: {
        'to_status': to.wire,
        'reason': ?reason,
        'summary': ?summary,
        'materials_confirmed': materialsConfirmed,
      },
    );
  }

  Future<List<InventoryItem>> inventory(String query) async {
    final page =
        await api.get('/inventory', query: {'page_size': 50, if (query.isNotEmpty) 'q': query})
            as Map<String, dynamic>;
    return (page['items'] as List<dynamic>)
        .map((j) => InventoryItem.fromJson(j as Map<String, dynamic>))
        .toList();
  }

  /// [commandId] is created once per user submit; retrying the same sheet reuses it (INV-05).
  Future<void> useMaterial(String requestId, String itemId, int quantity, String commandId) async {
    await api.post(
      '/requests/$requestId/materials',
      body: {'client_command_id': commandId, 'inventory_item_id': itemId, 'quantity': quantity},
    );
  }

  Future<List<int>> fileBytes(String fileId) => api.downloadBytes('/files/$fileId');

  // ---- profile / inbox --------------------------------------------------------------------

  Future<Loaded<List<AppNotification>>> notifications() async {
    try {
      final page =
          await api.get('/notifications', query: {'page_size': 50}) as Map<String, dynamic>;
      final items = page['items'] as List<dynamic>;
      db.putCache(_org, 'notifications', items);
      return Loaded(_parseNotes(items), fromCache: false, syncedAt: DateTime.now());
    } on ApiException catch (e) {
      final cached = db.getCache(_org, 'notifications');
      if (!e.isNetwork || cached == null) rethrow;
      return Loaded(
        _parseNotes(cached.json as List<dynamic>),
        fromCache: true,
        syncedAt: cached.syncedAt,
      );
    }
  }

  List<AppNotification> _parseNotes(List<dynamic> items) =>
      items.map((j) => AppNotification.fromJson(j as Map<String, dynamic>)).toList();

  Future<void> markRead(String id) async => api.post('/notifications/$id/read');

  Future<void> markAllRead() async => api.post('/notifications/read-all');

  /// Cheap authenticated call; also used to probe reachability while offline.
  Future<int> unreadCount() async {
    final json = await api.get('/notifications/unread-count') as Map<String, dynamic>;
    return json['count'] as int;
  }

  Future<Loaded<({List<AvailabilityInterval> weekly, List<TimeOff> timeOff})>>
  availability() async {
    try {
      final av = await api.get('/technicians/me/availability') as Map<String, dynamic>;
      final off = await api.get('/technicians/me/time-off') as Map<String, dynamic>;
      db.putCache(_org, 'availability', {'availability': av, 'time_off': off});
      return Loaded(_parseAvailability(av, off), fromCache: false, syncedAt: DateTime.now());
    } on ApiException catch (e) {
      final cached = db.getCache(_org, 'availability');
      if (!e.isNetwork || cached == null) rethrow;
      final j = cached.json as Map<String, dynamic>;
      return Loaded(
        _parseAvailability(
          j['availability'] as Map<String, dynamic>,
          j['time_off'] as Map<String, dynamic>,
        ),
        fromCache: true,
        syncedAt: cached.syncedAt,
      );
    }
  }

  ({List<AvailabilityInterval> weekly, List<TimeOff> timeOff}) _parseAvailability(
    Map<String, dynamic> av,
    Map<String, dynamic> off,
  ) => (
    weekly: (av['intervals'] as List<dynamic>)
        .map((j) => AvailabilityInterval.fromJson(j as Map<String, dynamic>))
        .toList(),
    timeOff: (off['items'] as List<dynamic>)
        .map((j) => TimeOff.fromJson(j as Map<String, dynamic>))
        .toList(),
  );

  // ---- offline outbox (MOB-04..07) ---------------------------------------------------------

  /// Queues a note for an already loaded, assigned job. The UUID is created here, once.
  OutboxEntry queueNote(String requestId, String body, {String visibility = 'PUBLIC'}) {
    return db.enqueue(
      clientCommandId: newCommandId(),
      organizationId: _org,
      type: OutboxType.note,
      requestId: requestId,
      payload: {'body': body.trim(), 'visibility': visibility},
    );
  }

  /// Copies the picked photo into the app's persistent directory first: the picker's temp file
  /// may disappear before the sync runs.
  Future<OutboxEntry> queuePhoto(String requestId, String sourcePath) async {
    final ext = p.extension(sourcePath).toLowerCase();
    if (!allowedPhotoExtensions.contains(ext)) {
      throw const PhotoRejected('Only JPEG, PNG or WebP photos are supported');
    }
    if (await File(sourcePath).length() > maxPhotoBytes) {
      throw const PhotoRejected('The photo is larger than 10 MB');
    }
    await filesDir.create(recursive: true);
    final commandId = newCommandId();
    final target = p.join(filesDir.path, '$commandId${p.extension(sourcePath).toLowerCase()}');
    await File(sourcePath).copy(target);
    return db.enqueue(
      clientCommandId: commandId,
      organizationId: _org,
      type: OutboxType.photo,
      requestId: requestId,
      filePath: target,
    );
  }

  Future<void> discard(OutboxEntry e) async {
    final path = e.filePath;
    db.delete(e.id);
    if (path != null) {
      final f = File(path);
      if (await f.exists()) await f.delete();
    }
  }

  Future<void> wipeLocalData() async {
    for (final e in db.outbox()) {
      await discard(e);
    }
    db.clearCacheExcept(null);
  }

  /// Sends one outbox entry. The same client_command_id goes out on every attempt.
  Future<void> sendEntry(OutboxEntry e) async {
    switch (e.type) {
      case OutboxType.note:
        await api.post(
          '/requests/${e.requestId}/notes',
          body: {
            'client_command_id': e.clientCommandId,
            'visibility': e.payload['visibility'] ?? 'PUBLIC',
            'body': e.noteBody,
          },
        );
      case OutboxType.photo:
        await api.upload(
          '/requests/${e.requestId}/files',
          filePath: e.filePath!,
          fields: {'kind': 'COMPLETION_PHOTO', 'client_command_id': e.clientCommandId},
        );
    }
  }
}
