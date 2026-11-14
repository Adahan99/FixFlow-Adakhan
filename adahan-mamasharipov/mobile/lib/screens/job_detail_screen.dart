import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:image_picker/image_picker.dart';
import 'package:url_launcher/url_launcher.dart';

import '../core/theme.dart';
import '../core/time.dart';
import '../data/api_client.dart';
import '../data/local_db.dart';
import '../data/models.dart';
import '../data/repository.dart';
import '../state/providers.dart';
import '../ui/async_body.dart';
import '../ui/chips.dart';
import '../ui/en_route_card.dart';
import '../ui/outbox_tile.dart';
import '../ui/primary_action_bar.dart';
import '../ui/widgets.dart';
import 'job_sheets.dart';

const requiresConnection = 'Requires connection';

/// Statuses in which the assigned technician still works on the job and may add evidence.
const _activeStatuses = {
  RequestStatus.scheduled,
  RequestStatus.accepted,
  RequestStatus.inProgress,
  RequestStatus.blocked,
};

class JobDetailScreen extends ConsumerStatefulWidget {
  const JobDetailScreen({super.key, required this.jobId});
  final String jobId;

  @override
  ConsumerState<JobDetailScreen> createState() => _JobDetailScreenState();
}

class _JobDetailScreenState extends ConsumerState<JobDetailScreen> {
  bool _busy = false;

  String get _id => widget.jobId;
  Repository get _repo => ref.read(repositoryProvider);

  void _reload() {
    ref.invalidate(jobDetailProvider(_id));
    ref.invalidate(jobsProvider);
  }

  Future<void> _refresh() async {
    await ref.read(outboxProvider.notifier).syncNow(force: true);
    try {
      ref.invalidate(jobDetailProvider(_id));
      await ref.read(jobDetailProvider(_id).future);
    } on Object {
      // shown by the error state
    }
  }

