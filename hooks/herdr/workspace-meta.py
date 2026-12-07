#!/usr/bin/env python3
"""One shared process per herdr server: keeps each workspace's sidebar tokens current.

Tokens written to every workspace (source "orchestra-ws"):
  ws_repobranch  repo:branch of the workspace's focused pane (the focused pane in
                 the focused workspace; otherwise the first pane of the workspace's
                 active tab)
  ws_tabs        tab count, e.g. "⧉ 3"

Refreshes on herdr focus/tab/pane events and every ORCHESTRA_WS_INTERVAL seconds
(default 15; catches `git switch`, which fires no event). Started by
claude-session-meta.sh; exits when herdr stops answering.
Usage: workspace-meta.py [--once]
"""
import json
import os
import socket
import subprocess
import sys
import time

SOURCE = "orchestra-ws"
INTERVAL = float(os.environ.get("ORCHESTRA_WS_INTERVAL", "15"))
DEBOUNCE = 0.15
EVENTS = [
    "tab.focused", "pane.focused", "workspace.focused", "tab.created",
    "tab.closed", "pane.created", "pane.closed", "pane.moved", "tab.moved",
    "workspace.created", "workspace.closed",
]
sent = {}  # workspace id -> (repobranch, tabs) last written


def herdr(*args):
    r = subprocess.run(["herdr", *args], capture_output=True, text=True, timeout=10)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip() or "herdr failed")
    return json.loads(r.stdout)["result"] if r.stdout.strip() else {}


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True, timeout=5)
    return r.stdout.strip() if r.returncode == 0 else ""


def repobranch(cwd):
    top = git(cwd, "rev-parse", "--show-toplevel") if cwd and os.path.isdir(cwd) else ""
    if not top:
        return ""
    branch = git(cwd, "symbolic-ref", "--short", "-q", "HEAD") or git(cwd, "rev-parse", "--short", "HEAD")
    return "%s:%s" % (os.path.basename(top), branch)


def refresh():
    workspaces = herdr("workspace", "list")["workspaces"]
    panes = herdr("pane", "list")["panes"]
    for ws in workspaces:
        wid = ws["workspace_id"]
        mine = [p for p in panes if p["workspace_id"] == wid]
        pane = next((p for p in mine if p.get("focused")), None) or next(
            (p for p in mine if p["tab_id"] == ws.get("active_tab_id")), None)
        cwd = (pane.get("foreground_cwd") or pane.get("cwd")) if pane else ""
        value = (repobranch(cwd), "⧉ %d" % ws["tab_count"])
        if sent.get(wid) == value:
            continue
        args = ["workspace", "report-metadata", wid, "--source", SOURCE]
        args += ["--token", "ws_tabs=" + value[1]]
        args += ["--token", "ws_repobranch=" + value[0]] if value[0] else ["--clear-token", "ws_repobranch"]
        herdr(*args)
        sent[wid] = value
    for wid in set(sent) - {w["workspace_id"] for w in workspaces}:
        del sent[wid]


def main():
    if "--once" in sys.argv:
        refresh()
        return
    path = os.environ.get("HERDR_SOCKET_PATH") or os.path.expanduser("~/.config/herdr/herdr.sock")
    sock = socket.socket(socket.AF_UNIX)
    sock.connect(path)
    req = {"id": "ws", "method": "events.subscribe",
           "params": {"subscriptions": [{"type": k} for k in EVENTS]}}
    sock.sendall((json.dumps(req) + "\n").encode())
    refresh()
    last = time.time()
    dirty = False
    while True:
        sock.settimeout(DEBOUNCE if dirty else max(0.5, INTERVAL - (time.time() - last)))
        try:
            chunk = sock.recv(65536)
            if not chunk:
                return  # herdr closed the connection
            dirty = True
            continue  # drain a burst before refreshing
        except socket.timeout:
            pass
        if dirty or time.time() - last >= INTERVAL:
            dirty = False
            last = time.time()
            refresh()


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.SubprocessError, ValueError):
        sys.exit(0)
