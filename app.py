from __future__ import annotations

import atexit
import base64
import datetime
import hashlib
import json
import math
import os
import pathlib
import subprocess
import threading
import tkinter as tk
from tkinter import ttk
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
from sqlalchemy.exc import SQLAlchemyError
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

  def get_code_analysis_reports(self, limit: int = 50) -> list[Any]:
    """Liefert Scan-Datensätze als report-kompatible Einträge für den Viewer."""
    session = get_session()
    try:
      rows = (
          session.query(Scan).order_by(Scan.scan_time.desc()).limit(limit).all()
      )
      reports: list[dict[str, Any]] = []
      for r in rows:
        data = r.result_data if isinstance(r.result_data, dict) else {}
        reports.append({
            "id": r.id,
            "module_id": data.get("module_id"),
            "file_hash_id": data.get("file_hash_id"),
            "status": data.get("status", "completed"),
            "summary": data.get(
                "summary", f"{r.scan_type} ({r.interface or 'n/a'})"
            ),
            "findings": data.get("findings", []),
            "analysis_time": r.scan_time,
        })
      return reports
    finally:
      session.close()


HEX_PALETTE: dict[str, str] = {
    "0": "#0D1117",
    "1": "#1F6FEB",
    "2": "#2EA043",
    "3": "#39D353",
    "4": "#58A6FF",
    "5": "#79C0FF",
    "6": "#A371F7",
    "7": "#D2A8FF",
    "8": "#F78166",
    "9": "#FFA657",
    "A": "#E3B341",
    "B": "#F2CC60",
    "C": "#FF7B72",
    "D": "#56D364",
    "E": "#7EE787",
    "F": "#F0F6FC",
}

GOLDEN_ANGLE = math.pi * (3.0 - math.sqrt(5.0))


