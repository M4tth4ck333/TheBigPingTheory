from __future__ import annotations

import base64
import cmath
import datetime
import hashlib
import json
import math
import tkinter as tk
from tkinter import ttk
from typing import Any

from sqlalchemy.exc import SQLAlchemyError

try:
  from db_manager_updated import DBManager, CodeAnalysisReport, Module, FileHash
except ImportError:
  DBManager = None  # type: ignore[assignment,misc]
  CodeAnalysisReport = None  # type: ignore[assignment,misc]
  Module = None  # type: ignore[assignment,misc]
  FileHash = None  # type: ignore[assignment,misc]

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


def hash_dom_graph_b64_b16(dom_graph: Any) -> dict[str, str]:
  """Berechnet SHA-256, Base64 und Base16 (kombiniert über Base64 -> Base16)."""
  canonical = canonicalize_dom_graph(dom_graph)
  digest_bytes = hashlib.sha256(canonical.encode("utf-8")).digest()
  sha256_hex = digest_bytes.hex().upper()
  b64_str = base64.b64encode(digest_bytes).decode("ascii")
  b64_x_b16_hex = b64_str.encode("ascii").hex().upper()
  return {
      "canonical": canonical,
      "sha256_hex": sha256_hex,
      "base64": b64_str,
      "b64_x_b16_hex": b64_x_b16_hex,
  }


def complex_log_spiral_points(
    stream_hex: str,
    scale: float = 16.0,
    growth: float = 0.08,
    step_angle: float = 0.42,
) -> list[complex]:
  """Bildet einen Hex-Stream (Base64 x Base16) auf eine logarithmische Spirale in C ab."""
  points: list[complex] = []
  growth_factor = cmath.exp(complex(growth, step_angle))
  for idx, ch in enumerate(stream_hex):
    nibble = int(ch, 16)
    radius_mod = 0.65 + (nibble / 15.0) * 0.75
    z = scale * radius_mod * (growth_factor ** (idx + 1))
    points.append(z)
  return points


