# SPEEDTRIALS2D 2026 - Phase 1 Autonomous Agent
### Course: Real-Time Software Engineering (RTSE) | Section 04
### Group Name: The Sprint Squad

---

## 🚗 Project Overview

This repository contains the autonomous driving agent developed by **The Sprint Squad** for the SpeedTrials2D autonomous racing simulator. The challenge is to travel the furthest possible distance in a 60-second time trial. The environment features a 5-lane highway with dynamic tokens, hazards, and environmental events:

*   **Green Tokens:** Increase speed by +10%.
*   **Red Tokens:** Decrease speed by -20%.
*   **Yellow Tokens:** Induce dynamic penalties (invisible tokens, camera latency, screen glitches, or control lag).
*   **Chasing Threat:** A fast-moving car from behind that causes a -50% speed penalty on collision.
*   **Police Chase:** Requires the agent to immediately collect a red token to slow down, or suffer a -50% speed penalty.
*   **Dark Phase:** Global illumination drops below 50%. The agent must identify the dark state, brake, and toggle the headlamps to resume.

Our agent uses a custom-trained **YOLOv8** object detection model combined with **OpenCV** state triggers and a **high-frequency real-time scheduling framework** written in Python to sense, decide, and act in real-time.

---

## 🛠️ The Development Journey & Weekly Milestones

We structured our development into three consecutive weeks of collaborative engineering:

```mermaid
gantt
    title The Sprint Squad Development Timeline
    dateFormat  YYYY-MM-DD
    section Week 1: Core Framework
    TCP Telemetry & Threading      :active, 2026-06-01, 2026-06-07
    YOLO Model Initialization       :active, 2026-06-01, 2026-06-07
    Pulsed Steering Queue           :active, 2026-06-01, 2026-06-07
    Lane Utility Pathfinder         :active, 2026-06-03, 2026-06-07
    section Week 2: Advanced Logic
    3D Perspective Projection       :2026-06-08, 2026-06-14
    Kinematic Threat Prediction     :2026-06-08, 2026-06-14
    Dark State OpenCV Downsampling :2026-06-10, 2026-06-14
    Exclusion Zone Avoidance        :2026-06-11, 2026-06-14
    section Week 3: Optimization & Tuning
    Golden Lane Clustering          :2026-06-15, 2026-06-21
    Survival Override Scoring       :2026-06-15, 2026-06-21
    State Sync & Shift-Lock Rules   :2026-06-17, 2026-06-21
```

### 📅 Week 1: Foundation & Baseline Controls
*   **Goal:** Establish real-time communications, verify the thread scheduler, and deploy a baseline driver.
*   **Key Accomplishments:**
    *   Setup the socket telemetry layer (Port 8080 for front-camera, 8082 for back-camera, 8081 for control signals).
    *   Created the multithreaded real-time task manager (`RTTask`) using thread priority overrides to ensure deterministic execution.
    *   Designed a pulsed queue control system to interface with Unity's edge-triggered lane shifts.
    *   Constructed a baseline heuristic pathfinder (`drive_w1.py`) scoring lane values by token proximity.

### 📅 Week 2: Advanced Math & Hazard Mitigation
*   **Goal:** Enhance tracking precision and implement threat evasion.
*   **Key Accomplishments:**
    *   Developed a 3D perspective projection formula projecting 2D screen coordinates into 3D lanes based on vanishing point scaling.
    *   Impeded chasing cars by projecting enemy velocity vectors 6.0 frames ahead to block and evasion lanes.
    *   Added OpenCV downsampling to detect global screen darkness (computing dark pixel coverage).
    *   Configured dark phase braking sequences (reverse throttle pulse of -1.0) and recovery holds (forward acceleration hold of 1.0).

### 📅 Week 3: Optimization & Overrides
*   **Goal:** Maximize token collection efficiency while safeguarding survival.
*   **Key Accomplishments:**
    *   Implemented "Golden Lane" detection triggered when density clustering detects three or more green tokens in a single lane.
    *   Incorporated magnetic utility scoring (+8000 bonus utility) to force aggressive lane shifts toward the Golden Lane.
    *   Added survival overrides to prioritize police car avoidance and obstacle penalties.
    *   Fine-tuned the shift-lock parameters to prevent steering command flooding.

---

## 👥 Team Roles & Contributions

Our team divided tasks according to our technical specialties:

### 👁️ Sufyan (Vision & Geometry Lead)
*   **YOLO ONNX Deployment:** Setup custom YOLOv8 model training, hyperparameter optimization, and synthetic dataset generation.
*   **3D Geometry Projection:** Wrote the vanishing-point and camera-relative lane alignment mathematics.
*   **Perception States:** Built the OpenCV frame-downsampler for high-speed darkness coverage detection.
*   **Token Density Clustering:** Designed the algorithm that counts clustered green tokens to declare a "Golden Lane".

