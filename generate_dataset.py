import os
import cv2
import numpy as np
import random
import glob

# Configuration
SPRITE_DIR = "Assets/Sprites"
BACKGROUND_DIR = "backgrounds"
OUTPUT_DIR = "dataset"
NUM_TRAIN = 60
NUM_VAL = 15

# Sprite mapping to class IDs
SPRITES_CONFIG = {
    "streetlights.png": 0,  # chasing
    "36254.png": 1,         # cop
    "green.png": 2,         # green
    "h8man2.png": 3,        # player
    "red.png": 4,           # red
    "unkown.png": 5,        # unkown
    "yellow.png": 6         # yellow
}

def setup_dirs():
    for split in ["train", "val"]:
        os.makedirs(os.path.join(OUTPUT_DIR, "images", split), exist_ok=True)
        os.makedirs(os.path.join(OUTPUT_DIR, "labels", split), exist_ok=True)

def overlay_sprite(background, sprite, x, y):
    sh, sw = sprite.shape[:2]
    sprite_bgr = sprite[:, :, :3]
    alpha = sprite[:, :, 3] / 255.0
    
    roi = background[y:y+sh, x:x+sw]
    for c in range(3):
        roi[:, :, c] = (sprite_bgr[:, :, c] * alpha + roi[:, :, c] * (1.0 - alpha)).astype(np.uint8)
    background[y:y+sh, x:x+sw] = roi

def generate_split(split_name, count, background_files, sprites):
    print(f"Generating {count} synthetic images for {split_name} split...")
    
    for i in range(count):
        # 1. Pick a random background
        bg_path = random.choice(background_files)
        bg = cv2.imread(bg_path)
        bg = cv2.resize(bg, (320, 240))  # Match simulator capture resolution
        
        # 2. Pick a random number of sprites to overlay (1 to 3)
        num_sprites = random.randint(1, 3)
        labels = []
        
        # Keep track of occupied coordinates to minimize overlaps
        occupied = []
        
        for _ in range(num_sprites):
            sprite_name, sprite_img = random.choice(sprites)
            class_id = SPRITES_CONFIG[sprite_name]
            
            # Random scale (width between 15 and 65 pixels)
            orig_h, orig_w = sprite_img.shape[:2]
            target_w = random.randint(20, 70)
            target_h = int(orig_h * (target_w / orig_w))
            
            resized_sprite = cv2.resize(sprite_img, (target_w, target_h), interpolation=cv2.INTER_AREA)
            
            # Find a non-overlapping position
            placed = False
            for _ in range(50):  # 50 attempts to find position
                x = random.randint(0, 320 - target_w)
                y = random.randint(0, 240 - target_h)
                
                # Check overlap
                overlap = False
                for ox, oy, ow, oh in occupied:
                    if not (x + target_w < ox or x > ox + ow or y + target_h < oy or y > oy + oh):
                        overlap = True
                        break
                
                if not overlap:
                    overlay_sprite(bg, resized_sprite, x, y)
                    occupied.append((x, y, target_w, target_h))
                    
                    # Convert bounding box to YOLO format
                    cx = (x + target_w / 2.0) / 320.0
                    cy = (y + target_h / 2.0) / 240.0
                    w = target_w / 320.0
                    h = target_h / 240.0
                    labels.append(f"{class_id} {cx:.6f} {cy:.6f} {w:.6f} {h:.6f}")
                    placed = True
                    break
            
            if not placed:
                continue
                
        # 3. Save final image and label
        img_name = f"synthetic_{split_name}_{i:04d}.jpg"
        lbl_name = f"synthetic_{split_name}_{i:04d}.txt"
        
        cv2.imwrite(os.path.join(OUTPUT_DIR, "images", split_name, img_name), bg)
        
        with open(os.path.join(OUTPUT_DIR, "labels", split_name, lbl_name), "w") as f:
            f.write("\n".join(labels))

def main():
    setup_dirs()
    
    # Load background paths
    background_files = glob.glob(os.path.join(BACKGROUND_DIR, "*.png"))
    if not background_files:
        # Fallback to the skyline wallpaper if no simulator backgrounds collected yet
        skyline_path = os.path.join(SPRITE_DIR, "city_skyline_silhouette-wallpaper-1366x768.jpg")
        if os.path.exists(skyline_path):
            print(f"Warning: No backgrounds in '{BACKGROUND_DIR}'. Using wallpaper as background.")
            background_files = [skyline_path]
        else:
            raise FileNotFoundError(f"No background images found in {BACKGROUND_DIR} and no skyline wallpaper.")
            
    # Load sprite images (with alpha channel)
    sprites = []
    for sprite_name in SPRITES_CONFIG.keys():
        path = os.path.join(SPRITE_DIR, sprite_name)
        if os.path.exists(path):
            img = cv2.imread(path, cv2.IMREAD_UNCHANGED)
            # Ensure the image has an alpha channel
            if img.shape[2] == 3:
                # Add alpha channel if missing
                alpha = np.ones((img.shape[0], img.shape[1], 1), dtype=img.dtype) * 255
                img = np.concatenate((img, alpha), axis=2)
            sprites.append((sprite_name, img))
            print(f"Loaded sprite: {sprite_name} (Shape: {img.shape})")
        else:
            print(f"Warning: Sprite '{sprite_name}' not found at {path}")
            
    if not sprites:
        print("Error: No sprites loaded!")
        return

    generate_split("train", NUM_TRAIN, background_files, sprites)
    generate_split("val", NUM_VAL, background_files, sprites)
    print("Dataset generation complete!")

if __name__ == "__main__":
    main()