def canonicalize_dom_graph(node: Any) -> str:
  if isinstance(node, dict):
    tag = str(node.get("tag", node.get("name", "node")))
    attrs = node.get("attrs", {})
    sorted_attrs = {
        str(k): str(v)
        for k, v in sorted(attrs.items(), key=lambda item: str(item[0]))
    }
    text = str(node.get("text", ""))
    children = node.get("children", [])
    norm_children = [canonicalize_dom_graph(child) for child in children]
    return json.dumps(
        {
            "tag": tag,
            "attrs": sorted_attrs,
            "text": text,
            "children": norm_children,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
  if isinstance(node, (list, tuple)):
    return json.dumps(
        [canonicalize_dom_graph(item) for item in node],
        sort_keys=True,
        ensure_ascii=False,
    )
  return json.dumps(node, sort_keys=True, ensure_ascii=False)


def flatten_dom_nodes(node: Any, depth: int = 0) -> list[tuple[int, str, str]]:
  entries: list[tuple[int, str, str]] = []
  if isinstance(node, dict):
    label = str(node.get("tag", node.get("name", "node")))
    sub_hash = hashlib.sha256(
        canonicalize_dom_graph(node).encode("utf-8")
    ).hexdigest()
    entries.append((depth, label, sub_hash))
    for child in node.get("children", []):
      entries.extend(flatten_dom_nodes(child, depth + 1))
  elif isinstance(node, (list, tuple)):
    for item in node:
      entries.extend(flatten_dom_nodes(item, depth))
  else:
    sub_hash = hashlib.sha256(
        canonicalize_dom_graph(node).encode("utf-8")
    ).hexdigest()
    entries.append((depth, str(node), sub_hash))
  return entries


def hash_dom_graph_b64_b16(dom_graph: Any) -> dict[str, str]:
  canonical = canonicalize_dom_graph(dom_graph)
  digest_bytes = hashlib.sha256(canonical.encode("utf-8")).digest()
  b64_str = base64.b64encode(digest_bytes).decode("ascii")
  b64_x_b16_hex = b64_str.encode("ascii").hex().upper()
  return {
      "canonical": canonical,
      "sha256_hex": digest_bytes.hex().upper(),
      "base64": b64_str,
      "b64_x_b16_hex": b64_x_b16_hex,
  }


def _tetrahedron_vertices() -> list[tuple[float, float, float]]:
  return [
      (1.0, 1.0, 1.0),
      (1.0, -1.0, -1.0),
      (-1.0, 1.0, -1.0),
      (-1.0, -1.0, 1.0),
  ]


def _rotate_3d(
    pt: tuple[float, float, float], yaw: float, pitch: float
) -> tuple[float, float, float]:
  x, y, z = pt
  cy, sy = math.cos(yaw), math.sin(yaw)
  x1 = x * cy + z * sy
  z1 = -x * sy + z * cy

  cp, sp = math.cos(pitch), math.sin(pitch)
  y2 = y * cp - z1 * sp
  z2 = y * sp + z1 * cp
  return (x1, y2, z2)


def _project_3d(
    pt: tuple[float, float, float],
    cx: float,
    cy: float,
    scale: float,
    yaw: float = 0.65,
    pitch: float = 0.42,
) -> tuple[float, float, float]:
  rx, ry, rz = _rotate_3d(pt, yaw, pitch)
  perspective = 1.0 / (1.0 - rz * 0.16)
  px = cx + rx * scale * perspective
  py = cy - ry * scale * perspective
  return (px, py, rz)


def fibonacci_tetrahedron_points(
    stream_hex: str,
    dom_nodes: list[tuple[int, str, str]],
    count: int = 72,
) -> list[dict[str, Any]]:
  verts = _tetrahedron_vertices()
  total = max(1, min(count, len(stream_hex)))
  max_depth = max([d for d, _, _ in dom_nodes] or [1])
  points: list[dict[str, Any]] = []

  for i in range(total):
    nib = stream_hex[i % len(stream_hex)]
    nibble_val = int(nib, 16)
    t = i / max(1, total - 1)

    theta = i * GOLDEN_ANGLE
    radial = (0.2 + 0.65 * (nibble_val / 15.0)) * math.sqrt(t + 0.08)
    vx = radial * math.cos(theta)
    vy = (t * 2.0 - 1.0) * 0.72
    vz = radial * math.sin(theta)

    corner = verts[i % 4]
    blend = 0.25 + 0.25 * (nibble_val / 15.0)
    px = (1.0 - blend) * vx + blend * corner[0]
    py = (1.0 - blend) * vy + blend * corner[1]
    pz = (1.0 - blend) * vz + blend * corner[2]

    dom_label = ""
    if dom_nodes:
      depth, tag, _ = dom_nodes[i % len(dom_nodes)]
      dom_label = f"{tag}(d={depth}/{max_depth})"

    points.append({
        "index": i,
        "nibble": nib,
        "color": HEX_PALETTE[nib],
        "coord3d": (px, py, pz),
        "label": dom_label,
    })

  return points


def findings_to_dom_graph(report: Any) -> dict[str, Any]:
  get_val = (
      report.get
      if isinstance(report, dict)
      else lambda k, d=None: getattr(report, k, d)
  )
  report_id = get_val("id", "unknown")
  status = str(get_val("status", "unknown"))
  summary = str(get_val("summary", ""))
  raw_findings = get_val("findings", None)

  if isinstance(raw_findings, str):
    try:
      raw_findings = json.loads(raw_findings)
    except ValueError:
      raw_findings = [{"type": "raw", "location": "n/a", "detail": raw_findings}]

  children: list[dict[str, Any]] = []
  if isinstance(raw_findings, list):
    for idx, finding in enumerate(raw_findings):
      if isinstance(finding, dict):
        f_type = str(finding.get("type", "finding"))
        f_loc = str(finding.get("location", "n/a"))
        f_detail = str(finding.get("detail", ""))
        children.append({
            "tag": "finding",
            "attrs": {
                "index": str(idx),
                "type": f_type,
                "location": f_loc,
            },
            "text": f_detail,
            "children": [
                {"tag": "type", "text": f_type},
                {"tag": "location", "text": f_loc},
            ],
        })
      else:
        children.append({
            "tag": "finding",
            "attrs": {"index": str(idx)},
            "text": str(finding),
        })

  return {
      "tag": "report",
      "attrs": {
          "id": str(report_id),
          "status": status,
      },
      "text": summary,
      "children": children,
  }


class DomFibonacciTetrahedronCanvas(ttk.Frame):
  def __init__(
      self, parent: tk.Misc, dom_graph: Any | None = None, **kwargs: Any
  ) -> None:
    super().__init__(parent, padding="8", **kwargs)
    self.yaw = 0.65
    self.pitch = 0.42
    self.dom_graph = dom_graph or {
        "tag": "div",
        "attrs": {"id": "root", "engine": "dom2orm2oop"},
        "children": [
            {"tag": "header", "text": "v1rtu4lyz1um"},
            {
                "tag": "main",
                "children": [
                    {"tag": "graph", "text": "tetra-fib"},
                    {"tag": "node", "text": "QEMU"},
                    {"tag": "node", "text": "Scan"},
                ],
            },
        ],
    }

    bar = tk.Frame(self, bg="#161B22")
    bar.pack(fill=tk.X, pady=(0, 6))

    self.info_label = tk.Label(
        bar,
        text="DOM -> Fibonacci -> Tetraeder (B64xB16)",
        fg="#79C0FF",
        bg="#161B22",
        font=("Consolas", 9, "bold"),
        anchor=tk.W,
    )
    self.info_label.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6, pady=4)

    rot_btn = tk.Button(
        bar,
        text="Drehen (+30°)",
        command=self.rotate_step,
        bg="#238636",
        fg="#FFFFFF",
        font=("Consolas", 9, "bold"),
        relief=tk.FLAT,
        padx=8,
        pady=3,
    )
    rot_btn.pack(side=tk.RIGHT, padx=6, pady=4)

    self.canvas = tk.Canvas(
        self,
        width=540,
        height=360,
        bg="#0D1117",
        highlightthickness=1,
        highlightbackground="#30363D",
    )
    self.canvas.pack(fill=tk.BOTH, expand=True)
    self.render_dom_graph(self.dom_graph)

  def rotate_step(self) -> None:
    self.yaw += math.radians(30.0)
    self.pitch += math.radians(12.0)
    self.render_dom_graph(self.dom_graph)

  def render_dom_graph(self, dom_graph: Any | None = None) -> dict[str, Any]:
    if dom_graph is not None:
      self.dom_graph = dom_graph

    digest = hash_dom_graph_b64_b16(self.dom_graph)
    b64_x_b16 = digest["b64_x_b16_hex"]
    dom_nodes = flatten_dom_nodes(self.dom_graph)
    spiral_pts = fibonacci_tetrahedron_points(b64_x_b16, dom_nodes, count=72)

    self.info_label.config(
        text=(
            f"Nodes: {len(dom_nodes)} | B64xB16: {b64_x_b16[:18]}... | "
            f"Tetra-Pts: {len(spiral_pts)}"
        )
    )

    self.canvas.delete("all")
    w = int(self.canvas.winfo_reqwidth() or 540)
    h = int(self.canvas.winfo_reqheight() or 360)
    cx, cy = w * 0.5, h * 0.52
    scale = min(w, h) * 0.28

    verts = _tetrahedron_vertices()
    proj_verts = [
        _project_3d(v, cx, cy, scale, self.yaw, self.pitch) for v in verts
    ]
    for i, j in [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]:
      x1, y1, _ = proj_verts[i]
      x2, y2, _ = proj_verts[j]
      self.canvas.create_line(
          x1, y1, x2, y2, fill="#30363D", width=2, dash=(4, 3)
      )

    for idx, (vx, vy, _) in enumerate(proj_verts):
      self.canvas.create_oval(
          vx - 4, vy - 4, vx + 4, vy + 4, fill="#8B949E", outline=""
      )
      self.canvas.create_text(
          vx + 6,
          vy - 6,
          text=f"V{idx}",
          fill="#8B949E",
          font=("Consolas", 8),
          anchor=tk.NW,
      )

    projected_spiral = [
        (*_project_3d(item["coord3d"], cx, cy, scale, self.yaw, self.pitch), item)
        for item in spiral_pts
    ]

    for idx in range(1, len(projected_spiral)):
      x1, y1, _, _ = projected_spiral[idx - 1]
      x2, y2, _, cur = projected_spiral[idx]
      self.canvas.create_line(
          x1, y1, x2, y2, fill=cur["color"], width=2, smooth=True
      )

    for idx, (px, py, pz, item) in enumerate(projected_spiral):
      r = max(2.2, 4.2 + pz * 0.9)
      self.canvas.create_oval(
          px - r, py - r, px + r, py + r, fill=item["color"], outline="#0D1117"
      )
      if item["label"] and idx % 8 == 0:
        self.canvas.create_text(
            px + r + 3,
            py,
            text=item["label"],
            fill="#C9D1D9",
            font=("Consolas", 7),
            anchor=tk.W,
        )

    return {"digest": digest, "dom_nodes": len(dom_nodes), "points": spiral_pts}


class GUIStreamPluginBase:
  def __init__(self) -> None:
    self.gui_frame: ttk.Frame | None = None

  def create_gui(self, parent: tk.Misc) -> ttk.Frame:
    self.gui_frame = ttk.Frame(parent, padding="10 10 10 10")
    self.gui_frame.columnconfigure(0, weight=1)
    return self.gui_frame


class JanEyeReportViewer(GUIStreamPluginBase):
  name = "Jan's Eye Reports"
  type = "analysis"
  stream_type = "report"
  description = "Zeigt Code-Analyseberichte und DOM-Fibonacci-Tetraeder an."
  author = "m4tt~h4ck"
  version = "1.1"

  def __init__(self, db_manager: DBManager | None = None) -> None:
    super().__init__()
    self.db_manager = db_manager if db_manager is not None else DBManager()
    self.reports: list[Any] = []
    self.title_label: tk.Label | None = None
    self.report_tree: ttk.Treeview | None = None
    self.detail_label: tk.Label | None = None
    self.detail_text: tk.Text | None = None
    self.tetra_canvas: DomFibonacciTetrahedronCanvas | None = None
    self.refresh_button: tk.Button | None = None

  def create_gui(self, parent: tk.Misc) -> ttk.Frame:
    frame = super().create_gui(parent)

    self.title_label = tk.Label(
        frame,
        text="Jan's Eye Code-Analyseberichte:",
        fg="#FFD700",
        bg="#222222",
        font=("Consolas", 14, "bold"),
    )
    self.title_label.pack(pady=(10, 5), fill=tk.X)

    lower_pane = tk.Frame(frame, bg="#111111")
    lower_pane.pack(padx=10, pady=(4, 8), fill=tk.BOTH, expand=True)

    left_col = tk.Frame(lower_pane, bg="#111111")
    left_col.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))

    tree_frame = tk.Frame(left_col)
    tree_frame.pack(pady=(0, 6), fill=tk.BOTH, expand=True)

    self.report_tree = ttk.Treeview(
        tree_frame,
        columns=("ID", "Module", "File", "Status", "Time", "Summary"),
        show="headings",
        height=8,
    )
    scrollbar = ttk.Scrollbar(
        tree_frame, orient="vertical", command=self.report_tree.yview
    )
    self.report_tree.configure(yscrollcommand=scrollbar.set)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
    self.report_tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

    for col, text, width, stretch in [
        ("ID", "ID", 40, tk.NO),
        ("Module", "Modul", 110, tk.NO),
        ("File", "Datei", 110, tk.NO),
        ("Status", "Status", 80, tk.NO),
        ("Time", "Zeit", 140, tk.NO),
        ("Summary", "Zusammenfassung", 240, tk.YES),
    ]:
      self.report_tree.heading(col, text=text, anchor=tk.W)
      self.report_tree.column(col, width=width, stretch=stretch)

    self.detail_label = tk.Label(
        left_col,
        text="Detaillierte Findings:",
        fg="#00FFFF",
        bg="#222222",
        font=("Consolas", 11),
    )
    self.detail_label.pack(pady=(4, 2), fill=tk.X)

    self.detail_text = tk.Text(
        left_col,
        bg="#181818",
        fg="#FFFFFF",
        height=7,
        width=60,
        state="disabled",
        font=("Consolas", 10),
    )
    self.detail_text.pack(fill=tk.BOTH, expand=True)

    right_col = tk.Frame(lower_pane, bg="#111111")
    right_col.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True, padx=(6, 0))

    self.tetra_canvas = DomFibonacciTetrahedronCanvas(right_col)
    self.tetra_canvas.pack(fill=tk.BOTH, expand=True)

    self.report_tree.bind("<<TreeviewSelect>>", self.on_report_select)

    self.refresh_button = tk.Button(
        frame,
        text="Berichte aktualisieren",
        command=self.update_gui,
        bg="#0066CC",
        fg="white",
        font=("Consolas", 10, "bold"),
        relief=tk.RAISED,
        bd=2,
        padx=5,
        pady=2,
    )
    self.refresh_button.pack(pady=5)

    return frame

  @staticmethod
  def _format_time(ts: Any) -> str:
    if isinstance(ts, datetime.datetime):
      return ts.strftime("%Y-%m-%d %H:%M:%S")
    return str(ts) if ts is not None else "N/A"

  def _lookup_name(
      self,
      model: Any,
      record_id: Any,
      attr_name: str,
      cache: dict[Any, str],
  ) -> str:
    if record_id is None or model is None:
      return "N/A"
    if record_id not in cache:
      session = get_session()
      try:
        obj = session.query(model).filter_by(id=record_id).first()
        cache[record_id] = getattr(obj, attr_name, "N/A") if obj else "N/A"
      except SQLAlchemyError as exc:
        print(f"Fehler beim Nachschlagen von {attr_name} ({record_id}): {exc}")
        cache[record_id] = "N/A"
      finally:
        session.close()
    return cache[record_id]

  def update_gui(self, data: Any = None) -> None:
    if not self.report_tree or not self.detail_text:
      return

    self.report_tree.delete(*self.report_tree.get_children())
    self.reports = self.db_manager.get_code_analysis_reports(limit=50) or []

    if not self.reports:
      self.report_tree.insert(
          "", tk.END, values=("", "", "", "", "", "Keine Berichte gefunden.")
      )
      return

    module_cache: dict[Any, str] = {}
    file_cache: dict[Any, str] = {}

    for report in self.reports:
      get_val = (
          report.get
          if isinstance(report, dict)
          else lambda k, d=None: getattr(report, k, d)
      )
      module_name = self._lookup_name(
          Module, get_val("module_id"), "name", module_cache
      )
      file_name = self._lookup_name(
          FileHash, get_val("file_hash_id"), "filename", file_cache
      )
      self.report_tree.insert(
          "",
          tk.END,
          values=(
              get_val("id", ""),
              module_name,
              file_name,
              get_val("status", "N/A"),
              self._format_time(get_val("analysis_time")),
              get_val("summary", ""),
          ),
      )

    self.detail_text.config(state="normal")
    self.detail_text.delete(1.0, tk.END)
    self.detail_text.config(state="disabled")

  @staticmethod
  def _format_findings(findings: Any) -> str:
    if isinstance(findings, str):
      try:
        findings = json.loads(findings)
      except ValueError:
        return findings

    if isinstance(findings, list) and findings:
      chunks: list[str] = []
      for finding in findings:
        if isinstance(finding, dict):
          chunks.append(
              f"Type: {finding.get('type', 'N/A')}\n"
              f"Location: {finding.get('location', 'N/A')}\n"
              f"Detail: {finding.get('detail', 'N/A')}"
          )
        else:
          chunks.append(str(finding))
      return "\n\n".join(chunks)

    return "Keine detaillierten Findings verfügbar."

  def on_report_select(self, event: Any = None) -> None:
    if not self.report_tree or not self.detail_text:
      return

    selected_item = self.report_tree.focus()
    if not selected_item:
      return

    item_values = self.report_tree.item(selected_item, "values")
    if not item_values:
      return

    try:
      report_id = int(item_values[0])
    except (ValueError, TypeError):
      return

    selected_report = next(
        (
            r
            for r in self.reports
            if (
                r.get("id")
                if isinstance(r, dict)
                else getattr(r, "id", None)
            )
            == report_id
        ),
        None,