  /// Accept / Start: one tap, success is announced only after the server confirmed (MOB-03).
  Future<void> _direct(AllowedAction a, String done) async {
    setState(() => _busy = true);
    try {
      await _repo.transition(_id, a.toStatus!);
      if (mounted) showSnack(context, done);
    } on ApiException catch (e) {
      if (mounted) {
        showSnack(context, e.isNetwork ? 'No connection. Nothing was changed.' : e.message);
      }
    } finally {
      _reload();
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _run(AllowedAction a, RequestDetail d) async {
    switch (a.action) {
      case 'accept':
        await _direct(a, 'Job accepted');
      case 'start':
        await _direct(a, 'Work started');
      case 'complete':
        final pending = ref
            .read(outboxProvider)
            .where((e) => e.requestId == _id && e.type == OutboxType.photo)
            .length;
        final ok = await showInputSheet<bool>(
          context,
          title: 'Complete job',
          child: Consumer(
            builder: (_, ref, _) => CompleteSheet(
              detail: d,
              online: ref.watch(onlineProvider),
              pendingPhotos: pending,
              onSubmit: (summary) =>
                  _repo.transition(_id, a.toStatus!, summary: summary, materialsConfirmed: true),
            ),
          ),
        );
        if (ok == true) _after('Job completed');
      case 'block':
        await _reason(
          a,
          title: 'Report a blocker',
          label: 'What is blocking the work?',
          hint: 'Missing part, no access, unsafe conditions…',
          confirm: 'Mark as blocked',
          done: 'Job marked as blocked',
        );
      case 'unblock':
        await _reason(
          a,
          title: 'Resume work',
          label: 'How was the blocker resolved?',
          hint: 'Part delivered, access granted…',
          confirm: 'Resume work',
          done: 'Work resumed',
        );
      case 'decline':
        await _reason(
          a,
          title: 'Decline this job?',
          explanation:
              'The job returns to the dispatcher for reassignment and disappears from your '
              'list. This cannot be undone from the app.',
          label: 'Reason for declining',
          hint: 'Why can you not take this job?',
          confirm: 'Decline job',
          done: 'Job declined',
          destructive: true,
          leave: true,
        );
    }
  }

  Future<void> _reason(
    AllowedAction a, {
    required String title,
    required String label,
    required String hint,
    required String confirm,
    required String done,
    String? explanation,
    bool destructive = false,
    bool leave = false,
  }) async {
    final ok = await showInputSheet<bool>(
      context,
      title: title,
      child: ReasonSheet(
        label: label,
        hint: hint,
        confirmLabel: confirm,
        explanation: explanation,
        destructive: destructive,
        onSubmit: (reason) => _repo.transition(_id, a.toStatus!, reason: reason),
      ),
    );
    if (ok == true) _after(done, leave: leave);
  }

  void _after(String message, {bool leave = false}) {
    if (!mounted) return;
    showSnack(context, message);
    if (leave) {
      ref.invalidate(jobsProvider);
      context.pop();
    } else {
      _reload();
    }
  }

  Future<void> _addNote(bool online) async {
    final text = await showInputSheet<String>(
      context,
      title: 'Add note',
      child: AddNoteSheet(online: online),
    );
    if (text == null || text.isEmpty) return;
    ref.read(outboxProvider.notifier).addNote(_id, text);
    await ref.read(outboxProvider.notifier).syncNow(force: true);
  }

  Future<void> _addPhoto() async {
    final source = await showModalBottomSheet<ImageSource>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            ListTile(
              minVerticalPadding: Gap.lg,
              leading: const Icon(Icons.photo_camera_outlined),
              title: const Text('Take a photo'),
              onTap: () => Navigator.pop(ctx, ImageSource.camera),
            ),
            ListTile(
              minVerticalPadding: Gap.lg,
              leading: const Icon(Icons.photo_library_outlined),
              title: const Text('Choose from gallery'),
              onTap: () => Navigator.pop(ctx, ImageSource.gallery),
            ),
          ],
        ),
      ),
    );
    if (source == null) return;
    try {
      // Downscaled and re-encoded by the picker: a sane upload size on mobile data.
      final picked = await ImagePicker().pickImage(
        source: source,
        maxWidth: 2000,
        maxHeight: 2000,
        imageQuality: 82,
      );
      if (picked == null) return;
      await ref.read(outboxProvider.notifier).addPhoto(_id, picked.path);
      await ref.read(outboxProvider.notifier).syncNow(force: true);
    } on PhotoRejected catch (e) {
      if (mounted) showSnack(context, e.message);
    } on Exception {
      if (mounted) {
        showSnack(context, 'Could not get the photo. Check the camera permission.');
      }
    }
  }

  /// "On my way": the customer is told only after the server confirmed.
  Future<void> _enRoute(int eta) async {
    try {
      await _repo.announceEnRoute(_id, eta);
      _after('Customer notified: on my way, about $eta min');
    } on ApiException catch (e) {
      if (mounted) {
        showSnack(context, e.isNetwork ? 'No connection. Nobody was notified.' : e.message);
      }
    }
  }

  Future<void> _addMaterial() async {
    final ok = await showInputSheet<bool>(
      context,
      title: 'Add material',
      child: AddMaterialSheet(requestId: _id),
    );
    if (ok == true) _after('Material recorded');
  }

  @override
  Widget build(BuildContext context) {
    final value = ref.watch(jobDetailProvider(_id));
    final online = ref.watch(onlineProvider);
    final zone = ref.watch(authProvider).zone;
    final queued = ref.watch(outboxProvider).where((e) => e.requestId == _id).toList();
    final detail = value.hasError ? null : value.value?.value;
    final primary = detail == null ? null : primaryActionOf(detail);
    final secondary = detail == null ? const <AllowedAction>[] : secondaryActionsOf(detail);

    return Scaffold(
      appBar: AppBar(
        title: const Text('Job'),
        actions: [
          if (secondary.isNotEmpty)
            PopupMenuButton<AllowedAction>(
              tooltip: 'More actions',
              onSelected: (a) => _run(a, detail!),
              itemBuilder: (_) => [
                for (final a in secondary)
                  PopupMenuItem(
                    value: a,
                    enabled: online && !_busy,
                    child: ListTile(
                      contentPadding: EdgeInsets.zero,
                      leading: Icon(actionMeta[a.action]!.icon),
                      title: Text(actionMeta[a.action]!.label),
                      subtitle: online ? null : const Text(requiresConnection),
                    ),
                  ),
              ],
            ),
        ],
      ),
      body: Column(
        children: [
          const OfflineBannerSlot(),
          Expanded(
            child: RefreshIndicator(
              onRefresh: _refresh,
              child: AsyncBody(
                value: value,
                onRetry: () => ref.invalidate(jobDetailProvider(_id)),
                // The job may be gone (reassigned / closed) while drafts for it are still here.
                errorExtra: queued.isEmpty ? null : _QueuedList(entries: queued, zone: zone),
                builder: (loaded) => _JobBody(
                  detail: loaded.value,
                  zone: zone,
                  online: online,
                  queued: queued,
                  onAddNote: () => _addNote(online),
                  onAddPhoto: _addPhoto,
                  onAddMaterial: _addMaterial,
                  onEnRoute: _enRoute,
                ),
              ),
            ),
          ),
        ],
      ),
      bottomNavigationBar: primary == null
          ? null
          : PrimaryActionBar(
              label: actionMeta[primary.action]!.label,
              icon: actionMeta[primary.action]!.icon,
              busy: _busy,
              disabledReason: !online
                  ? requiresConnection
                  : primary.action == 'start'
                  ? detail!.startBlockedReason
                  : null,
              onPressed: () => _run(primary, detail!),
            ),
    );
  }
}

