import socket
import threading
import struct
import cv2
import numpy as np
import time
import keyboard
import select
import ctypes
from ultralytics import YOLO

# Initialize custom trained YOLO model
print("Loading custom YOLO model...")
yolo_model = YOLO('best.pt')

# ---------------------------------------------------------
# Configuration
# ---------------------------------------------------------
CAMERA_HOST = '127.0.0.1'
FRONT_CAMERA_PORT = 8080
BACK_CAMERA_PORT = 8082
CONTROL_HOST = '127.0.0.1'
CONTROL_PORT = 8081

# Shared Resources with Mutex Lock for Concurrency
shared_data = {
    'latest_front_frame': None,
    'latest_back_frame': None,
    'steering_input' : 0.0,
    'acceleration_input' : 0.0,
    'current_lane': 3,
    'current_accel': 1.0,
    'steering_queue': []  # elements are: [steering_value, duration_seconds]
}
data_lock = threading.RLock()
is_running = True

# Mock movement state tracking
mock_state = {
    'start_time': None
}

# ---------------------------------------------------------
# Real-Time Scheduling Framework (Do not change this in your code)
# ---------------------------------------------------------
class TaskPriority:
    HIGH = 1
    MEDIUM = 2
    LOW = 3

class RTTask(threading.Thread):
    """
    Real-Time Task implementing:
    - Concurrency (inherits threading.Thread)
    - Task Period (enforced in run loop)
    - Task Priority (logical priority assigned)
    """
    def __init__(self, name, period, priority, execute_func):
        super().__init__()
        self.name = name
        self.period = period
        self.priority = priority
        self.execute_func = execute_func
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
        except Exception as e:
            pass

        while is_running:
            start_time = time.time()
            self.execute_func()
            exec_time = time.time() - start_time
            sleep_time = self.period - exec_time
            
            if sleep_time > 0:
                time.sleep(sleep_time)

# ---------------------------------------------------------
# Network Connection Setup (Do not change this in your code)
# ---------------------------------------------------------
front_camera_sock = None
back_camera_sock = None
control_conn = None

def setup_cameras():
    global front_camera_sock, back_camera_sock
    
    print("Connecting to Cameras...")
    front_connected = False
    back_connected = False
    
    while is_running and not (front_connected and back_connected):
        if not front_connected:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(1.0)
                s.connect((CAMERA_HOST, FRONT_CAMERA_PORT))
                front_camera_sock = s
                print("Connected to Front Camera successfully.")
                front_connected = True
            except Exception:
                pass
                
        if not back_connected:
            try:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.settimeout(1.0)
                s.connect((CAMERA_HOST, BACK_CAMERA_PORT))
                back_camera_sock = s
                print("Connected to Back Camera successfully.")
                back_connected = True
            except Exception:
                pass
                
        if not (front_connected and back_connected):
            time.sleep(1)

def setup_control_server():
    global control_conn
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind((CONTROL_HOST, CONTROL_PORT))
    server_sock.listen()
    server_sock.settimeout(1.0)
    print(f"Control server listening on {CONTROL_HOST}:{CONTROL_PORT}")
    
    while is_running:
        try:
            conn, addr = server_sock.accept()
            print(f"Control client connected from {addr}")
            control_conn = conn
            break
        except socket.timeout:
            continue

# ---------------------------------------------------------
# Task Implementations (This is where you write your tasks)
# ---------------------------------------------------------

def read_single_camera(sock, window_name, data_key):
    #This function reads the latest frame from the camera socket and stores it in the shared data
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
        while len(received_bytes) < image_length and is_running:
            packet = sock.recv(image_length - len(received_bytes))
            if not packet:
                break
            received_bytes += packet
            
        if len(received_bytes) == image_length:
            latest_frame_data = received_bytes
            
        while is_running:
            readable, _, _ = select.select([sock], [], [], 0.0)
            if not readable:
                break
                
            sock.settimeout(1.0)
            length_bytes = sock.recv(4)
            if not length_bytes:
                return
            image_length = int.from_bytes(length_bytes, 'little')
            received_bytes = b''
            while len(received_bytes) < image_length and is_running:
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
                with data_lock:
                    shared_data[data_key] = frame
                
                # You may disable this if you don't need to display the frames / This could effect the fps
                frame_resized = cv2.resize(frame, (640, 480))
                cv2.imshow(window_name, frame_resized)
                cv2.waitKey(1)
                
    except Exception as e:
        pass

