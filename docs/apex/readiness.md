# Apex — Motorsport Simulator: what we can build on

Assessment of 2027-01-01, from reading and measuring the code on `main`. No game code exists, and none was written. The product
requirements come separately.

## In short

- **The picture is largely there. The driving is not.** Cars, circuits, liveries, cameras, quality levels and lap replay can be
  reused. Physics, controls, collisions, sound, opponents that drive and a game loop have to be built.
- **A good first milestone is a time trial:** one car, one circuit, a ghost. It uses the most of what exists, needs no
  opponents and no server, and answers the two open questions: does the car feel right, and does it run smoothly.
- **Decide two things before any code:** whether Apex may ever earn money, and whether it uses real names. Both change which
  circuits and cars can be used at all (see "Rights").

## Part by part

| | Readiness | Reuse as it is | Has to change |
|---|---|---|---|
| **3D car** | High | One licensed car at four levels of detail (170 KB to 1.2 MB), liveries drawn in code, wheels, steering, flap and wheel display that move | All four wheels share one rotation and the suspension doesn't travel. A game needs each wheel by itself |
| **Full field of cars** | Medium | 22 cars in one draw call (`field-mesh.ts`) | Those cars are one rigid piece: wheels don't turn. Bodies and wheels need separate instancing |
| **Track geometry** | Medium | `CircuitLine` (place, direction, curvature, height at any distance) and meshes for road, kerbs, barriers, ground. Pure code, no React | See "Tracks" |
| **Telemetry processing** | High, as a yardstick | Real speed, pedals and gear along the lap, corner speeds, sector times | It says what a car did, not why. It can check a physics model, not replace one |
| **Replay engine** | High | `ReplayClock`, `ReplayLap`, `ReplayEngine`: no hidden state, any moment can be drawn, slow motion and seeking work | It reads finished laps. Apex needs a recorder that writes its own laps in that form |
| **Ghosts** | High | See-through car, comparison by time or distance, live gap. A real qualifying lap can be the ghost | Almost nothing for a time trial |
| **Cameras** | Medium | Chase, onboard, trackside and aerial positions | They look along the *road*. A sliding car points elsewhere, and a chase camera needs some lag to feel right |
| **Strategy** | High for race mode | Tyre wear, fuel and pit loss run in the browser already (`strategy-model.ts`), checked against the server's model | It works in whole laps and knows no traffic. Good for opponents' pit decisions, not for grip in a corner |
| **Quality levels, diagnostics** | High | Four levels, automatic step-down, frame, memory and GPU readings | Should also be able to lower physics extras |

Missing completely: physics, fixed-step game loop, keyboard, touch and gamepad input, collisions, sound, driving opponents,
race rules, game menus, saved progress.

## The seam that makes it work

Every 3D car is drawn from one small object, `CarState` (speed, steering, wheel rotation, pitch, roll, gear), and a `Pose`. Today
`ReplayEngine` fills them from telemetry. A physics model can fill the same two, and the car, livery, shadow and display follow
without knowing the difference. Likewise a recorded Apex lap becomes a ghost by being stored the way `ReplayLap` reads it.

```mermaid
flowchart LR
  T[Telemetry] --> RE[ReplayEngine] --> CS["CarState + Pose"]
  I[Controls] --> PH["Physics (new)"] --> CS
  CS --> CAR[Car, livery, display]
  CS --> CAM[Cameras]
  PH --> REC["Lap recorder (new)"] --> RE
```

## Tracks

Measured with the three circuits that ship with the site:

| | Lap | Height range | Typical sideways scatter of the laps used | Building all meshes | Looking up a place |
|---|---:|---:|---:|---:|---:|
| Suzuka | 5,745 m | 40 m | 0.7 m | 262 ms | 0.4 µs |
| Abu Dhabi | 5,206 m | 11 m | 0.7 m | 220 ms | 0.5 µs |
| Monaco | 3,235 m | 41 m | 0.4 m | 148 ms | 0.3 µs |

