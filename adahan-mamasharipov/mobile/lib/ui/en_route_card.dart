import 'package:material_ui/material_ui.dart';

import '../core/theme.dart';
import '../core/time.dart';
import 'widgets.dart';

const _etaChoices = [10, 20, 30, 45];

/// "On my way": the technician tells the customer they are heading to the visit, with an ETA.
/// Needs a connection; the caller shows the result only after the server confirmed.
class EnRouteCard extends StatefulWidget {
  const EnRouteCard({
    super.key,
    required this.announcedAt,
    required this.announcedEta,
    required this.zone,
    required this.online,
    required this.onSend,
  });

  final DateTime? announcedAt;
  final int? announcedEta;
  final String zone;
  final bool online;
  final Future<void> Function(int etaMinutes) onSend;

  @override
  State<EnRouteCard> createState() => _EnRouteCardState();
}

class _EnRouteCardState extends State<EnRouteCard> {
  int _eta = 20;
  bool _busy = false;

  Future<void> _send() async {
    setState(() => _busy = true);
    try {
      await widget.onSend(_eta);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    final sent = widget.announcedAt != null;
    return SectionCard(
      title: 'On my way',
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (sent) ...[
            Row(
              children: [
                Icon(Icons.check_circle, color: t.colorScheme.primary, size: 20),
                const SizedBox(width: Gap.sm),
                Expanded(
                  child: Text(
                    'Customer notified at ${formatOrgTime(widget.announcedAt!, widget.zone)}, '
                    'arriving in about ${widget.announcedEta} min',
                    key: const Key('en-route-status'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: Gap.md),
            Text('Running late or early? Update the time:', style: t.textTheme.bodySmall),
          ] else
            const Text('Let the customer know you are heading to them and when to expect you.'),
          const SizedBox(height: Gap.sm),
          Wrap(
            spacing: Gap.sm,
            children: [
              for (final m in _etaChoices)
                ChoiceChip(
                  key: Key('eta-$m'),
                  label: Text('$m min'),
                  selected: _eta == m,
                  onSelected: _busy ? null : (_) => setState(() => _eta = m),
                ),
            ],
          ),
          const SizedBox(height: Gap.md),
          SizedBox(
            width: double.infinity,
            child: FilledButton.tonalIcon(
              key: const Key('en-route'),
              onPressed: widget.online && !_busy ? _send : null,
              icon: _busy
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.directions_car),
              label: Text(sent ? 'Update ETA' : 'I am on my way'),
            ),
          ),
          if (!widget.online)
            Padding(
              padding: const EdgeInsets.only(top: Gap.xs),
              child: Text('Requires connection', style: t.textTheme.bodySmall),
            ),
        ],
      ),
    );
  }
}
