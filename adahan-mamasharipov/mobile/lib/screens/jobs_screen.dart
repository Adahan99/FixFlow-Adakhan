import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../core/theme.dart';
import '../core/time.dart';
import '../data/local_db.dart';
import '../data/models.dart';
import '../state/providers.dart';
import '../ui/async_body.dart';
import '../ui/chips.dart';
import '../ui/job_card.dart';
import '../ui/widgets.dart';

const _openStatuses = {
  RequestStatus.scheduled,
  RequestStatus.accepted,
  RequestStatus.inProgress,
  RequestStatus.blocked,
};

/// The job to pin on top of Today: the one being worked on, else the next open visit.
RequestSummary? pinnedJob(List<RequestSummary> today) {
  for (final j in today) {
    if (j.status == RequestStatus.inProgress || j.status == RequestStatus.blocked) {
      return j;
    }
  }
  for (final j in today) {
    if (_openStatuses.contains(j.status)) return j;
  }
  return null;
}

/// Jobs of [group] in visit order (Earlier: newest first), filtered by text and status.
List<RequestSummary> jobsFor(
  List<RequestSummary> all,
  JobGroup group,
  String zone,
  DateTime nowUtc, {
  String query = '',
  RequestStatus? status,
}) {
  final q = query.trim().toLowerCase();
  final list = all.where((j) {
    if (groupFor(j.visitStart, nowUtc, zone) != group) return false;
    if (status != null && j.status != status) return false;
    if (q.isEmpty) return true;
    return j.title.toLowerCase().contains(q) ||
        j.propertyName.toLowerCase().contains(q) ||
        j.propertyAddress.toLowerCase().contains(q);
  }).toList();
  final far = DateTime.utc(9999);
  list.sort((a, b) => (a.visitStart ?? far).compareTo(b.visitStart ?? far));
  return group == JobGroup.earlier ? list.reversed.toList() : list;
}

class JobsScreen extends ConsumerStatefulWidget {
  const JobsScreen({super.key});

  @override
  ConsumerState<JobsScreen> createState() => _JobsScreenState();
}

class _JobsScreenState extends ConsumerState<JobsScreen> {
  JobGroup _group = JobGroup.today;
  String _query = '';
  RequestStatus? _status;

  Future<void> _refresh() async {
    await ref.read(outboxProvider.notifier).syncNow(force: true);
    ref.invalidate(unreadCountProvider);
    try {
      ref.invalidate(jobsProvider);
      await ref.read(jobsProvider.future);
    } on Object {
      // shown by the error state
    }
  }

