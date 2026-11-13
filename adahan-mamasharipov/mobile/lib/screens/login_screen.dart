import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../core/config.dart';
import '../core/theme.dart';
import '../data/api_client.dart';
import '../state/providers.dart';
import '../ui/widgets.dart';

/// FixFlow's own mark (same artwork as the launcher icon): a bold "F" with a flow dot.
class BrandMark extends StatelessWidget {
  const BrandMark({super.key, this.size = 72});
  final double size;

  @override
  Widget build(BuildContext context) => Semantics(
    label: 'FixFlow',
    image: true,
    child: CustomPaint(size: Size.square(size), painter: const _MarkPainter()),
  );
}

class _MarkPainter extends CustomPainter {
  const _MarkPainter();

  @override
  void paint(Canvas canvas, Size size) {
    // Launcher viewport is 108 with the tile at 18..90; map that tile onto the widget.
    final k = size.width / 72;
    Rect r(double l, double t, double w, double h) =>
        Rect.fromLTWH((l - 18) * k, (t - 18) * k, w * k, h * k);
    canvas.drawRRect(
      RRect.fromRectAndRadius(Offset.zero & size, Radius.circular(size.width * 0.22)),
      Paint()..color = brandColor,
    );
    final white = Paint()..color = Colors.white;
    canvas
      ..drawRect(r(38, 32, 10, 44), white)
      ..drawRect(r(38, 32, 32, 10), white)
      ..drawRect(r(38, 50, 24, 10), white)
      ..drawCircle(Offset((66 - 18) * k, (71 - 18) * k), 6 * k, white);
  }

  @override
  bool shouldRepaint(_MarkPainter oldDelegate) => false;
}

String loginErrorText(Object error) {
  if (error is! ApiException) return 'Unexpected error. Try again.';
  return switch (error.kind) {
    ApiErrorKind.network =>
      "Can't reach the server. Check your connection and the Server URL under Advanced.",
    ApiErrorKind.unauthorized => 'Wrong email or password.',
    ApiErrorKind.forbidden when error.code == 'ACCOUNT_DISABLED' =>
      'This account is disabled. Contact your administrator.',
    _ => error.message,
  };
}

class LoginScreen extends ConsumerStatefulWidget {
  const LoginScreen({super.key});

