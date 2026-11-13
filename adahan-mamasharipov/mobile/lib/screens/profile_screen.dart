import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../core/theme.dart';
import '../state/providers.dart';
import '../ui/widgets.dart';

class ProfileScreen extends ConsumerWidget {
  const ProfileScreen({super.key});

  Future<void> _logout(BuildContext context, WidgetRef ref) async {
    final queued = ref.read(outboxProvider).length;
    final ok = await confirmSheet(
      context,
      title: 'Log out?',
      message: queued == 0
          ? 'Saved jobs are removed from this device.'
          : 'You have $queued unsent ${queued == 1 ? 'item' : 'items'} in the outbox. '
                'Logging out deletes ${queued == 1 ? 'it' : 'them'} permanently. '
                'Sync first to keep your work.',
      confirmLabel: queued == 0 ? 'Log out' : 'Log out and delete unsent items',
      destructive: true,
    );
    if (ok) await ref.read(authProvider.notifier).logout();
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(authProvider);
    final session = auth.session;
    if (session == null) return const SizedBox.shrink();
    final outbox = ref.watch(outboxProvider).length;
    final mode = ref.watch(themeModeProvider);
    final t = Theme.of(context);

    return ListView(
      padding: const EdgeInsets.all(Gap.lg),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(Gap.lg),
            child: Row(
              children: [
                CircleAvatar(
                  radius: 28,
                  child: Text(
                    session.user.fullName.isEmpty ? '?' : session.user.fullName[0].toUpperCase(),
                    style: t.textTheme.titleLarge,
                  ),
                ),
                const SizedBox(width: Gap.lg),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(session.user.fullName, style: t.textTheme.titleLarge),
                      Text(session.user.email),
                      const SizedBox(height: Gap.xs),
                      Text(
                        '${auth.membership?.organizationName ?? ''} · Technician',
                        style: t.textTheme.bodyMedium?.copyWith(
                          color: t.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
        const SizedBox(height: Gap.md),
        Card(
          clipBehavior: Clip.antiAlias,
          child: Column(
            children: [
              ListTile(
                key: const Key('profile-outbox'),
                minVerticalPadding: Gap.lg,
                leading: const Icon(Icons.outbox_outlined),
                title: const Text('Outbox'),
                subtitle: Text(outbox == 0 ? 'Everything is synced' : '$outbox waiting to be sent'),
                trailing: outbox == 0
                    ? const Icon(Icons.chevron_right)
                    : Badge.count(count: outbox),
                onTap: () => context.push('/outbox'),
              ),
              const Divider(height: 1),
              ListTile(
                minVerticalPadding: Gap.lg,
                leading: const Icon(Icons.event_available_outlined),
                title: const Text('Availability'),
                subtitle: const Text('Weekly hours and time off'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => context.push('/availability'),
              ),
              if (session.memberships.length > 1) ...[
                const Divider(height: 1),
                ListTile(
                  minVerticalPadding: Gap.lg,
                  leading: const Icon(Icons.apartment_outlined),
                  title: const Text('Switch organization'),
                  subtitle: Text(auth.membership?.organizationName ?? ''),
                  trailing: const Icon(Icons.chevron_right),
                  onTap: () => context.push('/org'),
                ),
              ],
            ],
          ),
        ),
        const SizedBox(height: Gap.md),
        SectionCard(
          title: 'Appearance',
          child: SizedBox(
            width: double.infinity,
            child: SegmentedButton<ThemeMode>(
              showSelectedIcon: false,
              segments: const [
                ButtonSegment(value: ThemeMode.system, label: Text('System')),
                ButtonSegment(value: ThemeMode.light, label: Text('Light')),
                ButtonSegment(value: ThemeMode.dark, label: Text('Dark')),
              ],
              selected: {mode},
              onSelectionChanged: (s) => ref.read(themeModeProvider.notifier).set(s.first),
            ),
          ),
        ),
        const SizedBox(height: Gap.md),
        SectionCard(
          title: 'Server',
          trailing: IconButton(
            tooltip: 'Copy server URL',
            icon: const Icon(Icons.copy),
            onPressed: () => copyToClipboard(context, session.serverUrl, 'Server URL'),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(session.serverUrl),
              const SizedBox(height: Gap.xs),
              Text(
                'Time zone: ${auth.zone}. To use another server, log out and change it under '
                'Advanced on the sign-in screen.',
                style: t.textTheme.bodySmall?.copyWith(color: t.colorScheme.onSurfaceVariant),
              ),
            ],
          ),
        ),
        const SizedBox(height: Gap.xl),
        OutlinedButton.icon(
          key: const Key('profile-logout'),
          style: OutlinedButton.styleFrom(foregroundColor: t.colorScheme.error),
          onPressed: () => _logout(context, ref),
          icon: const Icon(Icons.logout),
          label: const Text('Log out'),
        ),
      ],
    );
  }
}
