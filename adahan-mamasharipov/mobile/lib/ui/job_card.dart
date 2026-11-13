import 'package:material_ui/material_ui.dart';

import '../core/theme.dart';
import '../core/time.dart';
import '../data/models.dart';
import 'chips.dart';
import 'widgets.dart';

/// Job list card: visit time first and large, then title, address and a chip row.
class JobCard extends StatelessWidget {
  const JobCard({
    super.key,
    required this.job,
    required this.zone,
    required this.onTap,
    this.timeOnly = false,
    this.prominent = false,
    this.caption,
    this.pendingCount = 0,
    this.hasConflict = false,
  });

  final RequestSummary job;
  final String zone;
  final VoidCallback onTap;

  /// Today's list shows "09:00–11:00"; other lists include the date.
  final bool timeOnly;

  /// The pinned current / next job.
  final bool prominent;
  final String? caption;
  final int pendingCount;
  final bool hasConflict;

  String get _time {
    final start = job.visitStart;
    if (start == null) return 'Not scheduled';
    if (!timeOnly) return formatWindow(start, job.visitEnd, zone);
    final end = job.visitEnd;
    return end == null
        ? formatOrgTime(start, zone)
        : '${formatOrgTime(start, zone)}–${formatOrgTime(end, zone)}';
  }

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    final scheme = t.colorScheme;
    final timeStyle = (prominent ? t.textTheme.headlineSmall : t.textTheme.titleLarge)?.copyWith(
      fontWeight: FontWeight.w700,
      fontFeatures: const [FontFeature.tabularFigures()],
    );
    return Card(
      color: prominent ? scheme.primaryContainer.withValues(alpha: 0.45) : null,
      shape: prominent
          ? RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(12),
              side: BorderSide(color: scheme.primary, width: 1.5),
            )
          : null,
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.all(Gap.lg),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (caption != null) ...[
                Text(
                  caption!.toUpperCase(),
                  style: t.textTheme.labelMedium?.copyWith(
                    color: scheme.primary,
                    fontWeight: FontWeight.w700,
                    letterSpacing: 0.8,
                  ),
                ),
                const SizedBox(height: Gap.xs),
              ],
              Text(_time, style: timeStyle),
              const SizedBox(height: Gap.xs),
              Text(
                job.title,
                maxLines: 2,
                overflow: TextOverflow.ellipsis,
                style: t.textTheme.titleMedium,
              ),
              const SizedBox(height: Gap.xs),
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Padding(
                    padding: const EdgeInsets.only(top: 2),
                    child: Icon(Icons.place_outlined, size: 16, color: scheme.onSurfaceVariant),
                  ),
                  const SizedBox(width: Gap.xs),
                  Expanded(
                    child: Text(
                      '${job.propertyName} · ${job.propertyAddress}',
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                      style: t.textTheme.bodyMedium?.copyWith(color: scheme.onSurfaceVariant),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: Gap.md),
              Wrap(
                spacing: Gap.sm,
                runSpacing: Gap.sm,
                children: [
                  StatusChip(job.status),
                  PriorityChip(job.priority),
                  if (job.sla.status != null) SlaChip(job.sla),
                  if (hasConflict) const PendingSyncBadge(conflict: true),
                  if (pendingCount > 0) PendingSyncBadge(count: pendingCount),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
