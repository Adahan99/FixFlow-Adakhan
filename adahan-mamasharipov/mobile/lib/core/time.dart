import 'package:intl/intl.dart';
import 'package:timezone/data/latest.dart' as tzdata;
import 'package:timezone/timezone.dart' as tz;

bool _tzReady = false;

/// Converts a UTC instant into wall-clock time of the organization time zone (BIZ-04).
tz.TZDateTime inOrgZone(DateTime utc, String zone) {
  if (!_tzReady) {
    tzdata.initializeTimeZones();
    _tzReady = true;
  }
  tz.Location location;
  try {
    location = tz.getLocation(zone);
  } on Object {
    location = tz.UTC;
  }
  return tz.TZDateTime.from(utc, location);
}

String formatOrgTime(DateTime utc, String zone) => DateFormat.Hm().format(inOrgZone(utc, zone));

String formatOrgDate(DateTime utc, String zone) =>
    DateFormat('EEE, d MMM').format(inOrgZone(utc, zone));

String formatOrgDateTime(DateTime utc, String zone) =>
    DateFormat('d MMM, HH:mm').format(inOrgZone(utc, zone));

/// "Mon, 3 Nov 09:00–11:00" (or with both dates when the visit crosses midnight).
String formatWindow(DateTime start, DateTime? end, String zone) {
  final s = inOrgZone(start, zone);
  final head = '${DateFormat('EEE, d MMM').format(s)} ${DateFormat.Hm().format(s)}';
  if (end == null) return head;
  final e = inOrgZone(end, zone);
  final sameDay = s.year == e.year && s.month == e.month && s.day == e.day;
  return sameDay
      ? '$head–${DateFormat.Hm().format(e)}'
      : '$head – ${DateFormat('EEE, d MMM HH:mm').format(e)}';
}

enum JobGroup { today, upcoming, earlier }

/// Today / Upcoming / Earlier by the organization's calendar day of the visit start.
JobGroup groupFor(DateTime? visitStart, DateTime nowUtc, String zone) {
  if (visitStart == null) return JobGroup.upcoming;
  final v = inOrgZone(visitStart, zone);
  final n = inOrgZone(nowUtc, zone);
  final vDay = DateTime(v.year, v.month, v.day);
  final nDay = DateTime(n.year, n.month, n.day);
  if (vDay == nDay) return JobGroup.today;
  return vDay.isAfter(nDay) ? JobGroup.upcoming : JobGroup.earlier;
}

/// "45m", "3h 20m", "1h 05m", "2d 4h".
String formatDuration(int minutes) {
  final m = minutes.abs();
  if (m < 60) return '${m}m';
  if (m < 60 * 24) return '${m ~/ 60}h ${(m % 60).toString().padLeft(2, '0')}m';
  final hours = (m % (60 * 24)) ~/ 60;
  return hours == 0 ? '${m ~/ (60 * 24)}d' : '${m ~/ (60 * 24)}d ${hours}h';
}

/// Integer minor units (tyiyn) to "KGS 1,234.50". Integer math only: no float rounding.
String formatMoney(int minorUnits, String currency) {
  final sign = minorUnits < 0 ? '-' : '';
  final abs = minorUnits.abs();
  final whole = NumberFormat('#,##0', 'en_US').format(abs ~/ 100);
  return '$currency $sign$whole.${(abs % 100).toString().padLeft(2, '0')}';
}

const weekdayNames = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
