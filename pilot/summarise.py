"""Turn the raw run folders into numbered, readable results. Reads the raw data and never changes it. Standard library only.

usage: python3 summarise.py        (from this folder; writes results/, and rebuilds results/runs/ each time)
       python3 summarise.py --second   the same for the second round: reads round2/, writes round2/results/
       python3 summarise.py --real     the same for the first launch with real traffic, in real-launch/
results/index.html         open this in a browser: every run in order, with its chart and main numbers
results/README.md          every run in the order it was made, with its main numbers and a link to its page
results/runs.csv           the same table for a spreadsheet
results/runs/NNN-name.md   one page per run: what was tested, the outcome, and a chart; NNN is the order of starting
results/graphs/            comparison graphs, drawn by "plot.py all"; run that first, because index.html shows what is there
Seconds short and CPU come from judge.py, so they match the verdict. Results of compared runs stay hidden until all
of them are finished (50 in the pilot, 75 in the second round), so that nobody can act on half of a comparison.
"""
import csv
import html
import json
import os
import shutil
import sys
import time
from pathlib import Path

import campaign
import judge
import real_launch
import round2

OUT = Path("results")
ROUND, TOTAL, VERDICT = "Pilot", 50, "judge.py runs"      # main() changes both for the second round
KIND = {"overload": "Overload check", "capacity": "Load test", "interference": "Interference check", "history": "Prophet's history",
        "noise": "Noise check", "noise-failed": "Noise check (failed, kept)", "tuning": "Tuning",
        "tuning-disturbed": "Tuning (laptop in use, set aside)", "smoke": "Trial run", "runs": "PILOT", "discarded": "Discarded",
        "cost-runs": "Costs with several pods", "history-run": "Prophet's history"}
NAME = {"hpa_cpu": "HPA on CPU", "hpa_rate": "HPA on request rate", "prophet": "Prophet", "ours": "Ours",
        "reactive_costs": "Ours without the forecast", "fixed": "Fixed pods", "record_history": "Recording for Prophet",
        "ours2": "Ours: new costs and live check", "ours2_costs": "Ours: new costs only", "ours2_old_costs": "Ours: pilot's costs, tuned again",
        "ours2_old_costs_check": "Ours: pilot's costs and live check", "ours2_no_forecast": "Ours without the forecast",
        "hpa_rate_reset": "HPA on request rate, reset for v2"}
TEST = {"launch": "First launch", "release": "Release of v2", "trace": "First launch, real traffic pattern", "flat": "Steady load", "history": "Past traffic"}


def read(run):
    kind = run.parts[0]
    sit, arm, seed = run.parts[-3:] if kind != "discarded" else run.name.split("-", 1)[1].rsplit("-", 3)[1:]
    last = (run / "env.txt").read_text().strip().splitlines()[-1]
    env = dict(p.split("=", 1) for p in last.split() if "=" in p)
    r = {"kind": kind, "test": sit, "autoscaler": arm, "seed": seed, "start": float((run / "start.txt").read_text()),
         "folder": run.as_posix(), "peak": env.get("PEAK", ""), "pods": env.get("REPLICAS", ""), "version": env.get("VERSION", "v1"),
         "valid": not (run / "INVALID").exists() and kind != "discarded"}
    r["finished"] = (run / "done").exists() or kind in ("smoke", "discarded")
    r["setting"] = run.parts[1].split("-")[-1] if kind.startswith("tuning") else ""
    try:
        m = json.loads((run / "k6-summary.json").read_text())["metrics"]
        # A release run also has 5 minutes of v1 before the release: use only the measured minutes where k6 kept them apart.
        took, failed = (m.get(k + "{phase:measured}", m[k])["values"] for k in ("http_req_duration", "http_req_failed"))
        r.update(p95=took["p(95)"], median=took["med"], failed=failed["rate"] * 100, requests=m["http_reqs"]["values"]["count"])
    except (OSError, KeyError, ValueError):
        pass
    return r


def measure(r, cap):
    if r["test"] not in ("launch", "release", "trace") or not r["valid"]:
        return
    run = Path(r["folder"])
    r["short"], r["cores"] = judge.score(run, cap)
    knots, rows = json.loads((run / "knots.json").read_text()), {}
    for x in csv.DictReader((run / "pods.csv").open()):
        rows[int(float(x["epoch"]) - r["start"] + 1000) - 1000] = x
    r["series"], x = [], None
    for t in range(judge.WINDOW):
        x = rows.get(t, x) or next(rows[t - k] for k in range(1, 4) if t - k in rows)
        ready = {v: int(x[f"ready_{v}"]) for v in ("v1", "v2")}
        n, rate = sum(ready.values()), judge.line(knots, t)
        carry = min((judge.line([[0, 0]] + cap[v], n) for v, k in ready.items() if k), default=0)
        r["series"].append((t, rate, carry, judge.is_short(rate, ready, cap), n))


