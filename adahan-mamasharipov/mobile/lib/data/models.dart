/// API models mirroring the backend schemas (RequestSummary, RequestDetail, ...). Fields are read
/// from the server response only; nothing here is invented client-side.
library;

enum RequestStatus {
  submitted('SUBMITTED'),
  triaged('TRIAGED'),
  scheduled('SCHEDULED'),
  accepted('ACCEPTED'),
  inProgress('IN_PROGRESS'),
  completed('COMPLETED'),
  closed('CLOSED'),
  canceled('CANCELED'),
  blocked('BLOCKED'),
  reopened('REOPENED');

  const RequestStatus(this.wire);
  final String wire;

  static RequestStatus parse(String value) => RequestStatus.values.firstWhere(
    (s) => s.wire == value,
    orElse: () => throw FormatException('Unknown request status: $value'),
  );
}

enum Priority {
  low('LOW'),
  normal('NORMAL'),
  high('HIGH');

  const Priority(this.wire);
  final String wire;

  static Priority parse(String value) => Priority.values.firstWhere(
    (p) => p.wire == value,
    orElse: () => throw FormatException('Unknown priority: $value'),
  );
}

DateTime _dt(Object? v) => DateTime.parse(v as String).toUtc();
DateTime? _dtOrNull(Object? v) => v == null ? null : _dt(v);

class AppUser {
  const AppUser({required this.id, required this.email, required this.fullName});
  factory AppUser.fromJson(Map<String, dynamic> j) => AppUser(
    id: j['id'] as String,
    email: j['email'] as String,
    fullName: j['full_name'] as String,
  );
  Map<String, dynamic> toJson() => {'id': id, 'email': email, 'full_name': fullName};
  final String id;
  final String email;
  final String fullName;
}

class Membership {
  const Membership({
    required this.organizationId,
    required this.organizationName,
    required this.timezone,
    required this.role,
  });
  factory Membership.fromJson(Map<String, dynamic> j) => Membership(
    organizationId: j['organization_id'] as String,
    organizationName: j['organization_name'] as String,
    timezone: j['timezone'] as String,
    role: j['role'] as String,
  );
  Map<String, dynamic> toJson() => {
    'organization_id': organizationId,
    'organization_name': organizationName,
    'timezone': timezone,
    'role': role,
  };
  final String organizationId;
  final String organizationName;
  final String timezone;
  final String role;
}

class Sla {
  const Sla({
    required this.status,
    required this.dueAt,
    required this.remainingMinutes,
    required this.paused,
  });
  factory Sla.fromJson(Map<String, dynamic> j) => Sla(
    status: j['status'] as String?,
    dueAt: _dtOrNull(j['due_at']),
    remainingMinutes: j['remaining_minutes'] as int?,
    paused: j['paused'] as bool? ?? false,
  );
  final String? status; // ON_TRACK | AT_RISK | OVERDUE | PAUSED | MET | BREACHED
  final DateTime? dueAt;
  final int? remainingMinutes;
  final bool paused;
}

class RequestSummary {
  const RequestSummary({
    required this.id,
    required this.title,
    required this.status,
    required this.priority,
    required this.categoryName,
    required this.propertyName,
    required this.propertyAddress,
    required this.assetId,
    required this.visitStart,
    required this.visitEnd,
    required this.sla,
    required this.createdAt,
  });
  factory RequestSummary.fromJson(Map<String, dynamic> j) => RequestSummary(
    id: j['id'] as String,
    title: j['title'] as String,
    status: RequestStatus.parse(j['status'] as String),
    priority: Priority.parse(j['priority'] as String),
    categoryName: j['category_name'] as String,
    propertyName: j['property_name'] as String,
    propertyAddress: j['property_address'] as String,
    assetId: j['asset_id'] as String?,
    visitStart: _dtOrNull(j['visit_start']),
    visitEnd: _dtOrNull(j['visit_end']),
    sla: Sla.fromJson(j['sla'] as Map<String, dynamic>),
    createdAt: _dt(j['created_at']),
  );
  final String id;
  final String title;
  final RequestStatus status;
  final Priority priority;
  final String categoryName;
  final String propertyName;
  final String propertyAddress;
  final String? assetId;
  final DateTime? visitStart;
  final DateTime? visitEnd;
  final Sla sla;
  final DateTime createdAt;
}

class AllowedAction {
  const AllowedAction({required this.action, required this.toStatus, required this.reasonRequired});
  factory AllowedAction.fromJson(Map<String, dynamic> j) => AllowedAction(
    action: j['action'] as String,
    toStatus: j['to_status'] == null ? null : RequestStatus.parse(j['to_status'] as String),
    reasonRequired: j['reason_required'] as bool? ?? false,
  );
  final String action; // accept | decline | start | block | unblock | complete | ...
  final RequestStatus? toStatus;
  final bool reasonRequired;
}

