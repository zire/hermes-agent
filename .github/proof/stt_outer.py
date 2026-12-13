"""TEMPORARY Windows STT default proof orchestrator (never merges). Stdlib only.

After a real install.ps1, runs three scenarios against the install's own HERMES_HOME
(%LOCALAPPDATA%\\hermes), each in a fresh process through the installed hermes.exe:
  fresh       no keys, no stt config            -> must transcribe on Local Whisper (first-use install)
  paid_key    GROQ_API_KEY (fake) in .env       -> head: local; main: groq (fails on the fake key)
  cuda_pinned stt.local.device: cuda (no CUDA)  -> must fall back to CPU and transcribe
Prints one RESULT line per scenario.
"""
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

leg = sys.argv[1]
work = Path(os.environ["RUNNER_TEMP"]) / "leg"
work.mkdir(parents=True, exist_ok=True)
local = Path(os.environ["LOCALAPPDATA"])
home = local / "hermes"
checkout = home / "hermes-agent"
exe = next((p for p in (home / "bin" / "hermes.exe", home / "bin" / "hermes.cmd") if p.exists()), None)
if exe is None:
    found = shutil.which("hermes")
    exe = Path(found) if found else None
print(f"hermes launcher: {exe}; checkout exists: {checkout.exists()}")
shutil.copy(Path(__file__).with_name("stt_proof_driver.py"), checkout / "stt_proof_driver.py")
clip = work / "jfk.flac"
urllib.request.urlretrieve("https://raw.githubusercontent.com/openai/whisper/main/tests/jfk.flac", clip)

config = home / "config.yaml"
envfile = home / ".env"
base_cfg = config.read_text(encoding="utf-8") if config.exists() else ""
base_env = envfile.read_text(encoding="utf-8") if envfile.exists() else ""
print("--- installer config.yaml stt lines:", [l for l in base_cfg.splitlines() if "stt" in l.lower()][:5])

# paid_key runs first, while faster-whisper is not installed yet (main then falls back to Groq).
scenarios = {
    "paid_key": ("", "GROQ_API_KEY=gsk_fake_for_proof\n"),
    "fresh": ("", ""),
    "cuda_pinned": ("\nstt:\n  local:\n    device: cuda\n    compute_type: float16\n", ""),
}
for name, (cfg_extra, env_extra) in scenarios.items():
    config.write_text(base_cfg + cfg_extra, encoding="utf-8")
    envfile.write_text(base_env + env_extra, encoding="utf-8")
    log = work / f"{name}.log"
    env = {k: v for k, v in os.environ.items() if k.upper() not in ("PSMODULEPATH", "HERMES_DISABLE_LAZY_INSTALLS")}
    env["HERMES_DISABLE_LAZY_INSTALLS"] = "0"
    env["PYTHONUTF8"] = "1"
    try:
        p = subprocess.run([str(exe), "--run-module", "stt_proof_driver", str(clip)], cwd=str(work), env=env,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=1500)
        text, code = p.stdout + "\n--- stderr ---\n" + p.stderr, p.returncode
    except subprocess.TimeoutExpired as exc:
        text, code = f"TIMEOUT {exc}", -1
    log.write_text(text, encoding="utf-8")
    driver = next((json.loads(l[7:]) for l in text.splitlines() if l.startswith("DRIVER ")), None)
    fallback_logged = sum(1 for l in text.splitlines() if "can't use CUDA here" in l or "falling back to CPU" in l
                          or "retrying on CPU" in l)
    print("RESULT " + json.dumps({"leg": leg, "scenario": name, "exit": code, "driver": driver,
                                  "cuda_fallback_log_lines": fallback_logged}), flush=True)
    if driver is None:
        print(text[-3000:])
config.write_text(base_cfg, encoding="utf-8")
envfile.write_text(base_env, encoding="utf-8")
