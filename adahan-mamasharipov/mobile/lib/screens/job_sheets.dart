import 'dart:async';

import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/theme.dart';
import '../core/time.dart';
import '../data/api_client.dart';
import '../data/models.dart';
import '../data/repository.dart';
import '../state/providers.dart';
import '../ui/widgets.dart';

const minSummaryLength = 20; // LIFE-05, same limit as the server

String _sheetError(Object e) => e is ApiException
    ? (e.isNetwork ? 'No connection. Nothing was changed — try again.' : e.message)
    : 'Unexpected error. Try again.';

/// Free-text note. It goes to the outbox, so it also works offline (MOB-05).
class AddNoteSheet extends StatefulWidget {
  const AddNoteSheet({super.key, required this.online});
  final bool online;

  @override
  State<AddNoteSheet> createState() => _AddNoteSheetState();
}

class _AddNoteSheetState extends State<AddNoteSheet> {
  final _text = TextEditingController();

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final ok = _text.text.trim().isNotEmpty;
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        TextField(
          key: const Key('note-text'),
          controller: _text,
          autofocus: true,
          minLines: 3,
          maxLines: 6,
          maxLength: 3000,
          textCapitalization: TextCapitalization.sentences,
          onChanged: (_) => setState(() {}),
          decoration: const InputDecoration(
            labelText: 'Note',
            hintText: 'What did you find or do?',
            alignLabelWithHint: true,
          ),
        ),
        if (!widget.online)
          Padding(
            padding: const EdgeInsets.only(bottom: Gap.md),
            child: Text(
              'You are offline. The note is saved on this device and sent when the '
              'connection is back.',
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ),
        FilledButton(
          key: const Key('note-save'),
          onPressed: ok ? () => Navigator.pop(context, _text.text.trim()) : null,
          child: Text(widget.online ? 'Add note' : 'Save for sync'),
        ),
      ],
    );
  }
}

/// One required text field + submit: decline reason, blocker, resolution note (LIFE-03/04).
/// The sheet stays open with an inline error until the server accepts the change.
class ReasonSheet extends StatefulWidget {
  const ReasonSheet({
    super.key,
    required this.label,
    required this.hint,
    required this.confirmLabel,
    required this.onSubmit,
    this.explanation,
    this.destructive = false,
  });

  final String label;
  final String hint;
  final String confirmLabel;
  final String? explanation;
  final bool destructive;
  final Future<void> Function(String reason) onSubmit;

  @override
  State<ReasonSheet> createState() => _ReasonSheetState();
}

class _ReasonSheetState extends State<ReasonSheet> {
  final _text = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.onSubmit(_text.text.trim());
      if (mounted) Navigator.pop(context, true);
    } on Object catch (e) {
      if (mounted) setState(() => _error = _sheetError(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final ok = _text.text.trim().isNotEmpty && !_busy;
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (widget.explanation != null) ...[
          Text(widget.explanation!),
          const SizedBox(height: Gap.md),
        ],
        TextField(
          key: const Key('reason-text'),
          controller: _text,
          autofocus: true,
          minLines: 2,
          maxLines: 5,
          maxLength: 2000,
          textCapitalization: TextCapitalization.sentences,
          onChanged: (_) => setState(() {}),
          decoration: InputDecoration(
            labelText: widget.label,
            hintText: widget.hint,
            helperText: 'Required',
            alignLabelWithHint: true,
          ),
        ),
        if (_error != null) ...[InlineError(_error!), const SizedBox(height: Gap.md)],
        FilledButton(
          key: const Key('reason-submit'),
          style: widget.destructive
              ? FilledButton.styleFrom(
                  backgroundColor: scheme.error,
                  foregroundColor: scheme.onError,
                )
              : null,
          onPressed: ok ? _submit : null,
          child: Text(_busy ? 'Sending…' : widget.confirmLabel),
        ),
        const SizedBox(height: Gap.sm),
        OutlinedButton(
          onPressed: _busy ? null : () => Navigator.pop(context, false),
          child: const Text('Cancel'),
        ),
      ],
    );
  }
}

/// Completion (LIFE-05): summary of at least 20 characters, at least one synced completion
/// photo and a confirmation that materials are recorded. The button only enables when all three
/// hold; the server still makes the final decision.
class CompleteSheet extends StatefulWidget {
  const CompleteSheet({
    super.key,
    required this.detail,
    required this.online,
    required this.pendingPhotos,
    required this.onSubmit,
  });

  final RequestDetail detail;
  final bool online;

  /// Photos still in the outbox: they do not count until the server has them.
  final int pendingPhotos;
  final Future<void> Function(String summary) onSubmit;