class EstimateLine {
  const EstimateLine({required this.description, required this.quantity, required this.totalTyiyn});
  factory EstimateLine.fromJson(Map<String, dynamic> j) => EstimateLine(
    description: j['description'] as String,
    quantity: j['quantity'] as int,
    totalTyiyn: j['total_tyiyn'] as int,
  );
  final String description;
  final int quantity;
  final int totalTyiyn;
}

/// An estimate. The request detail carries the brief form; [lines] and labor come from
/// `GET /requests/{id}/estimates` and are empty/null when only the brief form is known.
class EstimateBrief {
  const EstimateBrief({
    required this.id,
    required this.version,
    required this.status,
    required this.currency,
    required this.totalTyiyn,
    this.laborMinutes,
    this.laborTotalTyiyn,
    this.lines = const [],
  });
  factory EstimateBrief.fromJson(Map<String, dynamic> j) => EstimateBrief(
    id: j['id'] as String,
    version: j['version'] as int,
    status: j['status'] as String,
    currency: j['currency'] as String,
    totalTyiyn: j['total_tyiyn'] as int,
    laborMinutes: j['labor_minutes'] as int?,
    laborTotalTyiyn: j['labor_total_tyiyn'] as int?,
    lines: (j['lines'] as List<dynamic>? ?? const [])
        .map((l) => EstimateLine.fromJson(l as Map<String, dynamic>))
        .toList(),
  );
  final String id;
  final int version;
  final String status; // DRAFT | AWAITING_APPROVAL | APPROVED | REJECTED | SUPERSEDED
  final String currency;
  final int totalTyiyn;
  final int? laborMinutes;
  final int? laborTotalTyiyn;
  final List<EstimateLine> lines;
}

class MaterialUse {
  const MaterialUse({
    required this.id,
    required this.itemName,
    required this.quantity,
    required this.totalTyiyn,
    required this.usedAt,
  });
  factory MaterialUse.fromJson(Map<String, dynamic> j) => MaterialUse(
    id: j['id'] as String,
    itemName: j['item_name'] as String,
    quantity: j['quantity'] as int,
    totalTyiyn: j['total_tyiyn'] as int,
    usedAt: _dt(j['used_at']),
  );
  final String id;
  final String itemName;
  final int quantity;
  final int totalTyiyn;
  final DateTime usedAt;
}

class NoteItem {
  const NoteItem({
    required this.id,
    required this.visibility,
    required this.body,
    required this.createdAt,
  });
  factory NoteItem.fromJson(Map<String, dynamic> j) => NoteItem(
    id: j['id'] as String,
    visibility: j['visibility'] as String,
    body: j['body'] as String,
    createdAt: _dt(j['created_at']),
  );
  final String id;
  final String visibility; // PUBLIC | INTERNAL
  final String body;
  final DateTime createdAt;
}

class FileItem {
  const FileItem({
    required this.id,
    required this.kind,
    required this.noteId,
    required this.contentType,
  });
  factory FileItem.fromJson(Map<String, dynamic> j) => FileItem(
    id: j['id'] as String,
    kind: j['kind'] as String,
    noteId: j['note_id'] as String?,
    contentType: j['content_type'] as String,
  );
  final String id;
  final String kind; // REQUEST_IMAGE | COMPLETION_PHOTO | NOTE_ATTACHMENT
  final String? noteId;
  final String contentType;
}

class HistoryItem {
  const HistoryItem({
    required this.fromStatus,
    required this.toStatus,
    required this.reason,
    required this.createdAt,
  });
  factory HistoryItem.fromJson(Map<String, dynamic> j) => HistoryItem(
    fromStatus: j['from_status'] == null ? null : RequestStatus.parse(j['from_status'] as String),
    toStatus: RequestStatus.parse(j['to_status'] as String),
    reason: j['reason'] as String?,
    createdAt: _dt(j['created_at']),
  );
  final RequestStatus? fromStatus;
  final RequestStatus toStatus;
  final String? reason;
  final DateTime createdAt;
}

