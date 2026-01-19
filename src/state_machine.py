"""
State Machine Module
Manages gesture detection states with debouncing and cooldown.
"""

from enum import Enum
from dataclasses import dataclass
from typing import Optional, Callable
import time

from .gesture_classifier import GestureType, GestureResult


class GestureState(Enum):
    """States for the gesture recognition FSM."""
    IDLE = "idle"           # Waiting for gesture
    TRACKING = "tracking"   # Fingers detected, tracking movement
    TRIGGERED = "triggered" # Gesture recognized, executing action
    COOLDOWN = "cooldown"   # Waiting before allowing re-trigger


@dataclass
class StateInfo:
    """Information about the current state."""
    state: GestureState
    gesture: Optional[GestureType]
    time_in_state_ms: float
    cooldown_remaining_ms: float


class GestureStateMachine:
    """
    Finite State Machine for managing gesture detection with debouncing.
    
    State Transitions:
    - IDLE → TRACKING: Fingers detected
    - TRACKING → TRIGGERED: Gesture threshold exceeded
    - TRIGGERED → COOLDOWN: Action executed (immediate)
    - COOLDOWN → IDLE: Cooldown timer expired
    - TRACKING → IDLE: Fingers no longer detected
    """
    
    def __init__(self, cooldown_ms: float = 500.0):
        """
        Initialize the state machine.
        
        Args:
            cooldown_ms: Time in milliseconds to wait before allowing re-trigger
        """
        self.cooldown_ms = cooldown_ms
        
        self._state = GestureState.IDLE
        self._state_enter_time = time.time()
        self._last_gesture: Optional[GestureType] = None
        self._cooldown_start_time: float = 0.0
        
        # Callback for when a gesture is triggered
        self._on_trigger: Optional[Callable[[GestureType], None]] = None
    
    @property
    def state(self) -> GestureState:
        """Current state of the machine."""
        return self._state
    
    @property
    def last_gesture(self) -> Optional[GestureType]:
        """Last triggered gesture."""
        return self._last_gesture
    
    def set_trigger_callback(self, callback: Callable[[GestureType], None]):
        """Set callback function to execute when gesture is triggered."""
        self._on_trigger = callback
    
    def _change_state(self, new_state: GestureState):
        """Change to a new state and record entry time."""
        self._state = new_state
        self._state_enter_time = time.time()
    
    def update(self, gesture_result: GestureResult) -> StateInfo:
        """
        Update the state machine with a new gesture result.
        
        Args:
            gesture_result: Result from the gesture classifier
            
        Returns:
            StateInfo with current state information
        """
        current_time = time.time()
        time_in_state = (current_time - self._state_enter_time) * 1000  # Convert to ms
        
        # Calculate cooldown remaining
        cooldown_remaining = 0.0
        if self._state == GestureState.COOLDOWN:
            elapsed = (current_time - self._cooldown_start_time) * 1000
            cooldown_remaining = max(0.0, self.cooldown_ms - elapsed)
        
        # State transitions
        if self._state == GestureState.IDLE:
            # Check if we have fingers to track
            if gesture_result.fingers_extended:
                self._change_state(GestureState.TRACKING)
        
        elif self._state == GestureState.TRACKING:
            # Check if fingers are still extended
            if not gesture_result.fingers_extended:
                self._change_state(GestureState.IDLE)
            # Check if a gesture was detected
            elif gesture_result.gesture is not None and gesture_result.gesture != GestureType.NONE:
                # Only trigger for swipe gestures
                if gesture_result.gesture.value.startswith("SWIPE"):
                    self._last_gesture = gesture_result.gesture
                    self._change_state(GestureState.TRIGGERED)
                    
                    # Execute callback
                    if self._on_trigger:
                        self._on_trigger(gesture_result.gesture)
                    
                    # Immediately transition to cooldown
                    self._cooldown_start_time = current_time
                    self._change_state(GestureState.COOLDOWN)
        
        elif self._state == GestureState.TRIGGERED:
            # This state is transient, should immediately go to cooldown
            self._cooldown_start_time = current_time
            self._change_state(GestureState.COOLDOWN)
        
        elif self._state == GestureState.COOLDOWN:
            # Check if cooldown has expired
            elapsed = (current_time - self._cooldown_start_time) * 1000
            if elapsed >= self.cooldown_ms:
                self._change_state(GestureState.IDLE)
                cooldown_remaining = 0.0
        
        return StateInfo(
            state=self._state,
            gesture=self._last_gesture,
            time_in_state_ms=time_in_state,
            cooldown_remaining_ms=cooldown_remaining
        )
    
    def reset(self):
        """Reset the state machine to IDLE."""
        self._state = GestureState.IDLE
        self._state_enter_time = time.time()
        self._last_gesture = None