  @override
  State<CompleteSheet> createState() => _CompleteSheetState();
}

class _CompleteSheetState extends State<CompleteSheet> {
  final _summary = TextEditingController();
  bool _materialsConfirmed = false;
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _summary.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await widget.onSubmit(_summary.text.trim());
      if (mounted) Navigator.pop(context, true);
    } on Object catch (e) {
      if (mounted) setState(() => _error = _sheetError(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    final d = widget.detail;
    final length = _summary.text.trim().length;
    final summaryOk = length >= minSummaryLength;
    final photos = d.completionPhotoCount;
    final photosOk = photos >= 1;
    final valid = summaryOk && photosOk && _materialsConfirmed && widget.online && !_busy;

    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        TextField(
          key: const Key('complete-summary'),
          controller: _summary,
          minLines: 3,
          maxLines: 6,
          maxLength: 3000,
          textCapitalization: TextCapitalization.sentences,
          onChanged: (_) => setState(() {}),
          decoration: InputDecoration(
            labelText: 'Work summary',
            hintText: 'What was done and the result',
            alignLabelWithHint: true,
            counterText: summaryOk
                ? '$length characters'
                : '$length / $minSummaryLength characters minimum',
          ),
        ),
        const SizedBox(height: Gap.sm),
        _Requirement(
          ok: summaryOk,
          text: summaryOk
              ? 'Summary is long enough'
              : 'Summary needs ${minSummaryLength - length} more '
                    '${minSummaryLength - length == 1 ? 'character' : 'characters'}',
        ),
        _Requirement(
          ok: photosOk,
          text: photosOk
              ? '$photos completion ${photos == 1 ? 'photo' : 'photos'} uploaded'
              : widget.pendingPhotos > 0
              ? 'At least 1 photo required — ${widget.pendingPhotos} still waiting to sync'
              : 'At least 1 completion photo required — add it in Photos',
        ),
        const SizedBox(height: Gap.sm),
        Text('Materials used', style: t.textTheme.titleSmall),
        const SizedBox(height: Gap.xs),
        if (d.materials.isEmpty)
          Text(
            'No materials recorded for this job.',
            style: t.textTheme.bodyMedium?.copyWith(color: t.colorScheme.onSurfaceVariant),
          )
        else
          for (final m in d.materials)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 2),
              child: Row(
                children: [
                  Expanded(child: Text('${m.itemName} × ${m.quantity}')),
                  MoneyText(m.totalTyiyn, 'KGS'),
                ],
              ),
            ),
        CheckboxListTile(
          key: const Key('complete-materials'),
          contentPadding: EdgeInsets.zero,
          controlAffinity: ListTileControlAffinity.leading,
          value: _materialsConfirmed,
          onChanged: (v) => setState(() => _materialsConfirmed = v ?? false),
          title: const Text('All materials I used are recorded'),
        ),
        if (!widget.online)
          const Padding(
            padding: EdgeInsets.only(bottom: Gap.md),
            child: InlineError('Requires connection. Completing a job cannot be queued.'),
          ),
        if (_error != null) ...[InlineError(_error!), const SizedBox(height: Gap.md)],
        FilledButton.icon(
          key: const Key('complete-submit'),
          onPressed: valid ? _submit : null,
          icon: const Icon(Icons.check_circle_outline),
          label: Text(_busy ? 'Completing…' : 'Complete job'),
        ),
      ],
    );
  }
}

class _Requirement extends StatelessWidget {
  const _Requirement({required this.ok, required this.text});
  final bool ok;
  final String text;

  @override
  Widget build(BuildContext context) {
    final c = toneColors(ok ? Tone.success : Tone.warning, Theme.of(context).brightness).fg;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(ok ? Icons.check_circle : Icons.radio_button_unchecked, size: 20, color: c),
          const SizedBox(width: Gap.sm),
          Expanded(child: Text(text)),
        ],
      ),
    );
  }
}

/// Pick a stock item and a quantity (INV-03/04). Online only; a 409 INSUFFICIENT_STOCK is shown
/// inline and changes nothing.
class AddMaterialSheet extends ConsumerStatefulWidget {
  const AddMaterialSheet({super.key, required this.requestId});
  final String requestId;

  @override
  ConsumerState<AddMaterialSheet> createState() => _AddMaterialSheetState();
}

class _AddMaterialSheetState extends ConsumerState<AddMaterialSheet> {
  Timer? _debounce;
  List<InventoryItem>? _items;
  String? _loadError;
  InventoryItem? _selected;
  int _quantity = 1;

  /// Created once per (item, quantity) submit and reused when that same submit is retried.
  String? _commandId;
  bool _busy = false;
  String? _error;

  Repository get _repo => ref.read(repositoryProvider);

