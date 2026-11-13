import 'package:material_ui/material_ui.dart';

import '../core/theme.dart';
import '../core/time.dart';
import '../data/models.dart';

/// Colour + icon + text pill; the meaning never relies on colour alone.
class TonePill extends StatelessWidget {
  const TonePill({super.key, required this.tone, required this.label, this.icon});
  final Tone tone;
  final String label;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    final c = toneColors(tone, Theme.of(context).brightness);
    return Semantics(
      label: label,
      excludeSemantics: true,
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: Gap.sm, vertical: Gap.xs),
        decoration: BoxDecoration(color: c.bg, borderRadius: BorderRadius.circular(999)),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (icon != null) ...[Icon(icon, size: 16, color: c.fg), const SizedBox(width: Gap.xs)],
            Flexible(
              child: Text(
                label,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: Theme.of(
                  context,
                ).textTheme.labelMedium?.copyWith(color: c.fg, fontWeight: FontWeight.w600),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class StatusMeta {
  const StatusMeta(this.label, this.tone, this.icon);
  final String label;
  final Tone tone;
  final IconData icon;
}

/// Same map as STATUS_META in the web panel.
StatusMeta statusMeta(RequestStatus s) => switch (s) {
  RequestStatus.submitted => const StatusMeta('Submitted', Tone.neutral, Icons.inbox_outlined),
  RequestStatus.triaged => const StatusMeta('Triaged', Tone.neutral, Icons.checklist),
  RequestStatus.scheduled => const StatusMeta('Scheduled', Tone.info, Icons.event_outlined),
  RequestStatus.accepted => const StatusMeta('Accepted', Tone.info, Icons.how_to_reg_outlined),
  RequestStatus.inProgress => const StatusMeta('In progress', Tone.info, Icons.build_outlined),
  RequestStatus.blocked => const StatusMeta('Blocked', Tone.warning, Icons.report_outlined),
  RequestStatus.reopened => const StatusMeta('Reopened', Tone.warning, Icons.replay),
  RequestStatus.completed => const StatusMeta(
    'Completed',
    Tone.success,
    Icons.check_circle_outline,
  ),
  RequestStatus.closed => const StatusMeta('Closed', Tone.neutral, Icons.archive_outlined),
  RequestStatus.canceled => const StatusMeta('Canceled', Tone.danger, Icons.block),
};

class StatusChip extends StatelessWidget {
  const StatusChip(this.status, {super.key});
  final RequestStatus status;
  @override
  Widget build(BuildContext context) {
    final m = statusMeta(status);
    return TonePill(tone: m.tone, label: m.label, icon: m.icon);
  }
}

class PriorityChip extends StatelessWidget {
  const PriorityChip(this.priority, {super.key});
  final Priority priority;
  @override
  Widget build(BuildContext context) {
    final (label, tone, icon) = switch (priority) {
      Priority.high => ('High', Tone.danger, Icons.arrow_upward),
      Priority.normal => ('Normal', Tone.neutral, Icons.remove),
      Priority.low => ('Low', Tone.neutral, Icons.arrow_downward),
    };
    return TonePill(tone: tone, label: label, icon: icon);
  }
}

class SlaChip extends StatelessWidget {
  const SlaChip(this.sla, {super.key});
  final Sla sla;

  @override
  Widget build(BuildContext context) {
    final r = sla.remainingMinutes;
    final view = switch (sla.status) {
      'ON_TRACK' => (r == null ? 'On track' : '${formatDuration(r)} left', Tone.success),
      'AT_RISK' => (r == null ? 'At risk' : '${formatDuration(r)} left', Tone.warning),
      'OVERDUE' => (r == null ? 'Overdue' : 'Overdue ${formatDuration(r)}', Tone.danger),
      'PAUSED' => ('SLA paused', Tone.info),
      'MET' => ('SLA met', Tone.success),
      'BREACHED' => ('SLA breached', Tone.danger),
      _ => null,
    };
    if (view == null) return const SizedBox.shrink();
    final icon = switch (sla.status) {
      'PAUSED' => Icons.pause_circle_outline,
      'OVERDUE' || 'BREACHED' => Icons.warning_amber,
      'MET' => Icons.check,
      _ => Icons.timer_outlined,
    };
    return TonePill(tone: view.$2, label: view.$1, icon: icon);
  }
}
