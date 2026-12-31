#!/usr/bin/env python3
"""Run the motor extraction job on llama.cpp with different models, and compare them.

Usage: python skills/llama-cpp/compare.py model-a.gguf model-b.gguf [--out results.csv]
Needs llama-server on the PATH (or --server path/to/llama-server). No packages to install.

The job, the prompt, the retry and the pass check are the repo's own: this script imports
ops/local/run_job.py and only replaces the function that talks to Ollama. It works on a
temporary copy, so nothing is written to results/ or metrics/.
"""
import argparse, csv, glob, json, os, re, shutil, socket, subprocess, sys, tempfile, time, urllib.request
from contextlib import redirect_stdout
from io import StringIO

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[:0] = [os.path.join(ROOT, "ops", "local"), os.path.join(ROOT, "tools")]
import run_job  # noqa: E402
from fetch_thrustcurve import parse_rasp  # noqa: E402

PORT = 8091
# The original job never says how the file is laid out. --explain adds this.
EXPLAIN = (" The first line without ';' is: name, diameter in mm, length in mm, delays, propellant in kg, total in kg, maker."
           " Give grams (kg x 1000). Every line after it is one curve point: time in s, thrust in N."
           " burn_s is the last time and max_thrust_N the highest thrust."
           " total_impulse_Ns is the area under the curve, and avg_thrust_N is that area divided by burn_s.")
COPIED = ["diameter_mm", "length_mm", "propellant_g", "total_g", "burn_s", "max_thrust_N", "curve"]


def llama_generate(base, model, prompt, schema, calls):
    """Same input and output as run_job.ollama_generate, but asks llama.cpp."""
    body = {
        "messages": [{"role": "user", "content": prompt}],
        # llama.cpp turns the schema into a grammar: the model can only write JSON of this shape.
        "response_format": {"type": "json_schema", "json_schema": {"name": "job", "schema": schema}},
        "chat_template_kwargs": {"enable_thinking": False},
        "temperature": 0.1, "seed": 1, "max_tokens": 3000,
        "cache_prompt": False,  # so every job pays for reading its own prompt
    }
    req = urllib.request.Request(f"{base}/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=1800) as r:
        out = json.load(r)
    calls.append(out["timings"])
    return {"response": out["choices"][0]["message"]["content"],
            "prompt_eval_count": out["usage"]["prompt_tokens"], "eval_count": out["usage"]["completion_tokens"]}


def start_server(server, model, threads):
    with socket.socket() as s:
        if s.connect_ex(("127.0.0.1", PORT)) == 0:
            sys.exit(f"Port {PORT} is busy. Stop the other server first, or it would answer instead.")
    log = open(os.path.join(tempfile.gettempdir(), "llama-server.log"), "w")
    proc = subprocess.Popen([server, "-m", model, "--port", str(PORT), "-c", "8192", "-np", "1", "--cache-ram", "0", "-t", str(threads)],
                            stdout=log, stderr=log)
    for _ in range(300):
        if proc.poll() is not None:
            sys.exit(f"llama-server stopped. See {log.name}")
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=2)
            return proc
        except OSError:  # still loading the model
            time.sleep(1)
    proc.kill()
    sys.exit("llama-server never became ready")


def peak_memory_gb(pid):
    try:
        with open(f"/proc/{pid}/status") as f:
            return round(int(re.search(r"VmHWM:\s+(\d+)", f.read()).group(1)) / 1e6, 1)
    except OSError:  # not Linux
        return None


def make_jobs(work, explain):
    """One copy of job T-011-1 per motor file already in the library."""
    job = run_job.load_json(os.path.join(ROOT, "jobs", "T-011-1.json"))
    jobs = []
    for n, path in enumerate(sorted(glob.glob(os.path.join(ROOT, "data", "library", "raw", "*.eng"))), 1):
        name, sim_id = os.path.basename(path)[:-4].rsplit("_", 1)
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f"; source: https://www.thrustcurve.org/simfiles/{sim_id}/\n{f.read()}"
        jid = f"T-011-{100 + n}"
        with open(os.path.join(work, f"{jid}.eng"), "w", encoding="utf-8") as f:
            f.write(text)
        out = f"results/{jid}/output.json"
        this = {**job, "id": jid, "inputs": [f"{jid}.eng"], "output_path": out,
                "goal": job["goal"].replace("Estes C6", name.replace("_", " ")) + (EXPLAIN if explain else ""),
                "acceptance": f'"{sys.executable}" data/library/validate.py --kind motors --file {out}'}
        with open(os.path.join(work, f"{jid}.json"), "w", encoding="utf-8") as f:
            json.dump(this, f)
        jobs.append((jid, name, text))
    return jobs


