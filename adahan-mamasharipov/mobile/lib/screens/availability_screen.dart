import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/theme.dart';
import '../core/time.dart';
import '../state/providers.dart';
import '../ui/async_body.dart';
import '../ui/widgets.dart';
import 'job_sheets.dart' show rangeText;

/// Read-only weekly availability and time off; both are managed by the dispatcher.
class AvailabilityScreen extends ConsumerWidget {
  const AvailabilityScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final zone = ref.watch(authProvider).zone;
    final t = Theme.of(context);
    final muted = t.textTheme.bodyMedium?.copyWith(color: t.colorScheme.onSurfaceVariant);
    return Scaffold(
      appBar: AppBar(title: const Text('Availability')),
      body: Column(
        children: [
          const OfflineBannerSlot(),
          Expanded(
            child: RefreshIndicator(
              onRefresh: () async {
                try {
                  ref.invalidate(availabilityProvider);
                  await ref.read(availabilityProvider.future);
                } on Object {
                  // shown by the error state
                }
              },
              child: AsyncBody(
                value: ref.watch(availabilityProvider),
                onRetry: () => ref.invalidate(availabilityProvider),
                builder: (loaded) {
                  final data = loaded.value;
                  return ListView(
                    physics: const AlwaysScrollableScrollPhysics(),
                    padding: const EdgeInsets.all(Gap.lg),
                    children: [
                      SectionCard(
                        title: 'Weekly hours',
                        child: Column(
                          children: [
                            for (var day = 0; day < 7; day++)
                              Padding(
                                padding: const EdgeInsets.symmetric(vertical: Gap.xs),
                                child: Row(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Expanded(child: Text(weekdayNames[day])),
                                    Text(
                                      () {
                                        final slots =
                                            data.weekly.where((i) => i.weekday == day).toList()
                                              ..sort((a, b) => a.startTime.compareTo(b.startTime));
                                        return slots.isEmpty
                                            ? 'Not working'
                                            : slots
                                                  .map((i) => '${i.startTime}–${i.endTime}')
                                                  .join('\n');
                                      }(),
                                      textAlign: TextAlign.end,
                                      style: const TextStyle(
                                        fontFeatures: [FontFeature.tabularFigures()],
                                      ),
                                    ),
                                  ],
                                ),
                              ),
                            const SizedBox(height: Gap.sm),
                            Align(
                              alignment: Alignment.centerLeft,
                              child: Text('Times are in $zone.', style: muted),
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: Gap.md),
                      SectionCard(
                        title: 'Time off',
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            if (data.timeOff.isEmpty) Text('No time off planned.', style: muted),
                            for (final off in data.timeOff)
                              Padding(
                                padding: const EdgeInsets.symmetric(vertical: Gap.xs),
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    Text(rangeText(off.startAt, off.endAt, zone)),
                                    if (off.reason != null && off.reason!.isNotEmpty)
                                      Text(off.reason!, style: muted),
                                  ],
                                ),
                              ),
                          ],
                        ),
                      ),
                      const SizedBox(height: Gap.md),
                      Text(
                        'To change your hours or request time off, contact your dispatcher.',
                        style: muted,
                      ),
                    ],
                  );
                },
              ),
            ),
          ),
        ],
      ),
    );
  }
}
