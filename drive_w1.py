from drive import BaseDriver
import cv2
from ultralytics import YOLO

class DriverW1(BaseDriver):
    def __init__(self, model_path="best.onnx"):
        super().__init__(model_path=model_path)

    def setup_model(self):
        print(f"Loading optimized ONNX model from {self.model_path}...")
        self.model = YOLO(self.model_path)

    def processing_task(self):
        with self.data_lock:
            front_frame = self.shared_data['latest_front_frame']
        
        if front_frame is not None:
            frame_to_process = front_frame.copy()
            
            # Using conf=0.1 to match previous settings
            results = self.model(frame_to_process, verbose=False, conf=0.1)
            
            annotated_frame = results[0].plot()
            
            for box in results[0].boxes:
                class_id = int(box.cls[0])
                class_name = self.model.names[class_id]
                conf = float(box.conf[0])
                print(f"Detected {class_name} with confidence {conf:.2f}")

            cv2.imshow("YOLO Detections - Version 1", cv2.resize(annotated_frame, (640, 480)))
            cv2.waitKey(1)

if __name__ == '__main__':
    driver = DriverW1(model_path="best.onnx")
    driver.start()
