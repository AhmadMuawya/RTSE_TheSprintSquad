import socket
import threading
import struct
import cv2
import numpy as np
import time
import keyboard
import select
import ctypes

class TaskPriority:
    HIGH = 1
    MEDIUM = 2
    LOW = 3

class RTTask(threading.Thread):
    def __init__(self, name, period, priority, execute_func, driver_instance):
        super().__init__()
        self.name = name
        self.period = period
        self.priority = priority
        self.execute_func = execute_func
        self.driver = driver_instance
        self.daemon = True

    def run(self):
        print(f"[{self.name}] Started | Period: {self.period}s | Priority: {self.priority}")
        try:
            handle = ctypes.windll.kernel32.GetCurrentThread()
            if self.priority == TaskPriority.HIGH:
                ctypes.windll.kernel32.SetThreadPriority(handle, 2)
            elif self.priority == TaskPriority.MEDIUM:
                ctypes.windll.kernel32.SetThreadPriority(handle, 0)
            elif self.priority == TaskPriority.LOW:
                ctypes.windll.kernel32.SetThreadPriority(handle, -2)
        except Exception:
            pass

        while self.driver.is_running:
            start_time = time.time()
            self.execute_func()
            exec_time = time.time() - start_time
            sleep_time = self.period - exec_time
            
            if sleep_time > 0:
                time.sleep(sleep_time)


