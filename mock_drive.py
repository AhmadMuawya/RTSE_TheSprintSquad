"""
mock_drive.py - Rapid lane shift stress tester.
No YOLO, no detection. Just slams through all 5 lanes as fast as possible
to verify the control connection and steering response time.

Pattern: 1 → 2 → 3 → 4 → 5 → 4 → 3 → 2 → 1 → repeat
"""
from drive import BaseDriver
import time
import threading


class MockDriver(BaseDriver):
    def __init__(self):
        super().__init__(model_path=None)
        self._mock_thread = None

    def setup_model(self):
        # No model needed for mock driving
        print("[MockDriver] No model loaded - pure steering test mode.")

    def processing_task(self):
        # No processing - skip detection entirely
        pass

    def _mock_shift_loop(self):
        """
        Waits for control connection, then rapidly bounces
        the car from lane 1 → 5 → 1 continuously.
        Each shift is separated by 0.6s to allow the pulse
        to complete (0.2s active + 0.3s neutral + 0.1s buffer).
        """
        print("[MockDriver] Waiting for control connection before starting shifts...")
        while self.is_running and self.control_conn is None:
            time.sleep(0.2)

        print("[MockDriver] Control connected! Starting rapid lane shift test...")
        print("[MockDriver] Pattern: Lane 1 → 5 → 1 → repeat. Press Ctrl+C to stop.\n")

        # Start from lane 3 (default), go to lane 1 first
        self.goto_lane(1)
        time.sleep(1.5)  # Let the queue drain

        while self.is_running:
            # Sweep right: lane 1 → 5
            for lane in range(2, 6):
                if not self.is_running:
                    break
                print(f"[MockDriver] → Shifting to Lane {lane}")
                self.goto_lane(lane)
                # Wait long enough for the steering pulse to execute
                # Each lane shift = 0.2s pulse + 0.3s neutral = 0.5s minimum
                time.sleep(0.7)

            # Sweep left: lane 5 → 1
            for lane in range(4, 0, -1):
                if not self.is_running:
                    break
                print(f"[MockDriver] ← Shifting to Lane {lane}")
                self.goto_lane(lane)
                time.sleep(0.7)

    def start(self):
        """Override start to launch the mock shift loop as a background thread."""
        import socket
        import cv2
        from drive import RTTask, TaskPriority

        self.setup_model()
        threading.Thread(target=self.setup_control_server, daemon=True).start()
        threading.Thread(target=self.setup_cameras, daemon=True).start()

        t_front = RTTask("ReadFrontCamera", 0.005, TaskPriority.HIGH,  self.read_front_camera_task, self)
        t_back  = RTTask("ReadBackCamera",  0.005, TaskPriority.HIGH,  self.read_back_camera_task,  self)
        t_proc  = RTTask("Processing",      0.005, TaskPriority.MEDIUM, self.processing_task,       self)
        t_ctrl  = RTTask("SendControls",    0.005, TaskPriority.HIGH,  self.send_controls_task,     self)

        t_front.start()
        t_back.start()
        t_proc.start()
        t_ctrl.start()

        # Launch the mock shift sequence in a background thread
        self._mock_thread = threading.Thread(target=self._mock_shift_loop, daemon=True)
        self._mock_thread.start()

        print("\n=== MockDriver Running — Ctrl+C to stop ===\n")
        try:
            while self.is_running:
                time.sleep(0.1)
        except KeyboardInterrupt:
            print("\n[MockDriver] Stopping...")
            self.is_running = False

        t_front.join()
        t_back.join()
        t_proc.join()
        t_ctrl.join()

        if self.front_camera_sock: self.front_camera_sock.close()
        if self.back_camera_sock:  self.back_camera_sock.close()
        if self.control_conn:      self.control_conn.close()


if __name__ == '__main__':
    driver = MockDriver()
    driver.start()
