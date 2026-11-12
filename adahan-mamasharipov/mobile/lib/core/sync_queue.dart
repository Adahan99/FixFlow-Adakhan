import 'dart:convert';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:uuid/uuid.dart';

class QueuedAction {
  final String id;
  final String clientCommandId;
  final String actionType; // 'NOTE' or 'PHOTO'
  final String requestId;
  final Map<String, dynamic> payload;
  final DateTime queuedAt;
  bool isSyncing;
  String? lastError;

  QueuedAction({
    required this.id,
    required this.clientCommandId,
    required this.actionType,
    required this.requestId,
    required this.payload,
    required this.queuedAt,
    this.isSyncing = false,
    this.lastError,
  });

  Map<String, dynamic> toJson() => {
        'id': id,
        'clientCommandId': clientCommandId,
        'actionType': actionType,
        'requestId': requestId,
        'payload': payload,
        'queuedAt': queuedAt.toIso8601String(),
        'lastError': lastError,
      };

  factory QueuedAction.fromJson(Map<String, dynamic> json) => QueuedAction(
        id: json['id'],
        clientCommandId: json['clientCommandId'],
        actionType: json['actionType'],
        requestId: json['requestId'],
        payload: json['payload'] as Map<String, dynamic>,
        queuedAt: DateTime.parse(json['queuedAt']),
        lastError: json['lastError'],
      );
}

class SyncQueue {
  static const String _queueKey = 'offline_sync_queue';
  static final _uuid = const Uuid();

  static Future<List<QueuedAction>> getQueue() async {
    final prefs = await SharedPreferences.getInstance();
    final data = prefs.getString(_queueKey);
    if (data == null) return [];
    try {
      final list = jsonDecode(data) as List<dynamic>;
      return list.map((item) => QueuedAction.fromJson(item)).toList();
    } catch (_) {
      return [];
    }
  }

  static Future<void> enqueueNote({
    required String requestId,
    required String content,
  }) async {
    final queue = await getQueue();
    final action = QueuedAction(
      id: _uuid.v4(),
      clientCommandId: _uuid.v4(),
      actionType: 'NOTE',
      requestId: requestId,
      payload: {
        'service_request_id': requestId,
        'content': content,
        'visibility': 'INTERNAL',
      },
      queuedAt: DateTime.now().toUtc(),
    );
    queue.add(action);
    await _saveQueue(queue);
  }

  static Future<void> removeAction(String id) async {
    final queue = await getQueue();
    queue.removeWhere((item) => item.id == id);
    await _saveQueue(queue);
  }

  static Future<void> _saveQueue(List<QueuedAction> queue) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_queueKey, jsonEncode(queue.map((e) => e.toJson()).toList()));
  }
}

