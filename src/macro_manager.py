"""
Macro Manager Module
Loads, saves, and matches gesture macros from configuration.
"""

import json
import os
from dataclasses import dataclass
from typing import List, Optional, Dict, Any
from pathlib import Path

from .gesture_classifier import GestureType


@dataclass
class MacroAction:
    """Action to execute when a macro is triggered."""
    type: str  # "key", "combo", "command"
    value: str  # Key name, combo string, or command


@dataclass
class Macro:
    """A gesture-to-action mapping."""
    id: str
    name: str
    gesture: GestureType
    fingers: List[int]  # Required finger tip indices
    action: MacroAction
    enabled: bool


class MacroManager:
    """Manages gesture-to-action macro mappings."""
    
    DEFAULT_MACROS_PATH = Path(__file__).parent.parent / "config" / "macros.json"
    
    def __init__(self, config_path: Optional[Path] = None):
        """
        Initialize the macro manager.
        
        Args:
            config_path: Path to macros.json file
        """
        self.config_path = config_path or self.DEFAULT_MACROS_PATH
        self.macros: List[Macro] = []
        
        self.load()
    
    def load(self) -> bool:
        """
        Load macros from the configuration file.
        
        Returns:
            True if loaded successfully, False otherwise
        """
        try:
            if not self.config_path.exists():
                print(f"Macros file not found: {self.config_path}")
                return False
            
            with open(self.config_path, 'r') as f:
                data = json.load(f)
            
            self.macros = []
            for macro_data in data.get("macros", []):
                try:
                    gesture = GestureType(macro_data["gesture"])
                    action = MacroAction(
                        type=macro_data["action"]["type"],
                        value=macro_data["action"]["value"]
                    )
                    macro = Macro(
                        id=macro_data["id"],
                        name=macro_data.get("name", macro_data["id"]),
                        gesture=gesture,
                        fingers=macro_data.get("fingers", []),
                        action=action,
                        enabled=macro_data.get("enabled", True)
                    )
                    self.macros.append(macro)
                except (KeyError, ValueError) as e:
                    print(f"Error parsing macro: {e}")
                    continue
            
            return True
        except Exception as e:
            print(f"Error loading macros: {e}")
            return False
    
    def save(self) -> bool:
        """
        Save macros to the configuration file.
        
        Returns:
            True if saved successfully, False otherwise
        """
        try:
            # Ensure directory exists
            self.config_path.parent.mkdir(parents=True, exist_ok=True)
            
            data = {
                "version": 1,
                "macros": [
                    {
                        "id": macro.id,
                        "name": macro.name,
                        "gesture": macro.gesture.value,
                        "fingers": macro.fingers,
                        "action": {
                            "type": macro.action.type,
                            "value": macro.action.value
                        },
                        "enabled": macro.enabled
                    }
                    for macro in self.macros
                ]
            }
            
            with open(self.config_path, 'w') as f:
                json.dump(data, f, indent=2)
            
            return True
        except Exception as e:
            print(f"Error saving macros: {e}")
            return False
    
    def get_enabled_macros(self) -> List[Macro]:
        """Get list of enabled macros."""
        return [m for m in self.macros if m.enabled]
    
    def match_gesture(
        self,
        gesture: GestureType,
        extended_fingers: List[int]
    ) -> Optional[Macro]:
        """
        Find a matching macro for the given gesture.
        
        Args:
            gesture: Detected gesture type
            extended_fingers: List of extended finger tip indices
            
        Returns:
            Matching Macro if found, None otherwise
        """
        for macro in self.get_enabled_macros():
            # Check gesture type matches
            if macro.gesture != gesture:
                continue
            
            # Check required fingers are extended
            if macro.fingers:
                if not all(f in extended_fingers for f in macro.fingers):
                    continue
            
            return macro
        
        return None
    
    def add_macro(
        self,
        name: str,
        gesture: GestureType,
        action_type: str,
        action_value: str,
        fingers: Optional[List[int]] = None
    ) -> Macro:
        """
        Add a new macro.
        
        Args:
            name: Human-readable name
            gesture: Gesture type to trigger
            action_type: Type of action ("key", "combo", "command")
            action_value: Action value
            fingers: Required finger tip indices (optional)
            
        Returns:
            The created Macro
        """
        # Generate unique ID
        base_id = name.lower().replace(" ", "_")
        macro_id = base_id
        counter = 1
        while any(m.id == macro_id for m in self.macros):
            macro_id = f"{base_id}_{counter}"
            counter += 1
        
        macro = Macro(
            id=macro_id,
            name=name,
            gesture=gesture,
            fingers=fingers or [],
            action=MacroAction(type=action_type, value=action_value),
            enabled=True
        )
        
        self.macros.append(macro)
        return macro
    
    def remove_macro(self, macro_id: str) -> bool:
        """
        Remove a macro by ID.
        
        Args:
            macro_id: ID of macro to remove
            
        Returns:
            True if removed, False if not found
        """
        for i, macro in enumerate(self.macros):
            if macro.id == macro_id:
                self.macros.pop(i)
                return True
        return False
    
    def update_macro(self, macro_id: str, **kwargs) -> bool:
        """
        Update a macro's properties.
        
        Args:
            macro_id: ID of macro to update
            **kwargs: Properties to update
            
        Returns:
            True if updated, False if not found
        """
        for macro in self.macros:
            if macro.id == macro_id:
                for key, value in kwargs.items():
                    if hasattr(macro, key):
                        setattr(macro, key, value)
                return True
        return False
    
    def get_available_gestures(self) -> List[str]:
        """Get list of available gesture types."""
        return [g.value for g in GestureType if g != GestureType.NONE]
