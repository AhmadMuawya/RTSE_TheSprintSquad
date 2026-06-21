from drive import BaseDriver
import cv2
import time
from ultralytics import YOLO

class DriverW11(BaseDriver):
    def __init__(self, model_path="best.onnx"):
        super().__init__(model_path=model_path)

    def setup_model(self):
        print(f"Loading optimized ONNX model from {self.model_path}...")
        self.model = YOLO(self.model_path)

    def processing_task(self):
        with self.data_lock:
            front_frame = self.shared_data['latest_front_frame']
            current_lane = self.shared_data['current_lane']

        if front_frame is not None:
            results = self.model(front_frame, verbose=False, conf=0.25, imgsz=640)

            annotated_frame = front_frame.copy()
            frame_h, frame_w = annotated_frame.shape[:2]

            # --- Configuration ---
            lane_width = frame_w // 5
            action_zone_top = 50               # OPT #4: Extended horizon - see threats earlier
            action_zone_bot = 480
            cooldown = 0.6                     # OPT #3: Faster reaction time (down from 1.0s)
            LANE_MEMORY_DURATION = 0.5         # OPT #5: Temporal smoothing duration in seconds

            # Token scoring weights (Green vs Not-Green)
            SCORE_GREEN    =  50
            SCORE_OBSTACLE = -100

            now = time.time()

            # --- Initialize persistent state ---
            if not hasattr(self, 'last_shift_time'):
                self.last_shift_time = 0
            # OPT #5: Lane memory - stores time when each lane was last marked dangerous
            if not hasattr(self, 'lane_danger_until'):
                self.lane_danger_until = [0.0] * 5

            # --- Build Raw Lane Scores from YOLO detections ---
            closest_tokens = [None] * 5  # (score, token_cy) for the token nearest the car per lane
            raw_lane_scores = [0] * 5

            # Draw action zone and lane dividers
            cv2.rectangle(annotated_frame, (0, action_zone_top), (frame_w, action_zone_bot), (80, 80, 80), 1)
            for i in range(1, 5):
                cv2.line(annotated_frame, (i * lane_width, action_zone_top),
                         (i * lane_width, action_zone_bot), (50, 50, 50), 1)

            for box in results[0].boxes:
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                class_id   = int(box.cls[0])
                class_name = self.model.names[class_id]
                conf       = float(box.conf[0])

                token_cx = (x1 + x2) // 2
                token_cy = (y1 + y2) // 2

                in_action_zone = action_zone_top <= token_cy <= action_zone_bot

                if class_name == "green":
                    color = (0, 255, 0)
                    score = SCORE_GREEN
                elif class_name == "player":
                    color = (220, 220, 220)
                    score = 0
                else:
                    color = (0, 0, 255)
                    score = SCORE_OBSTACLE

                cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), color, 2)
                cv2.putText(annotated_frame, f"{class_name} {conf:.2f}",
                            (x1, max(y1 - 8, 10)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.4, color, 1)

                if in_action_zone and score != 0:
                    lane_idx = min(4, max(0, token_cx // lane_width))
                    # Closest-token-wins: only the nearest token to the car determines the lane score
                    if closest_tokens[lane_idx] is None or token_cy > closest_tokens[lane_idx][1]:
                        closest_tokens[lane_idx] = (score, token_cy)

            for i in range(5):
                if closest_tokens[i] is not None:
                    raw_lane_scores[i] = closest_tokens[i][0]

            # OPT #5: Temporal smoothing - apply lane memory
            # If a lane was marked dangerous recently, keep it dangerous even if YOLO lost the token
            lane_scores = list(raw_lane_scores)
            for i in range(5):
                if raw_lane_scores[i] < 0:
                    self.lane_danger_until[i] = now + LANE_MEMORY_DURATION
                elif now < self.lane_danger_until[i]:
                    # YOLO temporarily lost the obstacle but we remember it's still dangerous
                    lane_scores[i] = SCORE_OBSTACLE

            # OPT #2: Dynamic speed control
            # Count how many lanes are dangerous in the immediate path
            dangerous_count = sum(1 for s in lane_scores if s < 0)
            if dangerous_count >= 3:
                # Heavy obstacle wall - slow down to give more reaction time
                with self.data_lock:
                    if self.shared_data['current_accel'] != -1.0:
                        print("[Speed] Dense obstacle wall detected! Braking.")
                        self.shared_data['current_accel'] = -1.0
            else:
                # Road is clear enough - ensure we're accelerating
                with self.data_lock:
                    if self.shared_data['current_accel'] != 1.0:
                        print("[Speed] Road clear. Accelerating.")
                        self.shared_data['current_accel'] = 1.0

            # --- Draw lane score HUD ---
            for i, s in enumerate(lane_scores):
                hud_x = i * lane_width + 4
                hud_y = action_zone_bot - 8
                hud_color = (0, 255, 0) if s > 0 else (0, 0, 255) if s < 0 else (180, 180, 180)
                cv2.putText(annotated_frame, f"L{i+1}:{s:+d}", (hud_x, hud_y),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.38, hud_color, 1)

            # Mark current lane
            cur_lane_x1 = (current_lane - 1) * lane_width
            cv2.rectangle(annotated_frame, (cur_lane_x1, action_zone_top),
                          (cur_lane_x1 + lane_width, action_zone_bot), (255, 255, 0), 2)
            cv2.putText(annotated_frame, f"L{current_lane}", (cur_lane_x1 + 5, action_zone_top + 18),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 1)

            # --- OPT #1: Multi-Lane Pathfinding Decision Logic ---
            if now - self.last_shift_time > cooldown:
                cur_idx   = current_lane - 1  # 0-indexed
                cur_score = lane_scores[cur_idx]

                # Priority 1: Current lane is DANGEROUS → find the globally best safe lane
                if cur_score < 0:
                    # Evaluate all 5 lanes and find the best globally
                    best_safe_idx = None
                    best_safe_score = -9999
                    for i in range(5):
                        if lane_scores[i] >= best_safe_score:
                            best_safe_score = lane_scores[i]
                            best_safe_idx = i

                    if best_safe_idx is not None and best_safe_idx != cur_idx:
                        # Shift one step at a time toward the globally best lane
                        if best_safe_idx < cur_idx:
                            print(f"[Path] Danger L{current_lane}(s={cur_score}). Best safe: L{best_safe_idx+1}(s={best_safe_score}). Shifting LEFT.")
                            self.shift_L()
                            self.last_shift_time = now
                        else:
                            print(f"[Path] Danger L{current_lane}(s={cur_score}). Best safe: L{best_safe_idx+1}(s={best_safe_score}). Shifting RIGHT.")
                            self.shift_R()
                            self.last_shift_time = now

                # Priority 2: Current lane is safe → chase highest-scoring green lane globally
                else:
                    best_idx   = max(range(5), key=lambda i: lane_scores[i])
                    best_score = lane_scores[best_idx]

                    if best_score > 0 and best_idx != cur_idx:
                        # Only shift if the immediate adjacent lane is not actively dangerous
                        if best_idx < cur_idx and lane_scores[cur_idx - 1] >= 0:
                            print(f"[Chase] Green target L{best_idx+1}(s={best_score}). Shifting LEFT.")
                            self.shift_L()
                            self.last_shift_time = now
                        elif best_idx > cur_idx and lane_scores[cur_idx + 1] >= 0:
                            print(f"[Chase] Green target L{best_idx+1}(s={best_score}). Shifting RIGHT.")
                            self.shift_R()
                            self.last_shift_time = now

            # Display
            cv2.imshow("W11 - Predictive Driver", cv2.resize(annotated_frame, (640, 480)))
            cv2.waitKey(1)

if __name__ == '__main__':
    driver = DriverW11(model_path="best.onnx")
    driver.start()