class _QueuedList extends ConsumerWidget {
  const _QueuedList({required this.entries, required this.zone});
  final List<OutboxEntry> entries;
  final String zone;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final outbox = ref.read(outboxProvider.notifier);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final e in entries)
          Padding(
            padding: const EdgeInsets.only(top: Gap.sm),
            child: OutboxItemTile(
              entry: e,
              zone: zone,
              onRetry: () => outbox.retry(e),
              onDiscard: () => outbox.discard(e),
            ),
          ),
      ],
    );
  }
}

class _JobBody extends StatelessWidget {
  const _JobBody({
    required this.detail,
    required this.zone,
    required this.online,
    required this.queued,
    required this.onAddNote,
    required this.onAddPhoto,
    required this.onAddMaterial,
    required this.onEnRoute,
  });

  final RequestDetail detail;
  final String zone;
  final bool online;
  final List<OutboxEntry> queued;
  final VoidCallback onAddNote;
  final VoidCallback onAddPhoto;
  final VoidCallback onAddMaterial;
  final Future<void> Function(int etaMinutes) onEnRoute;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    final muted = t.textTheme.bodyMedium?.copyWith(color: t.colorScheme.onSurfaceVariant);
    final s = detail.summary;
    final active = _activeStatuses.contains(s.status);
    final queuedNotes = queued.where((e) => e.type == OutboxType.note).toList();
    final queuedPhotos = queued.where((e) => e.type == OutboxType.photo).toList();
    final estimate = detail.estimates.isEmpty
        ? null
        : detail.estimates.reduce((a, b) => a.version >= b.version ? a : b);
    final address = '${s.propertyName}, ${s.propertyAddress}';

    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(Gap.lg, Gap.sm, Gap.lg, Gap.xl),
      children: [
        // ---- header ----------------------------------------------------------------------
        Text(s.title, style: t.textTheme.headlineSmall),
        const SizedBox(height: Gap.xs),
        Text(s.categoryName, style: muted),
        const SizedBox(height: Gap.md),
        Wrap(
          spacing: Gap.sm,
          runSpacing: Gap.sm,
          children: [
            StatusChip(s.status),
            PriorityChip(s.priority),
            if (s.sla.status != null) SlaChip(s.sla),
          ],
        ),
        const SizedBox(height: Gap.md),
        Row(
          children: [
            Icon(Icons.schedule, color: t.colorScheme.primary),
            const SizedBox(width: Gap.sm),
            Expanded(
              child: Text(
                s.visitStart == null
                    ? 'Visit not scheduled'
                    : formatWindow(s.visitStart!, s.visitEnd, zone),
                style: t.textTheme.titleMedium?.copyWith(
                  fontFeatures: const [FontFeature.tabularFigures()],
                ),
              ),
            ),
          ],
        ),
        if (s.status == RequestStatus.scheduled || s.status == RequestStatus.accepted) ...[
          const SizedBox(height: Gap.lg),
          EnRouteCard(
            announcedAt: detail.enRouteAt,
            announcedEta: detail.enRouteEtaMinutes,
            zone: zone,
            online: online,
            onSend: onEnRoute,
          ),
        ],
        const SizedBox(height: Gap.lg),

        // ---- location --------------------------------------------------------------------
        SectionCard(
          title: 'Location',
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(s.propertyName, style: t.textTheme.titleSmall),
              Text(s.propertyAddress),
              const SizedBox(height: Gap.md),
              Wrap(
                spacing: Gap.sm,
                runSpacing: Gap.sm,
                children: [
                  FilledButton.tonalIcon(
                    style: FilledButton.styleFrom(minimumSize: const Size(64, 48)),
                    onPressed: () async {
                      // geo: intent — handled by whatever maps app is installed; no API key.
                      final uri = Uri.parse('geo:0,0?q=${Uri.encodeComponent(address)}');
                      var opened = false;
                      try {
                        opened = await launchUrl(uri);
                      } on Exception {
                        opened = false;
                      }
                      if (!opened && context.mounted) {
                        showSnack(context, 'No maps app is installed. Address copied instead.');
                        await copyToClipboard(context, address, 'Address');
                      }
                    },
                    icon: const Icon(Icons.map_outlined),
                    label: const Text('Open in Maps'),
                  ),
                  OutlinedButton.icon(
                    onPressed: () => copyToClipboard(context, address, 'Address'),
                    icon: const Icon(Icons.copy),
                    label: const Text('Copy address'),
                  ),
                ],
              ),
              if (detail.accessInstructions.trim().isNotEmpty) ...[
                const Divider(height: Gap.xl),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(Icons.key_outlined, size: 20, color: t.colorScheme.onSurfaceVariant),
                    const SizedBox(width: Gap.sm),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text('Access instructions', style: t.textTheme.labelLarge),
                          const SizedBox(height: 2),
                          Text(detail.accessInstructions),
                        ],
                      ),
                    ),
                  ],
                ),
              ],
            ],
          ),
        ),
        const SizedBox(height: Gap.md),

        if (detail.assetName != null) ...[
          SectionCard(
            title: 'Asset',
            child: Row(
              children: [
                Icon(Icons.precision_manufacturing_outlined, color: t.colorScheme.onSurfaceVariant),
                const SizedBox(width: Gap.md),
                Expanded(child: Text(detail.assetName!)),
              ],
            ),
          ),
          const SizedBox(height: Gap.md),
        ],

        SectionCard(
          title: 'Description',
          child: Text(detail.description.trim().isEmpty ? 'No description.' : detail.description),
        ),
        const SizedBox(height: Gap.md),

        if (estimate != null) ...[
          _EstimateCard(estimate: estimate, blockedReason: detail.startBlockedReason),
          const SizedBox(height: Gap.md),
        ],

        // ---- photos ----------------------------------------------------------------------
        SectionCard(
          title: 'Photos',
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Wrap(
                spacing: Gap.sm,
                runSpacing: Gap.sm,
                children: [
                  if (active) _AddPhotoTile(onTap: onAddPhoto),
                  for (final f in detail.files) _PhotoThumb(file: f),
                ],
              ),
              if (!active && detail.files.isEmpty) Text('No photos.', style: muted),
              if (active && detail.completionPhotoCount == 0 && queuedPhotos.isEmpty) ...[
                const SizedBox(height: Gap.sm),
                Text('At least one photo is needed to complete the job.', style: muted),
              ],
              _QueuedList(entries: queuedPhotos, zone: zone),
            ],
          ),
        ),
        const SizedBox(height: Gap.md),

        // ---- notes -----------------------------------------------------------------------
        SectionCard(
          title: 'Notes',
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (detail.notes.isEmpty && queuedNotes.isEmpty) Text('No notes yet.', style: muted),
              for (final n in detail.notes)
                Padding(
                  padding: const EdgeInsets.only(bottom: Gap.md),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(n.body),
                      const SizedBox(height: 2),
                      Text(
                        '${formatOrgDateTime(n.createdAt, zone)}'
                        '${n.visibility == 'INTERNAL' ? ' · Internal' : ''}',
                        style: t.textTheme.bodySmall?.copyWith(
                          color: t.colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ],
                  ),
                ),
              _QueuedList(entries: queuedNotes, zone: zone),
              if (active) ...[
                const SizedBox(height: Gap.sm),
                OutlinedButton.icon(
                  key: const Key('add-note'),
                  onPressed: onAddNote,
                  icon: const Icon(Icons.add_comment_outlined),
                  label: const Text('Add note'),
                ),
              ],
            ],
          ),
        ),
        const SizedBox(height: Gap.md),

        // ---- materials -------------------------------------------------------------------
        SectionCard(
          title: 'Materials',
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (detail.materials.isEmpty) Text('No materials recorded.', style: muted),
              for (final m in detail.materials)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: Gap.xs),
                  child: Row(
                    children: [
                      Expanded(child: Text('${m.itemName} × ${m.quantity}')),
                      MoneyText(m.totalTyiyn, 'KGS'),
                    ],
                  ),
                ),
              if (s.status == RequestStatus.inProgress) ...[
                const SizedBox(height: Gap.sm),
                OutlinedButton.icon(
                  key: const Key('add-material'),
                  onPressed: online ? onAddMaterial : null,
                  icon: const Icon(Icons.add),
                  label: const Text('Add material'),
                ),
                if (!online)
                  Padding(
                    padding: const EdgeInsets.only(top: Gap.xs),
                    child: Text(requiresConnection, style: muted, textAlign: TextAlign.center),
                  ),
              ],
            ],
          ),
        ),
        const SizedBox(height: Gap.md),

        // ---- timeline --------------------------------------------------------------------
        SectionCard(
          title: 'Timeline',
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              if (detail.history.isEmpty) Text('No history yet.', style: muted),
              for (final h in detail.history.reversed)
                Padding(
                  padding: const EdgeInsets.only(bottom: Gap.md),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Icon(
                        statusMeta(h.toStatus).icon,
                        size: 20,
                        color: t.colorScheme.onSurfaceVariant,
                      ),
                      const SizedBox(width: Gap.md),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(statusMeta(h.toStatus).label, style: t.textTheme.titleSmall),
                            if (h.reason != null && h.reason!.trim().isNotEmpty) Text(h.reason!),
                            Text(
                              formatOrgDateTime(h.createdAt, zone),
                              style: t.textTheme.bodySmall?.copyWith(
                                color: t.colorScheme.onSurfaceVariant,
                              ),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
            ],
          ),
        ),
      ],
    );
  }
}

