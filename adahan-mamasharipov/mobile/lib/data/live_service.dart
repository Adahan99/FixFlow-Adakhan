import 'dart:async';
import 'dart:convert';

/// One change announced by the server (ids only; the app re-reads through REST).
class LiveEvent {
  const LiveEvent({this.entity, this.requestId});
  final String? entity;
  final String? requestId;
}

/// Parses one SSE block ("event: x\ndata: {...}"); null for comments and empty blocks.
({String event, String data})? parseSseBlock(String block) {
  var event = 'message';
  final data = <String>[];
  for (final line in block.split('\n')) {
    if (line.isEmpty || line.startsWith(':')) continue;
    if (line.startsWith('event:')) {
      event = line.substring(6).trim();
    } else if (line.startsWith('data:')) {
      data.add(line.substring(5).trim());
    }
  }
  if (data.isEmpty && event == 'message') return null;
  return (event: event, data: data.join('\n'));
}

/// Live updates while the app is in the foreground (API-06, COMM-03): reads the SSE stream,
/// reconnects with backoff and, while the stream is down, polls every [pollInterval]. Whoever
/// owns it calls [stop] when the app is backgrounded, on logout and on organization switch.
class LiveService {
  LiveService({
    required this.open,
    required this.onChange,
    required this.onRefreshAll,
    required this.onPoll,
    this.pollInterval = const Duration(seconds: 30),
    this.minBackoff = const Duration(seconds: 1),
    this.maxBackoff = const Duration(seconds: 15),
  });

  final Future<Stream<List<int>>> Function() open;
  final void Function(LiveEvent event) onChange;

  /// Connected (first time or after a drop): events may have been missed, so re-read everything.
  final void Function() onRefreshAll;

  /// Stream unavailable: the 30 s fallback poll of jobs and unread notifications.
  final void Function() onPoll;
  final Duration pollInterval;
  final Duration minBackoff;
  final Duration maxBackoff;

  int _generation = 0;
  Timer? _poll;
  bool _active = false;

  void start() {
    if (_active) return;
    _active = true;
    final gen = ++_generation;
    _run(gen);
  }

  void stop() {
    _active = false;
    _generation++;
    _poll?.cancel();
    _poll = null;
  }

  void _startPolling(int gen) {
    _poll ??= Timer.periodic(pollInterval, (_) {
      if (gen == _generation) onPoll();
    });
  }

  void _stopPolling() {
    _poll?.cancel();
    _poll = null;
  }

  Future<void> _run(int gen) async {
    var delay = minBackoff;
    while (gen == _generation) {
      try {
        final stream = await open();
        if (gen != _generation) return;
        var buffer = '';
        await for (final chunk in stream.cast<List<int>>().transform(utf8.decoder)) {
          if (gen != _generation) return;
          buffer += chunk.replaceAll('\r\n', '\n');
          int cut;
          while ((cut = buffer.indexOf('\n\n')) >= 0) {
            final block = buffer.substring(0, cut);
            buffer = buffer.substring(cut + 2);
            final parsed = parseSseBlock(block);
            if (parsed == null) continue;
            switch (parsed.event) {
              case 'ready':
                delay = minBackoff;
                _stopPolling();
                onRefreshAll();
              case 'change':
                onChange(_decode(parsed.data));
              case 'unauthorized':
                throw StateError('stream unauthorized');
            }
          }
        }
      } catch (_) {
        // dropped, refused or unauthorized: fall through to fallback polling and a retry
      }
      if (gen != _generation) return;
      _startPolling(gen);
      await Future<void>.delayed(delay);
      delay = delay * 2 > maxBackoff ? maxBackoff : delay * 2;
    }
  }

  LiveEvent _decode(String data) {
    try {
      final json = jsonDecode(data) as Map<String, dynamic>;
      return LiveEvent(entity: json['entity'] as String?, requestId: json['request_id'] as String?);
    } catch (_) {
      return const LiveEvent(); // unknown payload: treated as "refetch everything"
    }
  }
}
