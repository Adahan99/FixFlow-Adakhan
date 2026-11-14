import 'package:fixflow_mobile/core/time.dart';
import 'package:fixflow_mobile/data/local_db.dart';
import 'package:fixflow_mobile/data/models.dart';
import 'package:fixflow_mobile/screens/job_detail_screen.dart';
import 'package:fixflow_mobile/screens/job_sheets.dart';
import 'package:fixflow_mobile/screens/jobs_screen.dart';
import 'package:fixflow_mobile/screens/outbox_screen.dart';
import 'package:fixflow_mobile/state/providers.dart';
import 'package:fixflow_mobile/ui/chips.dart';
import 'package:fixflow_mobile/ui/job_card.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

import 'support.dart';

ButtonStyleButton button(WidgetTester tester, String key) =>
    tester.widget<ButtonStyleButton>(find.byKey(Key(key)));

void phone(WidgetTester tester, {Size size = const Size(360, 640)}) {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
}

Env envWithJob(Map<String, dynamic> detail, {List<Object?>? jobs}) {
  final env = Env();
  env.server
    ..on('GET', '/requests', (_) => (200, page(jobs ?? [summaryJson()])))
    ..on('GET', '/requests/$jobId', (_) => (200, detail));
  return env;
}

void main() {
  test('money, durations and SLA text follow the spec formats', () {
    expect(formatMoney(123450, 'KGS'), 'KGS 1,234.50');
    expect(formatMoney(5, 'KGS'), 'KGS 0.05');
    expect(formatDuration(200), '3h 20m');
    expect(formatDuration(-65), '1h 05m');
  });

  testWidgets('job card renders from the API list response', (tester) async {
    phone(tester);
    final start = DateTime.utc(2026, 11, 16, 4); // 10:00 in Asia/Bishkek
    final env = envWithJob(detailJson(), jobs: [summaryJson(visitStart: start)]);
    final jobs = (await tester.runAsync(() => env.repo.jobs()))!.value;

    await tester.pumpWidget(
      host(
        env.container(),
        Scaffold(
          body: JobCard(job: jobs.single, zone: zone, onTap: () {}, pendingCount: 2),
        ),
      ),
    );

    expect(find.text('Mon, 16 Nov 10:00–12:00'), findsOneWidget);
    expect(find.text('Replace leaking boiler valve'), findsOneWidget);
    expect(find.text('Apex Tower · 12 Chuy Avenue, Bishkek'), findsOneWidget);
    expect(find.text('Scheduled'), findsOneWidget);
    expect(find.text('High'), findsOneWidget);
    expect(find.text('3h 20m left'), findsOneWidget);
    expect(find.text('2 pending sync'), findsOneWidget);
  });

  testWidgets('jobs screen pins the next job of today and shows the empty state', (tester) async {
    phone(tester);
    final env = envWithJob(detailJson());
    await tester.pumpWidget(host(env.container(), const Scaffold(body: JobsScreen())));
    await settle(tester);

    expect(find.text('NEXT JOB'), findsOneWidget);
    expect(find.byType(JobCard), findsOneWidget);

    await tester.tap(find.text('Upcoming'));
    await settle(tester);
    expect(find.text('No upcoming jobs'), findsOneWidget);
  });

  testWidgets('job detail renders from the API response', (tester) async {
    phone(tester, size: const Size(360, 3200));
    final env = envWithJob(
      detailJson(
        status: 'ACCEPTED',
        actions: [action('start', 'IN_PROGRESS'), action('decline', 'TRIAGED', reason: true)],
        estimates: [
          {
            'id': 'e1',
            'version': 1,
            'status': 'APPROVED',
            'currency': 'KGS',
            'total_tyiyn': 250000,
          },
        ],
        notes: [
          {
            'id': 'n1',
            'author_id': 'u1',
            'visibility': 'PUBLIC',
            'body': 'Customer confirmed access',
            'created_at': DateTime.now().toUtc().toIso8601String(),
          },
        ],
      ),
    );
    env.server.on(
      'GET',
      '/requests/$jobId/estimates',
      (_) => (
        200,
        [
          {
            'id': 'e1',
            'version': 1,
            'status': 'APPROVED',
            'currency': 'KGS',
            'total_tyiyn': 250000,
            'labor_minutes': 60,
            'labor_total_tyiyn': 100000,
            'lines': [
              {'description': 'Ball valve 1/2"', 'quantity': 2, 'total_tyiyn': 150000},
            ],
          },
        ],
      ),
    );

    await tester.pumpWidget(host(env.container(), const JobDetailScreen(jobId: jobId)));
    await settle(tester);

    expect(find.text('Replace leaking boiler valve'), findsOneWidget);
    expect(find.byType(StatusChip), findsOneWidget);
    expect(find.text('Accepted'), findsWidgets);
    expect(find.text('12 Chuy Avenue, Bishkek'), findsOneWidget);
    expect(find.text('Key at the front desk, ask for Aida.'), findsOneWidget);
    expect(find.text('Open in Maps'), findsOneWidget);
    expect(find.text('Boiler B-2'), findsOneWidget);
    expect(find.text('Valve under the boiler drips constantly.'), findsOneWidget);
    expect(find.text('Ball valve 1/2" × 2'), findsOneWidget);
    expect(find.text('KGS 2,500.00'), findsOneWidget);
    expect(find.text('Customer confirmed access'), findsOneWidget);
    expect(find.text('Add photo'), findsOneWidget);
    // ROLE-03: no customer identity on the technician's screen.
    expect(find.textContaining('Customer:'), findsNothing);
  });

  for (final (name, status, actions, label) in [
    (
      'accept',
      'SCHEDULED',
      [action('accept', 'ACCEPTED'), action('decline', 'TRIAGED')],
      'Accept job',
    ),
    (
      'start',
      'ACCEPTED',
      [action('decline', 'TRIAGED'), action('start', 'IN_PROGRESS')],
      'Start work',
    ),
    (
      'complete',
      'IN_PROGRESS',
      [action('block', 'BLOCKED'), action('complete', 'COMPLETED')],
      'Complete job',
    ),
    ('unblock', 'BLOCKED', [action('unblock', 'IN_PROGRESS')], 'Resume work'),
  ]) {
    testWidgets('primary action bar shows exactly the server action "$name"', (tester) async {
      phone(tester);
      final env = envWithJob(detailJson(status: status, actions: actions));
      await tester.pumpWidget(host(env.container(), const JobDetailScreen(jobId: jobId)));
      await settle(tester);

      expect(find.byKey(const Key('primary-action')), findsOneWidget);
      expect(
        find.descendant(of: find.byKey(const Key('primary-action')), matching: find.text(label)),
        findsOneWidget,
      );
      for (final other in ['Accept job', 'Start work', 'Complete job', 'Resume work']) {
        if (other != label) expect(find.text(other), findsNothing);
      }
      expect(button(tester, 'primary-action').onPressed, isNotNull);
    });
  }

  testWidgets('no primary action when the server allows none', (tester) async {
    phone(tester);
    final env = envWithJob(detailJson(status: 'COMPLETED', actions: []));
    await tester.pumpWidget(host(env.container(), const JobDetailScreen(jobId: jobId)));
    await settle(tester);
    expect(find.byKey(const Key('primary-action')), findsNothing);
    expect(find.byKey(const Key('add-note')), findsNothing);
  });

  testWidgets('accept is confirmed by the server before the UI changes', (tester) async {
    phone(tester);
    var status = 'SCHEDULED';
    final env = Env();
    env.server
      ..on('GET', '/requests', (_) => (200, page([summaryJson(status: status)])))
      ..on(
        'GET',
        '/requests/$jobId',
        (_) => (
          200,
          detailJson(
            status: status,
            actions: status == 'SCHEDULED'
                ? [action('accept', 'ACCEPTED')]
                : [action('start', 'IN_PROGRESS')],
          ),
        ),
      )
      ..on('POST', '/requests/$jobId/transitions', (r) {
        status = (r.data as Map)['to_status'] as String;
        return (200, {'id': jobId, 'status': status, 'request': null});
      });
    await tester.pumpWidget(host(env.container(), const JobDetailScreen(jobId: jobId)));
    await settle(tester);

    await tester.tap(find.byKey(const Key('primary-action')));
    await settle(tester);

    expect(env.server.sent('POST', '/requests/$jobId/transitions').single.data, {
      'to_status': 'ACCEPTED',
      'materials_confirmed': false,
    });
    expect(find.text('Job accepted'), findsOneWidget);
    expect(find.text('Start work'), findsOneWidget);
  });

  testWidgets('start is disabled with the reason while an estimate awaits approval', (
    tester,
  ) async {
    phone(tester, size: const Size(360, 2400));
    final env = envWithJob(
      detailJson(
        status: 'ACCEPTED',
        actions: [action('start', 'IN_PROGRESS')],
        estimates: [
          {
            'id': 'e1',
            'version': 1,
            'status': 'AWAITING_APPROVAL',
            'currency': 'KGS',
            'total_tyiyn': 1000,
          },
        ],
      ),
    );
    await tester.pumpWidget(host(env.container(), const JobDetailScreen(jobId: jobId)));
    await settle(tester);

    expect(button(tester, 'primary-action').onPressed, isNull);
    expect(find.text('Estimate is awaiting customer approval'), findsOneWidget);
  });

  testWidgets('online-only actions are disabled offline; notes stay available', (tester) async {
    phone(tester, size: const Size(360, 2400));
    final env = envWithJob(
      detailJson(
        status: 'IN_PROGRESS',
        actions: [action('complete', 'COMPLETED'), action('block', 'BLOCKED', reason: true)],
      ),
    );
    final container = env.container();
    await tester.pumpWidget(host(container, const JobDetailScreen(jobId: jobId)));
    await settle(tester);
    expect(button(tester, 'primary-action').onPressed, isNotNull);
    expect(button(tester, 'add-material').onPressed, isNotNull);

    env.server.offline = true;
    container.read(onlineProvider.notifier).report(false);
    await settle(tester);

    expect(button(tester, 'primary-action').onPressed, isNull);
    expect(button(tester, 'add-material').onPressed, isNull);
    expect(find.text('Requires connection'), findsNWidgets(2));
    expect(find.textContaining('Offline'), findsOneWidget);
    expect(button(tester, 'add-note').onPressed, isNotNull, reason: 'notes are queued offline');

    await tester.tap(find.byTooltip('More actions'));
    await settle(tester);
    final block = tester.widget<PopupMenuItem<AllowedAction>>(
      find.byType(PopupMenuItem<AllowedAction>),
    );
    expect(block.enabled, isFalse);
  });

  testWidgets('offline note appears immediately as pending and is not sent twice', (tester) async {
    phone(tester, size: const Size(360, 2400));
    final env = envWithJob(
      detailJson(status: 'IN_PROGRESS', actions: [action('complete', 'COMPLETED')]),
    );
    final container = env.container();
    await tester.pumpWidget(host(container, const JobDetailScreen(jobId: jobId)));
    await settle(tester);
    env.server.offline = true;
    container.read(onlineProvider.notifier).report(false);
    await settle(tester);

    await tester.tap(find.byKey(const Key('add-note')));
    await settle(tester);
    await tester.enterText(find.byKey(const Key('note-text')), 'Pump primed, no leaks');
    await tester.pump();
    await tester.tap(find.byKey(const Key('note-save')));
    await settle(tester);

    expect(find.text('Pump primed, no leaks'), findsOneWidget);
    expect(find.text('Pending sync · Note'), findsOneWidget);
    expect(find.text('Retry'), findsOneWidget);
    expect(find.text('Delete'), findsOneWidget);
    expect(env.db.outbox().single.status, OutboxStatus.pending);
  });

  testWidgets('a conflict keeps the draft visible with Copy text and Discard', (tester) async {
    phone(tester);
    final env = envWithJob(detailJson());
    env.server.on(
      'POST',
      '/requests/$jobId/notes',
      (_) => (403, error('NOT_ASSIGNED', 'This task is not assigned to you')),
    );
    env.repo.queueNote(jobId, 'Draft written before reassignment');
    final container = env.container();
    await tester.pumpWidget(host(container, const OutboxScreen()));
    await settle(tester);

    await tester.tap(find.byKey(const Key('sync-now')));
    await settle(tester);

    expect(find.text('Sync conflict · Note'), findsOneWidget);
    expect(find.text('Draft written before reassignment'), findsOneWidget);
    expect(find.textContaining('This task is not assigned to you'), findsOneWidget);
    expect(find.text('Copy text'), findsOneWidget);
    expect(find.text('Retry'), findsNothing);

    await tester.tap(find.text('Discard'));
    await settle(tester);
    expect(env.db.outbox(), hasLength(1), reason: 'discard asks for confirmation first');
    await tester.tap(find.widgetWithText(FilledButton, 'Discard'));
    await settle(tester);
    expect(env.db.outbox(), isEmpty);
  });

  testWidgets('on my way is confirmed by the server before the UI says so', (tester) async {
    phone(tester, size: const Size(360, 1600));
    final env = Env();
    String? announcedAt;
    int? eta;
    List<Map<String, dynamic>> assignment() => [
      {
        'id': 'as1',
        'technician_profile_id': 'tp1',
        'technician_name': 'Tom',
        'start_at': '2026-11-16T04:00:00Z',
        'end_at': '2026-11-16T06:00:00Z',
        'timezone': 'Asia/Bishkek',
        'status': 'SCHEDULED',
        'reason': null,
        'en_route_at': announcedAt,
        'eta_minutes': eta,
      },
    ];
    env.server
      ..on('GET', '/requests', (_) => (200, page([summaryJson()])))
      ..on('GET', '/requests/$jobId', (_) => (200, detailJson(assignments: assignment())))
      ..on('POST', '/requests/$jobId/en-route', (r) {
        eta = (r.data as Map)['eta_minutes'] as int;
        announcedAt = '2026-11-16T03:50:00Z';
        return (200, {'en_route_at': announcedAt, 'eta_minutes': eta});
      });
    await tester.pumpWidget(host(env.container(), const JobDetailScreen(jobId: jobId)));
    await settle(tester);

    expect(find.byKey(const Key('en-route-status')), findsNothing);
    await tester.tap(find.byKey(const Key('eta-30')));
    await settle(tester);
    await tester.tap(find.byKey(const Key('en-route')));
    await settle(tester);

    expect(env.server.sent('POST', '/requests/$jobId/en-route').single.data, {'eta_minutes': 30});
    expect(find.text('Customer notified: on my way, about 30 min'), findsOneWidget);
    expect(find.textContaining('arriving in about 30 min'), findsOneWidget);
    expect(find.text('Update ETA'), findsOneWidget);
  });

  testWidgets('on my way needs a connection and disappears once work started', (tester) async {
    phone(tester, size: const Size(360, 1600));
    final env = envWithJob(detailJson());
    final container = env.container();
    await tester.pumpWidget(host(container, const JobDetailScreen(jobId: jobId)));
    await settle(tester);
    expect(button(tester, 'en-route').onPressed, isNotNull);

    env.server.offline = true;
    container.read(onlineProvider.notifier).report(false);
    await settle(tester);
    expect(button(tester, 'en-route').onPressed, isNull);
    expect(find.text('Requires connection'), findsWidgets);

    final started = envWithJob(
      detailJson(status: 'IN_PROGRESS', actions: [action('complete', 'COMPLETED')]),
    );
    await tester.pumpWidget(host(started.container(), const JobDetailScreen(jobId: jobId)));
    await settle(tester);
    expect(find.byKey(const Key('en-route')), findsNothing);
  });

  group('complete sheet', () {
    Future<List<String>> pump(
      WidgetTester tester, {
      required int photos,
      bool online = true,
    }) async {
      phone(tester, size: const Size(360, 800));
      final submitted = <String>[];
      final detail = RequestDetail.fromJson(
        detailJson(
          status: 'IN_PROGRESS',
          files: [for (var i = 0; i < photos; i++) photoJson('f$i')],
        ),
      );
      await tester.pumpWidget(
        MaterialApp(
          home: Scaffold(
            body: SingleChildScrollView(
              child: CompleteSheet(
                detail: detail,
                online: online,
                pendingPhotos: 0,
                onSubmit: (s) async => submitted.add(s),
              ),
            ),
          ),
        ),
      );
      return submitted;
    }

    testWidgets('is disabled until summary >= 20 chars, a photo and materials are confirmed', (
      tester,
    ) async {
      final submitted = await pump(tester, photos: 1);
      expect(button(tester, 'complete-submit').onPressed, isNull);

      await tester.enterText(find.byKey(const Key('complete-summary')), 'Too short');
      await tester.pump();
      expect(find.text('9 / 20 characters minimum'), findsOneWidget);
      expect(button(tester, 'complete-submit').onPressed, isNull);

      await tester.enterText(
        find.byKey(const Key('complete-summary')),
        'Replaced the valve and tested pressure',
      );
      await tester.pump();
      expect(button(tester, 'complete-submit').onPressed, isNull, reason: 'materials unconfirmed');

      await tester.tap(find.byKey(const Key('complete-materials')));
      await tester.pump();
      expect(button(tester, 'complete-submit').onPressed, isNotNull);

      await tester.tap(find.byKey(const Key('complete-submit')));
      await tester.pump();
      expect(submitted, ['Replaced the valve and tested pressure']);
    });

    testWidgets('stays disabled without a completion photo', (tester) async {
      await pump(tester, photos: 0);
      await tester.enterText(
        find.byKey(const Key('complete-summary')),
        'Replaced the valve and tested pressure',
      );
      await tester.tap(find.byKey(const Key('complete-materials')));
      await tester.pump();
      expect(button(tester, 'complete-submit').onPressed, isNull);
      expect(find.textContaining('At least 1 completion photo required'), findsOneWidget);
    });

    testWidgets('stays disabled offline', (tester) async {
      await pump(tester, photos: 1, online: false);
      await tester.enterText(
        find.byKey(const Key('complete-summary')),
        'Replaced the valve and tested pressure',
      );
      await tester.tap(find.byKey(const Key('complete-materials')));
      await tester.pump();
      expect(button(tester, 'complete-submit').onPressed, isNull);
    });
  });

  testWidgets('layout survives 360x640 at text scale 1.3 without overflow', (tester) async {
    phone(tester);
    final env = envWithJob(
      detailJson(
        status: 'IN_PROGRESS',
        actions: [action('complete', 'COMPLETED'), action('block', 'BLOCKED', reason: true)],
      ),
      jobs: [
        summaryJson(
          status: 'IN_PROGRESS',
          title: 'Quarterly preventive maintenance of the rooftop ventilation unit and ducts',
        ),
      ],
    );
    env.repo.queueNote(jobId, 'A fairly long pending note that wraps over several lines of text');
    final container = env.container();
    for (final screen in <Widget>[
      const Scaffold(body: JobsScreen()),
      const JobDetailScreen(jobId: jobId),
      const OutboxScreen(),
    ]) {
      await tester.pumpWidget(
        host(container, KeyedSubtree(key: UniqueKey(), child: screen), textScale: 1.3),
      );
      await settle(tester);
      expect(tester.takeException(), isNull);
    }
  });
}

/// Bounded replacement for pumpAndSettle: skeletons and progress indicators
/// animate forever, so settle would never return.
Future<void> settle(WidgetTester tester) async {
  for (var i = 0; i < 6; i++) {
    await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 10)));
    await tester.pump(const Duration(milliseconds: 100));
  }
}
