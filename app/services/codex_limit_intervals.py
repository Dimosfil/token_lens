"""One reducer for observed and reconstructed weekly drops. Input ordered by UTC."""
from app.storage.weekly_usage import write_interval


def has_gap(previous, row):
    # The preceding poll determined the deadline. Going idle at this poll
    # cannot retroactively extend a 30-second deadline to ten minutes.
    return row["ts"] - previous["ts"] > previous["cadence"] * 1.5


def unchanged_short_delay(previous, row):
    """A cumulative weekly counter cannot spend a displayed point and return
    to the same value inside a stable cycle. Never infer a missing reading.
    """
    return (row["source"] == "live"
            and row["remaining"] == previous["remaining"]
            and row["reset_ts"] is not None
            and row["reset_ts"] == previous["reset_ts"]
            and row["ts"] < row["reset_ts"]
            and row["ts"] - previous["ts"] <= min(90, 3 * previous["cadence"]))


def intervals(rows, *, anchored=False):
    first = previous = None
    quality = "ok" if anchored else "partial"
    for row in rows:
        reset = row["reset_ts"]
        if previous is None or row["source"] != previous["source"]:
            first = row
            if previous is not None:
                quality = "partial"
        elif (reset != previous["reset_ts"] or row["remaining"] > previous["remaining"]
              or (reset is not None and row["ts"] >= reset)):
            first, quality = row, "partial"
        else:
            if has_gap(previous, row) and not unchanged_short_delay(previous, row):
                if row["remaining"] < previous["remaining"]:
                    yield previous, row, "gap"
                    first, quality = row, "partial"
                else:
                    first, quality = row, "gap"
            if reset is None or not row["ts"] < reset <= first["ts"] + 7 * 86400:
                quality = "reset_unknown"
            if row["remaining"] < first["remaining"]:
                yield first, row, quality
                first, quality = row, "ok"
        previous = row


def reconcile(con, rows, *, through, anchored=False):
    for first, last, quality in intervals(rows, anchored=anchored):
        if last["source"] == "live" and last["ts"] > through and quality == "ok":
            quality = "pending"
        write_interval(con, first, last, quality)
