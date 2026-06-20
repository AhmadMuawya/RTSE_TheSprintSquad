import os
import yaml
from ultralytics import YOLO
import shutil

# Configuration
DATASET_DIR = os.path.abspath("dataset")
YAML_PATH = "dataset.yaml"

def create_yaml():
    data_config = {
        "path": DATASET_DIR,
        "train": "images/train",
        "val": "images/val",
        "names": {
            0: "red",
            1: "green",
            2: "yellow",
            3: "unkown",
            4: "h8man2",
            5: "36254",
            6: "streetlights"
        }
    }
    
    with open(YAML_PATH, "w") as f:
        yaml.safe_dump(data_config, f, default_flow_style=False)
    print(f"Created {YAML_PATH}")

def main():
    create_yaml()
    
    # 1. Initialize YOLOv8 Nano model structure with pretrained weights (transfer learning)
    print("Initializing YOLOv8n with pretrained weights...")
    model = YOLO("yolov8n.pt")
    
    # 2. Train the model
    # We specify imgsz=320 since the simulator uses 320x240 frames.
    # 30 epochs is generally enough for simple synthetic shapes to converge.
    print("Starting training...")
    results = model.train(
        data=YAML_PATH,
        epochs=20,
        imgsz=320,
        batch=4,
        lr0=0.01,
        workers=2,
        device=0 if YOLO().device == 'cuda' else 'cpu'  # Uses GPU if available, else CPU
    )
    
    # 3. Copy best weights to root for easy access
    best_weights_src = os.path.join("runs", "detect", "train", "weights", "best.pt")
    if os.path.exists(best_weights_src):
        shutil.copy(best_weights_src, "best.pt")
        print("Successfully trained model! Saved weights as 'best.pt' in root folder.")
    else:
        # Check alternative train directories if run multiple times
        print("Training complete, but could not locate best.pt automatically at standard path.")

if __name__ == "__main__":
    main()
