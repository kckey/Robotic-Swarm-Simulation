# Usage Notes

## Setup

- Set the robot count.
- Choose a formation: Grid, Circle, V-Wedge, or Scatter.
- Choose a behavior mode:
  - **Teleoperation:** send the swarm to clicked targets or drawn routes.
  - **Flocking:** boids-style separation, alignment, and cohesion.
  - **Leader-Follower:** first robot leads and the rest follow.
  - **Coverage Sweep:** spread robots across the workspace.

## Canvas Controls

- Left-click a robot to select it.
- Left-click empty canvas to set a target.
- Drag on the canvas to draw a path.
- Right-click to place or remove obstacles.

## Playback

- Pause/resume stops and restarts live simulation.
- Step advances one simulation tick while paused.
- Patrol mode loops the drawn path.

## Data

Path files are saved as JSON arrays of canvas points. They can be reloaded to repeat the same route in later sessions.
