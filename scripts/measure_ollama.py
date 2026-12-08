"""Mesure réelle d'Ollama : tokens/s, temps de chargement, mémoire (RSS du processus et taille du modèle).
Usage : python scripts/measure_ollama.py qwen2.5:7b  (écrit un JSON sur la sortie standard)."""
import json, subprocess, sys, time, urllib.request

model = sys.argv[1]
def post(path, body):
    req = urllib.request.Request("http://localhost:11434" + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=900))
def rss_mb():
    out = subprocess.run(["powershell", "-Command", "(Get-Process | Where-Object {$_.ProcessName -like 'ollama*'} | Measure-Object WorkingSet64 -Sum).Sum/1MB"], capture_output=True, text=True).stdout.strip()
    return round(float(out.replace(",", ".")), 0) if out else None
free = lambda: json.loads(subprocess.run(["powershell", "-Command", "(Get-CimInstance Win32_OperatingSystem | Select-Object @{n='free';e={[int]($_.FreePhysicalMemory/1024)}}).free"], capture_output=True, text=True).stdout.strip() or "0")
res = {"model": model, "free_ram_mb_before": free()}
t = time.time()
r = post("/api/generate", {"model": model, "prompt": "Explique en 3 phrases le risque 'harvest now, decrypt later'.", "stream": False, "options": {"num_predict": 120, "temperature": 0}})
res["wall_s"] = round(time.time() - t, 1)
res["load_s"] = round(r["load_duration"] / 1e9, 1)
res["prompt_tokens"], res["gen_tokens"] = r["prompt_eval_count"], r["eval_count"]
res["gen_tok_per_s"] = round(r["eval_count"] / (r["eval_duration"] / 1e9), 2)
res["prompt_tok_per_s"] = round(r["prompt_eval_count"] / (r["prompt_eval_duration"] / 1e9), 2)
res["ollama_rss_mb_after"], res["free_ram_mb_after"] = rss_mb(), free()
print(json.dumps(res, indent=1))
