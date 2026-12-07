from __future__ import annotations

import atexit
import datetime
import os
import pathlib
import subprocess
import threading
import tkinter as tk
from typing import Any

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Integer,
    JSON,
    String,
    Text,
    create_engine,
)
from sqlalchemy.orm import declarative_base, scoped_session, sessionmaker

BASE_DIR = pathlib.Path(__file__).resolve().parent
DB_PATH = os.getenv("DURGA_DB_PATH", str(BASE_DIR / "durga.db"))

engine = create_engine(
    f"sqlite:///{DB_PATH}",
    connect_args={"check_same_thread": False},
)
SessionLocal = scoped_session(sessionmaker(bind=engine, expire_on_commit=False))
Base = declarative_base()


def get_session():
  return SessionLocal()


class Scan(Base):
  __tablename__ = "scans"

  id = Column(Integer, primary_key=True)
  scan_type = Column(String, nullable=False)
  interface = Column(String, nullable=True)
  channel = Column(Integer, nullable=True)
  scan_time = Column(DateTime, default=datetime.datetime.utcnow)
  result_file = Column(String, nullable=True)
  result_data = Column(JSON, nullable=True)


class FileHash(Base):
  __tablename__ = "file_hashes"

  id = Column(Integer, primary_key=True)
  filename = Column(String, unique=True, nullable=False)
  sha256 = Column(String, nullable=False)
  created_at = Column(DateTime, default=datetime.datetime.utcnow)


class Module(Base):
  __tablename__ = "modules"

  id = Column(Integer, primary_key=True)
  name = Column(String, nullable=False)
  description = Column(Text, nullable=True)
  github_url = Column(String, nullable=True)
  enabled = Column(Boolean, default=True)


class QemuVMModel(Base):
  __tablename__ = "qemu_vms"

  id = Column(Integer, primary_key=True)
  name = Column(String, nullable=False)
  image_path = Column(String, nullable=False)
  memory = Column(Integer, default=512)
  cpus = Column(Integer, default=1)
  net_mode = Column(String, default="user")
  extra_args = Column(String, nullable=True)
  status = Column(String, default="stopped")
  timestamp = Column(String, default=lambda: datetime.datetime.now().isoformat())


Base.metadata.create_all(engine)


class DBManager:
  def add_scan(self, **kwargs: Any) -> int:
    session = get_session()
    try:
      scan = Scan(**kwargs)
      session.add(scan)
      session.commit()
      return scan.id
    finally:
      session.close()

  def add_file_hash(self, filename: str, sha256: str) -> int:
    session = get_session()
    try:
      file_hash = FileHash(filename=filename, sha256=sha256)
      session.add(file_hash)
      session.commit()
      return file_hash.id
    finally:
      session.close()

  def add_module(
      self,
      name: str,
      description: str | None = None,
      github_url: str | None = None,
      enabled: bool = True,
  ) -> int:
    session = get_session()
    try:
      module = Module(
          name=name,
          description=description,
          github_url=github_url,
          enabled=enabled,
      )
      session.add(module)
      session.commit()
      return module.id
    finally:
      session.close()

  def add_qemu_vm(self, **kwargs: Any) -> int:
    session = get_session()
    try:
      vm = QemuVMModel(**kwargs)
      session.add(vm)
      session.commit()
      return vm.id
    finally:
      session.close()

  def get_latest_scans(self, limit: int = 10) -> list[dict[str, Any]]:
    session = get_session()
    try:
      rows = (
          session.query(Scan).order_by(Scan.scan_time.desc()).limit(limit).all()
      )
      return [
          {
              "id": r.id,
              "scan_type": r.scan_type,
              "interface": r.interface,
              "channel": r.channel,
              "scan_time": r.scan_time.isoformat() if r.scan_time else None,
              "result_file": r.result_file,
              "result_data": r.result_data,
          }
          for r in rows
      ]
    finally:
      session.close()

  def get_all_qemu_vms(self) -> list[dict[str, Any]]:
    session = get_session()
    try:
      rows = session.query(QemuVMModel).all()
      return [
          {
              "id": r.id,
              "name": r.name,
              "image_path": r.image_path,
              "memory": r.memory,
              "cpus": r.cpus,
              "net_mode": r.net_mode,
              "extra_args": r.extra_args,
              "status": r.status,
              "timestamp": r.timestamp,
          }
          for r in rows
      ]
    finally:
      session.close()