class BaseDriver:
    def __init__(self, model_path="best.pt"):
        self.CAMERA_HOST = '127.0.0.1'
        self.FRONT_CAMERA_PORT = 8080
        self.BACK_CAMERA_PORT = 8082
        self.CONTROL_HOST = '127.0.0.1'
        self.CONTROL_PORT = 8081

        self.front_camera_sock = None
        self.back_camera_sock = None
        self.control_conn = None

        self.shared_data = {
            'latest_front_frame': None,
            'latest_back_frame': None,
            'current_lane': 3,
            'target_lane': 3,
            'current_accel': 1.0,
            'steering_queue': []
        }
        self.shift_in_progress = False
        self.data_lock = threading.RLock()
        self.is_running = True
        self.model_path = model_path
        self.model = None

    def setup_model(self):
        # To be overwritten by children if they want to load a model
        pass

    def setup_cameras(self):
        print("Connecting to Cameras...")
        front_connected = False
        back_connected = False
        
        while self.is_running and not (front_connected and back_connected):
            if not front_connected:
                try:
                    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    s.settimeout(1.0)
                    s.connect((self.CAMERA_HOST, self.FRONT_CAMERA_PORT))
                    self.front_camera_sock = s
                    print("Connected to Front Camera successfully.")
                    front_connected = True
                except Exception:
                    pass
                    
            if not back_connected:
                try:
                    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                    s.settimeout(1.0)
                    s.connect((self.CAMERA_HOST, self.BACK_CAMERA_PORT))
                    self.back_camera_sock = s
                    print("Connected to Back Camera successfully.")
                    back_connected = True
                except Exception:
                    pass
                    
            if not (front_connected and back_connected):
                time.sleep(1)

    def setup_control_server(self):
        server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server_sock.bind((self.CONTROL_HOST, self.CONTROL_PORT))
        server_sock.listen()
        server_sock.settimeout(1.0)
        print(f"Control server listening on {self.CONTROL_HOST}:{self.CONTROL_PORT}")
        
        while self.is_running:
            try:
                conn, addr = server_sock.accept()
                print(f"Control client connected from {addr}")
                self.control_conn = conn
                break
            except socket.timeout:
                continue

    def read_single_camera(self, sock, window_name, data_key):
        if sock is None:
            return
            
        try:
            latest_frame_data = None
            sock.settimeout(None)
            length_bytes = sock.recv(4)
            if not length_bytes:
                return
                
            image_length = int.from_bytes(length_bytes, 'little')
            received_bytes = b''
            while len(received_bytes) < image_length and self.is_running:
                packet = sock.recv(image_length - len(received_bytes))
                if not packet:
                    break
                received_bytes += packet
                
            if len(received_bytes) == image_length:
                latest_frame_data = received_bytes
                
            while self.is_running:
                readable, _, _ = select.select([sock], [], [], 0.0)
                if not readable:
                    break
                    
                sock.settimeout(1.0)
                length_bytes = sock.recv(4)
                if not length_bytes:
                    return
                image_length = int.from_bytes(length_bytes, 'little')
                received_bytes = b''
                while len(received_bytes) < image_length and self.is_running:
                    packet = sock.recv(image_length - len(received_bytes))
                    if not packet:
                        break
                    received_bytes += packet
                    
                if len(received_bytes) == image_length:
                    latest_frame_data = received_bytes
                    
            if latest_frame_data is not None:
                np_arr = np.frombuffer(latest_frame_data, np.uint8)
                frame = cv2.imdecode(np_arr, cv2.IMREAD_COLOR)
                if frame is not None:
                    with self.data_lock:
                        self.shared_data[data_key] = frame
                    
        except Exception:
            pass

    def read_front_camera_task(self):
        self.read_single_camera(self.front_camera_sock, "Front Camera", 'latest_front_frame')

    def read_back_camera_task(self):
        self.read_single_camera(self.back_camera_sock, "Back Camera", 'latest_back_frame')

    def processing_task(self):
        # To be overwritten by children
        with self.data_lock:
            front_frame = self.shared_data['latest_front_frame']
        
        if front_frame is not None:
            cv2.imshow("Processing View", cv2.resize(front_frame.copy(), (640, 480)))
            cv2.waitKey(1)

    def shift_L(self):
        with self.data_lock:
            if self.shift_in_progress:
                return False
                
            if self.shared_data['target_lane'] > 1:
                self.shared_data['target_lane'] -= 1
                self.shift_in_progress = True
                self.shared_data['steering_queue'].append((-1.0, 0.2))  # Pulse Left
                self.shared_data['steering_queue'].append((0.0, 0.3))   # Neutral Rest
                print(f"[Controls] Enqueued Left shift. Target lane is now {self.shared_data['target_lane']}.")
                return True
        return False

    def shift_R(self):
        with self.data_lock:
            if self.shift_in_progress:
                return False
                
            if self.shared_data['target_lane'] < 5:
                self.shared_data['target_lane'] += 1
                self.shift_in_progress = True
                self.shared_data['steering_queue'].append((1.0, 0.2))   # Pulse Right
                self.shared_data['steering_queue'].append((0.0, 0.3))   # Neutral Rest
                print(f"[Controls] Enqueued Right shift. Target lane is now {self.shared_data['target_lane']}.")
                return True
        return False

    def shift_F(self):
        with self.data_lock:
            self.shared_data['current_accel'] = 1.0
            print("[Controls] Acceleration state set to FORWARD (1.0).")

    def shift_B(self):
        with self.data_lock:
            self.shared_data['current_accel'] = -1.0
            print("[Controls] Acceleration state set to REVERSE/BRAKE (-1.0).")

    def goto_lane(self, target_lane):
        target_lane = max(1, min(5, target_lane))
        with self.data_lock:
            if self.shift_in_progress:
                return False
                
            current = self.shared_data['current_lane']
            if target_lane > current:
                return self.shift_R()
            elif target_lane < current:
                return self.shift_L()
        return False

    def send_controls_task(self):
        if self.control_conn is None:
            if hasattr(self, "current_pulse"):
                self.current_pulse = None
                self.last_run_time = None
            return
        
        now = time.time()
        if not hasattr(self, "last_run_time") or self.last_run_time is None:
            self.last_run_time = now
            self.current_pulse = None
            
        dt = now - self.last_run_time
        self.last_run_time = now

        with self.data_lock:
            steering_queue = self.shared_data['steering_queue']
            acceleration_input = self.shared_data['current_accel']

            if self.current_pulse is not None:
                steering_val, remaining_time = self.current_pulse
                remaining_time -= dt
                if remaining_time <= 0:
                    self.current_pulse = None
                else:
                    self.current_pulse = (steering_val, remaining_time)

            if self.current_pulse is None and len(steering_queue) > 0:
                steering_val, duration = steering_queue.pop(0)
                self.current_pulse = (steering_val, duration)
                print(f"[Executor] Executing pulse: steering={steering_val:.1f} for {duration}s.")

            if self.shift_in_progress and self.current_pulse is None and len(steering_queue) == 0:
                self.shared_data['current_lane'] = self.shared_data['target_lane']
                self.shift_in_progress = False
                print(f"[Controls] Shift complete. Physically arrived in L{self.shared_data['current_lane']}.")

            if self.current_pulse is not None:
                steering_input = self.current_pulse[0]
            else:
                steering_input = 0.0

        try:
            data = struct.pack('ff', steering_input, acceleration_input)
            self.control_conn.sendall(data)
        except Exception as e:
            print(f"Control send error: {e}")
            self.control_conn = None
            self.current_pulse = None
            self.last_run_time = None

    def start(self):
        self.setup_model()
        threading.Thread(target=self.setup_control_server, daemon=True).start()
        threading.Thread(target=self.setup_cameras, daemon=True).start()
        
        t_front = RTTask("ReadFrontCamera", 0.005, TaskPriority.HIGH, self.read_front_camera_task, self)
        t_back = RTTask("ReadBackCamera", 0.005, TaskPriority.HIGH, self.read_back_camera_task, self)
        t_proc = RTTask("Processing", 0.03, TaskPriority.MEDIUM, self.processing_task, self)
        t_ctrl = RTTask("SendControls", 0.005, TaskPriority.HIGH, self.send_controls_task, self)
        
        t_front.start()
        t_back.start()
        t_proc.start()
        t_ctrl.start()
        
        try:
            print("\n=== Driver Initialized ===")
            while self.is_running:
                if keyboard.is_pressed('1'): self.goto_lane(1); time.sleep(0.3)
                elif keyboard.is_pressed('2'): self.goto_lane(2); time.sleep(0.3)
                elif keyboard.is_pressed('3'): self.goto_lane(3); time.sleep(0.3)
                elif keyboard.is_pressed('4'): self.goto_lane(4); time.sleep(0.3)
                elif keyboard.is_pressed('5'): self.goto_lane(5); time.sleep(0.3)
                elif keyboard.is_pressed('l'): self.shift_L(); time.sleep(0.3)
                elif keyboard.is_pressed('r'): self.shift_R(); time.sleep(0.3)
                elif keyboard.is_pressed('f'): self.shift_F(); time.sleep(0.3)
                elif keyboard.is_pressed('b'): self.shift_B(); time.sleep(0.3)
                time.sleep(0.05)
        except KeyboardInterrupt:
            self.is_running = False

        t_front.join()
        t_back.join()
        t_proc.join()
        t_ctrl.join()
        
        if self.front_camera_sock: self.front_camera_sock.close()
        if self.back_camera_sock: self.back_camera_sock.close()
        if self.control_conn: self.control_conn.close()
        cv2.destroyAllWindows()
