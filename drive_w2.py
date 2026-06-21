from drive import BaseDriver
import cv2
import time
from ultralytics import YOLO

class DriverW2(BaseDriver):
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
            annotated_frame = front_frame.copy()
            frame_h, frame_w = annotated_frame.shape[:2]

            # --- Detect Dark State ---
            if not hasattr(self, 'is_dark'):
                self.is_dark = False
                self.dark_start_time = 0

            gray = cv2.cvtColor(front_frame, cv2.COLOR_BGR2GRAY)
            avg_brightness = cv2.mean(gray)[0]

            if avg_brightness < 40.0:  # Threshold for "dark"
                if not self.is_dark:
                    print(f"[Dark State] Brightness is {avg_brightness:.1f}. Hitting brake for max 1s!")
                    self.shift_B()
                    self.is_dark = True
                    self.dark_start_time = now
                elif self.is_dark and (now - self.dark_start_time >= 1.0):
                    with self.data_lock:
                        if self.shared_data['current_accel'] != 1.0:
                            print("[Dark State] 1 second limit reached. Resuming acceleration early!")
                            self.shift_F()
                
                cv2.putText(annotated_frame, "DARK STATE", (50, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 255), 2)
            else:
                if self.is_dark:
                    with self.data_lock:
                        if self.shared_data['current_accel'] != 1.0:
                            print("[Dark State] Over. Resuming acceleration.")
                            self.shift_F()
                    self.is_dark = False

            # --- Normal Processing ---
            results = self.model(front_frame, verbose=False, conf=0.25, imgsz=640)

            # --- Configuration ---
            lane_width = frame_w // 5
            action_zone_top = 50               # Extended horizon - see threats earlier
            action_zone_bot = 480
            cooldown = 0.6                     # Faster reaction time
            LANE_MEMORY_DURATION = 0.5         # Temporal smoothing duration in seconds

            # Token scoring weights
            SCORE_GREEN    =  50
            SCORE_OBSTACLE = -100
            SCORE_CRITICAL_OBSTACLE = -1000    # Top priority avoidance (cops, chasers)

            now = time.time()

            # --- Initialize persistent state ---
            if not hasattr(self, 'last_shift_time'):
                self.last_shift_time = 0
            # Lane memory - stores time when each lane was last marked dangerous
            if not hasattr(self, 'lane_danger_until'):
                self.lane_danger_until = [0.0] * 5
                self.lane_danger_score = [0] * 5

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

                # Categorize classes with top priorities for cops/chasing
                if class_name == "green":
                    color = (0, 255, 0)
                    score = SCORE_GREEN
                elif class_name in ["chasing", "cop"]:
                    color = (255, 0, 255) # Magenta for critical threats
                    score = SCORE_CRITICAL_OBSTACLE
                elif class_name == "player":
                    color = (220, 220, 220)
                    score = 0
                else:
                    color = (0, 0, 255) # Red for generic obstacles (red, yellow, unknown)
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

            # Temporal smoothing - apply lane memory
            lane_scores = list(raw_lane_scores)
            for i in range(5):
                if raw_lane_scores[i] < 0:
                    self.lane_danger_until[i] = now + LANE_MEMORY_DURATION
                    self.lane_danger_score[i] = raw_lane_scores[i]
                elif now < self.lane_danger_until[i]:
                    # Keep the severity of the danger even if it flickers out
                    lane_scores[i] = self.lane_danger_score[i]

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

            # --- Multi-Lane Pathfinding using goto_lane ---
            if now - self.last_shift_time > cooldown:
                cur_idx   = current_lane - 1  # 0-indexed
                cur_score = lane_scores[cur_idx]

                # Priority 1: Current lane is DANGEROUS → find the globally best safe lane
                if cur_score < 0:
                    best_safe_idx = None
                    best_safe_score = -9999
                    for i in range(5):
                        if lane_scores[i] >= best_safe_score:
                            best_safe_score = lane_scores[i]
                            best_safe_idx = i

                    if best_safe_idx is not None and best_safe_idx != cur_idx:
                        target_lane = best_safe_idx + 1
                        print(f"[Path] Danger L{current_lane}(s={cur_score}). Best safe: L{target_lane}(s={best_safe_score}). GOTO L{target_lane}.")
                        self.goto_lane(target_lane)
                        
                        # Add extra cooldown so we don't spam goto_lane while shifts are executing
                        shifts_needed = abs(target_lane - current_lane)
                        self.last_shift_time = now + max(0, (shifts_needed * 0.4))

                # Priority 2: Current lane is safe → chase highest-scoring green lane globally
                else:
                    best_idx   = max(range(5), key=lambda i: lane_scores[i])
                    best_score = lane_scores[best_idx]

                    if best_score > 0 and best_idx != cur_idx:
                        target_lane = best_idx + 1
                        print(f"[Chase] Green target L{target_lane}(s={best_score}). GOTO L{target_lane}.")
                        self.goto_lane(target_lane)
                        
                        shifts_needed = abs(target_lane - current_lane)
                        self.last_shift_time = now + max(0, (shifts_needed * 0.4))

            # Display
            cv2.imshow("W2 - Cop Evader", cv2.resize(annotated_frame, (640, 480)))
            cv2.waitKey(1)

if __name__ == '__main__':
    driver = DriverW2(model_path="best.onnx")
    driver.start()
