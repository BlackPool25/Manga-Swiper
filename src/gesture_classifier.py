"""
Gesture Classifier Module
Detects two-finger pointing gestures with proper reset requirement.
"""

from enum import Enum
from dataclasses import dataclass
from typing import Optional, List, Tuple
import math
import time

from .hand_detector import HandLandmarks, HandDetector


class GestureType(Enum):
    """Supported gesture types."""
    NONE = "NONE"
    POINT_LEFT = "POINT_LEFT"
    POINT_RIGHT = "POINT_RIGHT"
    POINT_UP = "POINT_UP"
    POINT_DOWN = "POINT_DOWN"
    SWIPE_LEFT = "SWIPE_LEFT"
    SWIPE_RIGHT = "SWIPE_RIGHT"
    SWIPE_UP = "SWIPE_UP"
    SWIPE_DOWN = "SWIPE_DOWN"
    FIST = "FIST"
    OPEN_PALM = "OPEN_PALM"


class GestureState(Enum):
    """Internal states for gesture detection."""
    IDLE = "idle"           # Waiting for gesture
    DETECTING = "detecting" # Gesture building up
    TRIGGERED = "triggered" # Gesture was triggered, waiting for reset
    RESET = "reset"         # User reset (neutral position), can trigger again


@dataclass
class GestureResult:
    """Result of gesture classification."""
    gesture: GestureType
    confidence: float
    fingers_extended: List[int]
    point_direction: Optional[Tuple[float, float]] = None
    state: str = "idle"  # Current internal state


