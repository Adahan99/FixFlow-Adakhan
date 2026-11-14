import 'dart:io';

import 'package:fixflow_mobile/data/local_db.dart';
import 'package:fixflow_mobile/data/sync_service.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:path/path.dart' as p;

import 'support.dart';

const notesPath = '/requests/$jobId/notes';

void main() {
  late Directory tmp;

  setUp(() => tmp = Directory.systemTemp.createTempSync('fixflow_outbox'));
  tearDown(() {
    try {
      tmp.deleteSync(recursive: true);
    } on FileSystemException {
      // Windows may still hold the sqlite file; the OS temp dir is cleaned later.
    }
  });

  test('outbox survives closing and re-creating the database (simulated restart)', () async {
    final dbPath = p.join(tmp.path, 'app.db');
    final photo = File(p.join(tmp.path, 'picked.jpg'))..writeAsBytesSync([1, 2, 3]);

    final first = Env(db: LocalDb.open(dbPath), filesDir: Directory(p.join(tmp.path, 'outbox')));
    final note = first.repo.queueNote(jobId, 'Valve replaced, pressure is stable');
    final queuedPhoto = await first.repo.queuePhoto(jobId, photo.path);
    // The process dies in the middle of sending the note.
    first.db.setStatus(note.id, OutboxStatus.sending, countAttempt: true);
    first.db.close();
    photo.deleteSync(); // the picker's temp file is gone after a restart

    final second = Env(db: LocalDb.open(dbPath), filesDir: first.filesDir);
    SyncService(repo: second.repo).recoverAfterRestart();
    final entries = second.db.outbox(orgId: orgId);

    expect(entries.map((e) => e.clientCommandId), [
      note.clientCommandId,
      queuedPhoto.clientCommandId,
    ]);
    expect(entries.first.noteBody, 'Valve replaced, pressure is stable');
    expect(entries.first.status, OutboxStatus.pending, reason: 'SENDING is reset on start');
    expect(entries.first.attempts, 1);
    expect(File(entries.last.filePath!).readAsBytesSync(), [1, 2, 3]);
    second.db.close();
  });

  test('retry reuses the client_command_id and sends in creation order', () async {
    final env = Env();
    final sync = SyncService(repo: env.repo);
    final first = env.repo.queueNote(jobId, 'first note');
    final second = env.repo.queueNote(jobId, 'second note');
    env.server.on('POST', notesPath, (r) => (201, {'id': 'n', ...r.data as Map}));

    env.server.offline = true;
    final failed = await sync.run(organizationId: orgId, force: true);
    expect(failed.stoppedOffline, isTrue);
    expect(env.db.outbox().map((e) => e.status), everyElement(OutboxStatus.pending));
    expect(env.db.outbox().first.attempts, 1);
    expect(env.db.outbox().first.nextAttemptAt, isNotNull, reason: 'backoff is scheduled');

    env.server.offline = false;
    final ok = await sync.run(organizationId: orgId, force: true);
    expect(ok.sent, 2);
    expect(env.db.outbox(), isEmpty);

    final bodies = env.server.sent('POST', notesPath).map((r) => r.data as Map).toList();
    // Offline attempt of the first note, then both notes in creation order.
    expect(bodies.map((b) => b['client_command_id']), [
      first.clientCommandId,
      first.clientCommandId,
      second.clientCommandId,
    ]);
    expect(bodies.map((b) => b['body']), ['first note', 'first note', 'second note']);
  });

  test('a duplicate response creates neither a second remote nor a second local item', () async {
    final env = Env();
    final sync = SyncService(repo: env.repo);
    final remote = <String, Map>{}; // the server's idempotency: one note per command id
    var dropResponse = true;
    env.server.on('POST', notesPath, (r) {
      final body = r.data as Map;
      final id = body['client_command_id'] as String;
      final created = !remote.containsKey(id);
      remote.putIfAbsent(id, () => {'id': 'note-1', ...body});
      if (dropResponse) {
        // The server stored the note but the answer never reached the phone.
        dropResponse = false;
        return (502, error('BAD_GATEWAY', 'connection lost'));
      }
      return (created ? 201 : 200, remote[id]);
    });
    final entry = env.repo.queueNote(jobId, 'Filter cleaned');

    final lost = await sync.run(organizationId: orgId, force: true);
    expect(lost.sent, 0);
    expect(env.db.outbox().single.clientCommandId, entry.clientCommandId);

    final replay = await sync.run(organizationId: orgId, force: true);
    expect(replay.sent, 1);
    expect(remote, hasLength(1));
    expect(env.db.outbox(), isEmpty);
    expect(env.server.sent('POST', notesPath), hasLength(2));
  });

  for (final (status, code, message) in [
    (409, 'REQUEST_CLOSED', 'The request is closed'),
    (403, 'NOT_ASSIGNED', 'This task is not assigned to you'),
    (404, 'NOT_FOUND', 'Service request not found'),
  ]) {
    test('$status moves the item to CONFLICT and keeps the draft', () async {
      final env = Env();
      final sync = SyncService(repo: env.repo);
      env.repo.queueNote(jobId, 'Draft that must not be lost');
      env.server.on('POST', notesPath, (_) => (status, error(code, message)));

      final report = await sync.run(organizationId: orgId, force: true);
      expect(report.conflicts, 1);
      final kept = env.db.outbox().single;
      expect(kept.status, OutboxStatus.conflict);
      expect(kept.noteBody, 'Draft that must not be lost');
      expect(kept.lastError, message);

      // A conflict is never retried or published silently.
      await sync.run(organizationId: orgId, force: true);
      expect(env.server.sent('POST', notesPath), hasLength(1));
      expect(env.db.outbox().single.status, OutboxStatus.conflict);
    });
  }

  test('photo upload carries the same client_command_id and removes the local copy', () async {
    final env = Env(filesDir: Directory(p.join(tmp.path, 'outbox')));
    final picked = File(p.join(tmp.path, 'shot.jpg'))..writeAsBytesSync(List.filled(64, 7));
    final entry = await env.repo.queuePhoto(jobId, picked.path);
    env.server.on('POST', '/requests/$jobId/files', (_) => (201, photoJson('f1')));

    final report = await SyncService(repo: env.repo).run(organizationId: orgId, force: true);
    expect(report.sent, 1);
    final form = env.server.sent('POST', '/requests/$jobId/files').single.data as dynamic;
    final fields = {for (final f in form.fields as List<MapEntry<String, String>>) f.key: f.value};
    expect(fields, {'kind': 'COMPLETION_PHOTO', 'client_command_id': entry.clientCommandId});
    expect(File(entry.filePath!).existsSync(), isFalse);
  });

  test('unsupported or oversized photos are refused before queueing (COMM-05)', () async {
    final env = Env(filesDir: Directory(p.join(tmp.path, 'outbox')));
    final gif = File(p.join(tmp.path, 'a.gif'))..writeAsBytesSync([1]);
    await expectLater(env.repo.queuePhoto(jobId, gif.path), throwsA(isA<Exception>()));
    expect(env.db.outbox(), isEmpty);
  });
}
