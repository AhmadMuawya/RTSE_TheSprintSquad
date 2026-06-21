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
            lane_width = frame_w // 5          # 128px per lane at 640px width
            action_zone_top = 150              # Only consider tokens in this Y range
            action_zone_bot = 450
            cooldown = 1.0                     # Seconds between shifts

            # Token scoring weights (Simplified: Green vs Not-Green)
            SCORE_GREEN  =  50
            SCORE_OBSTACLE = -100

            # Initialize cooldown tracker
            if not hasattr(self, 'last_shift_time'):
                self.last_shift_time = 0

            now = time.time()

            # --- Build Lane Scores ---
            # lane_scores[i] = score for lane i+1 (index 0 = lane 1)
            lane_scores = [0] * 5

            # Draw lane dividers and action zone
            cv2.rectangle(annotated_frame, (0, action_zone_top), (frame_w, action_zone_bot), (80, 80, 80), 1)
            for i in range(1, 5):
                cv2.line(annotated_frame, (i * lane_width, action_zone_top),
                         (i * lane_width, action_zone_bot), (60, 60, 60), 1)

            for box in results[0].boxes:
                x1, y1, x2, y2 = map(int, box.xyxy[0])
                class_id   = int(box.cls[0])
                class_name = self.model.names[class_id]
                conf       = float(box.conf[0])

                token_cx = (x1 + x2) // 2
                token_cy = (y1 + y2) // 2

                # Score tokens only inside the action zone
                in_action_zone = action_zone_top <= token_cy <= action_zone_bot

                # Choose box color by token type (Green vs Everything Else)
                if class_name == "green":
                    color = (0, 255, 0)
                    score = SCORE_GREEN
                elif class_name == "player":
                    # We still ignore the "player" bounding box so the car doesn't try to dodge itself
                    color = (255, 255, 255)
                    score = 0
                else:
                    # Treat everything else as a generic obstacle
                    color = (0, 0, 255)
                    score = SCORE_OBSTACLE

                cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), color, 2)
                cv2.putText(annotated_frame, f"{class_name} {conf:.2f}",
                            (x1, max(y1 - 8, 10)),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.45, color, 1)

                if in_action_zone and score != 0:
                    token_lane_idx = min(4, max(0, token_cx // lane_width))  # 0-indexed
                    lane_scores[token_lane_idx] += score

            # --- Draw lane score HUD ---
            for i, s in enumerate(lane_scores):
                hud_x = i * lane_width + 5
                hud_y = action_zone_bot - 8
                hud_color = (0, 255, 0) if s > 0 else (0, 0, 255) if s < 0 else (200, 200, 200)
                cv2.putText(annotated_frame, f"L{i+1}:{s:+d}", (hud_x, hud_y),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.4, hud_color, 1)

            # Mark current lane
            cur_lane_x1 = (current_lane - 1) * lane_width
            cv2.rectangle(annotated_frame, (cur_lane_x1, action_zone_top),
                          (cur_lane_x1 + lane_width, action_zone_bot), (255, 255, 0), 2)
            cv2.putText(annotated_frame, f"CAR: L{current_lane}", (cur_lane_x1 + 5, action_zone_top + 18),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 0), 1)

            # --- Decision Logic ---
            if now - self.last_shift_time > cooldown:
                cur_idx   = current_lane - 1  # 0-indexed
                cur_score = lane_scores[cur_idx]

                # Priority 1: Current lane is DANGEROUS → dodge immediately
                if cur_score < 0:
                    left_score  = lane_scores[cur_idx - 1] if cur_idx > 0 else -9999
                    right_score = lane_scores[cur_idx + 1] if cur_idx < 4 else -9999

                    if left_score >= right_score and cur_idx > 0:
                        print(f"[Avoid] Lane {current_lane} score={cur_score}. Shifting LEFT to L{current_lane-1} (score={left_score}).")
                        self.shift_L()
                        self.last_shift_time = now
                    elif cur_idx < 4:
                        print(f"[Avoid] Lane {current_lane} score={cur_score}. Shifting RIGHT to L{current_lane+1} (score={right_score}).")
                        self.shift_R()
                        self.last_shift_time = now

                # Priority 2: Current lane is safe → chase highest-scoring green lane
                else:
                    best_idx   = max(range(5), key=lambda i: lane_scores[i])
                    best_score = lane_scores[best_idx]

                    if best_score > 0 and best_idx != cur_idx:
                        if best_idx < cur_idx:
                            # Make sure adjacent lane is safe before shifting
                            if lane_scores[cur_idx - 1] >= 0:
                                print(f"[Chase] Green in L{best_idx+1} (score={best_score}). Shifting LEFT.")
                                self.shift_L()
                                self.last_shift_time = now
                        else:
                            if lane_scores[cur_idx + 1] >= 0:
                                print(f"[Chase] Green in L{best_idx+1} (score={best_score}). Shifting RIGHT.")
                                self.shift_R()
                                self.last_shift_time = now

            # Display
            cv2.imshow("W11 - Green vs Not-Green", cv2.resize(annotated_frame, (640, 480)))
            cv2.waitKey(1)

if __name__ == '__main__':
    driver = DriverW11(model_path="best.onnx")
    driver.start()
