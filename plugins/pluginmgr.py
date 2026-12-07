from __future__ import annotations

import base64
import hashlib
import json
import math
import tkinter as tk
from tkinter import ttk
from typing import Any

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
  """Erzeugt eine deterministische kanonische Darstellung eines DOM-Graphen."""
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
    payload = {
        "tag": tag,
        "attrs": sorted_attrs,
        "text": text,
        "children": norm_children,
    }
    return json.dumps(payload, sort_keys=True, ensure_ascii=False)
  if isinstance(node, (list, tuple)):
    return json.dumps(
        [canonicalize_dom_graph(item) for item in node],
        sort_keys=True,
        ensure_ascii=False,
    )
  return json.dumps(node, sort_keys=True, ensure_ascii=False)


def flatten_dom_nodes(
    node: Any, depth: int = 0
) -> list[tuple[int, str, str]]:
  """Flacht einen DOM-Baum zu (Tiefe, Label, Teil-Hash) ab."""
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
  """Berechnet SHA-256, Base64 und Base16 (Base64 -> Base16)."""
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
  """Vier Eckpunkte eines regulären Tetraeders im Raum."""
  return [
      (1.0, 1.0, 1.0),
      (1.0, -1.0, -1.0),
      (-1.0, 1.0, -1.0),
      (-1.0, -1.0, 1.0),
  ]


def _rotate_3d(
    pt: tuple[float, float, float], yaw: float, pitch: float
) -> tuple[float, float, float]:
  """Rotiert einen 3D-Punkt um Y- und X-Achse."""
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
  """Projiziert einen Punkt im Tetraeder auf 2D-Canvas-Koordinaten."""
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
  """Erzeugt Fibonacci-Spiralpunkte innerhalb des Tetraeders mit Base64xBase16-Farben."""
  verts = _tetrahedron_vertices()
  total = max(1, min(count, len(stream_hex)))
  max_depth = max([d for d, _, _ in dom_nodes] or [1])
  points: list[dict[str, Any]] = []

  for i in range(total):
    nib = stream_hex[i % len(stream_hex)]
    nibble_val = int(nib, 16)
    t = i / max(1, total - 1)

    # Fibonacci-Winkel und spiralförmige Verteilung über Tetraeder-Sektoren
    theta = i * GOLDEN_ANGLE
    radial = (0.2 + 0.65 * (nibble_val / 15.0)) * math.sqrt(t + 0.08)
    vx = radial * math.cos(theta)
    vy = (t * 2.0 - 1.0) * 0.72
    vz = radial * math.sin(theta)

    # Baryzentrisch leicht an einen der 4 Tetraeder-Eckpunkte koppeln
    corner = verts[i % 4]
    blend = 0.25 + 0.25 * (nibble_val / 15.0)
    px = (1.0 - blend) * vx + blend * corner[0]
    py = (1.0 - blend) * vy + blend * corner[1]
    pz = (1.0 - blend) * vz + blend * corner[2]

    dom_label = ""
    if dom_nodes:
      d_idx = i % len(dom_nodes)
      depth, tag, _ = dom_nodes[d_idx]
      dom_label = f"{tag}(d={depth}/{max_depth})"

    points.append({
        "index": i,
        "nibble": nib,
        "color": HEX_PALETTE[nib],
        "coord3d": (px, py, pz),
        "label": dom_label,
    })

  return points


class DomFibonacciTetrahedronCanvas(ttk.Frame):
  """Wandelt DOM-Graph + Base64xBase16-Hash über Fibonacci-Spirale in ein Tetraeder."""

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

    # 1. Tetraeder-Kanten (4 Eckpunkte -> 6 Kanten)
    verts = _tetrahedron_vertices()
    proj_verts = [
        _project_3d(v, cx, cy, scale, self.yaw, self.pitch) for v in verts
    ]
    edges = [(0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3)]
    for i, j in edges:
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

    # 2. Fibonacci-Spirale im Tetraeder (farbmoduliert über Base64 x Base16)
    projected_spiral: list[tuple[float, float, float, dict[str, Any]]] = []
    for item in spiral_pts:
      px, py, pz = _project_3d(
          item["coord3d"], cx, cy, scale, self.yaw, self.pitch
      )
      projected_spiral.append((px, py, pz, item))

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

    return {
        "digest": digest,
        "dom_nodes": len(dom_nodes),
        "points": spiral_pts,
    }