class DomSpiralHashCanvas(ttk.Frame):
  """Visualisiert DOM-Graphen, Base64xBase16-Farbcodes und QR-Logarithmus-Spirale."""

  def __init__(
      self, parent: tk.Misc, dom_graph: Any | None = None, **kwargs: Any
  ) -> None:
    super().__init__(parent, padding="8", **kwargs)
    self.dom_graph = dom_graph or {
        "tag": "div",
        "attrs": {"id": "app-shell", "role": "main"},
        "children": [
            {"tag": "header", "attrs": {"class": "bar"}, "text": "v1rtu4lyz1um"},
            {
                "tag": "section",
                "attrs": {"data-engine": "dom2orm2oop"},
                "children": [
                    {"tag": "node", "text": "QEMU"},
                    {"tag": "node", "text": "Graph"},
                ],
            },
        ],
    }

    top_bar = tk.Frame(self, bg="#161B22")
    top_bar.pack(fill=tk.X, pady=(0, 6))

    self.hash_label = tk.Label(
        top_bar,
        text="DOM Hash (B64xB16): -",
        fg="#79C0FF",
        bg="#161B22",
        font=("Consolas", 9, "bold"),
        anchor=tk.W,
    )
    self.hash_label.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=6, pady=4)

    render_btn = tk.Button(
        top_bar,
        text="Spirale neu rendern",
        command=self.render_dom_graph,
        bg="#238636",
        fg="#FFFFFF",
        font=("Consolas", 9, "bold"),
        relief=tk.FLAT,
        padx=8,
        pady=3,
    )
    render_btn.pack(side=tk.RIGHT, padx=6, pady=4)

    self.canvas = tk.Canvas(
        self,
        width=520,
        height=320,
        bg="#0D1117",
        highlightthickness=1,
        highlightbackground="#30363D",
    )
    self.canvas.pack(fill=tk.BOTH, expand=True)

    self.render_dom_graph(self.dom_graph)

  def _draw_qr_finder(
      self, cx: float, cy: float, cell: float, accent: str
  ) -> None:
    """Zeichnet QR-artige Ausrichtungs-/Finder-Rahmen um die Spirale."""
    outer = cell * 3.5
    inner = cell * 1.4
    self.canvas.create_rectangle(
        cx - outer, cy - outer, cx + outer, cy + outer, outline=accent, width=2
    )
    self.canvas.create_rectangle(
        cx - inner,
        cy - inner,
        cx + inner,
        cy + inner,
        fill=accent,
        outline="",
    )

  def render_dom_graph(self, dom_graph: Any | None = None) -> dict[str, str]:
    if dom_graph is not None:
      self.dom_graph = dom_graph

    info = hash_dom_graph_b64_b16(self.dom_graph)
    b64_x_b16 = info["b64_x_b16_hex"]
    self.hash_label.config(
        text=(
            f"B64: {info['base64'][:16]}... | "
            f"B64xB16: {b64_x_b16[:20]}... ({len(b64_x_b16)} nibbles)"
        )
    )

    self.canvas.delete("all")
    w = int(self.canvas.winfo_reqwidth() or 520)
    h = int(self.canvas.winfo_reqheight() or 320)

    # Linke Hälfte: QR-Raster + logarithmische Spirale im komplexen Raum
    qr_cx = w * 0.34
    qr_cy = h * 0.50
    cell = max(4.0, min(w, h) * 0.022)

    # Leichter QR-Matrix-Rahmen (11x11 Zellen)
    grid_n = 11
    start_x = qr_cx - (grid_n * cell) / 2.0
    start_y = qr_cy - (grid_n * cell) / 2.0
    for r in range(grid_n):
      for c in range(grid_n):
        idx = (r * grid_n + c) % len(b64_x_b16)
        nib = b64_x_b16[idx]
        color = HEX_PALETTE[nib]
        x0 = start_x + c * cell
        y0 = start_y + r * cell
        self.canvas.create_rectangle(
            x0, y0, x0 + cell - 1, y0 + cell - 1, outline="#161B22", fill=""
        )
        if int(nib, 16) % 2 == 1:
          self.canvas.create_oval(
              x0 + 1, y0 + 1, x0 + cell - 1, y0 + cell - 1, fill=color, outline=""
          )

    lead_color = HEX_PALETTE[b64_x_b16[0]]
    self._draw_qr_finder(
        start_x + cell, start_y + cell, cell * 0.45, lead_color
    )

    # Logarithmische Spirale z(k) = Re(z) + i*Im(z)
    points = complex_log_spiral_points(
        b64_x_b16[:96],
        scale=min(w, h) * 0.032,
        growth=0.045,
        step_angle=0.45,
    )
    coords: list[tuple[float, float, str]] = []
    for z in points:
      px = qr_cx + z.real
      py = qr_cy - z.imag
      coords.append((px, py, ""))

    for idx, ch in enumerate(b64_x_b16[: len(points)]):
      color = HEX_PALETTE[ch]
      px, py, _ = coords[idx]
      if idx > 0:
        prev_x, prev_y, _ = coords[idx - 1]
        self.canvas.create_line(
            prev_x, prev_y, px, py, fill=color, width=2, smooth=True
        )
      dot_r = 2.5 + (int(ch, 16) / 15.0) * 3.0
      self.canvas.create_oval(
          px - dot_r,
          py - dot_r,
          px + dot_r,
          py + dot_r,
          fill=color,
          outline="",
      )

    # Rechte Seite: Farbleiste der Base64 x Base16 Nibbles
    swatch_x0 = w * 0.68
    swatch_w = max(18.0, w * 0.26)
    sample = b64_x_b16[:48]
    step_y = max(4.0, (h - 24.0) / max(1, len(sample)))
    self.canvas.create_text(
        swatch_x0,
        10,
        text="Base64 x Base16 Palette",
        fill="#8B949E",
        font=("Consolas", 8),
        anchor=tk.NW,
    )
    for i, ch in enumerate(sample):
      y0 = 24.0 + i * step_y
      col = HEX_PALETTE[ch]
      self.canvas.create_rectangle(
          swatch_x0, y0, swatch_x0 + swatch_w, y0 + step_y - 1, fill=col, outline=""
      )
      if i % 4 == 0:
        self.canvas.create_text(
            swatch_x0 + swatch_w + 6,
            y0,
            text=f"{ch} ({int(ch, 16):04b})",
            fill="#C9D1D9",
            font=("Consolas", 7),
            anchor=tk.NW,
        )

    return info