class GestureClassifier:
    """
    Detects two-finger pointing gestures.
    Requires neutral position (fist/no fingers) to reset before re-triggering.
    """
    
    FINGER_TIPS = [
        HandDetector.THUMB_TIP,
        HandDetector.INDEX_TIP,
        HandDetector.MIDDLE_TIP,
        HandDetector.RING_TIP,
        HandDetector.PINKY_TIP
    ]
    
    FINGER_PIPS = [
        HandDetector.THUMB_IP,
        HandDetector.INDEX_PIP,
        HandDetector.MIDDLE_PIP,
        HandDetector.RING_PIP,
        HandDetector.PINKY_PIP
    ]
    
    FINGER_MCPS = [
        HandDetector.THUMB_MCP,
        HandDetector.INDEX_MCP,
        HandDetector.MIDDLE_MCP,
        HandDetector.RING_MCP,
        HandDetector.PINKY_MCP
    ]
    
    def __init__(
        self,
        point_hold_time_ms: float = 300.0,
        horizontal_threshold: float = 0.3,
        swipe_threshold_percent: float = 15.0  # Ignored, kept for compatibility
    ):
        """
        Initialize the gesture classifier.
        
        Args:
            point_hold_time_ms: Time to hold gesture before triggering
            horizontal_threshold: How horizontal fingers must be for left/right
        """
        self.point_hold_time_ms = point_hold_time_ms
        self.horizontal_threshold = horizontal_threshold
        
        self._state = GestureState.IDLE
        self._current_direction: Optional[GestureType] = None
        self._direction_start_time: Optional[float] = None
        self._last_triggered: Optional[GestureType] = None
        self._last_extended_fingers: List[int] = []
    
    def is_finger_extended(
        self,
        hand_data: HandLandmarks,
        tip_index: int,
        pip_index: int,
        mcp_index: int
    ) -> bool:
        """Check if a finger is extended."""
        tip = hand_data.landmarks[tip_index]
        pip = hand_data.landmarks[pip_index]
        wrist = hand_data.landmarks[HandDetector.WRIST]
        
        def distance_2d(p1, p2):
            return math.sqrt((p1[0] - p2[0])**2 + (p1[1] - p2[1])**2)
        
        tip_dist = distance_2d(tip, wrist)
        pip_dist = distance_2d(pip, wrist)
        
        return tip_dist > pip_dist * 1.1
    
    def get_extended_fingers(self, hand_data: HandLandmarks) -> List[int]:
        """Get list of extended finger tip indices."""
        extended = []
        
        for i, (tip, pip, mcp) in enumerate(zip(
            self.FINGER_TIPS[1:],
            self.FINGER_PIPS[1:],
            self.FINGER_MCPS[1:]
        )):
            if self.is_finger_extended(hand_data, tip, pip, mcp):
                extended.append(tip)
        
        thumb_tip = hand_data.landmarks[HandDetector.THUMB_TIP]
        index_mcp = hand_data.landmarks[HandDetector.INDEX_MCP]
        if abs(thumb_tip[0] - index_mcp[0]) > 0.1:
            extended.insert(0, HandDetector.THUMB_TIP)
        
        return extended
    
    def get_pointing_direction(
        self,
        hand_data: HandLandmarks,
        extended_fingers: List[int]
    ) -> Tuple[Optional[GestureType], Tuple[float, float]]:
        """Determine pointing direction from finger orientation."""
        if not extended_fingers:
            return None, (0, 0)
        
        avg_tip_x = sum(hand_data.landmarks[f][0] for f in extended_fingers) / len(extended_fingers)
        avg_tip_y = sum(hand_data.landmarks[f][1] for f in extended_fingers) / len(extended_fingers)
        
        wrist = hand_data.landmarks[HandDetector.WRIST]
        dx = avg_tip_x - wrist[0]
        dy = avg_tip_y - wrist[1]
        
        length = math.sqrt(dx*dx + dy*dy)
        if length < 0.01:
            return None, (0, 0)
        
        dx /= length
        dy /= length
        
        abs_dx = abs(dx)
        abs_dy = abs(dy)
        
        if abs_dx > abs_dy * (1 + self.horizontal_threshold):
            # REVERSED: Camera is mirrored, so user's left appears as right
            if dx > 0:
                return GestureType.POINT_RIGHT, (dx, dy)  # User pointing right
            else:
                return GestureType.POINT_LEFT, (dx, dy)   # User pointing left
        elif abs_dy > abs_dx * (1 + self.horizontal_threshold):
            if dy > 0:
                return GestureType.POINT_DOWN, (dx, dy)
            else:
                return GestureType.POINT_UP, (dx, dy)
        
        return None, (dx, dy)
    
    def classify(
        self,
        hand_data: Optional[HandLandmarks],
        required_fingers: Optional[List[int]] = None
    ) -> GestureResult:
        """
        Classify gesture with reset requirement.
        
        Flow:
        1. IDLE: waiting for two fingers pointing
        2. DETECTING: fingers pointing, building up hold time
        3. TRIGGERED: gesture triggered, waiting for reset
        4. RESET: user made fist/no fingers, ready to trigger again → back to IDLE
        """
        if required_fingers is None:
            required_fingers = [HandDetector.INDEX_TIP, HandDetector.MIDDLE_TIP]
        
        # No hand detected = reset
        if hand_data is None:
            self._state = GestureState.IDLE
            self._current_direction = None
            self._direction_start_time = None
            return GestureResult(GestureType.NONE, 0.0, [], state="no_hand")
        
        extended = self.get_extended_fingers(hand_data)
        self._last_extended_fingers = extended
        
        # Check if required fingers are extended
        has_required_fingers = all(f in extended for f in required_fingers)
        
        # State machine
        current_time = time.time() * 1000
        
        if self._state == GestureState.IDLE:
            if has_required_fingers:
                direction, (dx, dy) = self.get_pointing_direction(hand_data, required_fingers)
                if direction:
                    self._current_direction = direction
                    self._direction_start_time = current_time
                    self._state = GestureState.DETECTING
                    return GestureResult(GestureType.NONE, 0.1, extended, (dx, dy), "detecting")
            return GestureResult(GestureType.NONE, 0.0, extended, state="idle")
        
        elif self._state == GestureState.DETECTING:
            if not has_required_fingers:
                # Lost fingers, reset
                self._state = GestureState.IDLE
                self._current_direction = None
                return GestureResult(GestureType.NONE, 0.0, extended, state="idle")
            
            direction, (dx, dy) = self.get_pointing_direction(hand_data, required_fingers)
            
            if direction != self._current_direction:
                # Direction changed, restart
                self._current_direction = direction
                self._direction_start_time = current_time
                return GestureResult(GestureType.NONE, 0.1, extended, (dx, dy), "detecting")
            
            hold_time = current_time - self._direction_start_time
            progress = min(hold_time / self.point_hold_time_ms, 1.0)
            
            if hold_time >= self.point_hold_time_ms:
                # TRIGGER!
                self._state = GestureState.TRIGGERED
                self._last_triggered = direction
                
                # Map to SWIPE for macro compatibility
                triggered_gesture = {
                    GestureType.POINT_LEFT: GestureType.SWIPE_LEFT,
                    GestureType.POINT_RIGHT: GestureType.SWIPE_RIGHT,
                    GestureType.POINT_UP: GestureType.SWIPE_UP,
                    GestureType.POINT_DOWN: GestureType.SWIPE_DOWN,
                }.get(direction, direction)
                
                return GestureResult(triggered_gesture, 1.0, extended, (dx, dy), "triggered")
            
            return GestureResult(GestureType.NONE, progress, extended, (dx, dy), "detecting")
        
        elif self._state == GestureState.TRIGGERED:
            # Wait for reset: user must make fist (0 or 1 finger) or remove hand
            if len(extended) <= 1:
                self._state = GestureState.IDLE
                self._current_direction = None
                self._direction_start_time = None
                return GestureResult(GestureType.NONE, 0.0, extended, state="reset")
            
            # Still pointing, ignore
            return GestureResult(GestureType.NONE, 0.0, extended, state="waiting_reset")
        
        return GestureResult(GestureType.NONE, 0.0, extended, state="unknown")
    
    def reset(self):
        """Force reset the classifier state."""
        self._state = GestureState.IDLE
        self._current_direction = None
        self._direction_start_time = None
