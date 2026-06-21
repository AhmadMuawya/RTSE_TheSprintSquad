
from drive import BaseDriver
import cv2
import time
from ultralytics import YOLO


# ---------------------------------------------------------------------------
# Dataset class map (from YAML):
#   0: chasing  1: cop  2: green  3: player  4: red  5: unknown  6: yellow
# ---------------------------------------------------------------------------

class DriverW3(BaseDriver):
    def __init__(self, model_path="best.onnx"):
        super().__init__(model_path=model_path)

        # --- Camera / perspective constants ---
        self.VP_X               = 320
        self.VP_Y               = 120   # Lowered horizon to detect tokens earlier
        self.BOTTOM_LANE_WIDTH  = 180

        self.ACTION_ZONE_TOP    = self.VP_Y   # Start action zone right at the horizon
        self.ACTION_ZONE_BOT    = 480

        # --- Lane utility tuning ---
        # Survival is the objective, so threats dominate reward.
        self.SCORE_GREEN        =  25
        self.SCORE_CLEAR        =   0
        self.SCORE_OBSTACLE     = -250
        self.SCORE_EXTREME      = -9999

        # Priority penalties
        self.RED_PENALTY        = 4000
        self.YELLOW_PENALTY     = 4000  # Increased to match red
        self.UNKNOWN_PENALTY    = 1500  # Increased

        # Center preference for survival / escape options
        self.CENTER_BONUS       = [0, 8, 16, 8, 0]

        # Lane switching / stability
        self.LANE_SWITCH_COST   = 40
        self.MOVE_MARGIN        = 60
        self.MIN_SHIFT_INTERVAL = 0.05

        # Memory durations (short = responsive)
        self.LANE_MEMORY_DUR    = 0.15
        self.EXTREME_MEMORY_DUR = 0.50

        # Extreme movement prediction
        self.EXTREME_PREDICT_FRAMES = 6.0  # Increased to predict chasing cars further into the future

        # --- Dark-state ---
        self.DARK_THRESHOLD     = 30
        self.DARK_COVERAGE_MIN  = 0.75
        self.DARK_BRAKE_DUR     = 0.30
        self.DARK_FWD_HOLD      = 1.2

        # --- Inference throttle ---
        # Keep fresh perception for survival scoring.
        self.INFER_EVERY        = 1
        self._infer_tick        = 0
        self._last_results      = None

        # --- Internal state ---
        self._last_shift_time   = 0.0
        self._last_shift_dir    = None
        self._lane_danger_until = [0.0] * 5
        self._lane_extreme_until = [0.0] * 5

        self._dark_phase        = None   # None | 'braking' | 'fwd_hold'
        self._dark_phase_start  = None

        # Previous-frame extreme positions for simple motion prediction
        self._prev_extreme_positions = {
            "cop": [],
            "chasing": [],
        }

        # --- W3 Golden Lane State ---
        self.golden_lane_target = None
        self.golden_lane_until  = 0.0
        self.GOLDEN_TRIGGER_COUNT = 3  # If 3 or more green tokens are in one lane, it's golden!
        self.GOLDEN_BONUS = 8000

    # ------------------------------------------------------------------
    # Model
    # ------------------------------------------------------------------
    def setup_model(self):
        print(f"[W2] Loading ONNX model from {self.model_path} …")
        self.model = YOLO(self.model_path)

        # Warm-up pass so the first real inference isn't slow.
        import numpy as np
        dummy = np.zeros((480, 640, 3), dtype="uint8")
        self.model(dummy, verbose=False, conf=0.9, imgsz=640)
        print("[W2] Warm-up done.")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _get_lane_at(self, x, y, cur_lane):
        if y <= self.VP_Y:
            return cur_lane
        scale = (y - self.VP_Y) / (self.ACTION_ZONE_BOT - self.VP_Y)
        lw = self.BOTTOM_LANE_WIDTH * scale
        if lw == 0:
            return cur_lane
        return cur_lane + round((x - self.VP_X) / lw)

    def _dark_coverage(self, frame):
        """
        Return the fraction (0.0-1.0) of pixels below DARK_THRESHOLD.
        Downsamples by step=4 for speed (~1/16 of pixels, still accurate).
        """
        gray   = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        sample = gray[::4, ::4]
        return float((sample < self.DARK_THRESHOLD).sum()) / sample.size

    def _is_dark_frame(self, frame):
        return self._dark_coverage(frame) >= self.DARK_COVERAGE_MIN

    def _match_prev_extreme(self, class_name, cx, cy):
        """
        Match the current extreme detection to the nearest previous detection
        of the same class to estimate velocity.
        """
        prev = self._prev_extreme_positions.get(class_name, [])
        if not prev:
            return None

        best_i = None
        best_d = None
        for i, (px, py) in enumerate(prev):
            d = (cx - px) * (cx - px) + (cy - py) * (cy - py)
            if best_d is None or d < best_d:
                best_d = d
                best_i = i

        if best_i is None:
            return None
        return prev[best_i]

    # ------------------------------------------------------------------
    # Scoring
    # ------------------------------------------------------------------
    def _compute_lane_scores(self, results, current_lane, now):
        """
        Survival-first lane utility scoring.

        Priority:
          1) cop / chasing
          2) red
          3) yellow
          4) unknown
          5) green (small reward only)
        """
        EXTREME_CLASSES = {"cop", "chasing"}

        lane_scores = [0.0] * 5
        green_counts = [0] * 5
        draw_list = []
        has_extreme = False
        current_extreme_positions = {
            "cop": [],
            "chasing": [],
        }

        if results is None or len(results) == 0 or results[0].boxes is None:
            self._prev_extreme_positions = current_extreme_positions
            return lane_scores, draw_list, has_extreme

        for box in results[0].boxes:
            x1, y1, x2, y2 = map(int, box.xyxy[0])
            class_id   = int(box.cls[0])
            class_name = self.model.names[class_id]
            conf       = float(box.conf[0])

            cx = (x1 + x2) // 2
            cy = (y1 + y2) // 2

            in_action    = self.ACTION_ZONE_TOP <= cy <= self.ACTION_ZONE_BOT
            in_lookahead = self.VP_Y <= cy < self.ACTION_ZONE_TOP

            # Always draw the player.
            if class_name == "player":
                draw_list.append(((x1, y1, x2, y2), class_name, conf,
                                  (255, 255, 255), cx, cy))
                continue

            # Color for drawing
            if class_name == "green":
                color = (0, 255, 0)
            elif class_name == "red":
                color = (0, 0, 255)
            elif class_name == "yellow":
                color = (0, 255, 255)
            elif class_name in EXTREME_CLASSES:
                color = (0, 0, 200)
            else:
                color = (0, 80, 255)

            draw_list.append(((x1, y1, x2, y2), class_name, conf, color, cx, cy))

            if not (in_action or in_lookahead):
                continue

            lane = self._get_lane_at(cx, cy, current_lane)
            if not (1 <= lane <= 5):
                continue
            idx = lane - 1

            # Stronger influence lower in the frame.
            if in_action:
                t = (cy - self.ACTION_ZONE_TOP) / max(1.0, (self.ACTION_ZONE_BOT - self.ACTION_ZONE_TOP))
                proximity = 0.55 + 0.45 * (t ** 1.8)
            else:
                proximity = 0.35

            conf_w = 0.60 + 0.40 * conf
            weight = proximity * conf_w

            if class_name == "green":
                # Small reward only; do not sacrifice safety for green.
                lane_scores[idx] += self.SCORE_GREEN * weight
                green_counts[idx] += 1

            elif class_name == "red":
                lane_scores[idx] -= self.RED_PENALTY * weight
                self._lane_danger_until[idx] = max(self._lane_danger_until[idx], now + self.LANE_MEMORY_DUR)

            elif class_name == "yellow":
                lane_scores[idx] -= self.YELLOW_PENALTY * weight
                self._lane_danger_until[idx] = max(self._lane_danger_until[idx], now + self.LANE_MEMORY_DUR)

            elif class_name == "unknown":
                # Unknown can sometimes be green, so penalize but not like red.
                lane_scores[idx] -= self.UNKNOWN_PENALTY * weight
                self._lane_danger_until[idx] = max(self._lane_danger_until[idx], now + self.LANE_MEMORY_DUR)

            elif class_name in EXTREME_CLASSES:
                has_extreme = True
                current_extreme_positions[class_name].append((cx, cy))

                # Extreme threat covers its entire bounding box width!
                l_left = self._get_lane_at(x1, cy, current_lane)
                l_right = self._get_lane_at(x2, cy, current_lane)
                
                # Ensure they are within bounds
                start_lane = max(1, min(5, l_left))
                end_lane = max(1, min(5, l_right))
                
                # If they are out of order (due to perspective), swap them
                if start_lane > end_lane:
                    start_lane, end_lane = end_lane, start_lane

                for ex_lane in range(start_lane, end_lane + 1):
                    ex_idx = ex_lane - 1
                    lane_scores[ex_idx] = min(lane_scores[ex_idx], self.SCORE_EXTREME)
                    self._lane_extreme_until[ex_idx] = max(self._lane_extreme_until[ex_idx], now + self.EXTREME_MEMORY_DUR)

                # Predict motion and mark the future lane too.
                prev = self._match_prev_extreme(class_name, cx, cy)
                if prev is not None:
                    px, py = prev
                    vx = cx - px
                    vy = cy - py
                else:
                    vx = 0
                    vy = 0

                pred_cx = int(cx + vx * self.EXTREME_PREDICT_FRAMES)
                pred_cy = int(cy + vy * self.EXTREME_PREDICT_FRAMES)
                pred_x1 = int(x1 + vx * self.EXTREME_PREDICT_FRAMES)
                pred_x2 = int(x2 + vx * self.EXTREME_PREDICT_FRAMES)

                p_left = self._get_lane_at(pred_x1, pred_cy, current_lane)
                p_right = self._get_lane_at(pred_x2, pred_cy, current_lane)
                p_start = max(1, min(5, p_left))
                p_end = max(1, min(5, p_right))
                
                if p_start > p_end:
                    p_start, p_end = p_end, p_start
                    
                for p_lane in range(p_start, p_end + 1):
                    pidx = p_lane - 1
                    self._lane_extreme_until[pidx] = max(
                        self._lane_extreme_until[pidx],
                        now + self.EXTREME_MEMORY_DUR
                    )
                    lane_scores[pidx] = min(lane_scores[pidx], self.SCORE_EXTREME)


            else:
                # Any other label behaves like unknown.
                lane_scores[idx] -= self.UNKNOWN_PENALTY * weight
                self._lane_danger_until[idx] = max(self._lane_danger_until[idx], now + self.LANE_MEMORY_DUR)

        # Save current extremes for next-frame motion estimation.
        self._prev_extreme_positions = current_extreme_positions

        # Check for Golden Lane Trigger
        for i in range(5):
            if green_counts[i] >= self.GOLDEN_TRIGGER_COUNT:
                self.golden_lane_target = i + 1
                self.golden_lane_until = now + 5.0

        return lane_scores, draw_list, has_extreme

    def _apply_temporal_memory(self, raw_scores, now):
        scores = list(raw_scores)

        for i in range(5):
            if now < self._lane_extreme_until[i]:
                scores[i] = self.SCORE_EXTREME
                continue

            if now < self._lane_danger_until[i]:
                remaining = self._lane_danger_until[i] - now
                fade = max(0.0, min(1.0, remaining / max(self.LANE_MEMORY_DUR, 0.01)))
                scores[i] -= int(120 * fade)

        return scores

    # ------------------------------------------------------------------
    # Decision
    # ------------------------------------------------------------------
    def _decide_shift(self, lane_scores, current_lane, now):
        """
        Survival-first planner:
          - extreme lanes are escaped immediately
          - otherwise, move only when a target lane is meaningfully safer
          - smooth lane changes are preserved by only shifting one lane per action
        """
        cur_idx = current_lane - 1
        cur_score = lane_scores[cur_idx]

        if self.shift_in_progress:
            return None

        if now - self._last_shift_time < self.MIN_SHIFT_INTERVAL:
            return None

        def adjusted_score(i):
            if lane_scores[i] <= self.SCORE_EXTREME + 100:
                return self.SCORE_EXTREME  # Extreme threat overrides everything
                
            score = lane_scores[i] + self.CENTER_BONUS[i] - abs(i - cur_idx) * self.LANE_SWITCH_COST
            if self.golden_lane_target == (i + 1) and now < self.golden_lane_until:
                score += self.GOLDEN_BONUS
            return score

        adj_scores = [adjusted_score(i) for i in range(5)]
        best_idx = max(range(5), key=lambda i: adj_scores[i])

        # Emergency if current lane is extreme or clearly unsafe.
        emergency = (cur_score == self.SCORE_EXTREME) or (cur_score < -900)

        if emergency:
            if best_idx == cur_idx:
                # If current lane is blocked but best is still current due to equal scores,
                # pick the safest adjacent lane.
                candidates = []
                if cur_idx - 1 >= 0:
                    candidates.append(cur_idx - 1)
                if cur_idx + 1 <= 4:
                    candidates.append(cur_idx + 1)
                if candidates:
                    best_idx = max(candidates, key=lambda i: adj_scores[i])

            if best_idx == cur_idx:
                return None

            direction = 'L' if best_idx < cur_idx else 'R'
            print(f"[W2][Escape] L{current_lane}(s={cur_score:.1f}) -> L{best_idx+1}(s={lane_scores[best_idx]:.1f})")
            self._last_shift_time = now
            self._last_shift_dir = direction
            return direction

        # Normal behavior: only move if another lane is clearly safer.
        cur_adj = adj_scores[cur_idx]
        best_adj = adj_scores[best_idx]

        if best_idx != cur_idx and best_adj > cur_adj + self.MOVE_MARGIN:
            # Move one step toward the best lane, keeping shifts smooth.
            step_idx = cur_idx - 1 if best_idx < cur_idx else cur_idx + 1
            if not (0 <= step_idx <= 4):
                return None

            # Don't step directly into a blocked lane if an alternate adjacent lane is safer.
            if lane_scores[step_idx] == self.SCORE_EXTREME:
                alt = []
                if cur_idx - 1 >= 0:
                    alt.append(cur_idx - 1)
                if cur_idx + 1 <= 4:
                    alt.append(cur_idx + 1)
                safe_alts = [i for i in alt if lane_scores[i] != self.SCORE_EXTREME]
                if safe_alts:
                    step_idx = max(safe_alts, key=lambda i: adj_scores[i])
                else:
                    return None

            direction = 'L' if step_idx < cur_idx else 'R'
            print(f"[W2][Move] L{current_lane}(s={cur_score:.1f}) -> L{step_idx+1}(s={lane_scores[step_idx]:.1f})")
            self._last_shift_time = now
            self._last_shift_dir = direction
            return direction

        return None

    # ------------------------------------------------------------------
    # HUD
    # ------------------------------------------------------------------
    def _draw_hud(self, frame, lane_scores, current_lane, dark_phase):
        fh, fw = frame.shape[:2]

        cv2.line(frame, (0, self.ACTION_ZONE_TOP), (fw, self.ACTION_ZONE_TOP), (80, 80, 80), 1)
        cv2.line(frame, (0, self.ACTION_ZONE_BOT), (fw, self.ACTION_ZONE_BOT), (80, 80, 80), 1)
        cv2.line(frame, (0, self.VP_Y), (fw, self.VP_Y), (40, 40, 80), 1)

        for offset in range(-2, 4):
            bnd = offset - 0.5
            bot_x = int(self.VP_X + bnd * self.BOTTOM_LANE_WIDTH)
            sc    = (self.ACTION_ZONE_TOP - self.VP_Y) / (self.ACTION_ZONE_BOT - self.VP_Y)
            top_x = int(self.VP_X + bnd * self.BOTTOM_LANE_WIDTH * sc)
            cv2.line(frame, (top_x, self.ACTION_ZONE_TOP), (bot_x, self.ACTION_ZONE_BOT), (50, 50, 50), 1)

        for i, s in enumerate(lane_scores):
            al  = i + 1
            off = al - current_lane
            hx  = max(0, min(fw - 70, int(self.VP_X + off * self.BOTTOM_LANE_WIDTH - 18)))
            hy  = self.ACTION_ZONE_BOT - 8

            if s == self.SCORE_EXTREME:
                clr, lbl = (0, 0, 255), f"L{al}:EXT"
            elif self.golden_lane_target == al and time.time() < self.golden_lane_until:
                clr, lbl = (0, 215, 255), f"L{al}:GLD"
            elif s > 0:
                clr, lbl = (0, 255, 0), f"L{al}:{s:+.0f}"
            elif s < 0:
                clr, lbl = (0, 80, 255), f"L{al}:{s:+.0f}"
            else:
                clr, lbl = (180, 180, 180), f"L{al}: 0"

            cv2.putText(frame, lbl, (hx, hy), cv2.FONT_HERSHEY_SIMPLEX, 0.38, clr, 2)

        cv2.putText(frame, f"[L{current_lane}]",
                    (int(self.VP_X - 18), self.ACTION_ZONE_BOT - 25),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 2)

        if dark_phase == 'braking':
            cv2.putText(frame, "DARK — BRAKING", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
        elif dark_phase == 'fwd_hold':
            cv2.putText(frame, "DARK CLR — FWD HOLD", (10, 30),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 200, 255), 2)

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def processing_task(self):
        with self.data_lock:
            front_frame  = self.shared_data['latest_front_frame']
            current_lane = self.shared_data['current_lane']

        if front_frame is None:
            return

        now = time.time()
        coverage = self._dark_coverage(front_frame)
        full_dark    = coverage >= self.DARK_COVERAGE_MIN
        partial_dark = (coverage >= 0.1) and not full_dark

        # Dark state machine
        if partial_dark and self._dark_phase is None:
            print(f"[W2][Dark] Partial dark ({coverage:.0%}) — glitch, staying forward.")
            with self.data_lock:
                self.shared_data['current_accel'] = 1.0

        if full_dark and self._dark_phase is None:
            self._dark_phase       = 'braking'
            self._dark_phase_start = now
            print(f"[W2][Dark] Full dark ({coverage:.0%}) — backward pulse.")
            with self.data_lock:
                self.shared_data['current_accel'] = -1.0

        if self._dark_phase == 'braking':
            if now - self._dark_phase_start >= self.DARK_BRAKE_DUR:
                self._dark_phase       = 'fwd_hold'
                self._dark_phase_start = now
                print("[W2][Dark] Brake done — forward hold.")
                with self.data_lock:
                    self.shared_data['current_accel'] = 1.0

            disp = front_frame.copy()
            self._draw_hud(disp, [self.SCORE_CLEAR] * 5, current_lane, 'braking')
            cv2.imshow("W2 - Driver", cv2.resize(disp, (640, 480)))
            cv2.waitKey(1)
            return

        if self._dark_phase == 'fwd_hold':
            if now - self._dark_phase_start >= self.DARK_FWD_HOLD:
                self._dark_phase = None
                print("[W2][Dark] Hold done — normal.")
            else:
                with self.data_lock:
                    self.shared_data['current_accel'] = 1.0
                disp = front_frame.copy()
                self._draw_hud(disp, [self.SCORE_CLEAR] * 5, current_lane, 'fwd_hold')
                cv2.imshow("W2 - Driver", cv2.resize(disp, (640, 480)))
                cv2.waitKey(1)
                return

        # YOLO inference (fresh every frame)
        annotated = front_frame.copy()

        self._infer_tick += 1
        if self._infer_tick >= self.INFER_EVERY or self._last_results is None:
            self._infer_tick = 0
            self._last_results = self.model(
                front_frame,
                verbose=False,
                conf=0.22,
                imgsz=640,
            )

        results = self._last_results

        # Scoring
        raw_scores, draw_list, _ = self._compute_lane_scores(results, current_lane, now)
        lane_scores = self._apply_temporal_memory(raw_scores, now)

        # Keep acceleration forward in normal driving
        with self.data_lock:
            if self.shared_data['current_accel'] != 1.0:
                self.shared_data['current_accel'] = 1.0

        # Decision
        direction = self._decide_shift(lane_scores, current_lane, now)
        if direction == 'L':
            self.shift_L()
        elif direction == 'R':
            self.shift_R()

        # Draw detections
        fh, fw = annotated.shape[:2]
        for (x1, y1, x2, y2), cname, conf, color, cx, cy in draw_list:
            cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
            cv2.putText(annotated, f"{cname} {conf:.2f}",
                        (x1, max(y1 - 8, 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.4, color, 1)
            if cname == "player":
                cv2.line(annotated, (cx, 0), (cx, fh), (255, 255, 255), 1)
                cv2.line(annotated, (0, cy), (fw, cy), (255, 255, 255), 1)

        self._draw_hud(annotated, lane_scores, current_lane, self._dark_phase)
        cv2.imshow("W2 - Driver", cv2.resize(annotated, (640, 480)))
        cv2.waitKey(1)


if __name__ == '__main__':
    driver = DriverW3(model_path="best.onnx")
    driver.start()
