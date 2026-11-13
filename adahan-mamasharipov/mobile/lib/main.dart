import 'dart:io';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';

import 'app.dart';
import 'data/local_db.dart';
import 'data/session.dart';
import 'data/sync_service.dart';
import 'state/providers.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final docs = await getApplicationDocumentsDirectory();
  final db = LocalDb.open(p.join(docs.path, 'fixflow.db'));
  final holder = SessionHolder(SecureSessionStorage());
  await holder.restore();

  final container = ProviderContainer(
    retry: (_, _) => null, // failures are shown with a Retry button, never retried silently
    overrides: [
      sessionHolderProvider.overrideWithValue(holder),
      localDbProvider.overrideWithValue(db),
      filesDirProvider.overrideWithValue(Directory(p.join(docs.path, 'outbox'))),
    ],
  );
  // A row left in SENDING means the process died mid-request: send it again (MOB-06).
  SyncService(repo: container.read(repositoryProvider)).recoverAfterRestart();
  container.read(connectivityWatcherProvider);
  container.read(outboxProvider.notifier).syncNow(force: true); // sync on app start

  runApp(UncontrolledProviderScope(container: container, child: const FixFlowApp()));
}