def read_front_camera_task():
    read_single_camera(front_camera_sock, "Front Camera", 'latest_front_frame')

def read_back_camera_task():
    read_single_camera(back_camera_sock, "Back Camera", 'latest_back_frame')

def processing_task():
    #This is where you write your image processing code to decide how to control the car
    #You can use libraries like OpenCV to process the image
    #There is no limtation to the complexity of the processing task, you can use any libraries you want
    #Remember to use the shared_data to get the latest frame
    with data_lock:
        front_frame = shared_data['latest_front_frame']
    
    if front_frame is not None:
        # Make a copy to avoid modifying the original frame while it's being accessed elsewhere
        frame_to_process = front_frame.copy()
        
        # Run YOLO inference with a lower confidence threshold for testing
        results = yolo_model(frame_to_process, verbose=False, conf=0.1)
        
        # Draw bounding boxes (annotated frame)
        annotated_frame = results[0].plot()
        
        # Log detections
        for box in results[0].boxes:
            class_id = int(box.cls[0])
            class_name = yolo_model.names[class_id]
            conf = float(box.conf[0])
            print(f"Detected {class_name} with confidence {conf:.2f}")

        # Display the annotated frame
        cv2.imshow("YOLO Detections", annotated_frame)
        cv2.waitKey(1)


def shift_L():
    """
    Shifts one lane to the left.
    """
    with data_lock:
        if shared_data['current_lane'] > 1:
            shared_data['current_lane'] -= 1
            shared_data['steering_queue'].append((-1.0, 0.2))  # Pulse Left
            shared_data['steering_queue'].append((0.0, 0.3))   # Neutral Rest
            print(f"[Controls] Enqueued Left shift. Tracked lane is now {shared_data['current_lane']}.")
        else:
            print("[Controls] Left shift requested, but already in leftmost lane 1.")

def shift_R():
    """
    Shifts one lane to the right.
    """
    with data_lock:
        if shared_data['current_lane'] < 5:
            shared_data['current_lane'] += 1
            shared_data['steering_queue'].append((1.0, 0.2))   # Pulse Right
            shared_data['steering_queue'].append((0.0, 0.3))   # Neutral Rest
            print(f"[Controls] Enqueued Right shift. Tracked lane is now {shared_data['current_lane']}.")
        else:
            print("[Controls] Right shift requested, but already in rightmost lane 5.")

def shift_F():
    """
    Sets acceleration input to forward/speed up.
    """
    with data_lock:
        shared_data['current_accel'] = 1.0
        print("[Controls] Acceleration state set to FORWARD (1.0).")

def shift_B():
    """
    Sets acceleration input to reverse/braking.
    """
    with data_lock:
        shared_data['current_accel'] = -1.0
        print("[Controls] Acceleration state set to REVERSE/BRAKE (-1.0).")


def goto_lane(target_lane):
    """
    Moves the car from the current lane to the target lane (1 to 5).
    """
    target_lane = max(1, min(5, target_lane))
    with data_lock:
        current_lane = shared_data['current_lane']
        diff = target_lane - current_lane
        if diff > 0:
            print(f"[Controls] goto_lane({target_lane}) requested from lane {current_lane}. Enqueuing {diff} Right shifts.")
            for _ in range(diff):
                shift_R()
        elif diff < 0:
            print(f"[Controls] goto_lane({target_lane}) requested from lane {current_lane}. Enqueuing {abs(diff)} Left shifts.")
            for _ in range(abs(diff)):
                shift_L()
        else:
            print(f"[Controls] goto_lane({target_lane}) requested, but already in lane {current_lane}.")


