from __future__ import annotations

from contextlib import closing
from datetime import date, datetime, time, timedelta, timezone
from html import escape
import logging
import sqlite3

from app.services.codex_limit_history import SAMPLE_INTERVAL, LimitObservation, read_codex_limit_history
from app.storage.connection import connect_readonly


LOGGER = logging.getLogger("token_lens.codex_limit_view")
LIMIT_NAMES = {"weekly": "Недельный лимит", "5h": "Лимит на 5 часов"}


HISTORY_UNAVAILABLE = '<p class="limit-widget-error">История лимитов недоступна.</p>'


def render_codex_limit_history(db_path: str | None, now: datetime | None = None) -> str:
    if not db_path:
        return HISTORY_UNAVAILABLE
    now = now or datetime.now(timezone.utc)
    today = now.astimezone().date()
    yesterday = today - timedelta(days=1)
    tomorrow = today + timedelta(days=1)
    try:
        with closing(connect_readonly(db_path)) as con:
            series = read_codex_limit_history(con, _midnight(yesterday), now)
    except sqlite3.Error:
        LOGGER.exception("Could not read Codex limit history")
        return HISTORY_UNAVAILABLE

    periods = (
        ("today", today, tomorrow),
        ("yesterday", yesterday, today),
        ("two-days", yesterday, tomorrow),
    )
    ordered_keys = sorted(series, key=lambda key: (key[0] != "Codex", key[0], key[1] != "weekly", key[1]))
    panels = []
    for key, first, last in periods:
        hidden = "" if key == "today" else " hidden"
        start, end = _midnight(first), _midnight(last)
        label = first.strftime("%d.%m.%Y")
        if key == "two-days":
            label = f'{first:%d.%m}–{today:%d.%m.%Y}'
        figures = []
        for group, window in ordered_keys:
            observations = [point for point in series[group, window] if start <= point.fetched_at < end]
            if observations:
                title = f"{group} · {LIMIT_NAMES.get(window, window)}"
                figures.append(_render_chart(title, observations, first, last))
        content = "".join(figures) or '<p>За этот период нет сохранённых замеров.</p>'
        panels.append(
            f'<div data-limit-period-panel="{key}"{hidden}>'
            f'<p class="limit-history-date">{label} · местное время</p>{content}</div>'
        )
    return "".join(panels)


def _midnight(day: date) -> datetime:
    return datetime.combine(day, time.min).astimezone(timezone.utc)


def _render_chart(title: str, observations: list[LimitObservation], first: date, last: date) -> str:
    start, end = _midnight(first), _midnight(last)

    def x_position(at: datetime) -> float:
        return 1000 * (at - start).total_seconds() / (end - start).total_seconds()

    ticks = []
    two_days = last - first > timedelta(days=1)
    days = (first, first + timedelta(days=1)) if two_days else (first,)
    tick_hours = (0, 12) if two_days else (0, 6, 12, 18)
    for day in days:
        for hour in tick_hours:
            tick = datetime.combine(day, time(hour)).astimezone(timezone.utc)
            label = day.strftime("%d.%m") if two_days and hour == 0 else f"{hour:02}:00"
            ticks.append(f'<span style="left:{x_position(tick) / 10:.3f}%">{label}</span>')

    segments: list[list[str]] = []
    dots = []
    rows = []
    previous = None
    # Keep historical hourly lines until the first sub-hour sample.
    interval = timedelta(hours=1)
    for point in observations:
        if point.slot.minute:
            interval = SAMPLE_INTERVAL
        if previous is None or point.slot - previous.slot != interval or (
            previous.reset_at and point.reset_at != previous.reset_at
            and point.remaining_percent > previous.remaining_percent
        ):
            segments.append([])
        previous = point
        x = x_position(point.fetched_at)
        y = 200 - point.remaining_percent * 2
        value = f"{point.remaining_percent}%"
        segments[-1].append(f"{x:.3f},{y}")
        local_time = point.fetched_at.astimezone()
        stamp = local_time.strftime("%d.%m %H:%M")
        dots.append(f'<circle cx="{x:.3f}" cy="{y}" r="1"><title>{stamp} · {value}</title></circle>')
        rows.append(
            f'<tr><td><time datetime="{local_time.isoformat()}">{stamp}</time></td><td>{value}</td></tr>'
        )

    lines = "".join(f'<polyline points="{" ".join(segment)}" />' for segment in segments if len(segment) > 1)
    grid = "".join(f'<line x1="0" x2="1000" y1="{y}" y2="{y}" />' for y in (0, 50, 100, 150, 200))
    y_ticks = "".join(f'<span style="top:{100 - value}%">{value}%</span>' for value in (100, 75, 50, 25, 0))
    latest = observations[-1]
    latest_time = latest.fetched_at.astimezone().strftime("%H:%M")
    return (
        f'<figure class="limit-history-chart"><figcaption><strong>{escape(title)}</strong>'
        f'<span>{latest.remaining_percent}% в {latest_time}</span></figcaption>'
        f'<div class="limit-history-plot"><div class="limit-history-y" aria-hidden="true">{y_ticks}</div>'
        f'<svg viewBox="0 0 1000 200" preserveAspectRatio="none" role="img" aria-label="Остаток лимита, %">'
        f'{grid}{lines}{"".join(dots)}</svg></div>'
        f'<div class="limit-history-x" aria-hidden="true">{"".join(ticks)}</div>'
        '<details><summary>Все замеры</summary>'
        '<table><thead><tr><th scope="col">Замер</th><th scope="col">Остаток</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table></details></figure>'
    )
