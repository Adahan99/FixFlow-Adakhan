import 'dart:convert';

import 'package:sqlite3/sqlite3.dart';

enum OutboxType { note, photo }

enum OutboxStatus { pending, sending, failed, conflict }

/// One queued offline action (MOB-05). [clientCommandId] is created once, when the user acts,
/// and sent again unchanged on every retry so the server never creates a duplicate (API-04).
class OutboxEntry {
  const OutboxEntry({
    required this.id,
    required this.clientCommandId,
    required this.organizationId,
    required this.type,
    required this.requestId,
    required this.payload,
    required this.filePath,
    required this.status,
    required this.createdAt,
    required this.attempts,
    required this.lastError,
    required this.nextAttemptAt,
  });

  final int id;
  final String clientCommandId;
  final String organizationId;
  final OutboxType type;
  final String requestId;
  final Map<String, dynamic> payload;
  final String? filePath;
  final OutboxStatus status;
  final DateTime createdAt;
  final int attempts;
  final String? lastError;
  final DateTime? nextAttemptAt;

  String get noteBody => (payload['body'] as String?) ?? '';
}

class CachedValue {
  const CachedValue(this.json, this.syncedAt);
  final Object? json;
  final DateTime syncedAt;
}

/// The only local database: a read cache of the last synced server data plus the outbox. Plain
/// SQLite so the queue survives app restarts and process death (E2E-04, E2E-10).
class LocalDb {
  LocalDb(this._db) {
    _db.execute('''
      CREATE TABLE IF NOT EXISTS cache (
        org_id TEXT NOT NULL, key TEXT NOT NULL, json TEXT NOT NULL, synced_at INTEGER NOT NULL,
        PRIMARY KEY (org_id, key));
      CREATE TABLE IF NOT EXISTS outbox (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        client_command_id TEXT NOT NULL UNIQUE,
        org_id TEXT NOT NULL,
        type TEXT NOT NULL,
        request_id TEXT NOT NULL,
        payload TEXT NOT NULL,
        file_path TEXT,
        status TEXT NOT NULL,
        created_at INTEGER NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0,
        last_error TEXT,
        next_attempt_at INTEGER);
    ''');
  }

  factory LocalDb.open(String path) => LocalDb(sqlite3.open(path));
  factory LocalDb.inMemory() => LocalDb(sqlite3.openInMemory());

  final Database _db;

  void close() => _db.close();

  // ---- cache ----------------------------------------------------------------------------

  void putCache(String orgId, String key, Object? json, {DateTime? now}) {
    _db.execute('INSERT OR REPLACE INTO cache (org_id, key, json, synced_at) VALUES (?, ?, ?, ?)', [
      orgId,
      key,
      jsonEncode(json),
      (now ?? DateTime.now()).millisecondsSinceEpoch,
    ]);
  }

  CachedValue? getCache(String orgId, String key) {
    final rows = _db.select('SELECT json, synced_at FROM cache WHERE org_id = ? AND key = ?', [
      orgId,
      key,
    ]);
    if (rows.isEmpty) return null;
    return CachedValue(
      jsonDecode(rows.first['json'] as String),
      DateTime.fromMillisecondsSinceEpoch(rows.first['synced_at'] as int),
    );
  }

  /// Switching organization drops the cached data of every other organization (MOB-01).
  /// Device settings (org_id '') are kept.
  void clearCacheExcept(String? orgId) =>
      _db.execute("DELETE FROM cache WHERE org_id <> ? AND org_id <> ''", [orgId ?? '']);

  // ---- device settings (server URL, theme) ------------------------------------------------

  String? setting(String key) => getCache('', key)?.json as String?;
  void setSetting(String key, String value) => putCache('', key, value);

  /// Latest sync time of the jobs list, for the offline banner.
  DateTime? lastSyncedAt(String orgId) => getCache(orgId, 'jobs')?.syncedAt;

  // ---- outbox ---------------------------------------------------------------------------

  OutboxEntry enqueue({
    required String clientCommandId,
    required String organizationId,
    required OutboxType type,
    required String requestId,
    Map<String, dynamic> payload = const {},
    String? filePath,
    DateTime? now,
  }) {
    _db.execute(
      'INSERT INTO outbox (client_command_id, org_id, type, request_id, payload, file_path, '
      'status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
      [
        clientCommandId,
        organizationId,
        type.name.toUpperCase(),
        requestId,
        jsonEncode(payload),
        filePath,
        OutboxStatus.pending.name.toUpperCase(),
        (now ?? DateTime.now()).millisecondsSinceEpoch,
      ],
    );
    return _byCommandId(clientCommandId)!;
  }

  OutboxEntry? _byCommandId(String id) {
    final rows = _db.select('SELECT * FROM outbox WHERE client_command_id = ?', [id]);
    return rows.isEmpty ? null : _entry(rows.first);
  }

  OutboxEntry _entry(Row r) => OutboxEntry(
    id: r['id'] as int,
    clientCommandId: r['client_command_id'] as String,
    organizationId: r['org_id'] as String,
    type: OutboxType.values.firstWhere((t) => t.name.toUpperCase() == r['type']),
    requestId: r['request_id'] as String,
    payload: jsonDecode(r['payload'] as String) as Map<String, dynamic>,
    filePath: r['file_path'] as String?,
    status: OutboxStatus.values.firstWhere((s) => s.name.toUpperCase() == r['status']),
    createdAt: DateTime.fromMillisecondsSinceEpoch(r['created_at'] as int),
    attempts: r['attempts'] as int,
    lastError: r['last_error'] as String?,
    nextAttemptAt: r['next_attempt_at'] == null
        ? null
        : DateTime.fromMillisecondsSinceEpoch(r['next_attempt_at'] as int),
  );

  /// All entries of [orgId] (or of every organization when null), oldest first.
  List<OutboxEntry> outbox({String? orgId}) {
    final rows = orgId == null
        ? _db.select('SELECT * FROM outbox ORDER BY id')
        : _db.select('SELECT * FROM outbox WHERE org_id = ? ORDER BY id', [orgId]);
    return rows.map(_entry).toList();
  }

  int get outboxCount => (_db.select('SELECT COUNT(*) c FROM outbox').first['c'] as int);

  /// Entries that block logout (everything not yet confirmed by the server).
  int pendingCountForRequest(String requestId) =>
      _db.select('SELECT COUNT(*) c FROM outbox WHERE request_id = ?', [requestId]).first['c']
          as int;

  void setStatus(
    int id,
    OutboxStatus status, {
    String? error,
    bool countAttempt = false,
    DateTime? nextAttemptAt,
  }) {
    _db.execute(
      'UPDATE outbox SET status = ?, last_error = ?, attempts = attempts + ?, '
      'next_attempt_at = ? WHERE id = ?',
      [
        status.name.toUpperCase(),
        error,
        countAttempt ? 1 : 0,
        nextAttemptAt?.millisecondsSinceEpoch,
        id,
      ],
    );
  }

  /// A SENDING row left over from a killed process goes back to PENDING (MOB-06).
  void resetSending() =>
      _db.execute("UPDATE outbox SET status = 'PENDING' WHERE status = 'SENDING'");

  /// User chose Retry: back to PENDING, due immediately, same client_command_id.
  void requeue(int id) => _db.execute(
    "UPDATE outbox SET status = 'PENDING', next_attempt_at = NULL WHERE id = ?",
    [id],
  );

  void delete(int id) => _db.execute('DELETE FROM outbox WHERE id = ?', [id]);
}
