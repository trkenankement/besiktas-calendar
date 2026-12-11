"""Yayından önce docs/ içindeki ICS akışlarını denetler; bir sorun varsa sıfır olmayan kodla çıkar.

Denetimler (yalnızca standart kütüphane; icalendar varsa ayrıca onunla da ayrıştırılır):
- her dosya CRLF satır sonu kullanır, tek bir VCALENDAR ile sarılıdır ve hiçbir fiziksel satırı 75 oktetten uzun değildir;
- her VEVENT'te tek UID ve tek DTSTART vardır; UID'ler dosya içinde benzersizdir;
- `<kulüp>-all.ics` tam olarak futbol ve basketbol akışlarının birleşimidir (aynı UID'ler, aynı başlangıçlar);
- `--previous` klasöründeki önceki sürüme göre gelecekteki maç sayısı yarıdan fazla düşmemiştir
  (ikisi de aynı "şimdi"ye göre sayılır; önceki sayı küçükse bu denetim atlanır).

Kullanım: python scripts/validate_calendars.py docs --previous ÖNCEKİ_KLASÖR [--require-icalendar]
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

TURKEY = timezone(timedelta(hours=3))  # Türkiye yaz saati uygulamaz; tarih-yalnız etkinlikler Türkiye gününe göredir
MAX_OCTETS = 75
MIN_PREVIOUS_FUTURE = 4  # önceki akışta bundan az gelecek maç varsa (sezon sonu) düşüş denetimi yapılmaz
FEED_KINDS = ("all", "football", "basketball")


@dataclass(frozen=True)
class Event:
    uid: str
    dtstart: str  # ham değer (parametreleriyle), akışlar arası karşılaştırma için
    start: datetime | date
    cancelled: bool


@dataclass
class Feed:
    path: Path
    events: list[Event]


class InvalidCalendar(ValueError):
    pass


def _parse_start(prop: str, name: str) -> datetime | date:
    """`DTSTART;VALUE=DATE:20261224`, `DTSTART:20261224T170000Z` ya da `DTSTART;TZID=...:20261224T200000`."""
    head, _, value = prop.partition(":")
    params = head.upper().split(";")[1:]
    try:
        if "VALUE=DATE" in params:
            return datetime.strptime(value, "%Y%m%d").date()
        if value.endswith("Z"):
            return datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)
        # TZID'li ya da yüzen saat: yayınladığımız akışlar Türkiye saatindedir.
        return datetime.strptime(value, "%Y%m%dT%H%M%S").replace(tzinfo=TURKEY)
    except ValueError as exc:
        raise InvalidCalendar(f"{name}: okunamayan DTSTART: {prop!r}") from exc


def parse(data: bytes, name: str = "takvim") -> list[Event]:
    """Yapısal denetimleri yapar ve etkinlikleri döndürür; sorun varsa InvalidCalendar fırlatır."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise InvalidCalendar(f"{name}: UTF-8 değil") from exc
    if not text.endswith("\r\n"):
        raise InvalidCalendar(f"{name}: dosya CRLF ile bitmiyor")
    physical = text[:-2].split("\r\n")
    for number, line in enumerate(physical, 1):
        if "\n" in line or "\r" in line:
            raise InvalidCalendar(f"{name}: {number}. satırda CRLF olmayan satır sonu")
        if len(line.encode("utf-8")) > MAX_OCTETS:
            raise InvalidCalendar(f"{name}: {number}. satır {MAX_OCTETS} oktetten uzun")
    logical: list[str] = []
    for line in physical:
        if line[:1] in (" ", "\t"):
            if not logical:
                raise InvalidCalendar(f"{name}: dosya katlanmış bir satırla başlıyor")
            logical[-1] += line[1:]
        else:
            logical.append(line)
    if not logical or logical[0] != "BEGIN:VCALENDAR" or logical[-1] != "END:VCALENDAR":
        raise InvalidCalendar(f"{name}: BEGIN:VCALENDAR ... END:VCALENDAR ile sarılı değil")
    if logical.count("BEGIN:VCALENDAR") != 1 or logical.count("END:VCALENDAR") != 1:
        raise InvalidCalendar(f"{name}: birden fazla VCALENDAR")

    events: list[Event] = []
    stack: list[str] = []
    current: list[str] | None = None
    for line in logical[1:-1]:
        if line.startswith("BEGIN:"):
            stack.append(line[6:])
            if line == "BEGIN:VEVENT":
                if len(stack) != 1:
                    raise InvalidCalendar(f"{name}: iç içe VEVENT")
                current = []
            continue
        if line.startswith("END:"):
            if not stack or stack.pop() != line[4:]:
                raise InvalidCalendar(f"{name}: eşleşmeyen {line}")
            if line == "END:VEVENT" and current is not None:
                events.append(_event(current, name))
                current = None
            continue
        if current is not None and len(stack) == 1:
            current.append(line)
    if stack:
        raise InvalidCalendar(f"{name}: kapanmamış {stack[-1]}")

    seen: set[str] = set()
    for event in events:
        if event.uid in seen:
            raise InvalidCalendar(f"{name}: UID iki kez kullanılmış: {event.uid}")
        seen.add(event.uid)
    return events


def _event(lines: list[str], name: str) -> Event:
    def props(key: str) -> list[str]:
        return [line for line in lines if line.split(":", 1)[0].split(";", 1)[0].upper() == key]

    uids, starts = props("UID"), props("DTSTART")
    if len(uids) != 1 or not uids[0].partition(":")[2].strip():
        raise InvalidCalendar(f"{name}: UID'siz ya da birden fazla UID'li etkinlik")
    uid = uids[0].partition(":")[2]
    if len(starts) != 1:
        raise InvalidCalendar(f"{name}: {uid} etkinliğinde DTSTART yok ya da birden fazla")
    cancelled = any(line.upper() == "STATUS:CANCELLED" for line in props("STATUS"))
    return Event(uid, starts[0], _parse_start(starts[0], name), cancelled)