Fast enough for physics at 120 steps a second or more. (Measured on this container's processor; a phone is slower.) What is missing
for driving:

1. **The line is where cars drove, not the middle of the road.** Drawn with a road around it, the racing line is always the centre,
   so there is no better line to find. For a racing game this is the biggest gap in the tracks.
2. **Every road is 12 m wide.** Kerbs, barriers and run-off are drawn to a pattern, not measured. Banking is missing.
3. **From a place to the road.** The code turns distance into a place. Physics also needs the reverse: how far along and how far off
   the middle is this wheel, and what is it standing on. To be written.

Recommended: a track format of its own for Apex (centre line, width left and right, banking, surface, kerbs), which `sweep()` in
`circuit-geometry.ts` can draw after small changes. The first track is then designed by us instead of derived from laps.

## Speed: not proven yet

**No frame rate has been measured on a real device so far.** Everything ran in a container that draws in software. What is known
([benchmark](../3d-experience/performance-benchmark.md)):

| Medium quality | Draw calls | Triangles | Our code per frame |
|---|---:|---:|---:|
| Garage, one car | 138 | 170,000 | 2.0 ms |
| Replay with ghost | 279 | 350,000 | 6.2 ms |
| 22 cars, each one rigid piece | 21 | 258,000 | 1.0 ms |

A time trial draws about what the replay with a ghost draws now. Twenty cars drawn like the garage car would be some 2,800 draw
calls: too many, hence the separate instancing above.

**This can be settled before the first line of game code:** open a replay with `?perf=1` on your phone and a computer and note the
numbers ([how](../3d-experience/performance-benchmark.md)).

## Where it should live

- The same repository, as `apps/apex`, a third web app. The analytics site stays as quick as it is, and a fault in the game can't
  take it down.
- The shared parts move out of `apps/web/src/three` into `packages/` first, with no change in behaviour. Of its 36 files 11 use React;
  cars, circuits, cameras, replay and quality don't need it. Five depend on the API's types, so they need small types of their own.
- Physics as its own package without 3D or React: the same input gives the same result, so it can be tested like the rest of the
  repository, and run on a server later if lap times have to be checked.
- Built with the same rules as now: nothing paid, and only what changed is deployed.

## Rights

| | What it means for Apex |
|---|---|
| OpenF1 and Jolpica data: CC BY-NC-SA | **Non-commercial only, and shared under the same terms.** That covers circuits and ghosts derived from it. A version that earns money needs tracks made without this data |
| Vercel's free plan | Non-commercial too |
| Car model: CC BY 4.0 | Fine for any use, with the credit shown in the game |
| Team, driver, series and circuit names | Trademarks. Describing real races on a site differs from putting them in a game. Recommended: invented teams, drivers and circuits from the start |

This is a reading of the licences, not legal advice.

## Costs

A single-player game is static files, so it stays at $0. Leaderboards fit into the present API and database, but can be cheated
unless laps are checked. Racing against others live needs a server that is always on, which none of the free plans offer.

## Suggested order

1. Measure the site's replay on real devices.
2. Move the shared 3D code into packages. Nothing visible changes.
3. Physics for one car on a flat test track, with keyboard and gamepad, and checks against real lap data.
4. The first designed track, a chase camera, the lap recorder and ghost: **time trial, playable.**
5. Touch controls and sound.
6. Opponents, race rules, tyres and pit stops, using the strategy model.

Steps 3 and 4 carry the risk. Whether it is fun is known after step 4, before the expensive part.

## What the requirements should settle

1. Ever commercial, or a free hobby project?
2. Invented world, or real names with the risks above?
3. Simulation or easy to pick up? It decides how deep the tyre and suspension model goes.
4. Which devices count: phone, computer, or both? Touch or gamepad?
5. Alone against the clock, against the computer, or against others?
6. What is the smallest version you would show somebody?
