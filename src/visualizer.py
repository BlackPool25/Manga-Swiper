"""
Visualizer Module
Debug overlay for displaying hand landmarks and gesture state.
"""

import cv2
import time
from typing import Optional
import numpy as np

from .hand_detector import HandLandmarks, HandDetector
from .gesture_classifier import GestureType, GestureResult, GestureState


class Visualizer:
    """Draws debug information on the video frame."""
    
    # Colors (BGR format)
    COLOR_GREEN = (0, 255, 0)
    COLOR_RED = (0, 0, 255)
    COLOR_BLUE = (255, 0, 0)
    COLOR_YELLOW = (0, 255, 255)
    COLOR_CYAN = (255, 255, 0)
    COLOR_WHITE = (255, 255, 255)
    COLOR_BLACK = (0, 0, 0)
    
    def __init__(
        self,
        show_landmarks: bool = True,
        show_gesture_state: bool = True,
        show_fps: bool = True
    ):
        self.show_landmarks = show_landmarks
        self.show_gesture_state = show_gesture_state
        self.show_fps = show_fps
        
        self._last_time = time.time()
        self._fps_history = []
        self._fps_window = 30
        self._last_triggered = None
    
    def _calculate_fps(self) -> float:
        """Calculate current FPS."""
        current_time = time.time()
        delta = current_time - self._last_time
        self._last_time = current_time
        
        if delta > 0:
            fps = 1.0 / delta
            self._fps_history.append(fps)
            if len(self._fps_history) > self._fps_window:
                self._fps_history.pop(0)
        
        return sum(self._fps_history) / len(self._fps_history) if self._fps_history else 0
    
    def draw(
        self,
        frame: np.ndarray,
        hand_data: Optional[HandLandmarks],
        gesture_result: GestureResult,
        state_info = None  # Optional, not used
    ) -> np.ndarray:
        """Draw debug visualization on the frame."""
        # Draw landmarks
        if self.show_landmarks and hand_data:
            frame = self._draw_landmarks(frame, hand_data, gesture_result)
        
        # Draw status panel
        if self.show_gesture_state and gesture_result:
            frame = self._draw_status_panel(frame, gesture_result)
        
        # Draw FPS
        if self.show_fps:
            frame = self._draw_fps(frame)
        
        return frame
    
    def _draw_landmarks(
        self,
        frame: np.ndarray,
        hand_data: HandLandmarks,
        gesture_result: GestureResult
    ) -> np.ndarray:
        """Draw hand landmarks with highlighting for extended fingers."""
        for i, lm in enumerate(hand_data.landmarks):
            x = int(lm[0] * hand_data.frame_width)
            y = int(lm[1] * hand_data.frame_height)
            
            if i in gesture_result.fingers_extended:
                cv2.circle(frame, (x, y), 10, self.COLOR_GREEN, -1)
                cv2.circle(frame, (x, y), 12, self.COLOR_WHITE, 2)
            else:
                cv2.circle(frame, (x, y), 4, self.COLOR_RED, -1)
        
        # Draw connections
        connections = [
            (0, 1), (1, 2), (2, 3), (3, 4),
            (0, 5), (5, 6), (6, 7), (7, 8),
            (5, 9), (9, 10), (10, 11), (11, 12),
            (9, 13), (13, 14), (14, 15), (15, 16),
            (13, 17), (17, 18), (18, 19), (19, 20),
            (0, 17),
        ]
        
        for start, end in connections:
            start_lm = hand_data.landmarks[start]
            end_lm = hand_data.landmarks[end]
            start_pt = (int(start_lm[0] * hand_data.frame_width),
                       int(start_lm[1] * hand_data.frame_height))
            end_pt = (int(end_lm[0] * hand_data.frame_width),
                     int(end_lm[1] * hand_data.frame_height))
            cv2.line(frame, start_pt, end_pt, self.COLOR_CYAN, 2)
        
        return frame
    
    def _draw_status_panel(
        self,
        frame: np.ndarray,
        gesture_result: GestureResult
    ) -> np.ndarray:
        """Draw status panel with gesture information."""
        height, width = frame.shape[:2]
        
        # Panel background
        panel_height = 80
        overlay = frame.copy()
        cv2.rectangle(overlay, (0, 0), (width, panel_height), self.COLOR_BLACK, -1)
        frame = cv2.addWeighted(overlay, 0.6, frame, 0.4, 0)
        
        # State from gesture result
        state = gesture_result.state if hasattr(gesture_result, 'state') else "unknown"
        state_color = self.COLOR_GREEN if state == "idle" else self.COLOR_YELLOW
        if state == "triggered":
            state_color = self.COLOR_CYAN
        elif state == "waiting_reset":
            state_color = self.COLOR_BLUE
        
        state_text = f"State: {state.upper()}"
        cv2.putText(frame, state_text, (10, 25), cv2.FONT_HERSHEY_SIMPLEX, 
                   0.7, state_color, 2)
        
        # Gesture info
        gesture_name = gesture_result.gesture.value if gesture_result.gesture else "NONE"
        gesture_text = f"Gesture: {gesture_name}"
        cv2.putText(frame, gesture_text, (10, 50), cv2.FONT_HERSHEY_SIMPLEX,
                   0.6, self.COLOR_WHITE, 1)
        
        # Track last triggered
        if gesture_name != "NONE" and gesture_name.startswith("SWIPE"):
            self._last_triggered = gesture_name
        
        # Extended fingers and confidence
        finger_text = f"Fingers: {len(gesture_result.fingers_extended)} | Conf: {gesture_result.confidence:.0%}"
        cv2.putText(frame, finger_text, (10, 70), cv2.FONT_HERSHEY_SIMPLEX,
                   0.5, self.COLOR_CYAN, 1)
        
        # Last triggered
        if self._last_triggered:
            last_text = f"Last: {self._last_triggered}"
            cv2.putText(frame, last_text, (width - 200, 70),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, self.COLOR_GREEN, 1)
        
        return frame
    
    def _draw_fps(self, frame: np.ndarray) -> np.ndarray:
        """Draw FPS counter."""
        fps = self._calculate_fps()
        fps_text = f"FPS: {fps:.1f}"
        
        height, width = frame.shape[:2]
        cv2.putText(frame, fps_text, (width - 100, height - 10),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, self.COLOR_GREEN, 1)
        
        return frame
