from __future__ import annotations

import os
import threading
from typing import Any

from engine import DurgaEngine
from flask import Flask, jsonify, request

app = Flask(__name__)

durga_engine = DurgaEngine()
_locks_guard = threading.Lock()
_vm_locks: dict[str, threading.Lock] = {}
_vm_jobs: dict[str, dict[str, Any]] = {}


def _get_vm_lock(key: str) -> threading.Lock:
  with _locks_guard:
    if key not in _vm_locks:
      _vm_locks[key] = threading.Lock()
    return _vm_locks[key]


def _set_job_state(key: str, status: str, error: str | None = None) -> None:
  with _locks_guard:
    _vm_jobs[key] = {"status": status, "error": error}


def _run_guarded(key: str, fn: Any, *args: Any, **kwargs: Any) -> None:
  lock = _get_vm_lock(key)

  def _worker() -> None:
    _set_job_state(key, "running", None)
    try:
      with lock:
        fn(*args, **kwargs)
      _set_job_state(key, "idle", None)
    except Exception as exc:  # noqa: BLE001
      _set_job_state(key, "error", str(exc))

  threading.Thread(target=_worker, daemon=True).start()


def _find_vm(name: str):
  return next((v for v in durga_engine.qemu_vms if v.name == name), None)


def _serialize_vm(vm: Any) -> dict[str, Any]:
  with _locks_guard:
    job = _vm_jobs.get(vm.name, {"status": "idle", "error": None})
  return {
      "name": vm.name,
      "is_running": vm.is_running(),
      "memory": vm.memory,
      "cpus": vm.cpus,
      "net_mode": vm.net_mode,
      "job": job,
  }


@app.route("/api/state", methods=["GET"])
def get_state():
  with _locks_guard:
    all_vms_job = _vm_jobs.get("__all__", {"status": "idle", "error": None})
  return jsonify({
      "status": "online",
      "domain": os.getenv("V1RTU4LYZ1UM_DOMAIN", "v1rtu4lyz1um.local"),
      "dlc_guard": os.getenv("APEXS_DLC_GUARD", "local-home-server-ready"),
      "devices_count": len(durga_engine.devices),
      "all_vms_job": all_vms_job,
      "vms": [_serialize_vm(vm) for vm in durga_engine.qemu_vms],
  })


@app.route("/api/vms/start", methods=["POST"])
def start_vms():
  raw = request.get_json(silent=True)
  payload = raw if isinstance(raw, dict) else {}
  target_name = payload.get("name")

  if target_name:
    vm = _find_vm(target_name)
    if not vm:
      return jsonify({"error": f"VM '{target_name}' nicht gefunden"}), 404
    _run_guarded(target_name, vm.start)
    return jsonify({"status": "starting vm", "name": target_name}), 202

  _run_guarded("__all__", durga_engine.start_all_vms)
  return jsonify({"status": "starting all vms"}), 202


@app.route("/api/vms/stop", methods=["POST"])
def stop_vms():
  raw = request.get_json(silent=True)
  payload = raw if isinstance(raw, dict) else {}
  target_name = payload.get("name")

  if target_name:
    vm = _find_vm(target_name)
    if not vm:
      return jsonify({"error": f"VM '{target_name}' nicht gefunden"}), 404
    _run_guarded(target_name, vm.stop)
    return jsonify({"status": "stopping vm", "name": target_name}), 202

  _run_guarded("__all__", durga_engine.stop_all_vms)
  return jsonify({"status": "stopping all vms"}), 202


@app.route("/api/vms/status", methods=["GET"])
def get_vm_status():
  return jsonify([_serialize_vm(vm) for vm in durga_engine.qemu_vms])


if __name__ == "__main__":
  host = os.getenv("API_SERVER_HOST", "127.0.0.1")
  port = int(os.getenv("API_SERVER_PORT", "5000"))
  app.run(host=host, port=port, debug=False, use_reloader=False)
