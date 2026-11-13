import 'package:material_ui/material_ui.dart';

/// Brand accent shared with the web panel (`--accent` in web/src/app/globals.css).
const Color brandColor = Color(0xFF0F766E);

/// Spacing scale: 4 / 8 / 12 / 16 / 24.
class Gap {
  static const double xs = 4, sm = 8, md = 12, lg = 16, xl = 24;
}

/// The semantic tones of the web badges (neutral / info / success / warning / danger).
enum Tone { neutral, info, success, warning, danger }

class ToneColors {
  const ToneColors(this.fg, this.bg);
  final Color fg;
  final Color bg;
}

ToneColors toneColors(Tone tone, Brightness b) {
  final dark = b == Brightness.dark;
  return switch (tone) {
    Tone.neutral => ToneColors(
      dark ? const Color(0xFFECECEF) : const Color(0xFF18181B),
      dark ? const Color(0xFF262A33) : const Color(0xFFECEEF2),
    ),
    Tone.info => ToneColors(
      dark ? const Color(0xFF7AA7FF) : const Color(0xFF1D4ED8),
      dark ? const Color(0xFF12203F) : const Color(0xFFDBEAFE),
    ),
    Tone.success => ToneColors(
      dark ? const Color(0xFF4ADE80) : const Color(0xFF15803D),
      dark ? const Color(0xFF0F2A1A) : const Color(0xFFDCFCE7),
    ),
    Tone.warning => ToneColors(
      dark ? const Color(0xFFFBBF24) : const Color(0xFFA35A07),
      dark ? const Color(0xFF2E2308) : const Color(0xFFFEF3C7),
    ),
    Tone.danger => ToneColors(
      dark ? const Color(0xFFF87171) : const Color(0xFFB91C1C),
      dark ? const Color(0xFF2F1215) : const Color(0xFFFEE2E2),
    ),
  };
}

ThemeData buildTheme(Brightness brightness) {
  final scheme = ColorScheme.fromSeed(seedColor: brandColor, brightness: brightness);
  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    visualDensity: VisualDensity.standard,
    materialTapTargetSize: MaterialTapTargetSize.padded,
    cardTheme: CardThemeData(
      elevation: 0,
      margin: EdgeInsets.zero,
      color: scheme.surface,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(12),
        side: BorderSide(color: scheme.outlineVariant),
      ),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(minimumSize: const Size(64, 56)),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(minimumSize: const Size(64, 48)),
    ),
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(minimumSize: const Size(48, 48)),
    ),
    inputDecorationTheme: const InputDecorationTheme(border: OutlineInputBorder()),
    appBarTheme: AppBarTheme(
      backgroundColor: scheme.surface,
      surfaceTintColor: Colors.transparent,
      scrolledUnderElevation: 0,
    ),
  );
}
