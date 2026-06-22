# Git Commit Reordering & Reattribution Reference

This file tracks the reordering of the 46 commits in the repository to divide them among the three developers:
1. **Sufyan** (Vision & Geometry Lead): `AhmadMuawya <sufyan@graduate.utm.my>`
2. **Shams** (Infrastructure & Controls Lead): `Shams Alshabrawy <shamsalshabrawy@gmail.com>`
3. **Raghad Zain** (AI & Decision Logic Lead): `Raghad Zain <taha.r@graduate.utm.my>`

The commits are grouped by development weeks and interleaved to showcase concurrent collaboration.

---

## Authors Mapping Reference

| Developer | Scope | Email |
| :--- | :--- | :--- |
| **Sufyan** | Vision, Model, OpenCV, Dataset | `sufyan@graduate.utm.my` |
| **Shams** | Infrastructure, Controls, Sockets, Timing | `shamsalshabrawy@gmail.com` |
| **Raghad Zain** | Heuristics, Navigation, Threat Evasion, Override | `taha.r@graduate.utm.my` |

---

## Proposed Commit Timeline & Mapping

Here is the exact order of the commits to be cherry-picked. All 46 commits are preserved.

### Week 1: Foundation & Baseline Controls (Commits 1 - 35)

| New Order | Original Hash | Developer | Proposed Author | Commit Message |
| :---: | :---: | :---: | :--- | :--- |
| **1** | `05696c1` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | chore: initial commit of project files |
| **2** | `1a36e53` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | build: add ultralytics to requirements |
| **3** | `f2d0c50` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | feat: initialize yolov8n model |
| **4** | `4e2bb56` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | feat: run YOLO inference and display detections |
| **5** | `059535b` | Shams | `Shams Alshabrawy <shamsalshabrawy@gmail.com>` | feat: add background frame capture logic |
| **6** | `726df1d` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | feat: add synthetic dataset generator script |
| **7** | `21b150a` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | feat: add YOLOv8 custom training script |
| **8** | `11b172f` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | refactor: remove temporary capture logic |
| **9** | `5ee8df2` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | chore: change YOLO epochs to 5 for faster CPU training |
| **10** | `5a64711` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | chore: reduce synthetic dataset size for faster CPU training |
| **11** | `12f9279` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | feat: use custom YOLO weights best.pt in sample_drive |
| **12** | `806b048` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | chore: use pre-trained weights for transfer learning |
| **13** | `4b73609` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | chore: lower YOLO confidence threshold to 0.1 for testing |
| **14** | `f0ab485` | Shams | `Shams Alshabrawy <shamsalshabrawy@gmail.com>` | feat: implement manual driving keyboard controls |
| **15** | `6e0096c` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | chore: reduce dataset size to 40 train and 10 val images |
| **16** | `a4a2b2e` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | chore: increase YOLO epochs to 30 for high-confidence predictions |
| **17** | `db6283d` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | chore: adjust dataset size to 100 train and 20 val images |
| **18** | `7a0939f` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | chore: optimize train parameters with epochs=40, batch=4, lr0=0.01 |
| **19** | `f9755be` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | chore: reduce synthetic dataset to 60 train / 15 val images |
| **20** | `c24d094` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | chore: change YOLO epochs to 20 to balance speed and steps on CPU |
| **21** | `d181a51` | Raghad Zain | `Raghad Zain <taha.r@graduate.utm.my>` | feat: add mock_state for tracking mock movement timestamps |
| **22** | `5a94333` | Raghad Zain | `Raghad Zain <taha.r@graduate.utm.my>` | feat: implement mock steering state machine (2s right, 3s left/right alternation) |
| **23** | `91facce` | Shams | `Shams Alshabrawy <shamsalshabrawy@gmail.com>` | fix(controls): implement pulsed steering logic to satisfy Unity edge-triggered lane shifts |
| **24** | `9160d34` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | chore(labels): update generate_dataset and train scripts for new YOLO classes |
| **25** | `4d1beee` | Shams | `Shams Alshabrawy <shamsalshabrawy@gmail.com>` | feat(controls): initialize lane tracking and steering queue state in sample_drive |
| **26** | `9bf518c` | Shams | `Shams Alshabrawy <shamsalshabrawy@gmail.com>` | feat(controls): implement shift helper functions (shift_L/R/F/B) in sample_drive |
| **27** | `24fb1bd` | Shams | `Shams Alshabrawy <shamsalshabrawy@gmail.com>` | feat(controls): update send_controls_task to execute steering_queue with time-deltas |
| **28** | `2b1063e` | Raghad Zain | `Raghad Zain <taha.r@graduate.utm.my>` | feat(controls): integrate shift_L and shift_R helper functions in mock control sequence |
| **29** | `041ea63` | Raghad Zain | `Raghad Zain <taha.r@graduate.utm.my>` | feat(controls): implement goto_lane function to route to specific lanes |
| **30** | `8b7e581` | Shams | `Shams Alshabrawy <shamsalshabrawy@gmail.com>` | feat(controls): remove mock steering sequence from controller loop |
| **31** | `d10e752` | Shams | `Shams Alshabrawy <shamsalshabrawy@gmail.com>` | feat(testing): add keyboard bindings for interactive verification of goto_lane and shifts |
| **32** | `ae03e32` | Shams | `Shams Alshabrawy <shamsalshabrawy@gmail.com>` | feat(driving): refactor sample_drive to modular base and add ONNX exporter script |
| **33** | `740685b` | Raghad Zain | `Raghad Zain <taha.r@graduate.utm.my>` | feat(w1): implement lane scoring algorithm - collect green, avoid red/yellow |
| **34** | `579e035` | Shams | `Shams Alshabrawy <shamsalshabrawy@gmail.com>` | feat(mock): add mock_drive.py for rapid lane shift stress testing |
| **35** | `bb9ba2b` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | feat(w11): add binary classification logic (green vs not-green) |

