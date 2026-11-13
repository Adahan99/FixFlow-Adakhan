import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';

import 'models.dart';

/// Everything the app knows about the signed-in user. Tokens live in secure storage only.
class Session {
  const Session({
    required this.serverUrl,
    required this.accessToken,
    required this.refreshToken,
    required this.user,
    required this.memberships,
    required this.activeOrganizationId,
  });

  factory Session.fromJson(Map<String, dynamic> j) => Session(
    serverUrl: j['server_url'] as String,
    accessToken: j['access_token'] as String,
    refreshToken: j['refresh_token'] as String,
    user: AppUser.fromJson(j['user'] as Map<String, dynamic>),
    memberships: (j['memberships'] as List<dynamic>)
        .map((m) => Membership.fromJson(m as Map<String, dynamic>))
        .toList(),
    activeOrganizationId: j['active_organization_id'] as String?,
  );

  Map<String, dynamic> toJson() => {
    'server_url': serverUrl,
    'access_token': accessToken,
    'refresh_token': refreshToken,
    'user': user.toJson(),
    'memberships': memberships.map((m) => m.toJson()).toList(),
    'active_organization_id': activeOrganizationId,
  };

  final String serverUrl;
  final String accessToken;
  final String refreshToken;
  final AppUser user;
  final List<Membership> memberships;
  final String? activeOrganizationId;

  Membership? get activeMembership {
    for (final m in memberships) {
      if (m.organizationId == activeOrganizationId) return m;
    }
    return null;
  }

  Session copyWith({
    String? accessToken,
    String? refreshToken,
    List<Membership>? memberships,
    String? activeOrganizationId,
  }) => Session(
    serverUrl: serverUrl,
    accessToken: accessToken ?? this.accessToken,
    refreshToken: refreshToken ?? this.refreshToken,
    user: user,
    memberships: memberships ?? this.memberships,
    activeOrganizationId: activeOrganizationId ?? this.activeOrganizationId,
  );
}

abstract class SessionStorage {
  Future<String?> read();
  Future<void> write(String value);
  Future<void> clear();
}

/// Android Keystore-backed storage for the session (access and refresh tokens).
class SecureSessionStorage implements SessionStorage {
  SecureSessionStorage([FlutterSecureStorage? storage])
    : _storage = storage ?? const FlutterSecureStorage();
  static const _key = 'fixflow_session';
  final FlutterSecureStorage _storage;

  @override
  Future<String?> read() => _storage.read(key: _key);
  @override
  Future<void> write(String value) => _storage.write(key: _key, value: value);
  @override
  Future<void> clear() => _storage.delete(key: _key);
}

class MemorySessionStorage implements SessionStorage {
  String? value;
  @override
  Future<String?> read() async => value;
  @override
  Future<void> write(String v) async => value = v;
  @override
  Future<void> clear() async => value = null;
}

/// Holds the current session in memory and mirrors it to [SessionStorage].
class SessionHolder {
  SessionHolder(this.storage);
  final SessionStorage storage;
  Session? current;

  Future<Session?> restore() async {
    final raw = await storage.read();
    if (raw == null) return current = null;
    try {
      return current = Session.fromJson(jsonDecode(raw) as Map<String, dynamic>);
    } on Object {
      await storage.clear(); // corrupt entry: force a fresh login
      return current = null;
    }
  }

  Future<void> update(Session? session) async {
    current = session;
    if (session == null) {
      await storage.clear();
    } else {
      await storage.write(jsonEncode(session.toJson()));
    }
  }
}
