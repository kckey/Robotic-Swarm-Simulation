#!/usr/bin/env python3
"""
Swarm Studio  –  Enhanced Edition
==================================
New features over the original:
  • Formation types: Grid, Circle/Ring, V-Wedge, Random Scatter
  • Swarm behaviors: Flocking (Boids: separation + alignment + cohesion),
                     Leader-follower, Coverage sweep, Teleoperation (original)
  • Patrol / loop mode  – swarm cycles the drawn path indefinitely
  • Pause / Resume and Step-by-step controls
  • Obstacles: right-click to place/remove circular obstacles; robots avoid them
  • Robot selection: click a robot to inspect it; selected robot shows stats
  • Telemetry: per-robot distance travelled, collision event counter,
               time-to-target stopwatch, throughput counter
  • Save / Load path as JSON
  • Avoidance strength slider (was a hardcoded magic number)
  • Heat-map colouring by speed (slow = blue, fast = red)
"""

import json
import math
import random
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

# ─────────────────────────────────────────────────────────────── constants ── #
ROBOT_RADIUS       = 7
GRID_PAD_X         = 40
GRID_PAD_Y         = 40
CANVAS_W           = 860
CANVAS_H           = 640
MOVE_STEP          = 3
FPS                = 60
OBSTACLE_RADIUS    = 18
COLLISION_DISTANCE = ROBOT_RADIUS * 3.2

# ──────────────────────────────────────────────────────────── colour theme ── #
BG             = "#eef3f8"
PANEL_BG       = "#ffffff"
PANEL_ALT      = "#f6f9fc"
CANVAS_BG      = "#e6edf5"
CARD_BG        = "#f8fbff"
LINE_COLOR     = "#d5e0ec"
ACCENT         = "#0f9f7a"
ACCENT_DARK    = "#087b60"
ACCENT_2       = "#256fcb"
DANGER         = "#c0392b"
DANGER_DARK    = "#962d22"
WARN           = "#d79a12"
TEXT_PRIMARY   = "#172033"
TEXT_MUTED     = "#607086"
TEXT_DIM       = "#8a99aa"
INPUT_BG       = "#ffffff"
BTN_DARK       = "#e9f0f7"
BTN_DARK_HOVER = "#dce7f2"
SWARM_COLORS   = ("#0f9f7a", "#256fcb", "#38a3d1", "#d79a12")
OBSTACLE_COLOR = "#c0392b"
SELECTED_COLOR = "#f39c12"


# ─────────────────────────────────────────────────────── data structures ─── #
@dataclass
class Robot:
    id: int
    x: float
    y: float
    vx: float = 0.0          # current velocity (for flocking alignment)
    vy: float = 0.0
    target: Optional[Tuple[float, float]] = None
    path_idx: int = 0
    distance_travelled: float = 0.0
    color: str = SWARM_COLORS[0]
    is_leader: bool = False


@dataclass
class Obstacle:
    id: int        # canvas oval id
    x: float
    y: float
    radius: float = OBSTACLE_RADIUS


