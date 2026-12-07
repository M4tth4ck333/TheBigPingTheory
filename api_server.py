from __future__ import annotations

import os
import threading
from typing import Any

from engine import DurgaEngine, QemuVM
from flask import Flask, jsonify, request

app = Flask(__name__)

durga_engine = DurgaEngine()
_vm_lock = threading.Lock()


def _run_in_bg(fn: Any, *args: Any, **kwargs: Any) -> None:
  def _guarded() -> None:
    with _vm_lock:
      fn(*args, **kwargs)

  threading.Thread(target=_guarded, daemon=True).start()


@app.route("/api/state", methods=["GET"])
def get_state():
  vms = [
      {
          "name": vm.name,
          "is_running": vm.is_running(),
          "memory": vm.memory,
          "cpus": vm.cpus,
          "net_mode": vm.net_mode,
      }
      for vm in durga_engine.qemu_vms
  ]
  return jsonify({
      "status": "online",
      "domain": os.getenv("V1RTU4LYZ1UM_DOMAIN", "v1rtu4lyz1um.local"),
      "dlc_guard": os.getenv("APEXS_DLC_GUARD", "local-home-server-ready"),
      "devices_count": len(durga_engine.devices),
      "vms": vms,
  })


@app.route("/api/vms/start", methods=["POST"])
def start_vms():
  payload = request.get_json(silent=True) or {}
  target_name = payload.get("name")

  if target_name:
    vm = next(
        (v for v in durga_engine.qemu_vms if v.name == target_name), None
    )
    if not vm:
      return jsonify({"error": f"VM '{target_name}' nicht gefunden"}), 404
    _run_in_bg(vm.start)
    return jsonify({"status": "starting vm", "name": target_name}), 202

  _run_in_bg(durga_engine.start_all_vms)
  return jsonify({"status": "starting all vms"}), 202


@app.route("/api/vms/stop", methods=["POST"])
def stop_vms():
  payload = request.get_json(silent=True) or {}
  target_name = payload.get("name")

  if target_name:
    vm = next(
        (v for v in durga_engine.qemu_vms if v.name == target_name), None
    )
    if not vm:
      return jsonify({"error": f"VM '{target_name}' nicht gefunden"}), 404
    _run_in_bg(vm.stop)
    return jsonify({"status": "stopping vm", "name": target_name}), 202

  _run_in_bg(durga_engine.stop_all_vms)
  return jsonify({"status": "stopping all vms"}), 202


@app.route("/api/vms/status", methods=["GET"])
def get_vm_status():
  status_list = [
      {"name": vm.name, "is_running": vm.is_running()}
      for vm in durga_engine.qemu_vms
  ]
  return jsonify(status_list)


if __name__ == "__main__":
  host = os.getenv("API_SERVER_HOST", "127.0.0.1")
  port = int(os.getenv("API_SERVER_PORT", "5000"))
  app.run(host=host, port=port, debug=False, use_reloader=False)