def copied_right(entry, text):
    """Which values match the file, using the repo's own parser as the answer key."""
    head, curve = parse_rasp(text)
    truth = {"diameter_mm": head["diameter_mm"], "length_mm": head["length_mm"],
             "propellant_g": head["propellant_kg"] * 1000, "total_g": head["total_kg"] * 1000,
             "burn_s": curve[-1][0], "max_thrust_N": max(n for _, n in curve)}
    good = [k for k, v in truth.items() if abs(entry.get(k, 0) - v) <= 0.005 * v]
    points = entry.get("curve", [])
    if points[:1] != [[0, 0]]:  # the parser adds the starting point
        points = [[0, 0]] + points
    if points == curve:
        good.append("curve")
    return good


def run_model(model, server, threads, explain):
    rows = []
    with tempfile.TemporaryDirectory() as work:
        shutil.copytree(os.path.join(ROOT, "data", "library"), os.path.join(work, "data", "library"))
        os.makedirs(os.path.join(work, "metrics"))
        jobs = make_jobs(work, explain)
        run_job.ROOT = work
        proc = start_server(server, model, threads)
        try:
            for jid, name, text in jobs:
                calls = []
                run_job.ollama_generate = lambda *a: llama_generate(*a, calls)
                sys.argv = ["run_job.py", os.path.join(work, f"{jid}.json"), "--model", os.path.basename(model),
                            "--ollama", f"http://127.0.0.1:{PORT}"]
                started = time.time()
                with redirect_stdout(StringIO()):
                    run_job.main()
                result = run_job.load_json(os.path.join(work, "results", jid, "result.json"))
                try:
                    entries = run_job.load_json(os.path.join(work, "results", jid, "output.json"))["entries"]
                    good = copied_right(entries[0], text) if len(entries) == 1 else []
                except (OSError, KeyError):
                    good = []
                with open(os.path.join(work, "results", jid, "acceptance.log"), encoding="utf-8") as f:
                    problems = re.findall(r"PROBLEM: motors\[\d+\] (.*)", f.read())
                rows.append({
                    "model": os.path.basename(model), "explained": int(explain), "motor": name, "passed": int(result["status"] == "pass"),
                    "attempts": result["attempts"], "copied_right": len(good), "copied_of": len(COPIED),
                    "copied_wrong": " ".join(k for k in COPIED if k not in good), "seconds": round(time.time() - started, 1),
                    "write_tokens_per_s": round(sum(c["predicted_n"] for c in calls) / max(sum(c["predicted_ms"] for c in calls), 1) * 1000, 1),
                    "why_failed": "; ".join(problems) or result.get("escalation_reason") or "",
                })
                print(rows[-1], flush=True)
            memory = peak_memory_gb(proc.pid)
        finally:
            proc.terminate()
            proc.wait()
    for r in rows:
        r["peak_memory_gb"] = memory
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("models", nargs="+")
    ap.add_argument("--server", default="llama-server")
    ap.add_argument("--threads", type=int, default=os.cpu_count())
    ap.add_argument("--explain", action="store_true", help="tell the model how the file is laid out")
    ap.add_argument("--out", default="llama-results.csv")
    a = ap.parse_args()
    rows = []
    for model in a.models:
        rows += run_model(model, a.server, a.threads, a.explain)
        with open(a.out, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, rows[0].keys())
            w.writeheader()
            w.writerows(rows)
    print("\n| Model | Passed the check | Values copied right | Time per job | Writing speed | Memory |\n|---|---|---|---|---|---|")
    for model in dict.fromkeys(r["model"] for r in rows):
        m = [r for r in rows if r["model"] == model]
        print(f"| {model} | {sum(r['passed'] for r in m)}/{len(m)} | {sum(r['copied_right'] for r in m)}/{sum(r['copied_of'] for r in m)} "
              f"| {sum(r['seconds'] for r in m) / len(m):.0f} s | {sum(r['write_tokens_per_s'] for r in m) / len(m):.0f} tokens/s | {m[0]['peak_memory_gb']} GB |")


if __name__ == "__main__":
    main()
