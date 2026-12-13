"""TEMPORARY Windows STT default proof driver (never merges).

Run by stt_outer.py through the installed launcher: hermes.exe --run-module stt_proof_driver <audio>.
Resolves the default STT provider for the install's real HERMES_HOME and transcribes the clip.
"""
import json
import logging
import sys

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

from hermes_cli.config import load_config  # noqa: E402
import speech.transcription.transcriber as tr  # noqa: E402

stt = load_config().get("stt") or {}
out = {"faster_whisper_before": bool(tr._HAS_FASTER_WHISPER), "auto": tr.auto_stt_provider(stt),
       "action": tr._action_provider(stt)}
res = tr.transcribe_audio(sys.argv[1])
out["transcribe"] = {k: res.get(k) for k in ("success", "provider", "transcript", "error")}
try:
    import ctranslate2
    out["cuda_devices"] = ctranslate2.get_cuda_device_count()
except Exception as exc:
    out["cuda_devices"] = repr(exc)
model = getattr(tr, "_local_model", None)
out["model_device"] = str(getattr(getattr(model, "model", None), "device", None))
print("DRIVER " + json.dumps(out), flush=True)
