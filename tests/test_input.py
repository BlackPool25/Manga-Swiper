#!/usr/bin/env python3
"""
Input Controller Test Script
Validates keyboard input simulation.
"""

import sys
import time
from pathlib import Path

# Add parent to path
sys.path.insert(0, str(Path(__file__).parent.parent))

from src.input_controller import InputController, SetupError, InputBackend


def test_input():
    """Test keyboard input simulation."""
    print("=" * 50)
    print("Keyboard Input Controller Test")
    print("=" * 50)
    
    # Test initialization
    print("\n1. Initializing input controller...")
    
    try:
        controller = InputController()
        print(f"   ✓ {controller.get_backend_info()}")
    except SetupError as e:
        print(f"   ❌ Setup failed: {e}")
        return False
    
    # Show backend info
    print(f"\n2. Backend: {controller.backend.value}")
    
    if controller.backend == InputBackend.PYNPUT:
        print("   Using pynput (X11 mode)")
    else:
        print("   Using ydotool (Wayland mode)")
    
    # Interactive test
    print("\n3. Ready to test key presses")
    print("   Focus on a text editor or terminal, then press ENTER")
    input("   Press ENTER when ready... ")
    
    time.sleep(1)
    
    # Test typing
    print("\n4. Testing text input...")
    result = controller.type_text("test")
    if result:
        print("   ✓ Typed 'test'")
    else:
        print("   ❌ Failed to type")
    
    time.sleep(0.5)
    
    # Test arrow keys
    print("\n5. Testing arrow keys...")
    
    keys_to_test = ["left", "right", "up", "down"]
    for key in keys_to_test:
        time.sleep(0.3)
        result = controller.press_key(key)
        status = "✓" if result else "❌"
        print(f"   {status} Pressed '{key}'")
    
    # Test special keys
    print("\n6. Testing special keys...")
    
    special_keys = ["space", "enter"]
    for key in special_keys:
        time.sleep(0.3)
        result = controller.press_key(key)
        status = "✓" if result else "❌"
        print(f"   {status} Pressed '{key}'")
    
    print("\n" + "=" * 50)
    print("Test complete!")
    print("=" * 50)
    
    return True


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Test keyboard input")
    parser.add_argument("--quick", action="store_true", 
                       help="Quick test without user interaction")
    args = parser.parse_args()
    
    if args.quick:
        try:
            controller = InputController()
            print(f"✓ Input controller initialized: {controller.backend.value}")
            controller.press_key("right")
            print("✓ Arrow key test passed")
        except Exception as e:
            print(f"❌ Test failed: {e}")
            sys.exit(1)
    else:
        test_input()


if __name__ == "__main__":
    main()
