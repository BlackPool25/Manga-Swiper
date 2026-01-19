"""
Hand Detector Module
Wraps MediaPipe Hands (Task API) for efficient hand landmark detection.
"""

import cv2
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision
from dataclasses import dataclass
from typing import Optional, List, Tuple
import numpy as np
import urllib.request
import os


@dataclass
class HandLandmarks:
    """Container for hand landmark data."""
    landmarks: List[Tuple[float, float, float]]  # (x, y, z) normalized coordinates
    handedness: str  # "Left" or "Right"
    frame_width: int
    frame_height: int
    
    def get_landmark(self, index: int) -> Tuple[int, int]:
        """Get pixel coordinates for a specific landmark."""
        lm = self.landmarks[index]
        return (int(lm[0] * self.frame_width), int(lm[1] * self.frame_height))
    
    def get_normalized(self, index: int) -> Tuple[float, float]:
        """Get normalized (0-1) coordinates for a landmark."""
        lm = self.landmarks[index]
        return (lm[0], lm[1])


class HandDetector:
    """MediaPipe Hands wrapper using Task API."""
    
    # Landmark indices (MediaPipe standard)
    WRIST = 0
    THUMB_CMC = 1
    THUMB_MCP = 2
    THUMB_IP = 3
    THUMB_TIP = 4
    INDEX_MCP = 5
    INDEX_PIP = 6
    INDEX_DIP = 7
    INDEX_TIP = 8
    MIDDLE_MCP = 9
    MIDDLE_PIP = 10
    MIDDLE_DIP = 11
    MIDDLE_TIP = 12
    RING_MCP = 13
    RING_PIP = 14
    RING_DIP = 15
    RING_TIP = 16
    PINKY_MCP = 17
    PINKY_PIP = 18
    PINKY_DIP = 19
    PINKY_TIP = 20
    
    MODEL_URL = "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task"
    MODEL_FILENAME = "hand_landmarker.task"
    
    def __init__(
        self,
        min_detection_confidence: float = 0.7,
        min_tracking_confidence: float = 0.5,
        max_num_hands: int = 1
    ):
        """
        Initialize the hand detector.
        
        Args:
            min_detection_confidence: Minimum confidence for detection
            min_tracking_confidence: Minimum confidence for tracking
            max_num_hands: Maximum number of hands to detect
        """
        # Download model if needed
        model_path = self._ensure_model()
        
        # Create hand landmarker options
        base_options = python.BaseOptions(model_asset_path=model_path)
        options = vision.HandLandmarkerOptions(
            base_options=base_options,
            running_mode=vision.RunningMode.IMAGE,
            num_hands=max_num_hands,
            min_hand_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence
        )
        
        self.detector = vision.HandLandmarker.create_from_options(options)
        self._last_frame_width = 0
        self._last_frame_height = 0
    
    def _ensure_model(self) -> str:
        """Download model if not present."""
        model_dir = os.path.dirname(os.path.abspath(__file__))
        model_path = os.path.join(model_dir, self.MODEL_FILENAME)
        
        if not os.path.exists(model_path):
            print(f"Downloading hand landmarker model...")
            urllib.request.urlretrieve(self.MODEL_URL, model_path)
            print(f"Model saved to {model_path}")
        
        return model_path
    
    def detect(self, frame: np.ndarray) -> Optional[HandLandmarks]:
        """
        Detect hand landmarks in a frame.
        
        Args:
            frame: BGR frame from OpenCV
            
        Returns:
            HandLandmarks object if hand detected, None otherwise
        """
        # Store frame dimensions
        self._last_frame_height, self._last_frame_width = frame.shape[:2]
        
        # Flip horizontally for mirror effect
        frame_flipped = cv2.flip(frame, 1)
        
        # Convert BGR to RGB for MediaPipe
        rgb_frame = cv2.cvtColor(frame_flipped, cv2.COLOR_BGR2RGB)
        
        # Create MediaPipe Image
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb_frame)
        
        # Detect hand landmarks
        result = self.detector.detect(mp_image)
        
        if not result.hand_landmarks:
            return None
        
        # Get the first detected hand
        hand_landmarks = result.hand_landmarks[0]
        handedness = result.handedness[0][0].category_name if result.handedness else "Unknown"
        
        # Extract landmarks as list of tuples
        landmarks = [
            (lm.x, lm.y, lm.z) for lm in hand_landmarks
        ]
        
        return HandLandmarks(
            landmarks=landmarks,
            handedness=handedness,
            frame_width=self._last_frame_width,
            frame_height=self._last_frame_height
        )
    
    def draw_landmarks(self, frame: np.ndarray, hand_data: HandLandmarks) -> np.ndarray:
        """
        Draw hand landmarks on a frame.
        
        Args:
            frame: BGR frame to draw on (should already be flipped)
            hand_data: HandLandmarks object
            
        Returns:
            Frame with landmarks drawn
        """
        # Draw each landmark
        for i, lm in enumerate(hand_data.landmarks):
            x = int(lm[0] * hand_data.frame_width)
            y = int(lm[1] * hand_data.frame_height)
            cv2.circle(frame, (x, y), 5, (0, 255, 0), -1)
        
        # Draw connections
        connections = [
            (0, 1), (1, 2), (2, 3), (3, 4),    # Thumb
            (0, 5), (5, 6), (6, 7), (7, 8),    # Index
            (5, 9), (9, 10), (10, 11), (11, 12),  # Middle
            (9, 13), (13, 14), (14, 15), (15, 16),  # Ring
            (13, 17), (17, 18), (18, 19), (19, 20),  # Pinky
            (0, 17),  # Palm base
        ]
        
        for start, end in connections:
            start_pt = hand_data.get_landmark(start)
            end_pt = hand_data.get_landmark(end)
            cv2.line(frame, start_pt, end_pt, (0, 255, 255), 2)
        
        return frame
    
    def close(self):
        """Release resources."""
        pass
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
