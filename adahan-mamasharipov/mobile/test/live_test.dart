import 'dart:async';
import 'dart:convert';

import 'package:fixflow_mobile/data/live_service.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('parses SSE blocks and ignores heartbeats', () {
    expect(parseSseBlock(': ping'), isNull);
    final b = parseSseBlock('event: change\ndata: {"entity":"assignments"}')!;
    expect(b.event, 'change');
    expect(b.data, '{"entity":"assignments"}');
  });

  test('a change event reaches the app, ready refreshes everything', () async {
    final controller = StreamController<List<int>>();
    final changes = <LiveEvent>[];
    var refreshed = 0;
    final service = LiveService(
      open: () async => controller.stream,
      onChange: changes.add,
      onRefreshAll: () => refreshed++,
      onPoll: () {},
    )..start();
    controller.add(utf8.encode('event: ready\ndata: {}\n\n'));
    // Split in the middle of a block: the parser must buffer.
    controller.add(utf8.encode('event: change\ndata: {"entity":"assign'));
    controller.add(utf8.encode('ments","request_id":"r1"}\n\n'));
    await Future<void>.delayed(const Duration(milliseconds: 20));
    expect(refreshed, 1);
    expect(changes.single.entity, 'assignments');
    expect(changes.single.requestId, 'r1');
    service.stop();
    await controller.close();
  });

  test('falls back to polling while the stream is down, reconnects and refetches', () async {
    var opens = 0;
    var polls = 0;
    var refreshed = 0;
    StreamController<List<int>>? live;
    final service = LiveService(
      open: () async {
        opens++;
        if (opens == 1) throw StateError('stream unavailable');
        live = StreamController<List<int>>();
        return live!.stream;
      },
      onChange: (_) {},
      onRefreshAll: () => refreshed++,
      onPoll: () => polls++,
      pollInterval: const Duration(milliseconds: 20),
      minBackoff: const Duration(milliseconds: 70),
    )..start();
    await Future<void>.delayed(const Duration(milliseconds: 50));
    expect(polls, greaterThan(0), reason: 'polls while the stream is unavailable');
    await Future<void>.delayed(const Duration(milliseconds: 80));
    expect(opens, 2, reason: 'reconnected');
    live!.add(utf8.encode('event: ready\ndata: {}\n\n'));
    await Future<void>.delayed(const Duration(milliseconds: 10));
    expect(refreshed, 1, reason: 'full refetch after reconnect');
    final at = polls;
    await Future<void>.delayed(const Duration(milliseconds: 80));
    expect(polls, at, reason: 'polling stops once the stream is back');
    service.stop();
    await live!.close();
  });

  test('stop ends the loop: no more opens or polls', () async {
    var opens = 0;
    var polls = 0;
    final service = LiveService(
      open: () async {
        opens++;
        throw StateError('down');
      },
      onChange: (_) {},
      onRefreshAll: () {},
      onPoll: () => polls++,
      pollInterval: const Duration(milliseconds: 10),
      minBackoff: const Duration(milliseconds: 10),
    )..start();
    await Future<void>.delayed(const Duration(milliseconds: 40));
    service.stop();
    final (o, p) = (opens, polls);
    await Future<void>.delayed(const Duration(milliseconds: 80));
    expect((opens, polls), (o, p));
  });
}
