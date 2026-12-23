"""Summarize actual free-pool attempts without calling providers or reading project data."""
import argparse
import csv
from html import escape
from io import StringIO
import sys

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models.execution import RoutePerformance


def report(stream):
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(["task", "provider", "model", "samples", "failures", "success_percent", "mean_seconds"])
    table = RoutePerformance
    with SessionLocal() as db:
        for row in db.scalars(select(table).order_by(table.task, table.provider, table.model)):
            if row.samples:
                writer.writerow([row.task, row.provider, row.model, row.samples, row.failures,
                                 round(100 * (1 - row.failures / row.samples), 1), round(row.latency, 2)])


def dashboard(stream):
    """Standalone aggregate snapshot with no external assets or project identifiers."""
    data = StringIO()
    report(data)
    data.seek(0)
    rows = list(csv.DictReader(data))
    print("""<!doctype html><html lang="en"><meta charset="utf-8">
<title>AgentForge inference</title><style>
body{background:#101a29;color:#eef4ff;font:16px system-ui;margin:5vw}
p{color:#b4c6df}table{width:100%;border-collapse:collapse}th,td{padding:12px;text-align:left;
border-bottom:1px solid #36475c;font-variant-numeric:tabular-nums}th{color:#65debf}
td:last-child{text-align:right}meter{accent-color:#65debf;margin-right:8px}
</style><h1>AgentForge inference</h1>
<p>Aggregate route attempts since tracking began. Acceptance measures initial validation.
Final application tests run separately.</p>""", file=stream)
    for label, local in (("Ollama", True), ("Cloud providers", False)):
        group = [r for r in rows if (r["provider"] == "ollama") == local]
        count = sum(int(r["samples"]) for r in group)
        print(f"<h2>{label} &middot; {count} attempts</h2>", file=stream)
        if not group:
            continue
        print("<table><tr><th>Task<th>Provider<th>Model<th>Attempts<th>Failures<th>Accepted<th>Mean time", file=stream)
        for row in group:
            cells = "".join("<td>" + escape(row[k]) for k in ("task","provider","model","samples","failures"))
            pct = float(row["success_percent"])
            seconds = float(row["mean_seconds"])
            print(f"<tr>{cells}<td><meter max=100 value={pct}></meter>{pct}%<td>{seconds}s", file=stream)
        print("</table>", file=stream)
    print("</html>", file=stream)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--html", action="store_true")
    (dashboard if parser.parse_args().html else report)(sys.stdout)
