#!/usr/bin/env python3
"""
Swarm Studio

A compact tkinter sandbox with a styled control panel:

* Choose a swarm size and hit "Generate swarm".
* Adjust animation speed with the slider.
* Click anywhere on the stage (or use "Send to center") to move the whole swarm.
* Click-drag on the stage to draw a path; the entire swarm will follow it.
* Robots glide along a gridded stage with a lit target marker.
"""

import math
import tkinter as tk
from dataclasses import dataclass
from typing import List, Tuple

# --------------------------------------------------------------------------- #
# Configuration constants ----------------------------------------------------- #
ROBOT_RADIUS = 8          # pixels
GRID_PAD_X   = 40         # horizontal padding from the canvas edges
GRID_PAD_Y   = 40         # vertical padding from the canvas edges
CANVAS_W     = 800        # canvas width in px
CANVAS_H     = 600        # canvas height in px
MOVE_STEP    = 3          # how many pixels a robot moves each frame
FPS          = 60         # frames per second

# Visual theme
BG            = "#0c1118"
PANEL_BG      = "#111a27"
CANVAS_BG     = "#0f1824"
LINE_COLOR    = "#1f2f3f"
ACCENT        = "#7ee0be"
ACCENT_2      = "#6ab8ff"
TEXT_PRIMARY  = "#e9eef5"
TEXT_MUTED    = "#9badc2"
INPUT_BG      = "#0e1824"
SWARM_COLORS  = ("#6ce0c1", "#6fb7ff", "#8bd6ff", "#f2c14e")

# --------------------------------------------------------------------------- #
@dataclass
class Robot:
    """Represents one robot on the canvas."""
    id: int            # canvas object id (a circle)
    x: float           # current x position
    y: float           # current y position
    target: Tuple[float, float] | None = None   # where it is heading
    path_idx: int = 0  # current waypoint index in a drawn path