DEVICE_SYMBOLS = {
    "Router": "🛣️",
    "Switch": "⬜↔⬜",
    "Hub": "⭕",
    "Bridge": "⎔",
    "Gateway": "🚪",
    "AccessPoint": "📡",
    "Repeater": "🔁",
    "Modem": "🌐",
    "Firewall": "🧱",
    "LoadBalancer": "⚖️",
}

DEVICE_COLORS = {
    "Router": "#FF0000",
    "Switch": "#0074D9",
    "Hub": "#AAAAAA",
    "Bridge": "#39CCCC",
    "Gateway": "#B10DC9",
    "AccessPoint": "#2ECC40",
    "Repeater": "#FF851B",
    "Modem": "#FFDC00",
    "Firewall": "#85144b",
    "LoadBalancer": "#F012BE",
}


class Device:
  def __init__(self, name: str, device_type: str):
    self.name = name
    self.device_type = device_type
    self.color = DEVICE_COLORS.get(device_type, "#CCCCCC")
    self.symbol = DEVICE_SYMBOLS.get(device_type, "❓")

  def act(self, *args: Any, **kwargs: Any) -> None:
    print(f"{self.device_type} {self.name}: Keine spezifische Aktion definiert")


class QemuVM:
  def __init__(
      self,
      name: str,
      image_path: str,
      memory: int = 512,
      cpus: int = 1,
      net_mode: str = "user",
      extra_args: list[str] | None = None,
  ):
    self.name = name
    self.image_path = image_path
    self.memory = memory
    self.cpus = cpus
    self.net_mode = net_mode
    self.extra_args = extra_args or []
    self.process: subprocess.Popen[bytes] | None = None

  def start(self) -> None:
    if self.is_running():
      return
    qemu_cmd = [
        "qemu-system-x86_64",
        "-name",
        self.name,
        "-m",
        str(self.memory),
        "-smp",
        str(self.cpus),
        "-drive",
        f"file={self.image_path},if=virtio",
        "-nic",
        f"{self.net_mode},model=virtio-net-pci",
        *self.extra_args,
    ]
    print(f"[QEMU] Starte VM {self.name} ...")
    self.process = subprocess.Popen(
        qemu_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    threading.Thread(target=self._log_output, daemon=True).start()

  def _log_output(self) -> None:
    if not self.process or not self.process.stdout:
      return
    for line in iter(self.process.stdout.readline, b""):
      print(f"[{self.name}-QEMU] {line.decode(errors='replace').strip()}")

  def stop(self) -> None:
    if self.process and self.process.poll() is None:
      print(f"[QEMU] Stoppe VM {self.name} ...")
      self.process.terminate()
      try:
        self.process.wait(timeout=10)
      except subprocess.TimeoutExpired:
        self.process.kill()
      print(f"[QEMU] VM {self.name} gestoppt.")

  def is_running(self) -> bool:
    return bool(self.process and self.process.poll() is None)


class DurgaEngine:
  def __init__(self):
    self.db = DBManager()
    self.devices: list[Device] = []
    self.qemu_vms: list[QemuVM] = []
    self.plugins: list[Any] = []
    self.arme: dict[str, Any] = {}
    atexit.register(self.stop_all_vms)

  def add_device(self, device: Device) -> None:
    self.devices.append(device)

  def add_qemu_vm(self, vm: QemuVM) -> None:
    self.qemu_vms.append(vm)

  def register_arm(self, name: str, handler: Any) -> None:
    self.arme[name] = handler

  def start_all_vms(self) -> None:
    for vm in self.qemu_vms:
      vm.start()

  def stop_all_vms(self) -> None:
    for vm in self.qemu_vms:
      vm.stop()

  def run_plugin(self, name: str, *args: Any, **kwargs: Any) -> None:
    for plugin in self.plugins:
      if getattr(plugin, "name", None) == name:
        plugin.run(*args, **kwargs)

  def visualize(self) -> None:
    root = tk.Tk()
    root.title("DURGA Netzwerk-Visualisierung")
    canvas = tk.Canvas(root, width=800, height=500, bg="white")
    canvas.pack()
    for i, device in enumerate(self.devices):
      x, y = 100 + i * 100, 100
      canvas.create_text(
          x,
          y,
          text=device.symbol,
          font=("Arial", 32),
          fill=device.color,
          tags=("device", device.device_type, device.name),
      )
    root.mainloop()


if __name__ == "__main__":
  durga = DurgaEngine()
  durga.add_device(Device("R1", "Router"))
  durga.add_device(Device("S1", "Switch"))
  durga.add_device(Device("FW1", "Firewall"))
  durga.visualize()
