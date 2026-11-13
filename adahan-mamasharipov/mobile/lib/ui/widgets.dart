import 'package:material_ui/material_ui.dart';
import 'package:flutter/services.dart';

import '../core/theme.dart';
import '../core/time.dart';

/// Titled outlined card used for every section of the job detail.
class SectionCard extends StatelessWidget {
  const SectionCard({super.key, required this.title, required this.child, this.trailing});
  final String title;
  final Widget child;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(Gap.lg),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Semantics(
                    header: true,
                    child: Text(title, style: Theme.of(context).textTheme.titleMedium),
                  ),
                ),
                ?trailing,
              ],
            ),
            const SizedBox(height: Gap.md),
            child,
          ],
        ),
      ),
    );
  }
}

class EmptyView extends StatelessWidget {
  const EmptyView({super.key, required this.icon, required this.title, this.message});
  final IconData icon;
  final String title;
  final String? message;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(Gap.xl),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: 48, color: t.colorScheme.outline),
            const SizedBox(height: Gap.md),
            Text(title, style: t.textTheme.titleMedium, textAlign: TextAlign.center),
            if (message != null) ...[
              const SizedBox(height: Gap.sm),
              Text(
                message!,
                textAlign: TextAlign.center,
                style: t.textTheme.bodyMedium?.copyWith(color: t.colorScheme.onSurfaceVariant),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class ErrorView extends StatelessWidget {
  const ErrorView({super.key, required this.message, this.onRetry, this.forbidden = false});
  final String message;
  final VoidCallback? onRetry;
  final bool forbidden;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return Center(
      child: SingleChildScrollView(
        padding: const EdgeInsets.all(Gap.xl),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              forbidden ? Icons.lock_outline : Icons.error_outline,
              size: 48,
              color: t.colorScheme.error,
            ),
            const SizedBox(height: Gap.md),
            Text(forbidden ? 'No access' : 'Something went wrong', style: t.textTheme.titleMedium),
            const SizedBox(height: Gap.sm),
            Text(message, textAlign: TextAlign.center),
            if (onRetry != null) ...[
              const SizedBox(height: Gap.lg),
              FilledButton.icon(
                onPressed: onRetry,
                icon: const Icon(Icons.refresh),
                label: const Text('Retry'),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class LoadingView extends StatelessWidget {
  const LoadingView({super.key});
  @override
  Widget build(BuildContext context) => const Center(child: CircularProgressIndicator());
}

/// "Offline — data synced at 14:32" (MOB-03).
class OfflineBanner extends StatelessWidget {
  const OfflineBanner({super.key, required this.syncedAt, required this.zone});
  final DateTime? syncedAt;
  final String zone;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    final text = syncedAt == null
        ? 'Offline — no synced data yet'
        : 'Offline — data synced at ${formatOrgTime(syncedAt!.toUtc(), zone)}';
    return Semantics(
      liveRegion: true,
      child: Material(
        color: t.colorScheme.tertiaryContainer,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: Gap.lg, vertical: Gap.md),
          child: Row(
            children: [
              Icon(Icons.cloud_off, size: 20, color: t.colorScheme.onTertiaryContainer),
              const SizedBox(width: Gap.md),
              Expanded(
                child: Text(text, style: TextStyle(color: t.colorScheme.onTertiaryContainer)),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// "Pending sync" marker for items that exist only on this device (MOB-05).
class PendingSyncBadge extends StatelessWidget {
  const PendingSyncBadge({super.key, this.count, this.conflict = false});
  final int? count;
  final bool conflict;

  @override
  Widget build(BuildContext context) {
    final text = conflict
        ? 'Sync conflict'
        : (count == null ? 'Pending sync' : '$count pending sync');
    final c = toneColors(conflict ? Tone.danger : Tone.warning, Theme.of(context).brightness);
    return Semantics(
      label: text,
      excludeSemantics: true,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: Gap.sm, vertical: Gap.xs),
        decoration: BoxDecoration(color: c.bg, borderRadius: BorderRadius.circular(999)),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(
              conflict ? Icons.sync_problem : Icons.cloud_upload_outlined,
              size: 16,
              color: c.fg,
            ),
            const SizedBox(width: Gap.xs),
            Flexible(
              child: Text(
                text,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: Theme.of(context).textTheme.labelMedium?.copyWith(color: c.fg),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

const _tabular = [FontFeature.tabularFigures()];

class MoneyText extends StatelessWidget {
  const MoneyText(this.minorUnits, this.currency, {super.key, this.style});
  final int minorUnits;
  final String currency;
  final TextStyle? style;

  @override
  Widget build(BuildContext context) => Text(
    formatMoney(minorUnits, currency),
    style: (style ?? Theme.of(context).textTheme.bodyMedium)?.copyWith(fontFeatures: _tabular),
  );
}

class DateTimeText extends StatelessWidget {
  const DateTimeText(this.value, {super.key, required this.zone, this.style});
  final DateTime value;
  final String zone;
  final TextStyle? style;

  @override
  Widget build(BuildContext context) => Text(
    formatOrgDateTime(value, zone),
    style: (style ?? Theme.of(context).textTheme.bodyMedium)?.copyWith(fontFeatures: _tabular),
  );
}

/// Asks before a destructive or irreversible step. Returns true when confirmed.
Future<bool> confirmSheet(
  BuildContext context, {
  required String title,
  required String message,
  required String confirmLabel,
  bool destructive = false,
}) async {
  final result = await showModalBottomSheet<bool>(
    context: context,
    showDragHandle: true,
    isScrollControlled: true,
    builder: (ctx) => SafeArea(
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(Gap.lg, 0, Gap.lg, Gap.lg),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(title, style: Theme.of(ctx).textTheme.titleLarge),
            const SizedBox(height: Gap.sm),
            Text(message),
            const SizedBox(height: Gap.lg),
            FilledButton(
              style: destructive
                  ? FilledButton.styleFrom(
                      backgroundColor: Theme.of(ctx).colorScheme.error,
                      foregroundColor: Theme.of(ctx).colorScheme.onError,
                    )
                  : null,
              onPressed: () => Navigator.pop(ctx, true),
              child: Text(confirmLabel),
            ),
            const SizedBox(height: Gap.sm),
            OutlinedButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          ],
        ),
      ),
    ),
  );
  return result ?? false;
}

Future<void> copyToClipboard(BuildContext context, String text, String what) async {
  await Clipboard.setData(ClipboardData(text: text));
  if (context.mounted) showSnack(context, '$what copied');
}

void showSnack(BuildContext context, String message) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(message)));
}

/// Error text shown inside a form or sheet, next to the control that caused it.
class InlineError extends StatelessWidget {
  const InlineError(this.message, {super.key});
  final String message;

  @override
  Widget build(BuildContext context) {
    final c = toneColors(Tone.danger, Theme.of(context).brightness);
    return Semantics(
      liveRegion: true,
      child: Container(
        padding: const EdgeInsets.all(Gap.md),
        decoration: BoxDecoration(color: c.bg, borderRadius: BorderRadius.circular(8)),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.error_outline, size: 20, color: c.fg),
            const SizedBox(width: Gap.sm),
            Expanded(
              child: Text(message, style: TextStyle(color: c.fg)),
            ),
          ],
        ),
      ),
    );
  }
}

/// Standard bottom sheet for quick input: drag handle, title, keyboard-aware padding.
Future<T?> showInputSheet<T>(BuildContext context, {required String title, required Widget child}) {
  return showModalBottomSheet<T>(
    context: context,
    showDragHandle: true,
    isScrollControlled: true,
    useSafeArea: true,
    builder: (ctx) => Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(ctx).bottom),
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(Gap.lg, 0, Gap.lg, Gap.lg),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Semantics(header: true, child: Text(title, style: Theme.of(ctx).textTheme.titleLarge)),
            const SizedBox(height: Gap.md),
            child,
          ],
        ),
      ),
    ),
  );
}