# --------------------------------------------------------------------------- #
class SwarmApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Swarm Studio")
        self.configure(bg=BG)
        self.resizable(False, False)

        # Control variables / state
        self.speed_var = tk.DoubleVar(value=MOVE_STEP)
        self.num_var = tk.StringVar(value="20")
        self.status_var = tk.StringVar(value="Set a swarm size and click Generate.")
        self.target_ids: List[int] = []
        self.path_points: List[Tuple[float, float]] = []
        self.drawing_path = False
        self.following_path = False

        # --- Layout shell --------------------------------------------------- #
        container = tk.Frame(self, bg=BG)
        container.pack(fill="both", expand=True, padx=14, pady=14)
        container.columnconfigure(1, weight=1)

        self.control_frame = tk.Frame(container, bg=PANEL_BG, padx=14, pady=14)
        self.control_frame.grid(row=0, column=0, sticky="ns")
        self._build_controls()

        stage_frame = tk.Frame(container, bg=BG, padx=10, pady=10)
        stage_frame.grid(row=0, column=1, sticky="nsew")

        header = tk.Frame(stage_frame, bg=BG)
        header.pack(fill="x", pady=(0, 8))
        tk.Label(header,
                 text="Simulation stage",
                 fg=TEXT_PRIMARY,
                 bg=BG,
                 font=("Helvetica", 16, "bold")).pack(side=tk.LEFT)
        tk.Label(header,
                 text="Click or drag on the canvas to guide the swarm.",
                 fg=TEXT_MUTED,
                 bg=BG,
                 font=("Helvetica", 11)).pack(side=tk.RIGHT)

        # Canvas where the robots live
        self.canvas = tk.Canvas(stage_frame,
                                width=CANVAS_W,
                                height=CANVAS_H,
                                bg=CANVAS_BG,
                                highlightthickness=0)
        self.canvas.pack()
        self.draw_canvas_background()
        self.canvas.bind("<Button-1>", self.on_press)
        self.canvas.bind("<B1-Motion>", self.on_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_release)
        self.canvas.create_text(
            CANVAS_W / 2, 26,
            text="Click or drag to guide the swarm",
            fill=TEXT_MUTED,
            font=("Helvetica", 13, "bold"),
            tags="callout")

        # --- Swarm state ----------------------------------------------------- #
        self.robots: List[Robot] = []
        self.moving = False   # are we in the animation phase?

    # ----------------------------------------------------------------------- #
    def _build_controls(self) -> None:
        tk.Label(self.control_frame,
                 text="Swarm Studio",
                 fg=TEXT_PRIMARY,
                 bg=PANEL_BG,
                 font=("Helvetica", 18, "bold")).pack(anchor="w")
        tk.Label(self.control_frame,
                 text="Design the swarm, set its pace, then send it to a target point.",
                 fg=TEXT_MUTED,
                 bg=PANEL_BG,
                 wraplength=250,
                 justify="left").pack(anchor="w", pady=(4, 12))

        row_num = tk.Frame(self.control_frame, bg=PANEL_BG)
        row_num.pack(fill="x")
        tk.Label(row_num,
                 text="Robots",
                 fg=TEXT_PRIMARY,
                 bg=PANEL_BG,
                 font=("Helvetica", 12, "bold")).pack(side=tk.LEFT)
        self.entry_num = tk.Entry(row_num,
                                  textvariable=self.num_var,
                                  width=8,
                                  bg=INPUT_BG,
                                  fg=TEXT_PRIMARY,
                                  insertbackground=ACCENT,
                                  relief="flat",
                                  highlightthickness=1,
                                  highlightbackground=LINE_COLOR,
                                  highlightcolor=ACCENT)
        self.entry_num.pack(side=tk.RIGHT, padx=(8, 0))
        self.entry_num.bind("<Return>", lambda _evt: self.generate())

        tk.Button(self.control_frame,
                  text="Generate swarm",
                  command=self.generate,
                  bg=ACCENT,
                  fg="#0b1117",
                  activebackground=ACCENT_2,
                  activeforeground="#0b1117",
                  relief="flat",
                  font=("Helvetica", 11, "bold"),
                  padx=10,
                  pady=8).pack(fill="x", pady=(12, 6))

        tk.Button(self.control_frame,
                  text="Send to center",
                  command=self.send_to_center,
                  bg="#182433",
                  fg=TEXT_PRIMARY,
                  activebackground="#1f3042",
                  activeforeground=TEXT_PRIMARY,
                  relief="flat",
                  font=("Helvetica", 10, "bold"),
                  padx=10,
                  pady=7).pack(fill="x")

        speed_frame = tk.Frame(self.control_frame, bg=PANEL_BG)
        speed_frame.pack(fill="x", pady=(16, 8))
        tk.Label(speed_frame,
                 text="Animation speed",
                 fg=TEXT_PRIMARY,
                 bg=PANEL_BG,
                 font=("Helvetica", 12, "bold")).pack(anchor="w")
        tk.Scale(speed_frame,
                 variable=self.speed_var,
                 from_=1,
                 to=8,
                 resolution=0.5,
                 orient="horizontal",
                 length=240,
                 bg=PANEL_BG,
                 fg=TEXT_PRIMARY,
                 troughcolor="#1c2a3a",
                 highlightthickness=0,
                 sliderrelief="flat",
                 activebackground=ACCENT,
                 borderwidth=0).pack(anchor="w", pady=(6, 0))

        tk.Label(self.control_frame,
                 textvariable=self.status_var,
                 fg=TEXT_MUTED,
                 bg=PANEL_BG,
                 wraplength=260,
                 justify="left").pack(anchor="w", pady=(16, 0))

    # ----------------------------------------------------------------------- #
    def draw_canvas_background(self) -> None:
        """Stylized grid and border behind the robots."""
        self.canvas.delete("bg")
        self.canvas.create_rectangle(
            6, 6, CANVAS_W - 6, CANVAS_H - 6,
            outline=LINE_COLOR,
            width=2,
            tags=("bg", "frame"))
        spacing = 60
        for x in range(GRID_PAD_X, CANVAS_W - GRID_PAD_X + 1, spacing):
            self.canvas.create_line(x, GRID_PAD_Y, x, CANVAS_H - GRID_PAD_Y,
                                    fill=LINE_COLOR, width=1, tags=("bg", "grid"))
        for y in range(GRID_PAD_Y, CANVAS_H - GRID_PAD_Y + 1, spacing):
            self.canvas.create_line(GRID_PAD_X, y, CANVAS_W - GRID_PAD_X, y,
                                    fill=LINE_COLOR, width=1, tags=("bg", "grid"))
        self.canvas.create_rectangle(
            GRID_PAD_X, GRID_PAD_Y,
            CANVAS_W - GRID_PAD_X,
            CANVAS_H - GRID_PAD_Y,
            outline="#1a2535",
            width=1,
            tags=("bg", "frame"))
        self.canvas.tag_lower("bg")

    # ----------------------------------------------------------------------- #
    def generate(self) -> None:
        """Create a new swarm according to the number typed by the user."""
        try:
            n = int(self.entry_num.get())
            if n <= 0:
                raise ValueError
        except ValueError:
            tk.messagebox.showerror("Bad input", "Please enter a positive integer.")
            return

        # Clear previous robots, if any
        for r in self.robots:
            self.canvas.delete(r.id)
        self.robots.clear()
        self.moving = False
        self.canvas.delete("target")
        self.canvas.delete("path")
        self.target_ids.clear()
        self.path_points.clear()
        self.following_path = False

        # Compute grid size (rows × cols) that is as square as possible.
        rows = int(math.sqrt(n))
        while n % rows != 0:   # find the largest divisor ≤ sqrt(n)
            rows -= 1
        cols = n // rows

        # Cell dimensions inside the usable area of the canvas
        cell_w = (CANVAS_W - 2 * GRID_PAD_X) / cols
        cell_h = (CANVAS_H - 2 * GRID_PAD_Y) / rows

        # Place each robot in its grid cell centre.
        idx = 0
        for r_idx in range(rows):
            for c_idx in range(cols):
                if idx >= n:
                    break
                x = GRID_PAD_X + c_idx * cell_w + cell_w / 2
                y = GRID_PAD_Y + r_idx * cell_h + cell_h / 2
                color = SWARM_COLORS[idx % len(SWARM_COLORS)]
                circ_id = self.canvas.create_oval(
                    x - ROBOT_RADIUS, y - ROBOT_RADIUS,
                    x + ROBOT_RADIUS, y + ROBOT_RADIUS,
                    fill=color,
                    outline="#0b1118",
                    width=2,
                    tags="robot")
                self.robots.append(Robot(circ_id, x, y))
                idx += 1

        self.canvas.tag_raise("robot")
        self.status_var.set("Swarm ready. Click anywhere in the stage to launch.")
        self.canvas.itemconfig("callout", text="Click or drag to send the swarm")

    # ----------------------------------------------------------------------- #
    def on_press(self, event: tk.Event) -> None:
        """Begin drawing a path (click/drag) or single target (click)."""
        if self.moving:
            return
        if not self.robots:
            self.status_var.set("Generate a swarm first, then draw a path.")
            return
        self.drawing_path = True
        self.path_points = [(event.x, event.y)]
        self.canvas.delete("path")
        self.canvas.delete("target")
        self.target_ids.clear()
        self.following_path = False
        self.canvas.itemconfig("callout", text="Drag to sketch a path; release to launch.")
        # small dot to mark start
        self.canvas.create_oval(event.x - 3, event.y - 3,
                                event.x + 3, event.y + 3,
                                fill=ACCENT, outline="", tags="path")

    def on_drag(self, event: tk.Event) -> None:
        """While the mouse is held, add points to the path."""
        if not self.drawing_path:
            return
        last_x, last_y = self.path_points[-1]
        dx = event.x - last_x
        dy = event.y - last_y
        if dx * dx + dy * dy < 16:  # avoid dense points; threshold ~4px
            return
        self.path_points.append((event.x, event.y))
        self.canvas.create_line(last_x, last_y, event.x, event.y,
                                fill=ACCENT_2,
                                width=3,
                                capstyle="round",
                                smooth=True,
                                tags="path")

    def on_release(self, event: tk.Event) -> None:
        """End drawing and either follow the path or move to a single point."""
        if not self.drawing_path:
            return
        self.drawing_path = False
        # Catch the final point
        if self.path_points and (event.x, event.y) != self.path_points[-1]:
            self.path_points.append((event.x, event.y))

        if len(self.path_points) < 2:
            # Treat as a simple click target
            self.start_move_to_target(self.path_points[0])
            return

        self.following_path = True
        self.canvas.itemconfig("callout", text="Path set. Click-drag again to redraw.")
        for r in self.robots:
            r.path_idx = 0
            r.target = self.path_points[0]
        self.moving = True
        self.status_var.set(f"Following drawn path with {len(self.path_points)} waypoints.")
        self.animate()

    def send_to_center(self) -> None:
        """Quick action to send the swarm to the centre of the canvas."""
        self.start_move_to_target((CANVAS_W / 2, CANVAS_H / 2))

    def start_move_to_target(self, target: Tuple[float, float]) -> None:
        if self.moving:
            return
        if not self.robots:
            self.status_var.set("Generate a swarm first, then pick a target.")
            return
        self.canvas.delete("path")
        self.path_points = [target]
        self.following_path = False
        for r in self.robots:
            r.target = target
            r.path_idx = 0
        self.moving = True
        self.draw_target_marker(target)
        self.status_var.set(f"Moving toward ({int(target[0])}, {int(target[1])})")
        self.canvas.itemconfig("callout", text="Target locked. Click anywhere to redirect.")
        self.animate()

    # ----------------------------------------------------------------------- #
    def animate(self) -> None:
        """Move all robots a little bit towards their target."""
        still_moving = False

        speed = max(0.5, float(self.speed_var.get()))
        for r in self.robots:
            if r.target is None:
                continue

            dx = r.target[0] - r.x
            dy = r.target[1] - r.y
            dist_sq = dx * dx + dy * dy
            if dist_sq == 0:          # already at target
                if self.following_path:
                    r.path_idx += 1
                    if r.path_idx < len(self.path_points):
                        r.target = self.path_points[r.path_idx]
                    else:
                        r.target = None
                else:
                    r.target = None
                continue

            dist = math.sqrt(dist_sq)
            step = speed / dist   # normalize to MOVE_STEP pixels per frame

            # Clamp so we never overshoot the target
            new_x = r.x + dx * min(step, 1.0)
            new_y = r.y + dy * min(step, 1.0)

            # Update canvas and robot state
            self.canvas.move(r.id, new_x - r.x, new_y - r.y)
            r.x, r.y = new_x, new_y

            if r.target is not None:   # still hasn't reached target yet
                still_moving = True

        if still_moving:
            # Schedule next frame
            self.after(int(1000 / FPS), self.animate)
        else:
            self.moving = False
            self.status_var.set("Robots are aligned. Click a new target to move again.")
            if self.following_path:
                self.canvas.itemconfig("callout", text="Path complete. Draw another path.")
            self.following_path = False

    # ----------------------------------------------------------------------- #
    def draw_target_marker(self, target: Tuple[float, float]) -> None:
        """Stylized target marker with a subtle pulse."""
        self.canvas.delete("target")
        self.target_ids.clear()
        x, y = target

        ring = self.canvas.create_oval(
            x - 14, y - 14, x + 14, y + 14,
            outline=ACCENT,
            width=2,
            tags="target")
        cross_h = self.canvas.create_line(
            x - 14, y, x + 14, y,
            fill=ACCENT,
            width=2,
            tags="target")
        cross_v = self.canvas.create_line(
            x, y - 14, x, y + 14,
            fill=ACCENT,
            width=2,
            tags="target")
        halo = self.canvas.create_oval(
            x - 24, y - 24, x + 24, y + 24,
            outline=ACCENT_2,
            width=1,
            dash=(4, 3),
            tags="target")

        self.target_ids.extend([ring, cross_h, cross_v, halo])
        self.canvas.tag_raise("target")
        self.animate_target_pulse()

    def animate_target_pulse(self) -> None:
        """Keep the target halo gently animating."""
        if not self.target_ids:
            return
        ring, _, _, halo = self.target_ids
        dash_offset = (getattr(self, "_dash_offset", 0) + 1) % 20
        self._dash_offset = dash_offset
        self.canvas.itemconfig(ring, dashoffset=dash_offset)
        self.canvas.itemconfig(halo, dashoffset=(dash_offset * 2) % 30)
        self.after(40, self.animate_target_pulse)

    # ----------------------------------------------------------------------- #
def main() -> None:
    app = SwarmApp()
    app.mainloop()

# --------------------------------------------------------------------------- #
if __name__ == "__main__":
    main()