def send_controls_task():
    #This is where you send the control commands to the car using the control_conn
    global control_conn
    if control_conn is None:
        mock_state['start_time'] = None
        if hasattr(send_controls_task, "current_pulse"):
            send_controls_task.current_pulse = None
            send_controls_task.last_run_time = None
            if hasattr(send_controls_task, "initialized_mock"):
                delattr(send_controls_task, "initialized_mock")
        return
    
    # Track time between executions
    now = time.time()
    if not hasattr(send_controls_task, "last_run_time") or send_controls_task.last_run_time is None:
        send_controls_task.last_run_time = now
        send_controls_task.current_pulse = None
        
    dt = now - send_controls_task.last_run_time
    send_controls_task.last_run_time = now

    with data_lock:
        steering_queue = shared_data['steering_queue']
        acceleration_input = shared_data['current_accel']
        current_lane = shared_data['current_lane']

        # Populate queue dynamically if empty to maintain the mock sequence
        if len(steering_queue) == 0 and send_controls_task.current_pulse is None:
            if not hasattr(send_controls_task, "initialized_mock"):
                send_controls_task.initialized_mock = True
                print("[Mock Sequence] Connection established. Initiating sequence: 2 rights.")
                shift_R()
                shift_R()
            else:
                # If we are in lane 4 or 5, we need to go left (3 lefts)
                if current_lane >= 4:
                    print(f"[Mock Sequence] Lane is {current_lane}. Enqueuing 3 lefts.")
                    shift_L()
                    shift_L()
                    shift_L()
                # If we are in lane 1 or 2, we need to go right (3 rights)
                elif current_lane <= 2:
                    print(f"[Mock Sequence] Lane is {current_lane}. Enqueuing 3 rights.")
                    shift_R()
                    shift_R()
                    shift_R()
                else:
                    # Default fallback
                    print(f"[Mock Sequence] Lane is {current_lane}. Defaulting: Enqueuing 3 lefts.")
                    shift_L()
                    shift_L()
                    shift_L()

        # Process active steering pulse
        if send_controls_task.current_pulse is not None:
            steering_val, remaining_time = send_controls_task.current_pulse
            remaining_time -= dt
            if remaining_time <= 0:
                send_controls_task.current_pulse = None
            else:
                send_controls_task.current_pulse = (steering_val, remaining_time)

        # If no active pulse, pop the next one from the queue
        if send_controls_task.current_pulse is None and len(steering_queue) > 0:
            steering_val, duration = steering_queue.pop(0)
            send_controls_task.current_pulse = (steering_val, duration)
            print(f"[Executor] Executing pulse: steering={steering_val:.1f} for {duration}s. Pending in queue: {len(steering_queue)}")

        # Determine final steering value
        if send_controls_task.current_pulse is not None:
            steering_input = send_controls_task.current_pulse[0]
        else:
            steering_input = 0.0

    try:
        # Pack and send the control command
        data = struct.pack('ff', steering_input, acceleration_input)
        control_conn.sendall(data)
    except Exception as e:
        print(f"Control send error: {e}")
        control_conn = None
        mock_state['start_time'] = None
        send_controls_task.current_pulse = None
        send_controls_task.last_run_time = None
        if hasattr(send_controls_task, "initialized_mock"):
            delattr(send_controls_task, "initialized_mock")


# ---------------------------------------------------------
# Main (Scheduler Initialization)
# ---------------------------------------------------------
if __name__ == '__main__':
    print("Initializing RTSE Sample Drive...")
    
    # Initialize network connections
    threading.Thread(target=setup_control_server, daemon=True).start()
    threading.Thread(target=setup_cameras, daemon=True).start()
    
    print("\n--- Starting Real-Time Tasks (awaiting connections dynamically) ---\n")
    
    # This is where you define tasks with explicit Scheduling parameters (Concurrency, Priority, Period)
    # Period refers to the period of execution of the task in seconds
    # Priority refers to the priority of the task, higher priority means higher priority
    # Concurrency refers to the number of instances of the task that can run at the same time
    t_front_camera = RTTask("ReadFrontCamera", period=0.005, priority=TaskPriority.HIGH, execute_func=read_front_camera_task)
    t_back_camera = RTTask("ReadBackCamera", period=0.005, priority=TaskPriority.HIGH, execute_func=read_back_camera_task)
    t_processing = RTTask("Processing", period=0.005, priority=TaskPriority.MEDIUM, execute_func=processing_task)
    t_controls = RTTask("SendControls", period=0.005, priority=TaskPriority.HIGH, execute_func=send_controls_task)
    
    # Start tasks to run concurrently
    t_front_camera.start()
    t_back_camera.start()
    t_processing.start()
    t_controls.start()
    
    try:
        # You need this to keep the main thread alive, otherwise the program will exit immediately
        while is_running:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nKeyboard Interrupt detected. Stopping system...")
        is_running = False

    # This is to make sure that the tasks are terminated cleanly
    t_front_camera.join()
    t_back_camera.join()
    t_processing.join()
    t_controls.join()
    
    # This is to close all the connections
    if front_camera_sock:
        front_camera_sock.close()
    if back_camera_sock:
        back_camera_sock.close()
    if control_conn:
        control_conn.close()
    cv2.destroyAllWindows()
    print("System terminated cleanly.")
