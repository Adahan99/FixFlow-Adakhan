import 'package:material_ui/material_ui.dart';

import '../core/theme.dart';
import '../data/models.dart';

class ActionMeta {
  const ActionMeta(this.label, this.icon);
  final String label;
  final IconData icon;
}

/// Labels for the server's technician actions (LIFE-01). Nothing else is ever offered.
const actionMeta = <String, ActionMeta>{
  'accept': ActionMeta('Accept job', Icons.how_to_reg_outlined),
  'start': ActionMeta('Start work', Icons.play_arrow),
  'complete': ActionMeta('Complete job', Icons.check_circle_outline),
  'unblock': ActionMeta('Resume work', Icons.play_circle_outline),
  'decline': ActionMeta('Decline job', Icons.undo),
  'block': ActionMeta('Report a blocker', Icons.report_outlined),
};

const _primaryOrder = ['accept', 'start', 'complete', 'unblock'];

/// The single next step, taken from the server's `allowed_actions` (LIFE-09).
AllowedAction? primaryActionOf(RequestDetail d) {
  for (final name in _primaryOrder) {
    final a = d.action(name);
    if (a != null) return a;
  }
  return null;
}

/// Other technician actions the server allows, for the overflow menu.
List<AllowedAction> secondaryActionsOf(RequestDetail d) => [
  for (final a in d.allowedActions)
    if (!_primaryOrder.contains(a.action) && actionMeta.containsKey(a.action)) a,
];

/// One full-width button pinned to the bottom of the job screen. When [disabledReason] is set
/// the button is disabled and the reason is shown above it.
class PrimaryActionBar extends StatelessWidget {
  const PrimaryActionBar({
    super.key,
    required this.label,
    required this.icon,
    required this.onPressed,
    this.disabledReason,
    this.busy = false,
  });

  final String label;
  final IconData icon;
  final VoidCallback? onPressed;
  final String? disabledReason;
  final bool busy;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    final enabled = onPressed != null && disabledReason == null && !busy;
    return Material(
      color: t.colorScheme.surface,
      child: SafeArea(
        top: false,
        child: Container(
          decoration: BoxDecoration(
            border: Border(top: BorderSide(color: t.colorScheme.outlineVariant)),
          ),
          padding: const EdgeInsets.fromLTRB(Gap.lg, Gap.md, Gap.lg, Gap.md),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (disabledReason != null) ...[
                Row(
                  children: [
                    Icon(Icons.info_outline, size: 18, color: t.colorScheme.onSurfaceVariant),
                    const SizedBox(width: Gap.sm),
                    Expanded(
                      child: Text(
                        disabledReason!,
                        style: t.textTheme.bodySmall?.copyWith(
                          color: t.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: Gap.sm),
              ],
              FilledButton.icon(
                key: const Key('primary-action'),
                style: FilledButton.styleFrom(
                  minimumSize: const Size.fromHeight(56),
                  textStyle: t.textTheme.titleMedium,
                ),
                onPressed: enabled ? onPressed : null,
                icon: busy
                    ? const SizedBox(
                        width: 20,
                        height: 20,
                        child: CircularProgressIndicator(strokeWidth: 2),
                      )
                    : Icon(icon),
                label: Text(label),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
