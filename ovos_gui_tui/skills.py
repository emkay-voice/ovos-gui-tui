"""Pages of the skills OVOS ships with, drawn as text.

Their pages are the skills' own QML pages, not GUI-1 templates: ovos-skill-date-time shows ``time``, not
``SYSTEM_clock``. So a screen that knows them draws them from the same session data the QML pages read, keyed
``<skill_id>/<page>``, as ovos-gui-web (src/skills.ts) and ovos-gui-visage (lib/pages/router.dart) do:

    ovos-skill-date-time   the clock and the date
    ovos-skill-weather     now, a day, the days and the hours ahead, sunrise and sunset
    ovos-skill-alerts      timers (with Cancel), alarms (with Snooze and Cancel) and lists
    ovos.common_play       OCP's player, its search results and playlist

The buttons send what the skills' own QML sends, as ``interaction`` frames to the skill's namespace.
"""
import re

from .pages import Choice, Page, big, items, text, wrap
from .text import Span

MISSING = "–"


def blank(v) -> bool:
    return v is None or v == "" or v == "None"


def num(v):
    """A number, also as ovos-skill-weather sends them in the device's locale ("21,5")."""
    if blank(v) or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return v
    t = str(v).strip()
    try:
        return float(t.replace(",", ".") if re.fullmatch(r"-?\d+,\d+", t) else t)
    except ValueError:
        return None


def degrees(v) -> str:
    n = num(v)
    return MISSING if n is None else f"{round(n)}°"


def percent(v) -> str:
    n = num(v)
    return MISSING if n is None else f"{round(n)}%"


# the skill's weatherCode: 0 clear day, 1 clear night, 2-7 clouds, 8-11 rain, 12-13 storm, 14-15 snow, 16-17 mist
WEATHER = "☀☾☁☁☁☁☁☁☂☂☂☂ϟϟ❄❄≋≋"


def weather_icon(code) -> str:
    n = num(code)
    return WEATHER[int(n)] if n is not None and 0 <= n < len(WEATHER) else "☁"


def time_parts(d: dict):
    """"12:15 PM" with an empty ampm_string on 12-hour installs: the suffix goes on its own line."""
    time_, ampm = text(d, "time_string"), text(d, "ampm_string")
    m = not ampm and re.fullmatch(r"(.*?)\s*([AaPp][Mm])", time_)
    return (m.group(1), m.group(2).upper()) if m else (time_, ampm)


def parse_delta(v):
    """ovos-skill-alerts' timeDelta, "[d days, ]h:mm:ss" or "mm:ss", in seconds."""
    m = re.fullmatch(r"(?:(\d+)\s+days?,\s*)?(\d+(?::\d+){0,2})", str(v or "").strip())
    if not m:
        return None
    h, mi, s = ([0, 0, 0] + [int(x) for x in m.group(2).split(":")])[-3:]
    return int(m.group(1) or 0) * 86400 + h * 3600 + mi * 60 + s


def short(seconds: int) -> str:
    h, m, s = seconds // 3600, seconds // 60 % 60, seconds % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def where(d: dict, width: int) -> list:
    return wrap([Span(text(d, "weatherLocation"), "dim")], width) if not blank(d.get("weatherLocation")) else []


def title(t: str, width: int) -> list:
    return wrap([Span(t, "bold accent")], width) if t and not blank(t) else []


# ---- ovos-skill-date-time ---------------------------------------------------------------------------

def dt_time(d, width, now):
    time_, ampm = time_parts(d)
    digits = time_ if re.fullmatch(r"[\d:]+", time_) else ""
    lines = big(digits) if digits else [[Span(time_, "bold accent")]]
    if ampm:
        lines.append([Span(ampm, "bold")])
    return Page(lines + [[], [Span(text(d, "date_string"), "dim")]])


def dt_date(d, width, now):
    weekday = text(d, "weekday_string")
    lines = [[Span(weekday[:1].upper() + weekday[1:], "bold")]] if weekday else []
    lines += title(text(d, "daymonth_string") or text(d, "date_string"), width)
    lines.append([Span(text(d, "year_string"), "dim")])
    if not blank(d.get("location_string")):
        lines.append([Span(text(d, "location_string"), "dim")])
    return Page(lines)


# ---- ovos-skill-weather -------------------------------------------------------------------------------

def weather_now(single: bool):
    def draw(d, width, now):
        lines = title(text(d, "weatherDate" if single else "currentTimezone"), width) + where(d, width)
        temp = d.get("highTemperature" if single else "currentTemperature")
        lines += [[], [Span(weather_icon(d.get("weatherCode")) + "  ", "accent"), Span(degrees(temp), "bold accent")]]
        if single:
            chips = [(degrees(d.get("lowTemperature")), "low"), (percent(d.get("chanceOfPrecipitation")), "rain"),
                     (percent(d.get("humidity")), "humidity")]
        else:
            chips = [(degrees(d.get("highTemperature")), "high"), (degrees(d.get("lowTemperature")), "low"),
                     (percent(d.get("chanceOfPrecipitation")), "rain")]
        line = []
        for value, label in chips:
            line += [Span(value, "bold"), Span(f" {label}   ", "dim")]
        lines += [[], line]
        wind = num(d.get("windSpeed"))
        if wind is not None:
            more = ([f"humidity {percent(d.get('humidity'))}"] if not single and not blank(d.get("humidity")) else [])
            lines.append([Span(" · ".join(more + [f"wind {round(wind)}"]), "dim")])
        return Page(lines)
    return draw


