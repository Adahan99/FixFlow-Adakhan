import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:fixflow_mobile/data/api_client.dart';
import 'package:fixflow_mobile/data/local_db.dart';
import 'package:fixflow_mobile/data/models.dart';
import 'package:fixflow_mobile/data/repository.dart';
import 'package:fixflow_mobile/data/session.dart';
import 'package:fixflow_mobile/state/providers.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

const orgId = '11111111-1111-1111-1111-111111111111';
const jobId = '22222222-2222-2222-2222-222222222222';
const zone = 'Asia/Bishkek';

typedef Handler = FutureOr<(int, Object?)> Function(RequestOptions request);

/// HTTP is mocked here and only here: a Dio adapter that answers from [handlers] and records
/// every request. `offline = true` makes every call fail like a dropped connection.
class FakeServer implements HttpClientAdapter {
  final handlers = <String, Handler>{};
  final requests = <RequestOptions>[];
  bool offline = false;

  void on(String method, String path, Handler handler) =>
      handlers['$method /api/v1$path'] = handler;

  List<RequestOptions> sent(String method, String path) =>
      requests.where((r) => r.method == method && r.uri.path == '/api/v1$path').toList();

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    requests.add(options);
    // A real adapter consumes the body; this also releases the multipart file handles (Windows
    // refuses to delete a file that is still open).
    if (requestStream != null) await requestStream.drain<void>();
    if (offline) {
      throw DioException.connectionError(requestOptions: options, reason: 'offline');
    }
    final handler = handlers['${options.method} ${options.uri.path}'];
    final (status, body) = handler == null
        ? (404, error('NOT_FOUND', 'No handler for ${options.method} ${options.uri.path}'))
        : await handler(options);
    return ResponseBody.fromString(
      jsonEncode(body),
      status,
      headers: {
        Headers.contentTypeHeader: [Headers.jsonContentType],
      },
    );
  }

  @override
  void close({bool force = false}) {}
}

Map<String, dynamic> error(String code, String message) => {
  'error': {'code': code, 'message': message, 'details': <Object>[]},
};

Session testSession() => const Session(
  serverUrl: 'http://test',
  accessToken: 'access',
  refreshToken: 'refresh',
  user: AppUser(id: 'u1', email: 'tech@apex.example.com', fullName: 'Tom Technician'),
  memberships: [
    Membership(
      organizationId: orgId,
      organizationName: 'Apex Facilities',
      timezone: zone,
      role: 'TECHNICIAN',
    ),
  ],
  activeOrganizationId: orgId,
);

/// The data layer wired to a [FakeServer] and a real SQLite database.
class Env {
  Env({LocalDb? db, Directory? filesDir})
    : db = db ?? LocalDb.inMemory(),
      filesDir = filesDir ?? Directory.systemTemp.createTempSync('fixflow_test') {
    holder.current = testSession();
    api = ApiClient(
      holder: holder,
      dio: Dio(BaseOptions(validateStatus: (_) => true))..httpClientAdapter = server,
    );
    repo = Repository(api: api, db: this.db, holder: holder, filesDir: this.filesDir);
  }

  final server = FakeServer();
  final holder = SessionHolder(MemorySessionStorage());
  final LocalDb db;
  final Directory filesDir;
  late final ApiClient api;
  late final Repository repo;

  ProviderContainer container() => ProviderContainer(
    retry: (_, _) => null,
    overrides: [
      sessionHolderProvider.overrideWithValue(holder),
      localDbProvider.overrideWithValue(db),
      filesDirProvider.overrideWithValue(filesDir),
      apiClientProvider.overrideWithValue(api),
    ],
  );
}

Widget host(ProviderContainer container, Widget child, {double textScale = 1}) =>
    UncontrolledProviderScope(
      container: container,
      child: MaterialApp(
        builder: (context, c) => MediaQuery(
          data: MediaQuery.of(context).copyWith(textScaler: TextScaler.linear(textScale)),
          child: c!,
        ),
        home: child,
      ),
    );

// ---- API fixtures: the shapes the backend returns (RequestSummary / RequestDetail) ----------

Map<String, dynamic> summaryJson({
  String id = jobId,
  String status = 'SCHEDULED',
  String title = 'Replace leaking boiler valve',
  DateTime? visitStart,
}) {
  final start = (visitStart ?? DateTime.now()).toUtc();
  return {
    'id': id,
    'title': title,
    'status': status,
    'priority': 'HIGH',
    'category_id': 'c1',
    'category_name': 'Plumbing',
    'property_id': 'p1',
    'property_name': 'Apex Tower',
    'property_address': '12 Chuy Avenue, Bishkek',
    'asset_id': 'a1',
    'customer_id': null,
    'technician_profile_id': 't1',
    'technician_name': 'Tom Technician',
    'visit_start': start.toIso8601String(),
    'visit_end': start.add(const Duration(hours: 2)).toIso8601String(),
    'sla': {
      'due_at': start.add(const Duration(hours: 4)).toIso8601String(),
      'at_risk_at': null,
      'status': 'ON_TRACK',
      'budget_minutes': 480,
      'remaining_minutes': 200,
      'paused': false,
      'escalated_at': null,
    },
    'created_at': start.subtract(const Duration(days: 1)).toIso8601String(),
  };
}

Map<String, dynamic> action(String name, String to, {bool reason = false}) => {
  'action': name,
  'to_status': to,
  'reason_required': reason,
};

Map<String, dynamic> detailJson({
  String status = 'SCHEDULED',
  List<Map<String, dynamic>>? actions,
  List<Map<String, dynamic>> files = const [],
  List<Map<String, dynamic>> notes = const [],
  List<Map<String, dynamic>> estimates = const [],
  List<Map<String, dynamic>> materials = const [],
  List<Map<String, dynamic>> assignments = const [],
}) => {
  ...summaryJson(status: status),
  'organization_id': orgId,
  'description': 'Valve under the boiler drips constantly.',
  'customer_name': null,
  'asset_name': 'Boiler B-2',
  'property_contact_instructions': 'Key at the front desk, ask for Aida.',
  'desired_window_start': null,
  'desired_window_end': null,
  'duplicate_of_id': null,
  'assignments': assignments,
  'estimates': estimates,
  'materials': materials,
  'notes': notes,
  'files': files,
  'history': [
    {
      'from_status': 'TRIAGED',
      'to_status': 'SCHEDULED',
      'actor_id': 'd1',
      'reason': null,
      'created_at': DateTime.now().toUtc().toIso8601String(),
    },
  ],
  'allowed_actions':
      actions ?? [action('accept', 'ACCEPTED'), action('decline', 'TRIAGED', reason: true)],
};

Map<String, dynamic> photoJson(String id) => {
  'id': id,
  'kind': 'COMPLETION_PHOTO',
  'note_id': null,
  'content_type': 'image/jpeg',
  'size_bytes': 1000,
  'width': 10,
  'height': 10,
  'uploaded_by_id': 'u1',
  'created_at': DateTime.now().toUtc().toIso8601String(),
};

Map<String, dynamic> page(List<Object?> items) => {
  'items': items,
  'total': items.length,
  'page': 1,
  'page_size': 100,
};
