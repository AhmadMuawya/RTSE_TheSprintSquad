from ultralytics import YOLO

def main():
    print("Loading the YOLO model best.pt...")
    model = YOLO("best.pt")
    
    print("Exporting model to ONNX format for optimization...")
    # Exporting to ONNX provides good inference speedups, especially with ONNX Runtime.
    # half=True exports the model to FP16, which is faster and consumes less memory on supported hardware.
    # dynamic=True allows for dynamic input sizes if needed.
    path = model.export(format="onnx", half=True)
    print(f"Model successfully exported to: {path}")

if __name__ == "__main__":
    main()
