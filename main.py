#!/usr/bin/env python3
"""
Gesture Recognition - Headless Mode
Run gesture recognition without the configuration UI.
"""

import cv2
import json
import argparse
from pathlib import Path
import sys

from src.hand_detector import HandDetector
from src.gesture_classifier import GestureClassifier, GestureType
from src.state_machine import GestureStateMachine
from src.input_controller import InputController, SetupError
from src.macro_manager import MacroManager
from src.visualizer import Visualizer


def load_settings(config_path: Path) -> dict:
    """Load settings from JSON file."""
    if config_path.exists():
        with open(config_path, 'r') as f:
            return json.load(f)
    return {}


def main():
    parser = argparse.ArgumentParser(description="Gesture-based manga reader control")
    parser.add_argument("--no-preview", action="store_true", 
                       help="Run without video preview window")
    parser.add_argument("--camera", type=int, default=None,
                       help="Camera device ID (default: from config)")
    args = parser.parse_args()
    
    # Load configuration
    config_dir = Path(__file__).parent / "config"
    settings = load_settings(config_dir / "settings.json")
    
    # Get settings with defaults
    camera_id = args.camera if args.camera is not None else settings.get("camera", {}).get("device_id", 0)
    detection_conf = settings.get("detection", {}).get("min_detection_confidence", 0.7)
    tracking_conf = settings.get("detection", {}).get("min_tracking_confidence", 0.5)
    swipe_threshold = settings.get("gesture", {}).get("swipe_threshold_percent", 15)
    cooldown_ms = settings.get("state_machine", {}).get("cooldown_ms", 500)
    show_debug = settings.get("debug", {})
    
    print(f"🖐️ Gesture Recognition Starting...")
    print(f"   Camera: {camera_id}")
    print(f"   Detection confidence: {detection_conf}")
    print(f"   Swipe threshold: {swipe_threshold}%")
    print(f"   Cooldown: {cooldown_ms}ms")
    
    # Initialize components
    try:
        input_controller = InputController()
        print(f"   {input_controller.get_backend_info()}")
    except SetupError as e:
        print(f"\n❌ Input setup failed:\n{e}")
        sys.exit(1)
    
    hand_detector = HandDetector(
        min_detection_confidence=detection_conf,
        min_tracking_confidence=tracking_conf
    )
    
    gesture_classifier = GestureClassifier(
        swipe_threshold_percent=swipe_threshold
    )
    
    state_machine = GestureStateMachine(cooldown_ms=cooldown_ms)
    
    macro_manager = MacroManager(config_dir / "macros.json")
    print(f"   Loaded {len(macro_manager.get_enabled_macros())} enabled macros")
    
    visualizer = Visualizer(
        show_landmarks=show_debug.get("show_landmarks", True),
        show_gesture_state=show_debug.get("show_gesture_state", True),
        show_fps=show_debug.get("show_fps", True)
    )
    
    # Gesture trigger callback
    def on_gesture_triggered(gesture: GestureType):
        # Find matching macro
        macro = macro_manager.match_gesture(
            gesture, 
            gesture_classifier._last_extended_fingers
        )
        
        if macro:
            print(f"🎯 {macro.name}: {gesture.value} → {macro.action.value}")
            if macro.action.type == "key":
                input_controller.press_key(macro.action.value)
    
    state_machine.set_trigger_callback(on_gesture_triggered)
    
    # Open camera
    cap = cv2.VideoCapture(camera_id)
    if not cap.isOpened():
        print(f"\n❌ Failed to open camera {camera_id}")
        print("   Try: python tests/test_camera.py")
        sys.exit(1)
    
    # Set camera resolution
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, settings.get("camera", {}).get("width", 640))
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, settings.get("camera", {}).get("height", 480))
    
    print("\n✅ Ready! Press 'q' to quit.\n")
    
    try:
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret:
                print("Failed to grab frame")
                break
            
            # Flip frame for mirror effect
            frame = cv2.flip(frame, 1)
            
            # Detect hand
            hand_data = hand_detector.detect(cv2.flip(frame, 1))  # Un-flip for detection
            
            # Classify gesture
            # Get required fingers from first enabled macro matching current gesture
            required_fingers = None
            for macro in macro_manager.get_enabled_macros():
                if macro.fingers:
                    required_fingers = macro.fingers
                    break
            
            gesture_result = gesture_classifier.classify(hand_data, required_fingers)
            
            # Update state machine
            state_info = state_machine.update(gesture_result)
            
            # Draw visualization
            if not args.no_preview:
                frame = visualizer.draw(frame, hand_data, gesture_result, state_info)
                cv2.imshow("Gesture Recognition", frame)
                
                if cv2.waitKey(1) & 0xFF == ord('q'):
                    break
    
    except KeyboardInterrupt:
        print("\n\n👋 Interrupted by user")
    
    finally:
        cap.release()
        cv2.destroyAllWindows()
        hand_detector.close()
        print("Gesture recognition stopped.")


if __name__ == "__main__":
    main()
