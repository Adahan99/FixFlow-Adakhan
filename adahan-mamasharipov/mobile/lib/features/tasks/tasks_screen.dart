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
  String? _errorMessage;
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

    _errorMessage = null;
    try {
      // For a technician the server returns only requests assigned to them (ROLE-03).
      final res = await ApiClient.get('/requests?page_size=100');
      final items = (res as Map<String, dynamic>)['items'] as List<dynamic>;
      _tasks = items;
      await OfflineStorage.saveTasks(items);
      _isOffline = false;
    } on ApiException catch (e) {
      // The server answered: show its error, never pretend to be offline (MOB-03).
      _errorMessage = e.statusCode == 401
          ? 'Session expired. Please sign in again.'
          : e.message;
      _isOffline = false;
    } on Exception {
      // No connection: fall back to the last synced tasks (MOB-04).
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
          if (_errorMessage != null)
            Container(
              width: double.infinity,
              color: Colors.red.shade50,
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
              child: Text(
                _errorMessage!,
                style: TextStyle(color: Colors.red.shade800, fontSize: 13),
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
                          title: Text('${task['title']}'),
                          subtitle: Text(
                            '${task['property_name']} · ${task['status']}',
                          ),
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