def forecast(hourly: bool):
    def draw(d, width, now):
        source = d.get("hourlyForecast" if hourly else "forecast")
        rows = items(source, "hours" if hourly else "all") if isinstance(source, dict) else []
        lines = (title(text(d, "currentTimezone"), width) if hourly else []) + where(d, width)
        for it in rows:
            label = text(it, "time" if hourly else "date")
            lines.append([Span(f"{label:<8} ", "bold"), Span(weather_icon(it.get("weatherCondition")) + "  ", "accent"),
                          Span(f"{degrees(it.get('temperature' if hourly else 'highTemperature')):>4}"),
                          Span(f"  {percent(it.get('precipitation')) if hourly else degrees(it.get('lowTemperature'))}",
                               "dim")])
        return Page(lines)
    return draw


def sun(d, width, now):
    lines = title(text(d, "currentTimezone"), width) + where(d, width)
    rise = MISSING if blank(d.get("sunrise")) else text(d, "sunrise")
    set_ = MISSING if blank(d.get("sunset")) else text(d, "sunset")
    return Page(lines + [[], [Span(rise, "bold"), Span(" sunrise   ", "dim"),
                              Span(set_, "bold"), Span(" sunset", "dim")]])


# ---- ovos-skill-alerts ----------------------------------------------------------------------------------

def timers(d, width, now):
    active = d.get("activeTimers")
    found = items(active, "timers") if isinstance(active, dict) else []
    lines, choices = [], []
    for t in found:
        name = text(t, "timerName") or "Timer"
        lines.append([Span(name, "bold")])
        left = parse_delta(t.get("timeDelta"))
        done = t.get("expired") is True
        if done or left is None:
            lines.append([Span(text(t, "timeDelta") or "Time's up", "bold accent")])
        elif len(found) == 1:
            lines += big(short(left))           # the skill sends it anew every second
        else:
            lines.append([Span(short(left), "bold accent")])
        lines.append([])
        # as the skill's own TimerCard sends it
        label = f"■ Stop {name}" if done else f"✕ Cancel {name}"
        choices.append(Choice(label, "ovos.alerts.cancel_timer", {"timer": t}))
    return Page(lines, choices)


def alarms(d, width, now):
    found = [a for a in d.get("activeAlarms") or [] if isinstance(a, dict)]
    lines, choices = title("Alarms", width) + [[]], []
    for a in found:
        when = f"{text(a, 'alarmTime')} {text(a, 'alarmAmPm')}".strip()
        name = text(a, "alarmName") or "Alarm"
        detail = " · ".join(x for x in (name, text(a, "alarmRepeatStr")) if x)
        lines.append([Span(when + "  ", "bold" if a.get("alarmExpired") is not True else "bold accent"),
                      Span(detail, "dim")])
        # as the skill's own AlarmButtonView sends them
        params = {"alarmIndex": a.get("alarmIndex"), "alarmContext": "overview", "alarmName": a.get("alarmName")}
        if a.get("alarmExpired") is True:
            choices.append(Choice(f"💤 Snooze {name}", "ovos.alerts.snooze_alarm", params))
        choices.append(Choice(f"✕ Cancel {name} {when}".strip(), "ovos.alerts.cancel_alarm", params))
    return Page(lines, choices)


def alert_list(d, width, now):
    lines = title(text(d, "header"), width)
    for it in d.get("items") or []:
        main, second = (text(it, "main"), text(it, "secondary")) if isinstance(it, dict) else (str(it), "")
        words = [Span(main)] + ([Span(" – " + second, "dim")] if second else [])
        lines += wrap(words, width, first="• ", rest="  ")
    return Page(lines)


# ---- OCP --------------------------------------------------------------------------------------------------

def entries(model) -> list:
    data = model.get("data") if isinstance(model, dict) else None
    return [e for e in data or [] if isinstance(e, dict)]


def ocp_list(d, width, now):
    """OCP's search results and playlist: a choice plays one, as OCP's own QML sends it."""
    playlist = entries(d.get("playlistModel")) or [e for e in d.get("playlist") or [] if isinstance(e, dict)]
    known = {e.get("uri") for e in playlist}
    results = [e for e in entries(d.get("searchModel")) if e.get("uri") not in known]
    lines = title("Playlist" if playlist else "Search results", width)
    choices = [Choice(text(e, "track") or text(e, "title") or "Untitled", "playlist.play", {"playlistData": e})
               for e in playlist]
    choices += [Choice(text(e, "track") or text(e, "title") or "Untitled", "search.play", {"playlistData": e})
                for e in results]
    return Page(lines, choices[:20])


def ocp_busy(d, width, now):
    spin = "◐◓◑◒"[int(now * 4) % 4]
    return Page([[Span(f"{spin} ", "accent"), Span("Looking for something to play…")]])


SKILL_PAGES = {
    "ovos-skill-date-time.openvoiceos/time": dt_time,
    "ovos-skill-date-time.openvoiceos/date": dt_date,
    "ovos-skill-weather.openvoiceos/CurrentWeather": weather_now(False),
    "ovos-skill-weather.openvoiceos/SingleDay": weather_now(True),
    "ovos-skill-weather.openvoiceos/DailyForecast": forecast(False),
    "ovos-skill-weather.openvoiceos/HourlyForecast": forecast(True),
    "ovos-skill-weather.openvoiceos/SunriseSunset": sun,
    "ovos-skill-alerts.openvoiceos/Timer": timers,
    "ovos-skill-alerts.openvoiceos/AlarmsOverviewCard": alarms,
    "ovos-skill-alerts.openvoiceos/ListView": alert_list,
    "ovos.common_play/SuggestionsView": ocp_list,
    "ovos.common_play/PlaylistView": ocp_list,
    "ovos.common_play/busy": ocp_busy,
}
