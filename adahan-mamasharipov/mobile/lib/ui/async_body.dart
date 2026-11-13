import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/theme.dart';
import '../data/api_client.dart';
import '../state/providers.dart';
import 'widgets.dart';

/// Text a screen shows for a failed load.
String errorMessage(Object error) => switch (error) {
  ApiException(kind: ApiErrorKind.network) =>
    "Can't reach the server and there is no saved copy of this data yet.",
  ApiException(kind: ApiErrorKind.forbidden) => "You don't have access to this.",
  ApiException(kind: ApiErrorKind.notFound) => 'This item is no longer available to you.',
  ApiException(kind: ApiErrorKind.unauthorized) => 'Your session has expired. Sign in again.',
  ApiException(:final message) => message,
  _ => 'Unexpected error. Try again.',
};

bool isForbidden(Object error) =>
    error is ApiException &&
    (error.kind == ApiErrorKind.forbidden || error.kind == ApiErrorKind.notFound);

/// The one loading / error / data switch used by every screen (MOB-03), so the states look the
/// same everywhere. Previous data stays visible while a refresh is running.
class AsyncBody<T> extends StatelessWidget {
  const AsyncBody({
    super.key,
    required this.value,
    required this.onRetry,
    required this.builder,
    this.errorExtra,
  });

  final AsyncValue<T> value;
  final VoidCallback onRetry;
  final Widget Function(T data) builder;

  /// Shown under the error (e.g. unsent drafts of a job that is no longer accessible).
  final Widget? errorExtra;

  @override
  Widget build(BuildContext context) {
    return value.when(
      skipLoadingOnRefresh: true,
      skipLoadingOnReload: true,
      data: builder,
      loading: () => const LoadingSkeleton(),
      error: (error, _) {
        final view = ErrorView(
          message: errorMessage(error),
          forbidden: isForbidden(error),
          onRetry: onRetry,
        );
        if (errorExtra == null) return view;
        return ListView(
          padding: const EdgeInsets.all(Gap.lg),
          children: [
            SizedBox(height: 280, child: view),
            errorExtra!,
          ],
        );
      },
    );
  }
}

/// Grey placeholder cards shown while the first load is running.
class LoadingSkeleton extends StatelessWidget {
  const LoadingSkeleton({super.key, this.items = 4});
  final int items;

  @override
  Widget build(BuildContext context) {
    final c = Theme.of(context).colorScheme.surfaceContainerHighest;
    Widget bar(double width, double height) => Container(
      width: width,
      height: height,
      decoration: BoxDecoration(color: c, borderRadius: BorderRadius.circular(6)),
    );
    return Semantics(
      label: 'Loading',
      child: ListView.separated(
        physics: const NeverScrollableScrollPhysics(),
        padding: const EdgeInsets.all(Gap.lg),
        itemCount: items,
        separatorBuilder: (_, _) => const SizedBox(height: Gap.md),
        itemBuilder: (_, _) => Card(
          child: Padding(
            padding: const EdgeInsets.all(Gap.lg),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                bar(120, 20),
                const SizedBox(height: Gap.md),
                bar(220, 16),
                const SizedBox(height: Gap.sm),
                bar(160, 14),
                const SizedBox(height: Gap.md),
                Row(
                  children: [
                    bar(84, 24),
                    const SizedBox(width: Gap.sm),
                    bar(64, 24),
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Thin offline banner, visible on every signed-in screen while the server is unreachable.
class OfflineBannerSlot extends ConsumerWidget {
  const OfflineBannerSlot({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    if (ref.watch(onlineProvider)) return const SizedBox.shrink();
    ref.watch(jobsProvider); // re-read the sync time after each load
    return OfflineBanner(
      syncedAt: ref.watch(repositoryProvider).lastSyncedAt,
      zone: ref.watch(authProvider).zone,
    );
  }
}