  @override
  ConsumerState<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends ConsumerState<LoginScreen> {
  final _form = GlobalKey<FormState>();
  final _email = TextEditingController();
  final _password = TextEditingController();
  late final _server = TextEditingController(text: initialServerUrl(ref.read(localDbProvider)));
  bool _busy = false;
  bool _hide = true;
  String? _error;

  @override
  void dispose() {
    _email.dispose();
    _password.dispose();
    _server.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_busy || !_form.currentState!.validate()) return;
    final server = normalizeServerUrl(_server.text)!;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await ref.read(authProvider.notifier).login(server, _email.text.trim(), _password.text);
    } on Object catch (e) {
      if (mounted) setState(() => _error = loginErrorText(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    return Scaffold(
      body: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(Gap.xl),
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 420),
              child: AutofillGroup(
                child: Form(
                  key: _form,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const Center(child: BrandMark()),
                      const SizedBox(height: Gap.lg),
                      Text(
                        'FixFlow',
                        textAlign: TextAlign.center,
                        style: t.textTheme.headlineMedium?.copyWith(fontWeight: FontWeight.w700),
                      ),
                      Text(
                        'Technician sign in',
                        textAlign: TextAlign.center,
                        style: t.textTheme.bodyLarge?.copyWith(
                          color: t.colorScheme.onSurfaceVariant,
                        ),
                      ),
                      const SizedBox(height: Gap.xl),
                      TextFormField(
                        key: const Key('login-email'),
                        controller: _email,
                        keyboardType: TextInputType.emailAddress,
                        autofillHints: const [AutofillHints.username],
                        textInputAction: TextInputAction.next,
                        autocorrect: false,
                        decoration: const InputDecoration(
                          labelText: 'Email',
                          prefixIcon: Icon(Icons.mail_outline),
                        ),
                        validator: (v) =>
                            (v == null || !v.contains('@')) ? 'Enter your email' : null,
                      ),
                      const SizedBox(height: Gap.lg),
                      TextFormField(
                        key: const Key('login-password'),
                        controller: _password,
                        obscureText: _hide,
                        autofillHints: const [AutofillHints.password],
                        textInputAction: TextInputAction.done,
                        onFieldSubmitted: (_) => _submit(),
                        decoration: InputDecoration(
                          labelText: 'Password',
                          prefixIcon: const Icon(Icons.lock_outline),
                          suffixIcon: IconButton(
                            tooltip: _hide ? 'Show password' : 'Hide password',
                            icon: Icon(_hide ? Icons.visibility : Icons.visibility_off),
                            onPressed: () => setState(() => _hide = !_hide),
                          ),
                        ),
                        validator: (v) => (v == null || v.isEmpty) ? 'Enter your password' : null,
                      ),
                      if (_error != null) ...[const SizedBox(height: Gap.lg), InlineError(_error!)],
                      const SizedBox(height: Gap.xl),
                      FilledButton(
                        key: const Key('login-submit'),
                        onPressed: _busy ? null : _submit,
                        child: _busy
                            ? const SizedBox(
                                width: 22,
                                height: 22,
                                child: CircularProgressIndicator(strokeWidth: 2),
                              )
                            : const Text('Sign in'),
                      ),
                      const SizedBox(height: Gap.md),
                      Theme(
                        data: t.copyWith(dividerColor: Colors.transparent),
                        child: ExpansionTile(
                          tilePadding: EdgeInsets.zero,
                          childrenPadding: const EdgeInsets.only(bottom: Gap.sm, top: Gap.xs),
                          title: const Text('Advanced'),
                          children: [
                            TextFormField(
                              key: const Key('login-server'),
                              controller: _server,
                              keyboardType: TextInputType.url,
                              autocorrect: false,
                              decoration: const InputDecoration(
                                labelText: 'Server URL',
                                helperText:
                                    'Emulator: http://10.0.2.2:8000 · Phone: http://<PC IP>:8000',
                                helperMaxLines: 2,
                                prefixIcon: Icon(Icons.dns_outlined),
                              ),
                              validator: (v) => normalizeServerUrl(v ?? '') == null
                                  ? 'Enter a valid http(s) address'
                                  : null,
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Covers the app when the session has expired (AUTH-04). Signing in again as the same user
/// resumes exactly where the technician was; nothing queued is lost.
class ReLoginOverlay extends ConsumerStatefulWidget {
  const ReLoginOverlay({super.key});

  @override
  ConsumerState<ReLoginOverlay> createState() => _ReLoginOverlayState();
}

class _ReLoginOverlayState extends ConsumerState<ReLoginOverlay> {
  final _password = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _password.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final session = ref.read(authProvider).session;
    if (session == null || _busy || _password.text.isEmpty) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await ref
          .read(authProvider.notifier)
          .login(session.serverUrl, session.user.email, _password.text);
    } on Object catch (e) {
      if (mounted) setState(() => _error = loginErrorText(e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context);
    final session = ref.watch(authProvider).session;
    final queued = ref.watch(outboxProvider).length;
    return Material(
      color: Colors.black54,
      child: SafeArea(
        child: Center(
          child: SingleChildScrollView(
            padding: const EdgeInsets.all(Gap.xl),
            child: Card(
              child: Padding(
                padding: const EdgeInsets.all(Gap.xl),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Icon(Icons.lock_clock_outlined, size: 40, color: t.colorScheme.primary),
                    const SizedBox(height: Gap.md),
                    Text(
                      'Session expired',
                      textAlign: TextAlign.center,
                      style: t.textTheme.titleLarge,
                    ),
                    const SizedBox(height: Gap.sm),
                    Text(
                      queued == 0
                          ? 'Sign in again to continue where you left off.'
                          : 'Sign in again to continue. Your $queued unsent '
                                '${queued == 1 ? 'item is' : 'items are'} safe on this device.',
                      textAlign: TextAlign.center,
                    ),
                    const SizedBox(height: Gap.lg),
                    Text(session?.user.email ?? '', textAlign: TextAlign.center),
                    const SizedBox(height: Gap.md),
                    TextField(
                      key: const Key('relogin-password'),
                      controller: _password,
                      obscureText: true,
                      onSubmitted: (_) => _submit(),
                      decoration: const InputDecoration(labelText: 'Password'),
                    ),
                    if (_error != null) ...[const SizedBox(height: Gap.md), InlineError(_error!)],
                    const SizedBox(height: Gap.lg),
                    FilledButton(
                      onPressed: _busy ? null : _submit,
                      child: Text(_busy ? 'Signing in…' : 'Sign in'),
                    ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
