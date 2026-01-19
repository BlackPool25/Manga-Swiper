#!/usr/bin/env python3
"""
Camera Test Script
Validates webcam access and displays video feed.
"""

import cv2
import sys
from pathlib import Path

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent.parent))


def list_cameras(max_cameras: int = 10):
    """List available camera devices."""
    print("Scanning for cameras...")
    available = []
    
    for i in range(max_cameras):
        cap = cv2.VideoCapture(i)
        if cap.isOpened():
            ret, _ = cap.read()
            if ret:
                width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
                height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
                fps = cap.get(cv2.CAP_PROP_FPS)
                available.append((i, width, height, fps))
                print(f"  Camera {i}: {width}x{height} @ {fps:.0f}fps")
            cap.release()
    
    return available


def test_camera(device_id: int = 0):
    """Test a specific camera."""
    print(f"\nOpening camera {device_id}...")
    
    cap = cv2.VideoCapture(device_id)
    
    if not cap.isOpened():
        print(f"❌ Failed to open camera {device_id}")
        print("\nTroubleshooting:")
        print("  1. Check if camera is connected: ls /dev/video*")
        print("  2. Check permissions: sudo usermod -aG video $USER")
        print("  3. Try a different device ID")
        return False
    
    # Get camera info
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    backend = cap.getBackendName()
    
    print(f"✓ Camera opened successfully")
    print(f"  Resolution: {width}x{height}")
    print(f"  FPS: {fps:.0f}")
    print(f"  Backend: {backend}")
    
    print("\nPress 'q' to quit, 's' to take screenshot")
    
    while True:
        ret, frame = cap.read()
        if not ret:
            print("Failed to grab frame")
            break
        
        # Add info overlay
        cv2.putText(frame, f"Camera {device_id}: {width}x{height}", 
                   (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        cv2.putText(frame, "Press 'q' to quit", 
                   (10, height - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
        
        cv2.imshow("Camera Test", frame)
        
        key = cv2.waitKey(1) & 0xFF
        if key == ord('q'):
            break
        elif key == ord('s'):
            cv2.imwrite("camera_test.jpg", frame)
            print("Screenshot saved: camera_test.jpg")
    
    cap.release()
    cv2.destroyAllWindows()
    return True


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Test camera access")
    parser.add_argument("--list", action="store_true", help="List available cameras")
    parser.add_argument("--camera", type=int, default=0, help="Camera device ID")
    args = parser.parse_args()
    
    if args.list:
        cameras = list_cameras()
        if not cameras:
            print("No cameras found!")
        else:
            print(f"\nFound {len(cameras)} camera(s)")
    else:
        test_camera(args.camera)


if __name__ == "__main__":
    main()