class _EstimateCard extends StatelessWidget {
  const _EstimateCard({required this.estimate, required this.blockedReason});
  final EstimateBrief estimate;
  final String? blockedReason;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    final e = estimate;
    final (label, tone, icon) = switch (e.status) {
      'AWAITING_APPROVAL' => ('Awaiting approval', Tone.warning, Icons.hourglass_empty),
      'APPROVED' => ('Approved', Tone.success, Icons.check_circle_outline),
      'REJECTED' => ('Rejected', Tone.danger, Icons.cancel_outlined),
      'SUPERSEDED' => ('Superseded', Tone.neutral, Icons.history),
      _ => ('Draft', Tone.neutral, Icons.edit_outlined),
    };
    Widget row(String text, int amount) => Padding(
      padding: const EdgeInsets.symmetric(vertical: Gap.xs),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(child: Text(text)),
          const SizedBox(width: Gap.md),
          MoneyText(amount, e.currency),
        ],
      ),
    );
    return SectionCard(
      title: 'Estimate v${e.version}',
      trailing: TonePill(tone: tone, label: label, icon: icon),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (e.laborTotalTyiyn != null && e.laborTotalTyiyn! > 0)
            row('Labor · ${formatDuration(e.laborMinutes ?? 0)}', e.laborTotalTyiyn!),
          for (final l in e.lines) row('${l.description} × ${l.quantity}', l.totalTyiyn),
          const Divider(),
          Row(
            children: [
              Expanded(child: Text('Total', style: t.textTheme.titleSmall)),
              MoneyText(e.totalTyiyn, e.currency, style: t.textTheme.titleMedium),
            ],
          ),
          if (blockedReason != null) ...[
            const SizedBox(height: Gap.md),
            InlineError('Work cannot start: $blockedReason.'),
          ],
        ],
      ),
    );
  }
}

