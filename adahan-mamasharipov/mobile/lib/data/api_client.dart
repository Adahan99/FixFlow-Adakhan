import 'dart:async';

import 'package:dio/dio.dart';
import 'package:path/path.dart' as p;

import '../core/config.dart';
import 'models.dart';
import 'session.dart';

enum ApiErrorKind {
  network,
  unauthorized,
  forbidden,
  notFound,
  conflict,
  validation,
  server,
  other,
}

/// A failed API call. [kind] is what the UI and the outbox branch on; [code] and [message] come
/// from the backend error envelope (API-01) when there is one.
class ApiException implements Exception {
  const ApiException(this.kind, this.message, {this.status, this.code = 'ERROR'});
  final ApiErrorKind kind;
  final int? status;
  final String code;
  final String message;

  bool get isNetwork => kind == ApiErrorKind.network;

  @override
  String toString() => message;
}

/// The single HTTP client of the app (TECH-03). Adds the bearer token and the explicit
/// `X-Organization-Id` header (ROLE-02), refreshes an expired access token once, and reports
/// reachability so the UI can show the offline banner (MOB-03).
class ApiClient {
  ApiClient({required this.holder, Dio? dio, this.onSessionExpired, this.onReachability})
    : dio =
          dio ??
          Dio(
            BaseOptions(
              connectTimeout: const Duration(seconds: 10),
              receiveTimeout: const Duration(seconds: 30),
              sendTimeout: const Duration(seconds: 60),
              validateStatus: (_) => true,
            ),
          );

  final SessionHolder holder;
  final Dio dio;
  final void Function()? onSessionExpired;
  final void Function(bool reachable)? onReachability;
  Future<bool>? _refreshing;

  String get _base => holder.current?.serverUrl ?? defaultServerUrl;

  Options _options({bool auth = true, Options? base}) {
    final s = holder.current;
    final headers = <String, dynamic>{...?base?.headers};
    if (auth && s != null) {
      headers['Authorization'] = 'Bearer ${s.accessToken}';
      final org = s.activeOrganizationId;
      if (org != null) headers['X-Organization-Id'] = org;
    }
    return (base ?? Options()).copyWith(headers: headers, validateStatus: (_) => true);
  }

  /// Sends a request built by [call]; [call] may run twice (once more after a token refresh), so
  /// it must build its body — including multipart streams — from scratch every time.
  Future<dynamic> _send(
    Future<Response<dynamic>> Function(Options options, String base) call, {
    bool auth = true,
  }) async {
    var response = await _attempt(call, auth);
    if (response.statusCode == 401 && auth && holder.current != null) {
      final refreshed = await _refreshOnce();
      if (!refreshed) {
        onSessionExpired?.call();
        throw _toException(response);
      }
      response = await _attempt(call, auth);
      if (response.statusCode == 401) {
        onSessionExpired?.call();
      }
    }
    final status = response.statusCode ?? 0;
    if (status >= 200 && status < 300) return response.data;
    throw _toException(response);
  }

  Future<Response<dynamic>> _attempt(
    Future<Response<dynamic>> Function(Options, String) call,
    bool auth,
  ) async {
    try {
      final response = await call(_options(auth: auth), _base + apiPrefix);
      onReachability?.call(true);
      return response;
    } on DioException catch (e) {
      onReachability?.call(false);
      throw ApiException(
        ApiErrorKind.network,
        e.type == DioExceptionType.connectionTimeout || e.type == DioExceptionType.receiveTimeout
            ? 'The server took too long to answer'
            : "Can't reach the server",
      );
    }
  }

  Future<bool> _refreshOnce() {
    return _refreshing ??= _refresh().whenComplete(() => _refreshing = null);
  }

  Future<bool> _refresh() async {
    final s = holder.current;
    if (s == null) return false;
    try {
      final response = await dio.post<dynamic>(
        '${s.serverUrl}$apiPrefix/auth/refresh',
        data: {'refresh_token': s.refreshToken},
      );
      if (response.statusCode != 200) return false;
      final data = response.data as Map<String, dynamic>;
      await holder.update(
        s.copyWith(
          accessToken: data['access_token'] as String,
          refreshToken: data['refresh_token'] as String,
        ),
      );
      return true;
    } on DioException {
      return false; // cannot tell: keep the session, the caller reports the network error
    }
  }