  @override
  Widget build(BuildContext context) {
    final zone = ref.watch(authProvider).zone;
    final jobs = ref.watch(jobsProvider);
    final outbox = ref.watch(outboxProvider);
    final attention = outbox
        .where((e) => e.status == OutboxStatus.conflict || e.status == OutboxStatus.failed)
        .length;

    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(Gap.lg, Gap.sm, Gap.sm, 0),
          child: Row(
            children: [
              Expanded(
                child: TextField(
                  key: const Key('jobs-search'),
                  onChanged: (v) => setState(() => _query = v),
                  textInputAction: TextInputAction.search,
                  decoration: const InputDecoration(
                    hintText: 'Search title or address',
                    prefixIcon: Icon(Icons.search),
                    isDense: true,
                  ),
                ),
              ),
              PopupMenuButton<RequestStatus?>(
                tooltip: 'Filter by status',
                icon: Badge(isLabelVisible: _status != null, child: const Icon(Icons.filter_list)),
                onSelected: (s) => setState(() => _status = s),
                itemBuilder: (_) => [
                  const PopupMenuItem(value: null, child: Text('All statuses')),
                  for (final s in const [
                    RequestStatus.scheduled,
                    RequestStatus.accepted,
                    RequestStatus.inProgress,
                    RequestStatus.blocked,
                    RequestStatus.completed,
                    RequestStatus.closed,
                  ])
                    CheckedPopupMenuItem(
                      value: s,
                      checked: _status == s,
                      child: Text(statusMeta(s).label),
                    ),
                ],
              ),
            ],
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(Gap.lg, Gap.md, Gap.lg, Gap.sm),
          child: SizedBox(
            width: double.infinity,
            child: SegmentedButton<JobGroup>(
              showSelectedIcon: false,
              segments: const [
                ButtonSegment(value: JobGroup.today, label: Text('Today')),
                ButtonSegment(value: JobGroup.upcoming, label: Text('Upcoming')),
                ButtonSegment(value: JobGroup.earlier, label: Text('Earlier')),
              ],
              selected: {_group},
              onSelectionChanged: (s) => setState(() => _group = s.first),
            ),
          ),
        ),
        if (attention > 0)
          Padding(
            padding: const EdgeInsets.fromLTRB(Gap.lg, 0, Gap.lg, Gap.sm),
            child: Material(
              color: toneColors(Tone.danger, Theme.of(context).brightness).bg,
              borderRadius: BorderRadius.circular(8),
              child: ListTile(
                dense: true,
                leading: const Icon(Icons.sync_problem),
                title: Text(
                  '$attention unsent ${attention == 1 ? 'item needs' : 'items need'} attention',
                ),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => context.push('/outbox'),
              ),
            ),
          ),
        Expanded(
          child: RefreshIndicator(
            onRefresh: _refresh,
            child: AsyncBody(
              value: jobs,
              onRetry: () => ref.invalidate(jobsProvider),
              builder: (loaded) => _list(context, loaded.value, zone, outbox),
            ),
          ),
        ),
      ],
    );
  }

  Widget _list(
    BuildContext context,
    List<RequestSummary> all,
    String zone,
    List<OutboxEntry> outbox,
  ) {
    final items = jobsFor(
      all,
      _group,
      zone,
      DateTime.now().toUtc(),
      query: _query,
      status: _status,
    );
    final filtered = _query.trim().isNotEmpty || _status != null;
    if (items.isEmpty) {
      final (title, message) = filtered
          ? ('No matching jobs', 'Try another search or clear the status filter.')
          : switch (_group) {
              JobGroup.today => ('No jobs today', 'Jobs assigned to you for today appear here.'),
              JobGroup.upcoming => ('No upcoming jobs', 'Nothing is scheduled for later days.'),
              JobGroup.earlier => ('No earlier jobs', 'Past visits will be listed here.'),
            };
      // Scrollable so pull-to-refresh works on the empty state too.
      return LayoutBuilder(
        builder: (_, c) => SingleChildScrollView(
          physics: const AlwaysScrollableScrollPhysics(),
          child: SizedBox(
            height: c.maxHeight,
            child: EmptyView(icon: Icons.event_available_outlined, title: title, message: message),
          ),
        ),
      );
    }
    final pinned = _group == JobGroup.today && !filtered ? pinnedJob(items) : null;
    final ordered = [?pinned, ...items.where((j) => j.id != pinned?.id)];

    return ListView.separated(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.fromLTRB(Gap.lg, Gap.xs, Gap.lg, Gap.xl),
      itemCount: ordered.length,
      separatorBuilder: (_, _) => const SizedBox(height: Gap.md),
      itemBuilder: (context, i) {
        final job = ordered[i];
        final mine = outbox.where((e) => e.requestId == job.id);
        final isPinned = job.id == pinned?.id;
        return JobCard(
          key: Key('job-${job.id}'),
          job: job,
          zone: zone,
          timeOnly: _group == JobGroup.today,
          prominent: isPinned,
          caption: !isPinned
              ? null
              : (job.status == RequestStatus.inProgress || job.status == RequestStatus.blocked)
              ? 'Current job'
              : 'Next job',
          pendingCount: mine.where((e) => e.status != OutboxStatus.conflict).length,
          hasConflict: mine.any((e) => e.status == OutboxStatus.conflict),
          onTap: () => context.push('/job/${job.id}'),
        );
      },
    );
  }
}
