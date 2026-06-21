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
            VP_X = frame_w // 2                  # 320 (Camera center)
            VP_Y = 150                           # Horizon line (approx)
            BOTTOM_LANE_WIDTH = 180              # How wide a lane is at the bottom of the screen

            action_zone_top = VP_Y + 20          # Start tracking just below the horizon
            action_zone_bot = 480
            cooldown = 0.6                     # OPT #3: Faster reaction time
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

            def get_lane_at(x, y, cur_lane):
                # Find the width of a lane at this specific Y coordinate
                if y <= VP_Y:
                    return cur_lane # Too close to horizon to tell reliably
                
                scale = (y - VP_Y) / (action_zone_bot - VP_Y)
                lane_width_at_y = BOTTOM_LANE_WIDTH * scale
                
                # Offset in pixels from the center of the screen
                offset_pixels = x - VP_X
                # Convert to offset in lanes
                offset_lanes = round(offset_pixels / lane_width_at_y)
                
                # Absolute lane on the map (1 to 5)
                return cur_lane + offset_lanes

            # Draw action zone top/bot lines
            cv2.line(annotated_frame, (0, action_zone_top), (frame_w, action_zone_top), (80, 80, 80), 1)
            cv2.line(annotated_frame, (0, action_zone_bot), (frame_w, action_zone_bot), (80, 80, 80), 1)

            # Draw 3D perspective lines for visual debugging
            # We draw lines at boundaries offset -2.5, -1.5, -0.5, +0.5, +1.5, +2.5 from the center
            for offset in range(-2, 4):
                boundary_offset = offset - 0.5
                bot_x = int(VP_X + boundary_offset * BOTTOM_LANE_WIDTH)
                
                scale_top = (action_zone_top - VP_Y) / (action_zone_bot - VP_Y)
                top_x = int(VP_X + boundary_offset * BOTTOM_LANE_WIDTH * scale_top)
                
                cv2.line(annotated_frame, (top_x, action_zone_top), (bot_x, action_zone_bot), (50, 50, 50), 1)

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
                    absolute_lane = get_lane_at(token_cx, token_cy, current_lane)
                    # Only map it if it physically belongs to one of our 5 tracking lanes
                    if 1 <= absolute_lane <= 5:
                        lane_idx = absolute_lane - 1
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

            # OPT #2: Dynamic speed control removed - will be reimplemented later.
            # Car always drives at full forward acceleration.
            with self.data_lock:
                if self.shared_data['current_accel'] != 1.0:
                    self.shared_data['current_accel'] = 1.0

            # --- Draw perspective HUD ---
            for i, s in enumerate(lane_scores):
                absolute_lane = i + 1
                offset = absolute_lane - current_lane
                hud_x = int(VP_X + offset * BOTTOM_LANE_WIDTH - 15)
                hud_x = max(0, min(frame_w - 40, hud_x)) # clamp to screen
                hud_y = action_zone_bot - 8
                hud_color = (0, 255, 0) if s > 0 else (0, 0, 255) if s < 0 else (180, 180, 180)
                cv2.putText(annotated_frame, f"L{i+1}:{s:+d}", (hud_x, hud_y),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.4, hud_color, 2)

            # Mark current lane explicitly on HUD
            cur_lane_x = int(VP_X - 15)
            cv2.putText(annotated_frame, f"[{current_lane}]", (cur_lane_x, action_zone_bot - 25),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 2)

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
