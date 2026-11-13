import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/theme.dart';
import '../data/local_db.dart';
import '../state/providers.dart';
import '../ui/async_body.dart';
import '../ui/outbox_tile.dart';
import '../ui/widgets.dart';

/// Everything written on this device that the server has not confirmed yet (MOB-05..07).
class OutboxScreen extends ConsumerStatefulWidget {
  const OutboxScreen({super.key});

  @override
  ConsumerState<OutboxScreen> createState() => _OutboxScreenState();
}

class _OutboxScreenState extends ConsumerState<OutboxScreen> {
  bool _syncing = false;

  Future<void> _sync() async {
    setState(() => _syncing = true);
    final report = await ref.read(outboxProvider.notifier).syncNow(force: true);
    if (!mounted) return;
    setState(() => _syncing = false);
    if (report == null) return;
    showSnack(
      context,
      report.stoppedOffline
          ? "Can't reach the server. Items stay queued."
          : report.conflicts + report.failed > 0
          ? '${report.sent} sent, ${report.conflicts + report.failed} need attention'
          : report.sent == 0
          ? 'Nothing to send'
          : '${report.sent} sent',
    );
  }

  @override
  Widget build(BuildContext context) {
    final entries = ref.watch(outboxProvider);
    final zone = ref.watch(authProvider).zone;
    final titles = {
      for (final j in ref.watch(jobsProvider).value?.value ?? const []) j.id: j.title,
    };
    final outbox = ref.read(outboxProvider.notifier);
    final sendable = entries.any(
      (e) => e.status == OutboxStatus.pending || e.status == OutboxStatus.failed,
    );

    return Scaffold(
      appBar: AppBar(title: const Text('Outbox')),
      body: Column(
        children: [
          const OfflineBannerSlot(),
          Expanded(
            child: entries.isEmpty
                ? const EmptyView(
                    icon: Icons.cloud_done_outlined,
                    title: 'Everything is synced',
                    message: 'Notes and photos you add offline wait here until they are sent.',
                  )
                : ListView.separated(
                    padding: const EdgeInsets.all(Gap.lg),
                    itemCount: entries.length,
                    separatorBuilder: (_, _) => const SizedBox(height: Gap.md),
                    itemBuilder: (_, i) {
                      final e = entries[i];
                      return OutboxItemTile(
                        entry: e,
                        zone: zone,
                        jobTitle: titles[e.requestId] ?? 'Job no longer in your list',
                        onRetry: () => outbox.retry(e),
                        onDiscard: () => outbox.discard(e),
                      );
                    },
                  ),
          ),
        ],
      ),
      bottomNavigationBar: entries.isEmpty
          ? null
          : SafeArea(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(Gap.lg, Gap.sm, Gap.lg, Gap.md),
                child: FilledButton.icon(
                  key: const Key('sync-now'),
                  onPressed: _syncing || !sendable ? null : _sync,
                  icon: const Icon(Icons.sync),
                  label: Text(_syncing ? 'Syncing…' : 'Sync now'),
                ),
              ),
            ),
    );
  }
}