  ApiException _toException(Response<dynamic> r) {
    final status = r.statusCode ?? 0;
    var code = 'HTTP_$status';
    var message = 'Request failed ($status)';
    final data = r.data;
    if (data is Map<String, dynamic> && data['error'] is Map<String, dynamic>) {
      final error = data['error'] as Map<String, dynamic>;
      code = error['code'] as String? ?? code;
      message = error['message'] as String? ?? message;
      final details = error['details'];
      if (details is List && details.isNotEmpty && details.first is Map) {
        final first = (details.first as Map)['message'];
        if (first is String) message = '$message: $first';
      }
    }
    final kind = switch (status) {
      401 => ApiErrorKind.unauthorized,
      403 => ApiErrorKind.forbidden,
      404 => ApiErrorKind.notFound,
      409 => ApiErrorKind.conflict,
      400 || 422 => ApiErrorKind.validation,
      >= 500 => ApiErrorKind.server,
      _ => ApiErrorKind.other,
    };
    return ApiException(kind, message, status: status, code: code);
  }

  Future<dynamic> get(String path, {Map<String, dynamic>? query}) =>
      _send((o, base) => dio.get<dynamic>('$base$path', queryParameters: query, options: o));

  Future<dynamic> post(String path, {Object? body, bool auth = true}) => _send(
    (o, base) => dio.post<dynamic>('$base$path', data: body, options: o),
    auth: auth,
  );

  /// Multipart upload of one image; [fields] are sent as form fields.
  Future<dynamic> upload(
    String path, {
    required String filePath,
    required Map<String, String> fields,
  }) => _send((o, base) async {
    final name = p.basename(filePath);
    final form = FormData.fromMap({
      ...fields,
      'file': await MultipartFile.fromFile(filePath, filename: name, contentType: _imageType(name)),
    });
    return dio.post<dynamic>('$base$path', data: form, options: o);
  });

  /// Opens the Server-Sent Events stream (API-06) with the same auth and organization headers as
  /// every request. Returns the raw byte stream; it ends when the server or the network drops it.
  Future<Stream<List<int>>> openStream(String path, {CancelToken? cancel}) async {
    final response = await _attempt((o, base) {
      return dio.get<ResponseBody>(
        '$base$path',
        cancelToken: cancel,
        options: o.copyWith(
          responseType: ResponseType.stream,
          receiveTimeout: Duration.zero,
          headers: {...?o.headers, 'Accept': 'text/event-stream'},
        ),
      );
    }, true);
    final status = response.statusCode ?? 0;
    if (status != 200) throw _toException(response);
    return (response.data as ResponseBody).stream;
  }

  /// Authenticated image bytes (photos need the bearer header, so Image.network cannot be used).
  Future<List<int>> downloadBytes(String path) async {
    final response = await _attempt((o, base) async {
      return dio.get<List<int>>(
        '$base$path',
        options: o.copyWith(responseType: ResponseType.bytes),
      );
    }, true);
    final status = response.statusCode ?? 0;
    if (status != 200) throw _toException(response);
    return (response.data as List<dynamic>).cast<int>();
  }

  // ---- auth -----------------------------------------------------------------------------

  /// Signs in against [serverUrl]; returns the technician-only session (ROLE-01).
  Future<Session> login(String serverUrl, String email, String password) async {
    final response = await _attempt(
      (o, _) => dio.post<dynamic>(
        '$serverUrl$apiPrefix/auth/login',
        data: {'email': email, 'password': password},
        options: o,
      ),
      false,
    );
    final status = response.statusCode ?? 0;
    if (status != 200) {
      final e = _toException(response);
      if (status == 401) {
        throw ApiException(
          ApiErrorKind.unauthorized,
          e.code == 'ACCOUNT_DISABLED' ? e.message : 'Wrong email or password',
          status: 401,
          code: e.code,
        );
      }
      throw e;
    }
    final data = response.data as Map<String, dynamic>;
    final memberships = (data['memberships'] as List<dynamic>)
        .map((m) => Membership.fromJson(m as Map<String, dynamic>))
        .where((m) => m.role == 'TECHNICIAN')
        .toList();
    if (memberships.isEmpty) {
      throw const ApiException(
        ApiErrorKind.forbidden,
        'This account has no technician access in any organization',
        status: 403,
        code: 'NOT_A_TECHNICIAN',
      );
    }
    return Session(
      serverUrl: serverUrl,
      accessToken: data['access_token'] as String,
      refreshToken: data['refresh_token'] as String,
      user: AppUser.fromJson(data['user'] as Map<String, dynamic>),
      memberships: memberships,
      activeOrganizationId: memberships.length == 1 ? memberships.first.organizationId : null,
    );
  }

  /// Best effort: the local session is dropped regardless of the answer.
  Future<void> logoutRemote() async {
    try {
      await post('/auth/logout');
    } on ApiException {
      // Already expired or offline: the token dies on its own.
    }
  }
}

DioMediaType _imageType(String filename) {
  final ext = p.extension(filename).toLowerCase();
  return switch (ext) {
    '.png' => DioMediaType('image', 'png'),
    '.webp' => DioMediaType('image', 'webp'),
    _ => DioMediaType('image', 'jpeg'),
  };
}
