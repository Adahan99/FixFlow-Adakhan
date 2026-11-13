/// Build-time default server (MOB-09). The Android emulator reaches the host PC at 10.0.2.2;
/// a physical phone needs `--dart-define=API_BASE_URL=http://<PC LAN IP>:8000` or the Advanced
/// field on the login screen. No secrets are compiled in.
const String defaultServerUrl = String.fromEnvironment(
  'API_BASE_URL',
  defaultValue: 'http://10.0.2.2:8000',
);

const String apiPrefix = '/api/v1';

/// Turns whatever the user typed into a bare origin: adds `http://` when the scheme is missing and
/// strips trailing slashes and a pasted `/api/v1` suffix. Returns null when it is not a usable URL.
String? normalizeServerUrl(String raw) {
  var value = raw.trim();
  if (value.isEmpty) return null;
  if (!value.contains('://')) value = 'http://$value';
  final uri = Uri.tryParse(value);
  if (uri == null || uri.host.isEmpty) return null;
  if (uri.scheme != 'http' && uri.scheme != 'https') return null;
  var path = uri.path;
  while (path.endsWith('/')) {
    path = path.substring(0, path.length - 1);
  }
  if (path.endsWith(apiPrefix)) {
    path = path.substring(0, path.length - apiPrefix.length);
  }
  return Uri(
    scheme: uri.scheme,
    host: uri.host,
    port: uri.hasPort ? uri.port : null,
    path: path,
  ).toString();
}
