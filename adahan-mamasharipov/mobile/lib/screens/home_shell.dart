import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../state/providers.dart';
import '../ui/async_body.dart';
import 'inbox_screen.dart';
import 'jobs_screen.dart';
import 'profile_screen.dart';

/// Signed-in home: Jobs / Inbox / Profile behind a bottom NavigationBar.
class HomeShell extends ConsumerStatefulWidget {
  const HomeShell({super.key});

  @override
  ConsumerState<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends ConsumerState<HomeShell> {
  int _index = 0;

  @override
  Widget build(BuildContext context) {
    final unread = ref.watch(unreadCountProvider).value ?? 0;
    final outbox = ref.watch(outboxProvider).length;
    return Scaffold(
      appBar: AppBar(title: Text(const ['Jobs', 'Inbox', 'Profile'][_index])),
      body: Column(
        children: [
          const OfflineBannerSlot(),
          Expanded(
            child: IndexedStack(
              index: _index,
              children: const [JobsScreen(), InboxScreen(), ProfileScreen()],
            ),
          ),
        ],
      ),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _index,
        onDestinationSelected: (i) {
          setState(() => _index = i);
          if (i == 1) ref.invalidate(inboxProvider);
        },
        destinations: [
          const NavigationDestination(
            icon: Icon(Icons.assignment_outlined),
            selectedIcon: Icon(Icons.assignment),
            label: 'Jobs',
          ),
          NavigationDestination(
            icon: Badge.count(
              count: unread,
              isLabelVisible: unread > 0,
              child: const Icon(Icons.inbox_outlined),
            ),
            selectedIcon: const Icon(Icons.inbox),
            label: 'Inbox',
          ),
          NavigationDestination(
            icon: Badge.count(
              count: outbox,
              isLabelVisible: outbox > 0,
              child: const Icon(Icons.person_outline),
            ),
            selectedIcon: const Icon(Icons.person),
            label: 'Profile',
          ),
        ],
      ),
    );
  }
}
