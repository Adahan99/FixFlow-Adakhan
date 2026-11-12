import 'package:material_ui/material_ui.dart';
import '../../core/api_client.dart';
import '../../core/offline_storage.dart';
import '../../core/sync_queue.dart';

class TasksScreen extends StatefulWidget {
  const TasksScreen({super.key});

  @override
  State<TasksScreen> createState() => _TasksScreenState();
}

class _TasksScreenState extends State<TasksScreen> {
  List<dynamic> _tasks = [];
  bool _isLoading = true;
  bool _isOffline = false;
  int _pendingSyncCount = 0;

  @override
  void initState() {
    super.initState();
    _loadTasks();
  }

  Future<void> _loadTasks() async {
    setState(() {
      _isLoading = true;
    });

    final queue = await SyncQueue.getQueue();
    _pendingSyncCount = queue.length;

    try {
      final res = await ApiClient.get('/assignments');
      final items = res as List<dynamic>;
      _tasks = items;
      await OfflineStorage.saveTasks(items);
      _isOffline = false;
    } catch (_) {
      // Fallback to offline cached storage (MOB-04)
      _tasks = await OfflineStorage.getCachedTasks();
      _isOffline = true;
    } finally {
      if (mounted) {
        setState(() {
          _isLoading = false;
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('My Assignments'),
        backgroundColor: Colors.indigo,
        foregroundColor: Colors.white,
        actions: [
          IconButton(icon: const Icon(Icons.refresh), onPressed: _loadTasks),
        ],
      ),
      body: Column(
        children: [
          if (_isOffline)
            Container(
              color: Colors.amber.shade100,
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
              child: const Row(
                children: [
                  Icon(Icons.wifi_off, color: Colors.amber, size: 20),
                  SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      'Working in Offline Mode. Showing cached tasks.',
                      style: TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.bold,
                      ),
                    ),
                  ),
                ],
              ),
            ),
          if (_pendingSyncCount > 0)
            Container(
              color: Colors.blue.shade50,
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
              child: Row(
                children: [
                  const Icon(Icons.sync, color: Colors.blue, size: 20),
                  SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      'Pending sync: $_pendingSyncCount actions in queue',
                      style: const TextStyle(fontSize: 12),
                    ),
                  ),
                ],
              ),
            ),
          Expanded(
            child: _isLoading
                ? const Center(child: CircularProgressIndicator())
                : _tasks.isEmpty
                ? const Center(child: Text('No assigned tasks'))
                : ListView.builder(
                    itemCount: _tasks.length,
                    itemBuilder: (context, index) {
                      final task = _tasks[index];
                      return Card(
                        margin: const EdgeInsets.symmetric(
                          horizontal: 12,
                          vertical: 6,
                        ),
                        child: ListTile(
                          title: Text(
                            'Task #${task['id']?.toString().substring(0, 8) ?? ''}',
                          ),
                          subtitle: Text('Status: ${task['status']}'),
                          trailing: const Icon(Icons.chevron_right),
                          onTap: () {
                            // Task details
                          },
                        ),
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }
}