class RequestDetail {
  const RequestDetail({
    required this.summary,
    required this.description,
    required this.assetName,
    required this.accessInstructions,
    required this.estimates,
    required this.materials,
    required this.notes,
    required this.files,
    required this.history,
    required this.allowedActions,
    this.enRouteAt,
    this.enRouteEtaMinutes,
  });
  factory RequestDetail.fromJson(Map<String, dynamic> j) {
    List<T> list<T>(String key, T Function(Map<String, dynamic>) f) =>
        (j[key] as List<dynamic>? ?? const []).map((e) => f(e as Map<String, dynamic>)).toList();
    // "On my way" lives on the current (not declined / canceled) assignment.
    Map<String, dynamic>? current;
    for (final a in (j['assignments'] as List<dynamic>? ?? const [])) {
      final m = a as Map<String, dynamic>;
      if (m['status'] != 'DECLINED' && m['status'] != 'CANCELED') current = m;
    }
    return RequestDetail(
      enRouteAt: _dtOrNull(current?['en_route_at']),
      enRouteEtaMinutes: current?['eta_minutes'] as int?,
      summary: RequestSummary.fromJson(j),
      description: j['description'] as String,
      assetName: j['asset_name'] as String?,
      accessInstructions: j['property_contact_instructions'] as String? ?? '',
      estimates: list(
        j['estimates_full'] is List ? 'estimates_full' : 'estimates',
        EstimateBrief.fromJson,
      ),
      materials: list('materials', MaterialUse.fromJson),
      notes: list('notes', NoteItem.fromJson),
      files: list('files', FileItem.fromJson),
      history: list('history', HistoryItem.fromJson),
      allowedActions: list('allowed_actions', AllowedAction.fromJson),
    );
  }
  final RequestSummary summary;
  final String description;
  final String? assetName;
  final String accessInstructions;
  final List<EstimateBrief> estimates;
  final List<MaterialUse> materials;
  final List<NoteItem> notes;
  final List<FileItem> files;
  final List<HistoryItem> history;
  final List<AllowedAction> allowedActions;

  /// When the technician told the customer they are on the way, and the ETA they gave.
  final DateTime? enRouteAt;
  final int? enRouteEtaMinutes;

  int get completionPhotoCount => files.where((f) => f.kind == 'COMPLETION_PHOTO').length;

  /// Why the server would refuse "start" right now (EST-04), or null.
  String? get startBlockedReason {
    for (final e in estimates) {
      if (e.status == 'AWAITING_APPROVAL') {
        return 'Estimate is awaiting customer approval';
      }
      if (e.status == 'REJECTED') {
        return 'Estimate was rejected and must be replaced';
      }
    }
    return null;
  }

  AllowedAction? action(String name) {
    for (final a in allowedActions) {
      if (a.action == name) return a;
    }
    return null;
  }
}

class AppNotification {
  const AppNotification({
    required this.id,
    required this.type,
    required this.title,
    required this.body,
    required this.requestId,
    required this.readAt,
    required this.createdAt,
  });
  factory AppNotification.fromJson(Map<String, dynamic> j) => AppNotification(
    id: j['id'] as String,
    type: j['type'] as String,
    title: j['title'] as String,
    body: j['body'] as String,
    requestId: j['service_request_id'] as String?,
    readAt: _dtOrNull(j['read_at']),
    createdAt: _dt(j['created_at']),
  );
  final String id;
  final String type;
  final String title;
  final String body;
  final String? requestId;
  final DateTime? readAt;
  final DateTime createdAt;
  bool get unread => readAt == null;
}

class InventoryItem {
  const InventoryItem({
    required this.id,
    required this.code,
    required this.name,
    required this.unit,
    required this.quantity,
    required this.isLowStock,
  });
  factory InventoryItem.fromJson(Map<String, dynamic> j) => InventoryItem(
    id: j['id'] as String,
    code: j['code'] as String,
    name: j['name'] as String,
    unit: j['unit'] as String,
    quantity: j['quantity'] as int,
    isLowStock: j['is_low_stock'] as bool? ?? false,
  );
  final String id;
  final String code;
  final String name;
  final String unit;
  final int quantity;
  final bool isLowStock;
}

class AvailabilityInterval {
  const AvailabilityInterval({
    required this.weekday,
    required this.startTime,
    required this.endTime,
  });
  factory AvailabilityInterval.fromJson(Map<String, dynamic> j) => AvailabilityInterval(
    weekday: j['weekday'] as int,
    startTime: (j['start_time'] as String).substring(0, 5),
    endTime: (j['end_time'] as String).substring(0, 5),
  );
  final int weekday; // 0 = Monday, organization-local times
  final String startTime;
  final String endTime;
}

class TimeOff {
  const TimeOff({
    required this.id,
    required this.startAt,
    required this.endAt,
    required this.reason,
  });
  factory TimeOff.fromJson(Map<String, dynamic> j) => TimeOff(
    id: j['id'] as String,
    startAt: _dt(j['start_at']),
    endAt: _dt(j['end_at']),
    reason: j['reason'] as String?,
  );
  final String id;
  final DateTime startAt;
  final DateTime endAt;
  final String? reason;
}
