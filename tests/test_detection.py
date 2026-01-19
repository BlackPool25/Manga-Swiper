#!/usr/bin/env python3
"""
Hand Detection Test Script
Validates MediaPipe hand landmark detection.
"""

import cv2
import sys
from pathlib import Path

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.hand_detector import HandDetector


def test_detection(camera_id: int = 0):
    """Test hand landmark detection."""
    print("Starting hand detection test...")
    print("Hold your hand in front of the camera.")
    print("Press 'q' to quit.\n")
    
    # Initialize detector
    detector = HandDetector(
        min_detection_confidence=0.7,
        min_tracking_confidence=0.5
    )
    
    cap = cv2.VideoCapture(camera_id)
    if not cap.isOpened():
        print(f"❌ Failed to open camera {camera_id}")
        return False
    
    print("✓ Camera opened")
    print("✓ MediaPipe initialized")
    print("\nLooking for hands...")
    
    hands_detected = False
    
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        
        # Flip for mirror effect
        frame = cv2.flip(frame, 1)
        
        # Detect hand (detector does its own flip internally, so un-flip)
        hand_data = detector.detect(cv2.flip(frame, 1))
        
        if hand_data:
            if not hands_detected:
                print("✓ Hand detected!")
                hands_detected = True
            
            # Draw landmarks
            for i, lm in enumerate(hand_data.landmarks):
                x = int(lm[0] * hand_data.frame_width)
                y = int(lm[1] * hand_data.frame_height)
                
                # Draw point
                cv2.circle(frame, (x, y), 5, (0, 255, 0), -1)
                
                # Label finger tips
                if i in [4, 8, 12, 16, 20]:
                    cv2.putText(frame, str(i), (x + 10, y),
                               cv2.FONT_HERSHEY_SIMPLEX, 0.4, (255, 255, 255), 1)
            
            # Status
            cv2.putText(frame, f"Hand: {hand_data.handedness}", (10, 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.putText(frame, "21 landmarks detected", (10, 60),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 1)
        else:
            cv2.putText(frame, "No hand detected", (10, 30),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
            cv2.putText(frame, "Show your hand to the camera", (10, 60),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1)
        
        cv2.imshow("Hand Detection Test", frame)
        
        if cv2.waitKey(1) & 0xFF == ord('q'):
            break
    
    cap.release()
    cv2.destroyAllWindows()
    detector.close()
    
    return hands_detected


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Test hand detection")
    parser.add_argument("--camera", type=int, default=0, help="Camera device ID")
    args = parser.parse_args()
    
    success = test_detection(args.camera)
    
    if success:
        print("\n✓ Hand detection test passed!")
    else:
        print("\n⚠️ No hands were detected during the test")
        print("Tips:")
        print("  - Ensure good lighting")
        print("  - Keep hand fully in frame")
        print("  - Try adjusting detection confidence")


if __name__ == "__main__":
    main()
