from __future__ import annotations

import datetime
import json
import os
import urllib.error
import urllib.request
from typing import Any

from fastapi import FastAPI
import reactpy
from reactpy import component, html, use_state
from reactpy.backend.fastapi import configure

API_STATE_URL = os.getenv("APEXS_API_STATE_URL", "http://127.0.0.1:5000/api/state")
HOST = os.getenv("REACTPY_HOST", "127.0.0.1")
PORT = int(os.getenv("REACTPY_PORT", "8080"))

STACK_ITEMS = [
    ("8-Bit Multi-Console Core", "WASM / Emulator Ready", "#58a6ff"),
    ("Quantum Backend (Qiskit MCP)", "Connected", "#2ea043"),
    ("Oper8 Orchestrator", "Active", "#58a6ff"),
    ("Janet C-Scripting Runtime", "Loaded", "#c9d1d9"),
]

INITIAL_LOGS = [
    "[INFO] Initializing PyWebServer_qemuj gateway...",
    "[INFO] Loading custom Jupyter Shebang Metakernel...",
    "[OK] QEMU virtualization bridge active.",
    "[OK] Qiskit Serverless runtime connected.",
    "[READY] Awaiting user commands...",
]


def _now_ts() -> str:
  return datetime.datetime.now().strftime("%H:%M:%S")


def _fetch_remote_state(url: str, timeout: float = 1.5) -> dict[str, Any]:
  with urllib.request.urlopen(url, timeout=timeout) as resp:
    if resp.status != 200:
      raise RuntimeError(f"HTTP {resp.status}")
    return json.loads(resp.read().decode("utf-8"))