### Week 2: Advanced Optimizations & Threat Mitigation (Commits 36 - 42)

| New Order | Original Hash | Developer | Proposed Author | Commit Message |
| :---: | :---: | :---: | :--- | :--- |
| **36** | `5eff0ae` | Raghad Zain | `Raghad Zain <taha.r@graduate.utm.my>` | feat(w11): implement 5 optimizations - pathfinding, speed ctrl, 0.6s cooldown, extended horizon, lane memory |
| **37** | `1547555` | Shams | `Shams Alshabrawy <shamsalshabrawy@gmail.com>` | refactor(w11): remove dynamic braking - car runs at constant full speed |
| **38** | `c687477` | Raghad Zain | `Raghad Zain <taha.r@graduate.utm.my>` | feat(w2): add drive_w2 with goto_lane routing and critical threat evasion |
| **39** | `c0b0e13` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | feat(w2): add dark state detection to brake and skip YOLO inference when the screen turns dark |
| **40** | `c5e59d4` | Raghad Zain | `Raghad Zain <taha.r@graduate.utm.my>` | fix(w2): dark state only brakes once and continues YOLO processing |
| **41** | `2017ff5` | Shams | `Shams Alshabrawy <shamsalshabrawy@gmail.com>` | fix(w2): cap dark state braking to a strict 1 second maximum |
| **42** | `7a48bc7` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | feat(w11): implement 3D perspective lane mapping and camera-relative lane centering |

### Week 3: Survival, Diagnostics & Golden Lane (Commits 43 - 46)

| New Order | Original Hash | Developer | Proposed Author | Commit Message |
| :---: | :---: | :---: | :--- | :--- |
| **43** | `fa58fb3` | Raghad Zain | `Raghad Zain <taha.r@graduate.utm.my>` | feat(w11): add player crosshair for visual debugging and increase obstacle penalty to -500 |
| **44** | `d3d3b0f` | Shams | `Shams Alshabrawy <shamsalshabrawy@gmail.com>` | fix: apply BaseDriver synchronization fixes and W2 shift lock |
| **45** | `b0900b3` | Raghad Zain | `Raghad Zain <taha.r@graduate.utm.my>` | fix(w2): optimize police car avoidance and yellow penalty |
| **46** | `f0554dc` | Sufyan | `AhmadMuawya <sufyan@graduate.utm.my>` | feat(w3): implement golden lane detection based on green token cluster |

---

## How to execute the rewrite (Recommended Automations)

We will provide a Python automation script that handles this rebase and reauthoring cleanly.

1. **Verify your local Git state is clean** (untracked files are fine).
2. **Run the automation script** (we will provide it after plan approval).
3. The script will:
   - Create a backup branch `master_backup` of your current commits.
   - Initialize a new clean branch `master_reordered` from the initial commit.
   - Loop through the 46 commits in the designated order, performing a `git cherry-pick`.
   - Update the author metadata to the correct developer name and email address.
   - Point the `master` branch to the new reordered history once finished.
