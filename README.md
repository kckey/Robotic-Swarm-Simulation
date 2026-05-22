# Robotic Swarm Simulation

Tkinter-based robotic swarm simulator for experimenting with multi-robot coordination, formation control, path following, obstacle avoidance, and telemetry.

This repository now uses `src/SwarmSim.py` as the current final simulator version. The previous repository script is preserved in `legacy/`.

## Features

- Formation generation: grid, circle, V-wedge, and scatter
- Swarm behaviors: teleoperation, flocking, leader-follower, and coverage sweep
- Drawn path following with optional patrol/loop mode
- Pause, resume, and single-step controls
- Right-click obstacle placement and removal
- Adjustable collision and obstacle avoidance
- Robot selection and per-robot inspection
- Live telemetry for collisions, throughput, elapsed time, and distance
- Optional speed heat-map coloring
- Save/load path JSON files
- Optional map image loading for route planning context

## Repository Layout

```text
src/
  SwarmSim.py              Current simulator
legacy/
  SwarmSIm_original.py     Earlier version preserved for reference
docs/
  usage.md                 Controls and workflow notes
examples/
  sample_path.json         Example path file
```

## Run

```bash
python3 src/SwarmSim.py
```

Tkinter ships with most Python installations. On Linux, install the `python3-tk` package if Tkinter is missing.

## Basic Workflow

1. Choose a robot count, formation, and behavior.
2. Click **Generate swarm**.
3. Click the canvas to send robots to a target, or drag on the canvas to draw a route.
4. Use pause, step, patrol, obstacle, and telemetry tools to inspect the swarm behavior.
