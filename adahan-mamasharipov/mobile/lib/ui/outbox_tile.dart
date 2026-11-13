import 'dart:io';

import 'package:material_ui/material_ui.dart';

import '../core/theme.dart';
import '../core/time.dart';
import '../data/local_db.dart';
import 'widgets.dart';

/// One queued note or photo (MOB-05/07): what it is, when it was queued, its sync state and the
/// actions that state allows. Used in the job screen and in the Outbox.
class OutboxItemTile extends StatelessWidget {
  const OutboxItemTile({
    super.key,
    required this.entry,
    required this.zone,
    required this.onRetry,
    required this.onDiscard,
    this.jobTitle,
  });

  final OutboxEntry entry;
  final String zone;
  final VoidCallback onRetry;
  final VoidCallback onDiscard;

  /// Shown in the Outbox, where items of several jobs are mixed.
  final String? jobTitle;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    final scheme = t.colorScheme;
    final isNote = entry.type == OutboxType.note;
    final conflict = entry.status == OutboxStatus.conflict;
    final failed = entry.status == OutboxStatus.failed;
    final tone = toneColors(conflict || failed ? Tone.danger : Tone.warning, t.brightness);
    final (stateLabel, stateIcon) = switch (entry.status) {
      OutboxStatus.pending => ('Pending sync', Icons.cloud_upload_outlined),
      OutboxStatus.sending => ('Sending…', Icons.sync),
      OutboxStatus.failed => ('Not sent', Icons.error_outline),
      OutboxStatus.conflict => ('Sync conflict', Icons.sync_problem),
    };
    final reason = switch (entry.status) {
      OutboxStatus.conflict =>
        'Not published: ${entry.lastError ?? 'the job changed on the server'}. '
            'Your draft is kept on this device.',
      OutboxStatus.failed => entry.lastError ?? 'The server rejected this item.',
      _ => entry.attempts > 0 && entry.lastError != null ? 'Last try: ${entry.lastError}' : null,
    };

    return Container(
      key: Key('outbox-${entry.clientCommandId}'),
      decoration: BoxDecoration(
        border: Border.all(color: tone.fg.withValues(alpha: 0.5)),
        borderRadius: BorderRadius.circular(12),
        color: tone.bg.withValues(alpha: 0.35),
      ),
      padding: const EdgeInsets.all(Gap.md),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(stateIcon, size: 18, color: tone.fg),
              const SizedBox(width: Gap.sm),
              Expanded(
                child: Text(
                  '$stateLabel · ${isNote ? 'Note' : 'Photo'}',
                  style: t.textTheme.labelLarge?.copyWith(color: tone.fg),
                ),
              ),
              Text(
                'Queued ${formatOrgDateTime(entry.createdAt.toUtc(), zone)}',
                style: t.textTheme.bodySmall?.copyWith(color: scheme.onSurfaceVariant),
              ),
            ],
          ),
          if (jobTitle != null) ...[
            const SizedBox(height: Gap.xs),
            Text(
              jobTitle!,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: t.textTheme.bodySmall?.copyWith(color: scheme.onSurfaceVariant),
            ),
          ],
          const SizedBox(height: Gap.sm),
          if (isNote)
            Text(entry.noteBody)
          else if (entry.filePath != null)
            ClipRRect(
              borderRadius: BorderRadius.circular(8),
              child: Image.file(
                File(entry.filePath!),
                height: 120,
                width: 120,
                fit: BoxFit.cover,
                semanticLabel: 'Queued photo',
                errorBuilder: (_, _, _) => const SizedBox(
                  height: 120,
                  width: 120,
                  child: Icon(Icons.broken_image_outlined),
                ),
              ),
            ),
          if (reason != null) ...[
            const SizedBox(height: Gap.sm),
            Text(reason, style: t.textTheme.bodySmall?.copyWith(color: tone.fg)),
          ],
          const SizedBox(height: Gap.xs),
          Wrap(
            spacing: Gap.sm,
            children: [
              if (!conflict && entry.status != OutboxStatus.sending)
                TextButton.icon(
                  onPressed: onRetry,
                  icon: const Icon(Icons.refresh),
                  label: const Text('Retry'),
                ),
              if (conflict && isNote)
                TextButton.icon(
                  onPressed: () => copyToClipboard(context, entry.noteBody, 'Note text'),
                  icon: const Icon(Icons.copy),
                  label: const Text('Copy text'),
                ),
              if (entry.status != OutboxStatus.sending)
                TextButton.icon(
                  onPressed: () async {
                    final ok = await confirmSheet(
                      context,
                      title: conflict ? 'Discard this draft?' : 'Delete this item?',
                      message: isNote
                          ? 'The note exists only on this device and will be lost.'
                          : 'The photo exists only in this queue and will be removed from it.',
                      confirmLabel: conflict ? 'Discard' : 'Delete',
                      destructive: true,
                    );
                    if (ok) onDiscard();
                  },
                  icon: const Icon(Icons.delete_outline),
                  label: Text(conflict ? 'Discard' : 'Delete'),
                ),
            ],
          ),
        ],
      ),
    );
  }
}
