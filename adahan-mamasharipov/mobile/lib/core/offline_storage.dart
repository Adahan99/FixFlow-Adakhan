import 'dart:convert';
import 'package:shared_preferences/shared_preferences.dart';

class OfflineStorage {
  static const String _tasksKey = 'cached_assigned_tasks';

  static Future<void> saveTasks(List<dynamic> tasks) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_tasksKey, jsonEncode(tasks));
  }

  static Future<List<dynamic>> getCachedTasks() async {
    final prefs = await SharedPreferences.getInstance();
    final data = prefs.getString(_tasksKey);
    if (data == null) return [];
    try {
      return jsonDecode(data) as List<dynamic>;
    } catch (_) {
      return [];
    }
  }
}