const double _thumb = 96;

class _AddPhotoTile extends StatelessWidget {
  const _AddPhotoTile({required this.onTap});
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Semantics(
      button: true,
      label: 'Add photo',
      excludeSemantics: true,
      child: Material(
        color: scheme.primaryContainer,
        borderRadius: BorderRadius.circular(12),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          key: const Key('add-photo'),
          onTap: onTap,
          child: SizedBox(
            width: _thumb,
            height: _thumb,
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(Icons.add_a_photo_outlined, size: 32, color: scheme.onPrimaryContainer),
                const SizedBox(height: Gap.xs),
                Text(
                  'Add photo',
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  textScaler: TextScaler.noScaling,
                  style: TextStyle(color: scheme.onPrimaryContainer, fontWeight: FontWeight.w600),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Server photo: downloaded with the bearer token, shown as a thumbnail, tap to enlarge.
class _PhotoThumb extends ConsumerWidget {
  const _PhotoThumb({required this.file});
  final FileItem file;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final scheme = Theme.of(context).colorScheme;
    final bytes = ref.watch(fileBytesProvider(file.id));
    final label = switch (file.kind) {
      'COMPLETION_PHOTO' => 'Completion photo',
      'REQUEST_IMAGE' => 'Photo from the customer',
      _ => 'Note attachment',
    };
    return ClipRRect(
      borderRadius: BorderRadius.circular(12),
      child: Container(
        width: _thumb,
        height: _thumb,
        color: scheme.surfaceContainerHighest,
        child: bytes.when(
          skipLoadingOnRefresh: true,
          loading: () => const Center(
            child: SizedBox(
              width: 20,
              height: 20,
              child: CircularProgressIndicator(strokeWidth: 2),
            ),
          ),
          error: (_, _) => Semantics(
            label: '$label, not loaded',
            child: IconButton(
              tooltip: 'Reload photo',
              icon: const Icon(Icons.image_not_supported_outlined),
              onPressed: () => ref.invalidate(fileBytesProvider(file.id)),
            ),
          ),
          data: (data) => InkWell(
            onTap: () => showDialog<void>(
              context: context,
              builder: (ctx) => Dialog.fullscreen(
                backgroundColor: Colors.black,
                child: Stack(
                  children: [
                    Positioned.fill(
                      child: InteractiveViewer(child: Image.memory(data, semanticLabel: label)),
                    ),
                    SafeArea(
                      child: IconButton(
                        tooltip: 'Close',
                        color: Colors.white,
                        icon: const Icon(Icons.close),
                        onPressed: () => Navigator.pop(ctx),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            child: Image.memory(data, fit: BoxFit.cover, semanticLabel: label),
          ),
        ),
      ),
    );
  }
}
