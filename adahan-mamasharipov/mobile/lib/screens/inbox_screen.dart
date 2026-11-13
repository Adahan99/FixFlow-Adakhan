import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../core/theme.dart';
import '../core/time.dart';
import '../data/api_client.dart';
import '../data/models.dart';
import '../state/providers.dart';
import '../ui/async_body.dart';
import '../ui/widgets.dart';

/// Notifications of the signed-in technician. Unread ones are highlighted; a tap marks the
/// notification read (once the server confirms) and opens its job.
class InboxScreen extends ConsumerWidget {
  const InboxScreen({super.key});

  Future<void> _open(BuildContext context, WidgetRef ref, AppNotification n) async {
    if (n.unread) {
      try {
        await ref.read(repositoryProvider).markRead(n.id);
        ref.invalidate(inboxProvider);
        ref.invalidate(unreadCountProvider);
      } on ApiException catch (e) {
        if (context.mounted && !e.isNetwork) showSnack(context, e.message);
      }
    }
    if (n.requestId != null && context.mounted) {
      context.push('/job/${n.requestId}');
    }
  }

  Future<void> _readAll(BuildContext context, WidgetRef ref) async {
    try {
      await ref.read(repositoryProvider).markAllRead();
      ref.invalidate(inboxProvider);
      ref.invalidate(unreadCountProvider);
    } on ApiException catch (e) {
      if (context.mounted) {
        showSnack(context, e.isNetwork ? 'Requires connection' : e.message);
      }
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final zone = ref.watch(authProvider).zone;
    final online = ref.watch(onlineProvider);
    final t = Theme.of(context);
    return RefreshIndicator(
      onRefresh: () async {
        ref.invalidate(unreadCountProvider);
        try {
          ref.invalidate(inboxProvider);
          await ref.read(inboxProvider.future);
        } on Object {
          // shown by the error state
        }
      },
      child: AsyncBody(
        value: ref.watch(inboxProvider),
        onRetry: () => ref.invalidate(inboxProvider),
        builder: (loaded) {
          final items = loaded.value;
          if (items.isEmpty) {
            return LayoutBuilder(
              builder: (_, c) => SingleChildScrollView(
                physics: const AlwaysScrollableScrollPhysics(),
                child: SizedBox(
                  height: c.maxHeight,
                  child: const EmptyView(
                    icon: Icons.notifications_none,
                    title: 'No notifications',
                    message: 'New assignments and changes to your jobs appear here.',
                  ),
                ),
              ),
            );
          }
          final unread = items.where((n) => n.unread).length;
          return ListView.separated(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(Gap.lg, Gap.sm, Gap.lg, Gap.xl),
            itemCount: items.length + 1,
            separatorBuilder: (_, _) => const SizedBox(height: Gap.sm),
            itemBuilder: (context, i) {
              if (i == 0) {
                return Row(
                  children: [
                    Expanded(
                      child: Text(
                        unread == 0 ? 'All caught up' : '$unread unread',
                        style: t.textTheme.titleSmall,
                      ),
                    ),
                    TextButton(
                      onPressed: unread > 0 && online ? () => _readAll(context, ref) : null,
                      child: const Text('Mark all read'),
                    ),
                  ],
                );
              }
              final n = items[i - 1];
              return Card(
                color: n.unread ? t.colorScheme.primaryContainer.withValues(alpha: 0.45) : null,
                clipBehavior: Clip.antiAlias,
                child: Semantics(
                  label: n.unread ? 'Unread' : null,
                  child: ListTile(
                    minVerticalPadding: Gap.md,
                    leading: Icon(
                      n.unread ? Icons.mark_email_unread_outlined : Icons.drafts_outlined,
                      color: n.unread ? t.colorScheme.primary : t.colorScheme.onSurfaceVariant,
                    ),
                    title: Text(
                      n.title,
                      style: TextStyle(fontWeight: n.unread ? FontWeight.w700 : FontWeight.w400),
                    ),
                    subtitle: Text('${n.body}\n${formatOrgDateTime(n.createdAt, zone)}'),
                    trailing: n.requestId == null ? null : const Icon(Icons.chevron_right),
                    onTap: () => _open(context, ref, n),
                  ),
                ),
              );
            },
          );
        },
      ),
    );
  }
}