def answered(r):
    """For runs without a capacity score: requests answered and failed each second, from HAProxy's counters."""
    run = Path(r["folder"])
    try:
        knots, total = json.loads((run / "knots.json").read_text()), {}
        for s in json.loads((run / "haproxy_backend_http_responses_total.json").read_text())["data"]["result"]:
            for t, v in s["values"]:
                pair = total.setdefault(round(t - r["start"]), [0, 0])
                pair[s["metric"]["code"] != "2xx"] += float(v)
    except (OSError, KeyError, ValueError):
        return
    times = [t for t in sorted(total) if 0 <= t <= knots[-1][0] + 5]
    step = max(1, len(times) // 140)          # at most about 140 points, so that long runs stay readable
    r["steady"] = []
    for a, b in zip(times[::step], times[step::step]):
        ok, bad = ((total[b][i] - total[a][i]) / (b - a) for i in (0, 1))
        if ok >= 0 and bad >= 0:              # HAProxy's counters restart from zero if it does
            r["steady"].append((b, judge.line(knots, min(b, knots[-1][0])), ok, bad))


def chart(r, path):
    steady = "steady" in r
    points = r["steady"] if steady else r["series"]
    last, top = max(p[0] for p in points) + 1, max(max(p[1], p[2], p[3] if steady else 0) for p in points) * 1.1
    x, y = (lambda t: 60 + t * 660 / last), (lambda v: 260 - 220 * v / top)
    path_of = lambda i: " ".join(f"{x(p[0]):.1f},{y(p[i]):.1f}" for p in points)
    if steady:
        bad = f'<polyline points="{path_of(3)}" fill="none" stroke="#c0392b" stroke-width="2"/>'
        blue, red = "answered", "Red line = requests that failed"
    else:
        bad = "".join(f'<rect x="{x(p[0]):.1f}" y="40" width="1.3" height="220" fill="#f6c9c4"/>' for p in points if p[3])
        blue, red = "what the ready pods can carry", "Red background = short of capacity"
    gap = 60 if last <= 700 else 600
    ticks = "".join(f'<text x="{x(t):.0f}" y="278" text-anchor="middle">{t // 60}</text>' for t in range(0, int(last), gap))
    grid = next(g for g in (10, 20, 50, 100, 200, 500, 1000) if top / g <= 7)
    ticks += "".join(f'<text x="54" y="{y(v) + 4:.0f}" text-anchor="end">{v:,}</text><path d="M60 {y(v):.0f}H720" stroke="#ddd"/>'
                     for v in range(0, int(top), grid))
    path.write_text(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 740 310" font-family="sans-serif" font-size="12" fill="#333">
<rect width="740" height="310" fill="#fff"/>{bad}{ticks}
<polyline points="{path_of(2)}" fill="none" stroke="#1f6fb4" stroke-width="2"/>
<polyline points="{path_of(1)}" fill="none" stroke="#222" stroke-width="2" stroke-dasharray="5 3"/>
<text x="60" y="16">Requests per second: <tspan fill="#1f6fb4">blue line = {blue}</tspan>, black dashes = the load sent</text>
<text x="60" y="32" fill="#a33">{red}</text><text x="390" y="300" text-anchor="middle">Minutes since the test began</text></svg>''', encoding="utf-8")


def title(r):
    who = NAME.get(r["autoscaler"], r["autoscaler"])
    if r["autoscaler"] == "fixed":
        who = f"{r['pods'] or '?'} fixed pod{'' if r['pods'] == '1' else 's'}, {r['version']}"
        if r["kind"] == "interference":
            who += ", load on other processors: " + ("yes" if "busy" in r["folder"] else "no")
    return who + (f", setting {r['setting']}" if r["setting"] else "")


def show(r, key, form, hidden):
    return "hidden" if hidden else form.format(r[key]) if key in r else "-"


def main():
    global ROUND, TOTAL, VERDICT
    if sys.argv[1:] == ["--second"]:
        os.chdir(round2.ROOT)
        ROUND, TOTAL, VERDICT, KIND["runs"] = "Second round", round2.COMPARED, "round2.py judge", "SECOND ROUND"
    if sys.argv[1:] == ["--real"]:
        os.chdir(real_launch.ROOT)
        ROUND, TOTAL, VERDICT, KIND["runs"] = "Real traffic", real_launch.COMPARED, "real_launch.py judge", "REAL TRAFFIC"
    state = campaign.load_state()
    cap = campaign.judge_capacity(state)
    runs = sorted((read(p.parent) for p in Path(".").rglob("start.txt") if p.parts[0] in KIND and p.read_text().strip()), key=lambda r: r["start"])
    done = sum(r["kind"] == "runs" and r["finished"] for r in runs)
    shutil.rmtree(OUT / "runs", ignore_errors=True)
    (OUT / "runs").mkdir(parents=True)
    index, table, cards, charts = [], [], [], 0
    for i, r in enumerate(runs, 1):
        hidden = r["kind"] == "runs" and done < TOTAL
        name = f"{i:03d}-{r['kind']}-{r['test']}-{r['autoscaler']}{'-' + r['setting'] if r['setting'] else ''}-seed{r['seed']}"
        if r["finished"] and not hidden:
            measure(r, cap)
            if "series" not in r:
                answered(r)
        note = "not finished" if not r["finished"] else "ok" if r["valid"] else "not valid: kept, not counted"
        if r["kind"] == "capacity" and not r["valid"]:
            note = "load generator could not keep up: rate counted as too high"
        when = time.strftime("%d %b %H:%M", time.gmtime(r["start"] + 19800))
        cells = [show(r, "short", "{} s", hidden), show(r, "cores", "{:.0f}", hidden), show(r, "p95", "{:.1f} ms", hidden),
                 show(r, "failed", "{:.2f}%", hidden), show(r, "requests", "{:,}", hidden)]
        index.append(f"| [{i:03d}](runs/{name}.md) | {when} | {KIND[r['kind']]} | {TEST.get(r['test'], r['test'])} | {title(r)} | "
                     f"{r['seed']} | {r['peak']}/s | {' | '.join(cells[:4])} | {note} |")
        table.append([i, when, KIND[r["kind"]], r["test"], r["autoscaler"], r["setting"], r["pods"], r["version"], r["seed"], r["peak"],
                      *("" if hidden else r.get(k, "") for k in ("short", "cores", "p95", "median", "failed", "requests")), note, r["folder"]])
        page = [f"# Run {i:03d}: {title(r)}", "", f"**{KIND[r['kind']]}** · {TEST.get(r['test'], r['test'])} · seed {r['seed']} · peak "
                f"{r['peak']} requests/s · started {when} India time · {note}", ""]
        if hidden:
            page += [f"The result is hidden until all {TOTAL} {ROUND.lower()} runs are finished."]
        else:
            if "short" in r:
                page += [f"**The app was short of capacity for {r['short']} of {judge.WINDOW} seconds.**", ""]
            page += ["| Measure | Value |", "| --- | --- |", f"| Seconds short of capacity | {cells[0]} |", f"| CPU set aside (core-seconds) | {cells[1]} |",
                     f"| 95% of requests were faster than | {cells[2]} |", f"| Failed requests | {cells[3]} |", f"| Requests sent, whole run | {cells[4]} |"]
            if "series" in r:
                page += [f"| Most pods ready | {max(s[4] for s in r['series'])} |"]
            if r.get("series") or r.get("steady"):
                page += ["", f"![Load over time]({name}.svg)"]
                chart(r, OUT / "runs" / f"{name}.svg")
                charts += 1
        picture = (OUT / "runs" / f"{name}.svg").exists()
        facts = " · ".join(f"{k}: {v}" for k, v in zip(("short of capacity", "CPU set aside", "p95 latency", "failed"), cells) if v != "-")
        cards.append(f'<section><h2>{i:03d} · {html.escape(title(r))}</h2><p>{html.escape(KIND[r["kind"]])} · {TEST.get(r["test"], r["test"])} · '
                     f'seed {r["seed"]} · peak {r["peak"]}/s · {when} · {html.escape(note)}</p><p><b>{facts}</b></p>'
                     + (f'<img loading="lazy" alt="Load over time" src="runs/{name}.svg">' if picture else "<p>No chart yet.</p>") + "</section>")
        page += ["", f"Raw data: [`{r['folder']}`](../../{r['folder']})"]
        (OUT / "runs" / f"{name}.md").write_text("\n".join(page) + "\n", encoding="utf-8")
    head = ["No.", "Started (IST)", "Purpose", "Test", "What was tested", "Seed", "Peak load", "Short of capacity", "CPU set aside", "p95 latency", "Failed", "Status"]
    shop = (OUT / "real-traffic-shop/README.md").exists()          # written after its runs, by hand and by shop_study.py
    graphs = [("What each number of pods can carry", "capacity"), ("The noise and interference checks", "checks"),
              ("Tuning: every setting tried (practice, not results)", "tuning-practice")]
    if done >= TOTAL:
        graphs += [(f"{ROUND}: time short and CPU used", "summary"), (f"{ROUND}: response times and failures", "supporting"),
                   (f"{ROUND}: every first launch over time", "over-time-launch"), (f"{ROUND}: every release over time", "over-time-release"), (f"{ROUND}: every run over time", "over-time-trace")]
    graphs = [(text, file) for text, file in graphs if (OUT / "graphs" / f"{file}.png").exists()]      # only what plot.py has drawn
    (OUT / "README.md").write_text("\n".join([
        "# Results of every run, in order", "", "Built from the raw data by `summarise.py`. Open a number to see that run's page and chart.", "",
        f"- **{ROUND} progress:** {done} of {TOTAL} runs finished." + ("" if done >= TOTAL else f" {ROUND} results stay hidden until all {TOTAL} are finished."),
        f"- **Only rows marked {KIND['runs']} are evidence for the comparison.** Tuning chose the settings; the other runs checked the set-up.",
        "- **Short of capacity:** seconds, out of 600, when the ready pods could not carry the load. Lower is better.",
        "- **CPU set aside:** core-seconds reserved for pods. Lower is cheaper.",
        "- **p95 latency:** 95% of requests were answered faster than this. **-** means the measure doesn't apply to that run.",
        f"- The overall verdict comes from `python3 {VERDICT}`. For a spreadsheet, open `runs.csv`.", "",
        *(["The first launch on the 12-service shop with real traffic patterns has [its own page](real-traffic-shop/README.md)."
           " The [tuning trials on the shop](shop-tuning-trials/README.md), the [practice runs of the newest method](shop-practice-runs/README.md)",
           "and the [memory check of Train Ticket](train-ticket-check/README.md) are practice, not results.", ""] if shop else []),
        "## Comparison graphs", *(f"- [{text}](graphs/{file}.png)" for text, file in graphs), "", "## Every run", "",
        "| " + " | ".join(head) + " |", "|" + " --- |" * len(head), *index]) + "\n", encoding="utf-8")
    pictures = ''.join(f'<section><h2>E-commerce shop, real traffic patterns: {html.escape(text)}</h2><img loading="lazy" alt="" src="real-traffic-shop/{file}.png"></section>'
                       for text, file in (("poor service and CPU", "summary"), ("CPU in each service", "cpu-by-service"), ("every run over time", "over-time"))) if shop else ""
    pictures += "".join(f'<section><h2>{html.escape(text)}</h2><img loading="lazy" alt="" src="graphs/{file}.png"></section>' for text, file in graphs)
    (OUT / "index.html").write_text(f'''<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>Results of every run</title>
<style>body{{font:15px sans-serif;max-width:800px;margin:2em auto;padding:0 1em;color:#222}}section{{border-top:1px solid #ccc;padding:.5em 0}}h2{{font-size:1.1em}}img{{width:100%}}</style>
<h1>Results of every run, in order</h1><p>{ROUND} progress: {done} of {TOTAL} runs finished.{"" if done >= TOTAL else f" {ROUND} results stay hidden until all {TOTAL} are finished."}
Only runs marked {KIND["runs"]} are evidence for the comparison. The same numbers are in README.md and runs.csv.</p>{pictures}{"".join(cards)}</html>''', encoding="utf-8")
    with (OUT / "runs.csv").open("w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([["no", "started_ist", "purpose", "test", "autoscaler", "setting", "fixed_pods", "version", "seed", "peak_per_s", "seconds_short",
                                  "cpu_core_seconds", "p95_ms", "median_ms", "failed_percent", "requests", "status", "raw_data"], *table])
    print(f"{len(runs)} runs written to {OUT}/, {charts} with charts; {ROUND.lower()} {done} of {TOTAL}")


if __name__ == "__main__":
    main()