# ──────────────────────────────────────────────────────────── main app ────── #
class SwarmApp(tk.Tk):
    # ---------------------------------------------------------------- init ── #
    def __init__(self) -> None:
        super().__init__()
        self.title("Swarm Studio — Enhanced")
        self.configure(bg=BG)
        self.resizable(False, False)

        # ── tk variables ────────────────────────────────────────────────── #
        self.speed_var          = tk.DoubleVar(value=MOVE_STEP)
        self.avoidance_var      = tk.DoubleVar(value=2.4)
        self.num_var            = tk.StringVar(value="20")
        self.status_var         = tk.StringVar(value="Set a swarm size and click Generate.")
        self.robot_count_var    = tk.StringVar(value="0")
        self.mode_var           = tk.StringVar(value="Idle")
        self.waypoint_var       = tk.StringVar(value="0")
        self.speed_label_var    = tk.StringVar(value=f"{MOVE_STEP:.1f}")
        self.map_name_var       = tk.StringVar(value="No map loaded")
        self.avoid_collisions_var = tk.BooleanVar(value=True)
        self.patrol_var         = tk.BooleanVar(value=False)
        self.heatmap_var        = tk.BooleanVar(value=False)
        self.formation_var      = tk.StringVar(value="Grid")
        self.behavior_var       = tk.StringVar(value="Teleoperation")

        # telemetry vars
        self.collision_count_var  = tk.StringVar(value="0")
        self.throughput_var       = tk.StringVar(value="0")
        self.elapsed_var          = tk.StringVar(value="0.0s")
        self.dist_var             = tk.StringVar(value="0")
        self.selected_info_var    = tk.StringVar(value="—")

        # ── state ───────────────────────────────────────────────────────── #
        self.robots:     List[Robot]    = []
        self.obstacles:  List[Obstacle] = []
        self.target_ids: List[int]      = []
        self.path_points: List[Tuple[float, float]] = []
        self.map_photo     = None
        self.map_image_id  = None
        self.drawing_path  = False
        self.following_path = False
        self.moving        = False
        self.paused        = False
        self.step_pending  = False   # for step-by-step mode
        self.placing_obstacle = False
        self.selected_robot: Optional[Robot] = None

        # telemetry state
        self.collision_events = 0
        self.throughput       = 0
        self._move_start_time: Optional[float] = None
        self._elapsed_secs    = 0.0
        self._dash_offset     = 0

        # speed tracking for heat-map (per robot, last few frames)
        self._robot_speeds: dict = {}

        self.speed_var.trace_add("write", lambda *_: self._update_speed_label())

        # ── layout ──────────────────────────────────────────────────────── #
        container = tk.Frame(self, bg=BG)
        container.pack(fill="both", expand=True, padx=18, pady=18)
        container.columnconfigure(1, weight=1)

        self.control_frame = tk.Frame(container, bg=PANEL_BG, padx=18, pady=14,
                                      highlightthickness=1,
                                      highlightbackground=LINE_COLOR)
        self.control_frame.grid(row=0, column=0, sticky="ns")
        self._build_controls()

        stage_frame = tk.Frame(container, bg=BG, padx=14, pady=0)
        stage_frame.grid(row=0, column=1, sticky="nsew")

        header = tk.Frame(stage_frame, bg=BG)
        header.pack(fill="x", pady=(0, 10))
        tk.Label(header, text="Simulation Stage",
                 fg=TEXT_PRIMARY, bg=BG,
                 font=("Helvetica", 20, "bold")).pack(side=tk.LEFT)
        self.header_hint = tk.Label(header,
                 text="Click to target · Drag to draw route · Right-click for obstacle",
                 fg=TEXT_MUTED, bg=BG, font=("Helvetica", 10, "bold"))
        self.header_hint.pack(side=tk.RIGHT, pady=(6, 0))

        canvas_shell = tk.Frame(stage_frame, bg=LINE_COLOR, padx=1, pady=1)
        canvas_shell.pack()
        self.canvas = tk.Canvas(canvas_shell, width=CANVAS_W, height=CANVAS_H,
                                bg=CANVAS_BG, highlightthickness=0)
        self.canvas.pack()
        self.draw_canvas_background()

        self.canvas.bind("<Button-1>",        self.on_press)
        self.canvas.bind("<B1-Motion>",       self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.bind("<Button-3>",        self.on_right_click)

        self.canvas.create_text(CANVAS_W / 2, 26,
                                text="Click or drag to guide the swarm",
                                fill=TEXT_MUTED,
                                font=("Helvetica", 13, "bold"),
                                tags="callout")

        # periodic elapsed-time update
        self._tick_elapsed()

    # ═══════════════════════════════════════════════════ control panel ═══ #
    def _build_controls(self) -> None:
        cf = self.control_frame
        cf.configure(width=330)

        tk.Label(cf, text="Swarm Studio", fg=TEXT_PRIMARY, bg=PANEL_BG,
                 font=("Helvetica", 22, "bold")).pack(anchor="w")
        tk.Label(cf,
                 text="Plan routes, tune behavior, inspect swarm telemetry.",
                 fg=TEXT_MUTED, bg=PANEL_BG,
                 wraplength=280,
                 justify="left",
                 font=("Helvetica", 10, "bold")).pack(anchor="w", pady=(2, 12))

        style = ttk.Style(self)
        style.configure("Swarm.TNotebook", background=PANEL_BG, borderwidth=0)
        style.configure("Swarm.TNotebook.Tab", padding=(12, 7), font=("Helvetica", 10, "bold"))
        style.map("Swarm.TNotebook.Tab",
                  foreground=[("selected", ACCENT_DARK), ("!selected", TEXT_MUTED)])

        notebook = ttk.Notebook(cf, style="Swarm.TNotebook")
        notebook.pack(fill="both", expand=True)

        setup_page = tk.Frame(notebook, bg=PANEL_BG, padx=2, pady=10)
        run_page = tk.Frame(notebook, bg=PANEL_BG, padx=2, pady=10)
        telemetry_page = tk.Frame(notebook, bg=PANEL_BG, padx=2, pady=10)
        notebook.add(setup_page, text="Setup")
        notebook.add(run_page, text="Run")
        notebook.add(telemetry_page, text="Telemetry")

        # ── Setup: Formation ───────────────────────────────────────────── #
        self._section_label("Formation", parent=setup_page)

        row_num = self._card(setup_page, pack_pady=(0, 8))
        tk.Label(row_num, text="Robots", fg=TEXT_PRIMARY, bg=PANEL_ALT,
                 font=("Helvetica", 11, "bold")).pack(side=tk.LEFT)
        self.entry_num = tk.Entry(row_num, textvariable=self.num_var,
                                  width=7, bg=INPUT_BG, fg=TEXT_PRIMARY,
                                  insertbackground=ACCENT, relief="flat",
                                  justify="center",
                                  font=("Helvetica", 13, "bold"),
                                  highlightthickness=1,
                                  highlightbackground=LINE_COLOR,
                                  highlightcolor=ACCENT)
        self.entry_num.pack(side=tk.RIGHT, padx=(8, 0), ipady=4)
        self.entry_num.bind("<Return>", lambda _: self.generate())

        # formation type picker
        form_row = self._card(setup_page, pack_pady=(0, 8))
        tk.Label(form_row, text="Shape", fg=TEXT_PRIMARY, bg=PANEL_ALT,
                 font=("Helvetica", 11, "bold")).pack(anchor="w", pady=(0, 6))
        shape_grid = tk.Frame(form_row, bg=PANEL_ALT)
        shape_grid.pack(fill="x")
        for idx, shape in enumerate(("Grid", "Circle", "V-Wedge", "Scatter")):
            tk.Radiobutton(shape_grid, text=shape, variable=self.formation_var,
                           value=shape, bg=PANEL_ALT, fg=TEXT_PRIMARY,
                           activebackground=PANEL_ALT, selectcolor=PANEL_ALT,
                           font=("Helvetica", 9, "bold")).pack(
                               side=tk.LEFT, expand=True, anchor="w")

        self._make_button("Generate swarm", self.generate,
                          ACCENT, "#071018", ACCENT_DARK,
                          parent=setup_page).pack(fill="x", pady=(0, 6))
        self._make_button("Send to center", self.send_to_center,
                          BTN_DARK, TEXT_PRIMARY, BTN_DARK_HOVER,
                          parent=setup_page).pack(fill="x")

        # ── Behavior ───────────────────────────────────────────────────── #
        self._section_label("Behavior", parent=setup_page, pady=(12, 6))
        beh_frame = self._card(setup_page, pack_pady=(0, 8))
        for idx, beh in enumerate(("Teleoperation", "Flocking", "Leader-Follower", "Coverage")):
            tk.Radiobutton(beh_frame, text=beh, variable=self.behavior_var,
                           value=beh, bg=PANEL_ALT, fg=TEXT_PRIMARY,
                           activebackground=PANEL_ALT, selectcolor=PANEL_ALT,
                           font=("Helvetica", 9, "bold"),
                           command=self._on_behavior_change).grid(
                               row=idx // 2, column=idx % 2, sticky="w", padx=(0, 8), pady=2)
        beh_frame.columnconfigure(0, weight=1)
        beh_frame.columnconfigure(1, weight=1)

        # ── Motion controls ────────────────────────────────────────────── #
        self._section_label("Motion", parent=setup_page, pady=(8, 6))
        motion_card = self._card(setup_page)

        tk.Label(motion_card, text="Speed", fg=TEXT_PRIMARY, bg=PANEL_ALT,
                 font=("Helvetica", 10, "bold")).pack(anchor="w")
        tk.Scale(motion_card, variable=self.speed_var, from_=0.5, to=10,
                 resolution=0.5, orient="horizontal", length=220,
                 bg=PANEL_ALT, fg=TEXT_MUTED, troughcolor="#c5d4e3",
                 highlightthickness=0, sliderrelief="flat",
                 activebackground=ACCENT, borderwidth=0,
                 showvalue=False).pack(anchor="w", pady=(3, 6))

        tk.Label(motion_card, text="Avoidance strength",
                 fg=TEXT_PRIMARY, bg=PANEL_ALT,
                 font=("Helvetica", 10, "bold")).pack(anchor="w")
        tk.Scale(motion_card, variable=self.avoidance_var, from_=0.0, to=6.0,
                 resolution=0.2, orient="horizontal", length=220,
                 bg=PANEL_ALT, fg=TEXT_MUTED, troughcolor="#c5d4e3",
                 highlightthickness=0, sliderrelief="flat",
                 activebackground=ACCENT_2, borderwidth=0,
                 showvalue=False).pack(anchor="w", pady=(3, 0))

        # checkboxes
        chk_frame = self._card(setup_page, pack_pady=(8, 0))
        for text, var in (
            ("Avoid robot collisions", self.avoid_collisions_var),
            ("Patrol (loop path)",     self.patrol_var),
            ("Heat-map by speed",      self.heatmap_var),
        ):
            tk.Checkbutton(chk_frame, text=text, variable=var,
                           bg=PANEL_ALT, fg=TEXT_PRIMARY,
                           activebackground=PANEL_ALT,
                           activeforeground=TEXT_PRIMARY,
                           selectcolor=PANEL_ALT,
                           font=("Helvetica", 9, "bold")).pack(anchor="w")

        # playback controls
        self._section_label("Playback", parent=run_page)
        pb_row = tk.Frame(run_page, bg=PANEL_BG)
        pb_row.pack(fill="x", pady=(0, 8))
        self.pause_btn = self._make_button("⏸  Pause", self.toggle_pause,
                                           BTN_DARK, TEXT_PRIMARY, BTN_DARK_HOVER,
                                           parent=pb_row)
        self.pause_btn.pack(side=tk.LEFT, fill="x", expand=True, padx=(0, 4))
        self._make_button("⏭  Step", self.step_once,
                          BTN_DARK, TEXT_PRIMARY, BTN_DARK_HOVER,
                          parent=pb_row).pack(side=tk.LEFT, fill="x", expand=True)

        # obstacle toggle
        self._section_label("Obstacles", parent=run_page, pady=(8, 6))
        obs_row = tk.Frame(run_page, bg=PANEL_BG)
        obs_row.pack(fill="x", pady=(0, 8))
        self.obs_btn = self._make_button("⬤  Place obstacle", self.toggle_obstacle_mode,
                                         BTN_DARK, TEXT_PRIMARY, BTN_DARK_HOVER,
                                         parent=obs_row)
        self.obs_btn.pack(side=tk.LEFT, fill="x", expand=True, padx=(0, 4))
        self._make_button("Clear all", self.clear_obstacles,
                          BTN_DARK, TEXT_PRIMARY, BTN_DARK_HOVER,
                          parent=obs_row).pack(side=tk.LEFT, fill="x", expand=True)

        # ── Map & path I/O ─────────────────────────────────────────────── #
        self._section_label("Map / Path", parent=run_page, pady=(8, 6))
        io_frame = self._card(run_page, pack_pady=(0, 8))
        tk.Label(io_frame, textvariable=self.map_name_var,
                 fg=TEXT_MUTED, bg=PANEL_ALT, wraplength=265, justify="left",
                 font=("Helvetica", 9, "bold")).pack(anchor="w", pady=(0, 8))
        btn_grid = tk.Frame(io_frame, bg=PANEL_ALT)
        btn_grid.pack(fill="x")
        for col, (label, cmd) in enumerate((
            ("Load map",    self.load_map),
            ("Clear map",   self.clear_map),
            ("Save path",   self.save_path),
            ("Load path",   self.load_path),
        )):
            self._make_button(label, cmd, BTN_DARK, TEXT_PRIMARY, BTN_DARK_HOVER,
                              parent=btn_grid).grid(row=col // 2, column=col % 2,
                                                    sticky="ew", padx=(0, 6 if col % 2 == 0 else 0),
                                                    pady=(0, 6))
        btn_grid.columnconfigure(0, weight=1)
        btn_grid.columnconfigure(1, weight=1)

        # ── Status ─────────────────────────────────────────────────────── #
        self._section_label("Status", parent=run_page, pady=(8, 6))
        status_card = self._card(run_page)
        tk.Label(status_card, textvariable=self.status_var,
                 fg=TEXT_MUTED, bg=PANEL_ALT, wraplength=265, justify="left",
                 font=("Helvetica", 10, "bold")).pack(anchor="w")

        # ── Telemetry ──────────────────────────────────────────────────── #
        self._section_label("Live Metrics", parent=telemetry_page)
        metrics = tk.Frame(telemetry_page, bg=PANEL_BG)
        metrics.pack(fill="x")
        self._metric_card(metrics, "ROBOTS",     self.robot_count_var,   0, 0, ACCENT)
        self._metric_card(metrics, "MODE",       self.mode_var,          0, 1, ACCENT_2)
        self._metric_card(metrics, "WAYPOINTS",  self.waypoint_var,      1, 0, "#f5c85b")
        self._metric_card(metrics, "SPEED",      self.speed_label_var,   1, 1, "#9cd7ff")
        self._metric_card(metrics, "COLLISIONS", self.collision_count_var, 2, 0, DANGER)
        self._metric_card(metrics, "ELAPSED",    self.elapsed_var,       2, 1, "#b39ddb")
        self._metric_card(metrics, "THRUPUT",    self.throughput_var,    3, 0, WARN)
        self._metric_card(metrics, "DIST (avg)", self.dist_var,          3, 1, "#80cbc4")

        # selected robot info
        self._section_label("Selected Robot", parent=telemetry_page, pady=(10, 6))
        sel_card = self._card(telemetry_page, bg=CARD_BG)
        tk.Label(sel_card, textvariable=self.selected_info_var,
                 fg=TEXT_MUTED, bg=CARD_BG, wraplength=255, justify="left",
                 font=("Helvetica", 9, "bold")).pack(anchor="w")

    # ──────────────────────────────────────────── widget helpers ──────── #
    def _section_label(self, text: str, parent=None, pady=(0, 6)) -> None:
        parent = parent or self.control_frame
        tk.Label(parent, text=text.upper(),
                 fg=TEXT_DIM, bg=PANEL_BG,
                 font=("Helvetica", 8, "bold")).pack(anchor="w", pady=pady)

    def _card(self, parent, bg=PANEL_ALT, padx=12, pady=8, pack_pady=(0, 6)) -> tk.Frame:
        card = tk.Frame(parent, bg=bg, padx=padx, pady=pady,
                        highlightthickness=1, highlightbackground=LINE_COLOR)
        card.pack(fill="x", pady=pack_pady)
        return card

    def _make_button(self, text, command, bg, fg, hover_bg,
                     parent=None) -> tk.Button:
        parent = parent or self.control_frame
        b = tk.Button(parent, text=text, command=command,
                      bg=bg, fg=fg, activebackground=hover_bg,
                      activeforeground=fg, relief="flat",
                      font=("Helvetica", 10, "bold"),
                      padx=8, pady=6, cursor="hand2")
        b.bind("<Enter>", lambda _: b.configure(bg=hover_bg))
        b.bind("<Leave>", lambda _: b.configure(bg=bg))
        return b

    def _metric_card(self, parent, label, variable, row, col, color) -> None:
        card = tk.Frame(parent, bg=CARD_BG, padx=8, pady=5,
                        highlightthickness=1, highlightbackground=LINE_COLOR)
        card.grid(row=row, column=col, sticky="ew",
                  padx=(0 if col == 0 else 6, 0), pady=(0, 5))
        parent.columnconfigure(col, weight=1, uniform="metric")
        tk.Label(card, text=label, fg=TEXT_DIM, bg=CARD_BG,
                 font=("Helvetica", 6, "bold")).pack(anchor="w")
        tk.Label(card, textvariable=variable, fg=color, bg=CARD_BG,
                 font=("Helvetica", 12, "bold")).pack(anchor="w", pady=(1, 0))

    def _update_speed_label(self) -> None:
        self.speed_label_var.set(f"{self.speed_var.get():.1f}")

    def _sync_metrics(self) -> None:
        self.robot_count_var.set(str(len(self.robots)))
        self.waypoint_var.set(str(len(self.path_points)))
        self.collision_count_var.set(str(self.collision_events))
        self.throughput_var.set(str(self.throughput))
        if self.robots:
            avg = sum(r.distance_travelled for r in self.robots) / len(self.robots)
            self.dist_var.set(f"{avg:.0f}px")

    def _tick_elapsed(self) -> None:
        if self.moving and not self.paused and self._move_start_time:
            self._elapsed_secs = time.time() - self._move_start_time
            self.elapsed_var.set(f"{self._elapsed_secs:.1f}s")
        self.after(200, self._tick_elapsed)

    # ──────────────────────────────────────── behavior / formation ────── #
    def _on_behavior_change(self) -> None:
        beh = self.behavior_var.get()
        hints = {
            "Teleoperation":   "Click to target · Drag to draw route",
            "Flocking":        "Robots flock autonomously — click to set goal",
            "Leader-Follower": "Click a robot to make it leader, then click a target",
            "Coverage":        "Robots spread to cover the field automatically",
        }
        self.header_hint.configure(text=hints.get(beh, ""))
        if beh == "Coverage" and self.robots:
            self._start_coverage()
        elif beh == "Flocking" and self.robots:
            self._start_flocking()

    # ── formation generators ──────────────────────────────────────────── #
    def _positions_for_formation(self, n: int) -> List[Tuple[float, float]]:
        shape = self.formation_var.get()
        cx, cy = CANVAS_W / 2, CANVAS_H / 2
        positions = []

        if shape == "Circle":
            r = min(CANVAS_W, CANVAS_H) * 0.35
            for i in range(n):
                angle = 2 * math.pi * i / n
                positions.append((cx + r * math.cos(angle),
                                  cy + r * math.sin(angle)))

        elif shape == "V-Wedge":
            spacing = max(ROBOT_RADIUS * 2.5, 18)
            half = n // 2
            positions.append((cx, cy))   # leader tip
            for i in range(1, half + 1):
                positions.append((cx - i * spacing, cy + i * spacing * 0.7))
            for i in range(1, n - half):
                positions.append((cx + i * spacing, cy + i * spacing * 0.7))
            positions = positions[:n]

        elif shape == "Scatter":
            margin = ROBOT_RADIUS * 3
            while len(positions) < n:
                x = random.uniform(GRID_PAD_X + margin, CANVAS_W - GRID_PAD_X - margin)
                y = random.uniform(GRID_PAD_Y + margin, CANVAS_H - GRID_PAD_Y - margin)
                # avoid overlap with existing
                ok = all(math.hypot(x - px, y - py) > ROBOT_RADIUS * 2.5
                         for px, py in positions)
                if ok:
                    positions.append((x, y))

        else:  # Grid
            rows = int(math.sqrt(n))
            while n % rows != 0:
                rows -= 1
            cols = n // rows
            cell_w = (CANVAS_W - 2 * GRID_PAD_X) / cols
            cell_h = (CANVAS_H - 2 * GRID_PAD_Y) / rows
            for r_idx in range(rows):
                for c_idx in range(cols):
                    if len(positions) >= n:
                        break
                    positions.append((GRID_PAD_X + c_idx * cell_w + cell_w / 2,
                                      GRID_PAD_Y + r_idx * cell_h + cell_h / 2))
        return positions

    # ──────────────────────────────────────────────── generate ────────── #
    def generate(self) -> None:
        try:
            n = int(self.entry_num.get())
            if n <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Bad input", "Please enter a positive integer.")
            return

        self.canvas.delete("robot")
        self.robots.clear()
        self._robot_speeds.clear()
        self.selected_robot = None
        self.selected_info_var.set("—")
        self.moving = False
        self.paused = False
        self.collision_events = 0
        self.throughput = 0
        self._elapsed_secs = 0.0
        self._move_start_time = None
        self.elapsed_var.set("0.0s")
        self.canvas.delete("target")
        self.canvas.delete("path")
        self.target_ids.clear()
        self.path_points.clear()
        self.following_path = False

        positions = self._positions_for_formation(n)
        for idx, (x, y) in enumerate(positions):
            color = SWARM_COLORS[idx % len(SWARM_COLORS)]
            is_leader = (idx == 0 and self.behavior_var.get() == "Leader-Follower")
            oid = self.canvas.create_oval(
                x - ROBOT_RADIUS, y - ROBOT_RADIUS,
                x + ROBOT_RADIUS, y + ROBOT_RADIUS,
                fill=color, outline="#ffffff", width=2, tags="robot")
            robot = Robot(id=oid, x=x, y=y, color=color, is_leader=is_leader)
            self.robots.append(robot)
            if is_leader:
                self.canvas.itemconfig(oid, outline=SELECTED_COLOR, width=3)

        self._layer_canvas_items()
        self.mode_var.set("Ready")
        self._sync_metrics()
        self.status_var.set(
            f"{n} robots generated as {self.formation_var.get()}. "
            f"Behavior: {self.behavior_var.get()}.")
        self.canvas.itemconfig("callout", text="Click or drag to send the swarm")

        beh = self.behavior_var.get()
        if beh == "Coverage":
            self._start_coverage()
        elif beh == "Flocking":
            self._start_flocking()

    # ──────────────────────────────────── movement / path control ────── #
    def send_to_center(self) -> None:
        self.start_move_to_target((CANVAS_W / 2, CANVAS_H / 2))

    def start_move_to_target(self, target: Tuple[float, float]) -> None:
        if self.moving:
            return
        if not self.robots:
            self.status_var.set("Generate a swarm first.")
            return
        self.canvas.delete("path")
        self.path_points = [target]
        self.following_path = False
        self.paused = False
        for r in self.robots:
            r.target = target
            r.path_idx = 0
        self.moving = True
        self._move_start_time = time.time()
        self.mode_var.set("Target")
        self._sync_metrics()
        self.draw_target_marker(target)
        self.status_var.set(f"Moving to ({int(target[0])}, {int(target[1])})")
        self.canvas.itemconfig("callout", text="Target locked. Click to redirect.")
        self.animate()

    def _start_coverage(self) -> None:
        """Spread robots across the canvas evenly."""
        if not self.robots:
            return
        n = len(self.robots)
        positions = self._positions_for_formation(n)
        # shuffle target positions so they spread rather than cross-map
        random.shuffle(positions)
        for r, pos in zip(self.robots, positions):
            r.target = pos
            r.path_idx = 0
        self.following_path = False
        self.moving = True
        self.paused = False
        self._move_start_time = time.time()
        self.mode_var.set("Coverage")
        self._sync_metrics()
        self.status_var.set("Coverage sweep: robots spreading across field.")
        self.animate()

    def _start_flocking(self) -> None:
        """Begin autonomous flocking — robots will flock toward a shared goal."""
        if not self.robots:
            return
        self.following_path = False
        self.moving = True
        self.paused = False
        self._move_start_time = time.time()
        self.mode_var.set("Flocking")
        self.status_var.set("Flocking active. Click canvas to set flock goal.")
        # assign centre as default goal
        for r in self.robots:
            r.target = (CANVAS_W / 2, CANVAS_H / 2)
        self.animate()

    # ──────────────────────────────────────────────── canvas events ───── #
    def on_press(self, event: tk.Event) -> None:
        if self.placing_obstacle:
            return  # handled by right-click

        beh = self.behavior_var.get()

        # robot selection click
        for r in self.robots:
            if math.hypot(event.x - r.x, event.y - r.y) <= ROBOT_RADIUS + 3:
                self._select_robot(r)
                if beh == "Leader-Follower":
                    self._set_leader(r)
                return

        if beh in ("Flocking", "Coverage"):
            # just update goal
            for r in self.robots:
                r.target = (event.x, event.y)
            if not self.moving:
                self.moving = True
                self._move_start_time = time.time()
                self.animate()
            return

        if self.moving and beh == "Teleoperation":
            return
        if not self.robots:
            self.status_var.set("Generate a swarm first.")
            return

        self.drawing_path = True
        self.path_points = [(event.x, event.y)]
        self.canvas.delete("path")
        self.canvas.delete("target")
        self.target_ids.clear()
        self.following_path = False
        self.canvas.itemconfig("callout", text="Drag to sketch a path; release to launch.")
        self.mode_var.set("Drawing")
        self.waypoint_var.set("1")
        self.canvas.create_oval(event.x - 3, event.y - 3,
                                event.x + 3, event.y + 3,
                                fill=ACCENT, outline="", tags="path")

    def on_drag(self, event: tk.Event) -> None:
        if not self.drawing_path:
            return
        last_x, last_y = self.path_points[-1]
        dx, dy = event.x - last_x, event.y - last_y
        if dx * dx + dy * dy < 16:
            return
        self.path_points.append((event.x, event.y))
        self.waypoint_var.set(str(len(self.path_points)))
        self.canvas.create_line(last_x, last_y, event.x, event.y,
                                fill=ACCENT_2, width=3,
                                capstyle="round", smooth=True, tags="path")

    def on_release(self, event: tk.Event) -> None:
        if not self.drawing_path:
            return
        self.drawing_path = False
        if self.path_points and (event.x, event.y) != self.path_points[-1]:
            self.path_points.append((event.x, event.y))

        if len(self.path_points) < 2:
            self.start_move_to_target(self.path_points[0])
            return

        self.following_path = True
        self.paused = False
        self.canvas.itemconfig("callout", text="Path set. Drag again to redraw.")
        for r in self.robots:
            r.path_idx = 0
            r.target = self.path_points[0]
        self.moving = True
        self._move_start_time = time.time()
        self.mode_var.set("Path")
        self._sync_metrics()
        self._layer_canvas_items()
        self.status_var.set(
            f"Following path ({len(self.path_points)} waypoints)"
            + (" — PATROL ON" if self.patrol_var.get() else "") + ".")
        self.animate()

    def on_right_click(self, event: tk.Event) -> None:
        """Place or remove an obstacle at the clicked position."""
        # check if clicking an existing obstacle to remove it
        for obs in list(self.obstacles):
            if math.hypot(event.x - obs.x, event.y - obs.y) <= obs.radius + 4:
                self.canvas.delete(obs.id)
                self.obstacles.remove(obs)
                self.status_var.set("Obstacle removed.")
                return

        # place new obstacle
        oid = self.canvas.create_oval(
            event.x - OBSTACLE_RADIUS, event.y - OBSTACLE_RADIUS,
            event.x + OBSTACLE_RADIUS, event.y + OBSTACLE_RADIUS,
            fill=OBSTACLE_COLOR, outline="#7b241c", width=2, tags="obstacle")
        self.obstacles.append(Obstacle(id=oid, x=event.x, y=event.y))
        self._layer_canvas_items()
        self.status_var.set(f"Obstacle placed at ({event.x}, {event.y}). Right-click to remove.")

    # ──────────────────────────────────────────── robot selection ─────── #
    def _select_robot(self, robot: Robot) -> None:
        # de-highlight previous
        if self.selected_robot and self.selected_robot is not robot:
            prev = self.selected_robot
            self.canvas.itemconfig(prev.id,
                                   outline="#ffffff" if not prev.is_leader else SELECTED_COLOR,
                                   width=2 if not prev.is_leader else 3)
        self.selected_robot = robot
        self.canvas.itemconfig(robot.id, outline=SELECTED_COLOR, width=3)
        self._update_selected_info()

    def _update_selected_info(self) -> None:
        r = self.selected_robot
        if not r:
            self.selected_info_var.set("—")
            return
        idx = self.robots.index(r) if r in self.robots else -1
        role = "Leader" if r.is_leader else f"#{idx + 1}"
        tx = f"({int(r.target[0])}, {int(r.target[1])})" if r.target else "none"
        spd = self._robot_speeds.get(id(r), 0.0)
        self.selected_info_var.set(
            f"Robot {role}  pos ({int(r.x)}, {int(r.y)})\n"
            f"Target {tx}  dist {r.distance_travelled:.0f}px\n"
            f"Speed {spd:.1f}px/f  path_idx {r.path_idx}")

    def _set_leader(self, robot: Robot) -> None:
        for r in self.robots:
            r.is_leader = False
            self.canvas.itemconfig(r.id, outline="#ffffff", width=2)
        robot.is_leader = True
        self.canvas.itemconfig(robot.id, outline=SELECTED_COLOR, width=3)
        self.status_var.set(
            f"Robot #{self.robots.index(robot) + 1} is now leader. "
            "Click the canvas to set its destination.")

    # ─────────────────────────────────── playback / obstacle controls ─── #
    def toggle_pause(self) -> None:
        if not self.robots:
            return
        self.paused = not self.paused
        if self.paused:
            self.pause_btn.configure(text="▶  Resume")
            self.status_var.set("Paused.")
            self.mode_var.set("Paused")
        else:
            self.pause_btn.configure(text="⏸  Pause")
            self.status_var.set("Resumed.")
            if self.moving:
                self.animate()

    def step_once(self) -> None:
        """Advance exactly one animation frame."""
        if not self.robots:
            return
        if not self.paused:
            self.toggle_pause()
        self.step_pending = True
        self._do_animate_frame()

    def toggle_obstacle_mode(self) -> None:
        self.placing_obstacle = not self.placing_obstacle
        if self.placing_obstacle:
            self.obs_btn.configure(text="✕  Cancel obstacle", bg="#fde8e6")
            self.status_var.set("Right-click canvas to place obstacles. Right-click again to remove.")
        else:
            self.obs_btn.configure(text="⬤  Place obstacle", bg=BTN_DARK)
            self.status_var.set("Obstacle mode off.")

    def clear_obstacles(self) -> None:
        for obs in self.obstacles:
            self.canvas.delete(obs.id)
        self.obstacles.clear()
        self.status_var.set("All obstacles cleared.")

    # ────────────────────────────────────────── animation / physics ───── #
    def animate(self) -> None:
        if self.paused and not self.step_pending:
            return
        self.step_pending = False
        still_moving = self._do_animate_frame()
        if still_moving and not self.paused:
            self.after(int(1000 / FPS), self.animate)

    def _do_animate_frame(self) -> bool:
        beh = self.behavior_var.get()
        speed = max(0.5, float(self.speed_var.get()))
        arrival_r = COLLISION_DISTANCE * 0.55 if self.avoid_collisions_var.get() else 0.5
        still_moving = False

        for r in self.robots:
            if r.target is None:
                continue

            # ── leader-follower: followers target leader's position ── #
            if beh == "Leader-Follower" and not r.is_leader:
                leader = next((x for x in self.robots if x.is_leader), None)
                if leader:
                    # offset behind leader based on index
                    idx = self.robots.index(r)
                    angle = math.atan2(leader.vy or 0.01, leader.vx or 0.01)
                    behind = idx * (ROBOT_RADIUS * 2.2)
                    r.target = (leader.x - behind * math.cos(angle),
                                leader.y - behind * math.sin(angle))

            dx = r.target[0] - r.x
            dy = r.target[1] - r.y
            dist_sq = dx * dx + dy * dy

            if dist_sq <= arrival_r * arrival_r:
                self._advance_robot_target(r)
                r.vx = r.vy = 0.0
                continue

            dist = math.sqrt(dist_sq)
            step = speed / dist

            move_x = dx * min(step, 1.0)
            move_y = dy * min(step, 1.0)

            # ── boids: add alignment + cohesion if flocking ── #
            if beh == "Flocking":
                ax, ay = self._boids_adjustment(r)
                move_x += ax
                move_y += ay

            avoid_x, avoid_y = self._avoidance_adjustment(r)
            obs_x, obs_y     = self._obstacle_avoidance(r)

            new_x = r.x + move_x + avoid_x + obs_x
            new_y = r.y + move_y + avoid_y + obs_y
            new_x = max(ROBOT_RADIUS, min(CANVAS_W - ROBOT_RADIUS, new_x))
            new_y = max(ROBOT_RADIUS, min(CANVAS_H - ROBOT_RADIUS, new_y))

            actual_dx = new_x - r.x
            actual_dy = new_y - r.y
            frame_dist = math.hypot(actual_dx, actual_dy)
            r.distance_travelled += frame_dist
            r.vx, r.vy = actual_dx, actual_dy
            self._robot_speeds[id(r)] = frame_dist

            self.canvas.move(r.id, actual_dx, actual_dy)
            r.x, r.y = new_x, new_y

            if self.heatmap_var.get():
                self._apply_heatmap_color(r, frame_dist, speed)

            if r.target is not None:
                still_moving = True

        # collision event detection
        self._detect_collision_events()

        # update selected robot info
        if self.selected_robot:
            self._update_selected_info()

        self._sync_metrics()

        if not still_moving:
            self.moving = False
            self.mode_var.set("Ready")
            self.status_var.set("Robots aligned. Click a new target to move again.")
            if self.following_path and self.patrol_var.get():
                # loop path
                for r in self.robots:
                    r.path_idx = 0
                    r.target = self.path_points[0]
                self.moving = True
                self.status_var.set("Patrol: looping path.")
                self.after(int(1000 / FPS), self.animate)
                return True
            if self.following_path:
                self.canvas.itemconfig("callout", text="Path complete. Draw another path.")
            self.following_path = False
            self.throughput += len(self.robots)
            self.throughput_var.set(str(self.throughput))

        return still_moving

    def _advance_robot_target(self, robot: Robot) -> None:
        if self.following_path:
            robot.path_idx += 1
            if robot.path_idx < len(self.path_points):
                robot.target = self.path_points[robot.path_idx]
            else:
                robot.target = None
        else:
            robot.target = None

    def _avoidance_adjustment(self, robot: Robot) -> Tuple[float, float]:
        if not self.avoid_collisions_var.get() or len(self.robots) < 2:
            return 0.0, 0.0
        strength = float(self.avoidance_var.get())
        push_x = push_y = 0.0
        for other in self.robots:
            if other is robot:
                continue
            dx = robot.x - other.x
            dy = robot.y - other.y
            dist_sq = dx * dx + dy * dy
            if dist_sq <= 0.001:
                dx, dy, dist_sq = 1.0, 0.0, 1.0
            if dist_sq < COLLISION_DISTANCE * COLLISION_DISTANCE:
                dist = math.sqrt(dist_sq)
                s = (COLLISION_DISTANCE - dist) / COLLISION_DISTANCE
                push_x += (dx / dist) * s
                push_y += (dy / dist) * s
        return push_x * strength, push_y * strength

    def _obstacle_avoidance(self, robot: Robot) -> Tuple[float, float]:
        push_x = push_y = 0.0
        strength = float(self.avoidance_var.get()) * 1.5
        avoid_dist = OBSTACLE_RADIUS + ROBOT_RADIUS * 3
        for obs in self.obstacles:
            dx = robot.x - obs.x
            dy = robot.y - obs.y
            dist_sq = dx * dx + dy * dy
            if dist_sq <= 0.001:
                dx, dy, dist_sq = 1.0, 0.0, 1.0
            if dist_sq < avoid_dist * avoid_dist:
                dist = math.sqrt(dist_sq)
                s = (avoid_dist - dist) / avoid_dist
                push_x += (dx / dist) * s * strength
                push_y += (dy / dist) * s * strength
        return push_x, push_y

    def _boids_adjustment(self, robot: Robot) -> Tuple[float, float]:
        """Alignment + cohesion components (separation already handled by avoidance)."""
        neighbors = []
        neighbor_r = COLLISION_DISTANCE * 3
        for other in self.robots:
            if other is robot:
                continue
            if math.hypot(robot.x - other.x, robot.y - other.y) < neighbor_r:
                neighbors.append(other)
        if not neighbors:
            return 0.0, 0.0

        # alignment: match average velocity of neighbors
        avg_vx = sum(n.vx for n in neighbors) / len(neighbors)
        avg_vy = sum(n.vy for n in neighbors) / len(neighbors)

        # cohesion: drift toward center of neighbors
        cx = sum(n.x for n in neighbors) / len(neighbors)
        cy = sum(n.y for n in neighbors) / len(neighbors)
        coh_x = (cx - robot.x) * 0.002
        coh_y = (cy - robot.y) * 0.002

        return avg_vx * 0.08 + coh_x, avg_vy * 0.08 + coh_y

    def _detect_collision_events(self) -> None:
        min_sep = ROBOT_RADIUS * 2.1
        for i, a in enumerate(self.robots):
            for b in self.robots[i + 1:]:
                if math.hypot(a.x - b.x, a.y - b.y) < min_sep:
                    self.collision_events += 1

    def _apply_heatmap_color(self, robot: Robot, frame_dist: float, max_speed: float) -> None:
        t = min(1.0, frame_dist / max(0.1, max_speed))
        r = int(20 + 210 * t)
        g = int(80 * (1 - t))
        b = int(220 * (1 - t))
        color = f"#{r:02x}{g:02x}{b:02x}"
        self.canvas.itemconfig(robot.id, fill=color)

    # ──────────────────────────────────────────────── path I/O ────────── #
    def save_path(self) -> None:
        if not self.path_points:
            messagebox.showinfo("Nothing to save", "Draw a path first.")
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".json",
            filetypes=[("JSON path file", "*.json"), ("All files", "*.*")],
            title="Save path")
        if not path:
            return
        with open(path, "w") as f:
            json.dump(self.path_points, f, indent=2)
        self.status_var.set(f"Path saved to {Path(path).name}.")

    def load_path(self) -> None:
        path = filedialog.askopenfilename(
            filetypes=[("JSON path file", "*.json"), ("All files", "*.*")],
            title="Load path")
        if not path:
            return
        try:
            with open(path) as f:
                pts = json.load(f)
            self.path_points = [tuple(p) for p in pts]
        except Exception as exc:
            messagebox.showerror("Load failed", str(exc))
            return
        self.canvas.delete("path")
        for i in range(1, len(self.path_points)):
            x0, y0 = self.path_points[i - 1]
            x1, y1 = self.path_points[i]
            self.canvas.create_line(x0, y0, x1, y1,
                                    fill=ACCENT_2, width=3,
                                    capstyle="round", smooth=True, tags="path")
        self.waypoint_var.set(str(len(self.path_points)))
        self.status_var.set(f"Path loaded: {len(self.path_points)} waypoints.")

    # ────────────────────────────────────────────── map loading ────────── #
    def load_map(self) -> None:
        path = filedialog.askopenfilename(
            title="Choose a map image",
            filetypes=[("Image files", "*.png *.gif *.jpg *.jpeg *.bmp"),
                       ("All files", "*.*")])
        if not path:
            return
        try:
            self.map_photo = self._load_map_photo(path)
        except Exception as exc:
            messagebox.showerror("Map loading failed", str(exc))
            return
        self.canvas.delete("map")
        self.map_image_id = self.canvas.create_image(
            CANVAS_W / 2, CANVAS_H / 2,
            image=self.map_photo, anchor="center", tags="map")
        self._layer_canvas_items()
        self.map_name_var.set(Path(path).name)
        self.status_var.set("Map loaded.")

    def _load_map_photo(self, path: str) -> tk.PhotoImage:
        try:
            from PIL import Image, ImageTk
            img = Image.open(path)
            img.thumbnail((CANVAS_W, CANVAS_H))
            return ImageTk.PhotoImage(img)
        except ImportError:
            photo = tk.PhotoImage(file=path)
            scale = max(photo.width() / CANVAS_W, photo.height() / CANVAS_H, 1)
            sub = max(1, math.ceil(scale))
            return photo.subsample(sub, sub) if sub > 1 else photo

    def clear_map(self) -> None:
        self.canvas.delete("map")
        self.map_photo = None
        self.map_image_id = None
        self.map_name_var.set("No map loaded")
        self._layer_canvas_items()
        self.status_var.set("Map cleared.")

    # ──────────────────────────────────── canvas drawing helpers ─────── #
    def draw_canvas_background(self) -> None:
        self.canvas.delete("bg")
        for y in range(0, CANVAS_H, 4):
            t = y / max(1, CANVAS_H - 1)
            rv = int(230 + 8 * t)
            gv = int(237 + 6 * t)
            bv = int(245 + 4 * t)
            self.canvas.create_rectangle(0, y, CANVAS_W, y + 4,
                                         fill=f"#{rv:02x}{gv:02x}{bv:02x}",
                                         outline="", tags=("bg", "wash"))
        self.canvas.create_rectangle(10, 10, CANVAS_W - 10, CANVAS_H - 10,
                                     outline=LINE_COLOR, width=2,
                                     tags=("bg", "frame"))
        spacing = 60
        for x in range(GRID_PAD_X, CANVAS_W - GRID_PAD_X + 1, spacing):
            self.canvas.create_line(x, GRID_PAD_Y, x, CANVAS_H - GRID_PAD_Y,
                                    fill=LINE_COLOR, width=1, tags=("bg", "grid"))
        for y in range(GRID_PAD_Y, CANVAS_H - GRID_PAD_Y + 1, spacing):
            self.canvas.create_line(GRID_PAD_X, y, CANVAS_W - GRID_PAD_X, y,
                                    fill=LINE_COLOR, width=1, tags=("bg", "grid"))
        self.canvas.create_rectangle(GRID_PAD_X, GRID_PAD_Y,
                                     CANVAS_W - GRID_PAD_X, CANVAS_H - GRID_PAD_Y,
                                     outline="#c5d2df", width=1, tags=("bg", "frame"))
        self.canvas.create_text(GRID_PAD_X + 12, GRID_PAD_Y + 14,
                                text="SWARM FIELD", fill=TEXT_DIM, anchor="w",
                                font=("Helvetica", 9, "bold"), tags=("bg", "badge"))
        self.canvas.create_text(CANVAS_W - GRID_PAD_X - 12, CANVAS_H - GRID_PAD_Y - 14,
                                text=f"{CANVAS_W - GRID_PAD_X * 2} × {CANVAS_H - GRID_PAD_Y * 2}",
                                fill=TEXT_DIM, anchor="e",
                                font=("Helvetica", 9, "bold"), tags=("bg", "badge"))
        self._layer_canvas_items()

    def draw_target_marker(self, target: Tuple[float, float]) -> None:
        self.canvas.delete("target")
        self.target_ids.clear()
        x, y = target
        ring = self.canvas.create_oval(x - 14, y - 14, x + 14, y + 14,
                                       outline=ACCENT, width=2, tags="target")
        ch = self.canvas.create_line(x - 14, y, x + 14, y,
                                     fill=ACCENT, width=2, tags="target")
        cv = self.canvas.create_line(x, y - 14, x, y + 14,
                                     fill=ACCENT, width=2, tags="target")
        halo = self.canvas.create_oval(x - 24, y - 24, x + 24, y + 24,
                                       outline=ACCENT_2, width=1,
                                       dash=(4, 3), tags="target")
        self.target_ids.extend([ring, ch, cv, halo])
        self._layer_canvas_items()
        self.animate_target_pulse()

    def animate_target_pulse(self) -> None:
        if not self.target_ids:
            return
        ring, _, _, halo = self.target_ids
        self._dash_offset = (self._dash_offset + 1) % 20
        self.canvas.itemconfig(ring, dashoffset=self._dash_offset)
        self.canvas.itemconfig(halo, dashoffset=(self._dash_offset * 2) % 30)
        self.after(40, self.animate_target_pulse)

    def _layer_canvas_items(self) -> None:
        self.canvas.tag_lower("wash")
        if self.map_image_id is not None:
            self.canvas.tag_raise("map", "wash")
        for tag in ("grid", "frame", "badge", "obstacle", "path",
                    "target", "robot", "callout"):
            self.canvas.tag_raise(tag)


# ─────────────────────────────────────────────────────────────── entry ─── #
def main() -> None:
    app = SwarmApp()
    app.mainloop()


if __name__ == "__main__":
    main()