@component
def CoreEngineApp():
  logs, set_logs = use_state(INITIAL_LOGS)
  badge_text, set_badge_text = use_state(
      "System Status: Stand-by [QEMU + Qiskit + Oper8]"
  )
  busy, set_busy = use_state(False)

  def append_lines(new_lines: list[str]) -> None:
    ts = _now_ts()
    stamped = [f"[{ts}] {line}" for line in new_lines]
    set_logs(lambda prev: [*prev, *stamped])

  def handle_run(_event=None) -> None:
    if busy:
      return
    set_busy(True)
    append_lines(["Requesting state from local / home-server backend..."])

    try:
      data = _fetch_remote_state(API_STATE_URL)
      guard_raw = data.get("dlc_guard")
      guard = guard_raw[:12] if isinstance(guard_raw, str) else "n/a"
      status = str(data.get("status", "unknown"))
      domain = str(data.get("domain", "local"))

      append_lines([
          f"Connected! DLC Guard: {guard}...",
          f"Status: {status} (Domain: {domain})",
      ])
      set_badge_text(f"System Status: {status} [QEMU + Qiskit + Oper8]")
    except (urllib.error.URLError, TimeoutError, ValueError, RuntimeError):
      append_lines([
          "[WARN] Backend offline (fallback to local simulation mode).",
          "Executing custom metakernel routine via local bridge...",
          "Success: QEMU and Qiskit pipelines synchronized (simulated).",
      ])
      set_badge_text("System Status: Sim-Local [QEMU + Qiskit + Oper8]")
    finally:
      set_busy(False)

  def handle_clear(_event=None) -> None:
    set_logs([f"[{_now_ts()}] [INFO] Terminal reset."])

  page_style = {
      "backgroundColor": "#0d1117",
      "color": "#c9d1d9",
      "fontFamily": "ui-monospace, SFMono-Regular, Menlo, Consolas, monospace",
      "minHeight": "100vh",
      "display": "flex",
      "flexDirection": "column",
      "justifyContent": "space-between",
      "padding": "2rem",
  }

  panel_style = {
      "backgroundColor": "#161b22",
      "border": "1px solid #30363d",
      "borderRadius": "6px",
      "padding": "1.5rem",
      "display": "flex",
      "flexDirection": "column",
  }

  btn_base = {
      "backgroundColor": "#21262d",
      "border": "1px solid #30363d",
      "color": "#c9d1d9",
      "padding": "0.5rem 1rem",
      "borderRadius": "6px",
      "cursor": "pointer",
      "fontFamily": "inherit",
      "fontSize": "0.9rem",
      "textDecoration": "none",
      "display": "inline-block",
  }

  btn_primary = {
      **btn_base,
      "backgroundColor": "#2ea043",
      "borderColor": "#2ea043",
      "color": "#ffffff",
  }

  return html.div(
      {"style": page_style},
      html.header(
          {
              "style": {
                  "borderBottom": "1px solid #30363d",
                  "paddingBottom": "1.5rem",
                  "marginBottom": "2rem",
                  "display": "flex",
                  "justifyContent": "space-between",
                  "alignItems": "center",
                  "flexWrap": "wrap",
                  "gap": "1rem",
              }
          },
          html.h1(
              {"style": {"fontSize": "1.5rem", "color": "#58a6ff", "margin": "0"}},
              "v1rtu4lyz1um.com // PyWebServer_qemuj",
          ),
          html.div(
              {
                  "style": {
                      "backgroundColor": "rgba(88, 166, 255, 0.15)",
                      "border": "1px solid #58a6ff",
                      "color": "#58a6ff",
                      "padding": "0.25rem 0.75rem",
                      "borderRadius": "20px",
                      "fontSize": "0.85rem",
                  }
              },
              badge_text,
          ),
      ),
      html.main(
          {
              "style": {
                  "display": "grid",
                  "gridTemplateColumns": "repeat(auto-fit, minmax(340px, 1fr))",
                  "gap": "2rem",
                  "flexGrow": "1",
                  "marginBottom": "2rem",
              }
          },
          html.section(
              {"style": panel_style},
              html.h2(
                  {
                      "style": {
                          "fontSize": "1.1rem",
                          "marginBottom": "1rem",
                          "paddingBottom": "0.5rem",
                          "borderBottom": "1px solid #30363d",
                      }
                  },
                  "System & QEMU Core Interface",
              ),
              html.pre(
                  {
                      "style": {
                          "backgroundColor": "#010409",
                          "border": "1px solid #30363d",
                          "borderRadius": "4px",
                          "padding": "1rem",
                          "fontSize": "0.85rem",
                          "color": "#7ee787",
                          "height": "220px",
                          "overflowY": "auto",
                          "marginBottom": "1rem",
                          "whiteSpace": "pre-wrap",
                      }
                  },
                  "\n".join(logs),
              ),
              html.div(
                  {"style": {"display": "flex", "gap": "1rem", "flexWrap": "wrap"}},
                  html.button(
                      {
                          "type": "button",
                          "style": btn_primary,
                          "disabled": busy,
                          "onClick": handle_run,
                      },
                      "Metakernel Run" if not busy else "Running...",
                  ),
                  html.button(
                      {
                          "type": "button",
                          "style": btn_base,
                          "onClick": handle_clear,
                      },
                      "Clear Log",
                  ),
                  html.a(
                      {
                          "href": "https://github.com/M4tth4ck333/TheBigPingTheory",
                          "target": "_blank",
                          "rel": "noopener noreferrer",
                          "style": btn_base,
                      },
                      "GitHub Repo",
                  ),
              ),
          ),
          html.section(
              {"style": panel_style},
              html.h2(
                  {
                      "style": {
                          "fontSize": "1.1rem",
                          "marginBottom": "1rem",
                          "paddingBottom": "0.5rem",
                          "borderBottom": "1px solid #30363d",
                      }
                  },
                  "Active Architecture Stacks",
              ),
              html.ul(
                  {
                      "style": {
                          "listStyleType": "none",
                          "display": "flex",
                          "flexDirection": "column",
                          "gap": "0.75rem",
                          "padding": "0",
                          "margin": "0",
                      }
                  },
                  [
                      html.li(
                          {
                              "key": name,
                              "style": {
                                  "display": "flex",
                                  "justifyContent": "space-between",
                                  "alignItems": "center",
                                  "backgroundColor": "#0d1117",
                                  "padding": "0.75rem",
                                  "borderRadius": "4px",
                                  "border": "1px solid #30363d",
                                  "fontSize": "0.9rem",
                              },
                          },
                          html.span(name),
                          html.span({"style": {"color": color}}, state_label),
                      )
                      for name, state_label, color in STACK_ITEMS
                  ],
              ),
          ),
      ),
      html.footer(
          {
              "style": {
                  "borderTop": "1px solid #30363d",
                  "paddingTop": "1rem",
                  "textAlign": "center",
                  "fontSize": "0.8rem",
                  "color": "#8b949e",
              }
          },
          "© 2026 v1rtu4lyz1um.com — Open Source Engineering & Virtualization Architecture",
      ),
  )


app = FastAPI()
configure(app, CoreEngineApp)

if __name__ == "__main__":
  import uvicorn

  uvicorn.run(app, host=HOST, port=PORT)