  @override
  void initState() {
    super.initState();
    _load('');
  }

  @override
  void dispose() {
    _debounce?.cancel();
    super.dispose();
  }

  Future<void> _load(String query) async {
    setState(() => _loadError = null);
    try {
      final items = await _repo.inventory(query.trim());
      if (!mounted) return;
      setState(() {
        _items = items;
        final sel = _selected;
        if (sel != null) {
          _selected = items.where((i) => i.id == sel.id).firstOrNull ?? sel;
        }
      });
    } on Object catch (e) {
      if (mounted) setState(() => _loadError = _sheetError(e));
    }
  }

  void _setQuantity(int q) => setState(() {
    _quantity = q;
    _commandId = null;
    _error = null;
  });

  Future<void> _submit() async {
    final item = _selected!;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await _repo.useMaterial(widget.requestId, item.id, _quantity, _commandId ??= newCommandId());
      if (mounted) Navigator.pop(context, true);
    } on ApiException catch (e) {
      if (!mounted) return;
      if (e.code == 'INSUFFICIENT_STOCK') {
        setState(() => _error = 'Not enough stock. Nothing was written off. ${e.message}');
        await _load('');
      } else {
        setState(() => _error = _sheetError(e));
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    final sel = _selected;
    final items = _items;
    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (sel == null) ...[
          TextField(
            key: const Key('material-search'),
            decoration: const InputDecoration(
              hintText: 'Search by name or code',
              prefixIcon: Icon(Icons.search),
            ),
            onChanged: (v) {
              _debounce?.cancel();
              _debounce = Timer(const Duration(milliseconds: 300), () => _load(v));
            },
          ),
          const SizedBox(height: Gap.sm),
          if (_loadError != null)
            InlineError(_loadError!)
          else if (items == null)
            const Padding(
              padding: EdgeInsets.all(Gap.xl),
              child: Center(child: CircularProgressIndicator()),
            )
          else if (items.isEmpty)
            const Padding(
              padding: EdgeInsets.all(Gap.xl),
              child: Text('No items found', textAlign: TextAlign.center),
            )
          else
            ConstrainedBox(
              constraints: const BoxConstraints(maxHeight: 320),
              child: ListView.builder(
                shrinkWrap: true,
                itemCount: items.length,
                itemBuilder: (_, i) {
                  final item = items[i];
                  final out = item.quantity <= 0;
                  return ListTile(
                    contentPadding: EdgeInsets.zero,
                    enabled: !out,
                    title: Text(item.name),
                    subtitle: Text(
                      out
                          ? '${item.code} · Out of stock'
                          : '${item.code} · In stock: ${item.quantity} ${item.unit}',
                    ),
                    trailing: const Icon(Icons.chevron_right),
                    onTap: () => setState(() {
                      _selected = item;
                      _quantity = 1;
                      _commandId = null;
                      _error = null;
                    }),
                  );
                },
              ),
            ),
        ] else ...[
          ListTile(
            contentPadding: EdgeInsets.zero,
            title: Text(sel.name),
            subtitle: Text('In stock: ${sel.quantity} ${sel.unit}'),
            trailing: TextButton(
              onPressed: _busy ? null : () => setState(() => _selected = null),
              child: const Text('Change'),
            ),
          ),
          const SizedBox(height: Gap.sm),
          Row(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              IconButton.filledTonal(
                tooltip: 'Decrease quantity',
                iconSize: 28,
                onPressed: _quantity > 1 && !_busy ? () => _setQuantity(_quantity - 1) : null,
                icon: const Icon(Icons.remove),
              ),
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: Gap.xl),
                child: Text(
                  '$_quantity ${sel.unit}',
                  key: const Key('material-quantity'),
                  style: t.textTheme.headlineSmall,
                ),
              ),
              IconButton.filledTonal(
                tooltip: 'Increase quantity',
                iconSize: 28,
                onPressed: _quantity < sel.quantity && !_busy
                    ? () => _setQuantity(_quantity + 1)
                    : null,
                icon: const Icon(Icons.add),
              ),
            ],
          ),
          const SizedBox(height: Gap.lg),
          if (_error != null) ...[InlineError(_error!), const SizedBox(height: Gap.md)],
          FilledButton(
            key: const Key('material-submit'),
            onPressed: _busy || sel.quantity < _quantity ? null : _submit,
            child: Text(_busy ? 'Saving…' : 'Add material'),
          ),
        ],
      ],
    );
  }
}

/// Used by the timeline and time-off lists.
String rangeText(DateTime start, DateTime end, String zone) =>
    '${formatOrgDateTime(start, zone)} – ${formatOrgDateTime(end, zone)}';