### ⚙️ Shams (Infrastructure & Controls Lead)
*   **Network & Telemetry Sockets:** Built the socket architecture managing concurrent packet receiving loops.
*   **Scheduler Implementation:** Developed the `RTTask` scheduler class matching execution periods and thread priorities.
*   **Pulsed Steering Queue:** Engineered the timed command queue structure enforcing strict steering duty cycles.
*   **Synchronization Locks:** Implemented safety mutex locks guarding the controller states across threads.

### 🧠 Raghad Zain (AI & Decision Logic Lead)
*   **Heuristic Lane Pathfinder:** Authored the lane scoring model mapping rewards/penalties to each of the 5 lanes.
*   **Temporal Memory Buffer:** Designed decay parameters to remember obstacles even if bounding boxes flicker.
*   **Kinematic Threat Prediction:** Programmed the trajectory estimation tracking the velocity of chasing cars.
*   **Survival Overrides:** Set up the high-priority obstacle utility weights to steer the vehicle clear of collisions.

---

## ⚡ Technical Challenges & Solutions

### 1. Unity Edge-Triggered Steering
*   *Challenge:* Sending constant steering angles caused the car to drift or fail to shift completely. Unity expects a brief impulse to shift lanes.
*   *Solution:* We implemented a **Pulsed Steering Queue** in `drive.py`. A single lane shift enqueues a steering pulse of `1.0` (or `-1.0`) for exactly `0.2 seconds`, followed by a neutral rest of `0.0` for `0.3 seconds`. This guarantees clean, discrete lane changes without over-steering.

### 2. Occlusion & Flickering Bounding Boxes
*   *Challenge:* The YOLO detector occasionally dropped bounding boxes for red tokens/chasing cars, causing the pathfinder to shift back into a dangerous lane.
*   *Solution:* We built a **Temporal Memory Buffer**. When an obstacle is detected in a lane, that lane's penalty is locked for `0.15s` (or `0.5s` for threats) and decays smoothly, preventing the car from stepping into hazards due to flickering detections.

### 3. High Inference Latency on CPU
*   *Challenge:* Running YOLO inference at full resolution on a standard CPU bottlenecked the control loop.
*   *Solution:* We exported the custom YOLOv8 model to **ONNX format**, set the confidence threshold to `0.22`, and warmed up the model during startup. This achieved a processing speed of over 60 FPS on standard CPUs.

---

## 📂 File Architecture

*   `drive.py`: Defines the parent `BaseDriver` setting up socket threads, real-time scheduling tasks, and control queues.
*   `drive_w1.py`: Baseline driver containing the Week 1 scoring heuristics.
*   `drive_w11.py`: Intermediate driver containing pathfinding optimizations and lane memory buffers.
*   `drive_w2.py`: Advanced driver implementing dark state downsampling and kinematic threat prediction.
*   `drive_w3.py`: Final driver incorporating density-based Golden Lane triggers and safety overrides.
*   `train.py` & `generate_dataset.py`: Scripts used to generate synthetic images and train the YOLOv8 model.
*   `mock_drive.py`: Stress-testing scripts simulating telemetry input without requiring the Unity engine.

---

## 🚀 How to Run the Agent

### 1. Prerequisites
Install all dependencies listed in the requirements file:
```bash
pip install -r requirements.txt
```

### 2. Custom YOLO weights
Ensure the model weights file (`best.pt` or `best.onnx`) is located in the root of the project folder.

### 3. Model Training & Google Colab
The YOLOv8 target detection model was trained using Google Colab's GPU runtime. 
*   **Interactive Run:** You can open and run the notebook directly in your browser on Google Colab using the badge below:

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/drive/15klDlLbe8HWpfS89LPW3PkkO4aQMOjrU?usp=sharing)

*   **Version Control:** We recommend downloading your `.ipynb` notebook file and committing it directly to this repository (e.g., as `YOLOv8_Training.ipynb`). This keeps the model training logic version-controlled and allows GitHub to render it natively.

### 4. Executing the Driver
To run the final, production-ready autonomous driver (Week 3 build):
```bash
python drive_w3.py
```
*(You can also test earlier versions by running `python drive_w1.py` or `python drive_w2.py` respectively).*

### 5. Connect to Simulator
1. Launch the **SpeedTrials2D** Unity application.
2. Click **Start** or select the autonomous mode.
3. The Python driver will log the connection and take control of the vehicle instantly.