def is_future(event: Event, now: datetime) -> bool:
    if isinstance(event.start, datetime):
        return event.start >= now
    return event.start >= now.astimezone(TURKEY).date()


def future_count(events: list[Event], now: datetime) -> int:
    return sum(1 for event in events if not event.cancelled and is_future(event, now))


def _icalendar_problems(data: bytes, events: list[Event], name: str) -> list[str]:
    import icalendar  # isteğe bağlı; yalnızca kuruluysa kullanılır

    try:
        calendar = icalendar.Calendar.from_ical(data)
    except Exception as exc:  # noqa: BLE001 - kütüphanenin her ayrıştırma hatası raporlanır
        return [f"{name}: icalendar ayrıştıramadı: {exc}"]
    parsed = [component for component in calendar.walk() if component.name == "VEVENT"]
    problems = []
    if calendar.name != "VCALENDAR":
        problems.append(f"{name}: icalendar kök bileşeni VCALENDAR değil")
    if len(parsed) != len(events):
        problems.append(f"{name}: icalendar {len(parsed)} etkinlik buldu, yapısal denetim {len(events)}")
    if {str(component.get("UID")) for component in parsed} != {event.uid for event in events}:
        problems.append(f"{name}: icalendar'ın okuduğu UID'ler farklı")
    if any(component.get("DTSTART") is None for component in parsed):
        problems.append(f"{name}: icalendar DTSTART'sız etkinlik buldu")
    return problems


def find_feeds(directory: Path) -> dict[str, Path]:
    """`<kulüp>-all.ics`, `<kulüp>-football.ics`, `<kulüp>-basketball.ics` (tek kulüp öneki)."""
    files = sorted(directory.glob("*.ics"))
    prefixes = {path.name.rsplit("-", 1)[0] for path in files if "-" in path.name}
    if len(prefixes) != 1:
        raise InvalidCalendar(f"{directory}: tek bir kulübün akışları beklenirken bulunanlar: {[p.name for p in files]}")
    (prefix,) = prefixes
    feeds = {kind: directory / f"{prefix}-{kind}.ics" for kind in FEED_KINDS}
    unexpected = set(files) - set(feeds.values())
    missing = [path.name for path in feeds.values() if not path.is_file()]
    if missing or unexpected:
        raise InvalidCalendar(f"{directory}: eksik {missing}, beklenmeyen {sorted(p.name for p in unexpected)}")
    return feeds


def validate(
    directory: Path, previous: Path | None = None, now: datetime | None = None, require_icalendar: bool = False
) -> list[str]:
    now = now or datetime.now(UTC)
    try:
        import icalendar  # noqa: F401
    except ImportError:
        if require_icalendar:
            return ["icalendar kurulu değil (--require-icalendar)"]
        use_icalendar = False
    else:
        use_icalendar = True

    try:
        paths = find_feeds(directory)
    except InvalidCalendar as exc:
        return [str(exc)]
    problems: list[str] = []
    feeds: dict[str, list[Event]] = {}
    for kind, path in paths.items():
        data = path.read_bytes()
        try:
            feeds[kind] = parse(data, path.name)
        except InvalidCalendar as exc:
            problems.append(str(exc))
            continue
        if use_icalendar:
            problems += _icalendar_problems(data, feeds[kind], path.name)

    if set(feeds) == set(FEED_KINDS):
        football = {event.uid: event.dtstart for event in feeds["football"]}
        basketball = {event.uid: event.dtstart for event in feeds["basketball"]}
        combined = {event.uid: event.dtstart for event in feeds["all"]}
        if football.keys() & basketball.keys():
            problems.append("aynı UID hem futbol hem basketbol akışında")
        if combined != {**football, **basketball}:
            extra = combined.keys() - football.keys() - basketball.keys()
            missing = (football.keys() | basketball.keys()) - combined.keys()
            problems.append(
                f"{paths['all'].name} futbol ∪ basketbol değil (fazla {len(extra)}, eksik {len(missing)}, "
                "ya da başlangıç saatleri farklı)"
            )

    if previous is not None:
        for kind, events in feeds.items():
            old_path = previous / paths[kind].name
            if not old_path.is_file():
                continue
            try:
                old_events = parse(old_path.read_bytes(), f"önceki {old_path.name}")
            except InvalidCalendar as exc:
                print(f"::warning::önceki sürüm okunamadı, düşüş denetimi atlandı: {exc}")
                continue
            before, after = future_count(old_events, now), future_count(events, now)
            if before >= MIN_PREVIOUS_FUTURE and after * 2 < before:
                message = f"{paths[kind].name}: gelecekteki maç sayısı {before} → {after} (yarıdan fazla düştü)"
                if os.environ.get("CLUB_CALENDAR_ACCEPT_SHRINK") == "1":
                    print(f"::warning::{message}; elle onaylandığı için kabul edildi")
                else:
                    problems.append(f"{message}. Düşüş gerçekse iş akışını elle 'accept_shrink' seçeneğiyle çalıştırın.")
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("directory", type=Path)
    parser.add_argument("--previous", type=Path, help="önceki commit'teki ICS dosyalarının bulunduğu klasör")
    parser.add_argument("--require-icalendar", action="store_true", help="icalendar kurulu değilse başarısız ol")
    args = parser.parse_args(argv)
    problems = validate(args.directory, args.previous, require_icalendar=args.require_icalendar)
    for problem in problems:
        print(f"::error::{problem}")
    if not problems:
        print(f"{args.directory}: takvim akışları geçerli.")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
