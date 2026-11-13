import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../core/theme.dart';
import '../state/providers.dart';

/// Shown after login when the account is a technician in several organizations, and from the
/// profile to switch. Switching drops the other organization's cached data (AUTH-03).
class OrgPickerScreen extends ConsumerWidget {
  const OrgPickerScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(authProvider);
    final memberships = auth.session?.memberships ?? const [];
    final t = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Choose organization')),
      body: ListView.separated(
        padding: const EdgeInsets.all(Gap.lg),
        itemCount: memberships.length + 1,
        separatorBuilder: (_, _) => const SizedBox(height: Gap.md),
        itemBuilder: (context, i) {
          if (i == 0) {
            return Text(
              'You work as a technician in more than one organization. Jobs, notifications and '
              'the outbox are kept separately for each.',
              style: t.textTheme.bodyMedium?.copyWith(color: t.colorScheme.onSurfaceVariant),
            );
          }
          final m = memberships[i - 1];
          final active = m.organizationId == auth.orgId;
          return Card(
            clipBehavior: Clip.antiAlias,
            child: ListTile(
              minVerticalPadding: Gap.lg,
              leading: const Icon(Icons.apartment_outlined),
              title: Text(m.organizationName),
              subtitle: Text('Technician · ${m.timezone}'),
              trailing: Icon(active ? Icons.check_circle : Icons.chevron_right),
              onTap: () async {
                await ref.read(authProvider.notifier).selectOrganization(m.organizationId);
                ref.read(outboxProvider.notifier).syncNow(force: true);
                if (context.mounted) context.go('/');
              },
            ),
          );
        },
      ),
    );
  }
}
