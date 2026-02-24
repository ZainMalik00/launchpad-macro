"""
Setup script to create virtual environment, install dependencies, and verify Launchpad connection
"""
import json
import sys
import subprocess
import os
import shutil
from pathlib import Path

# Default config structure when creating config.json for the first time
DEFAULT_CONFIG = {
    "launchpad_type": "mk2",
    "macros": {},
    "colors": {
        "default": 60,
        "app": 5,
        "script": 21,
        "command": 13,
        "mode_button": 62,
        "mode_button_animation": 21,
    },
    "animations": {"modes": ["rainbow", "wave_horizontal", "wave_vertical", "radial"]},
    "mode_switcher_button": 19,
}


def check_python_version():
    """Check if Python version is compatible"""
    if sys.version_info < (3, 7):
        print("Error: Python 3.7 or higher is required")
        print(f"Current version: {sys.version}")
        return False
    print(f"✓ Python version: {sys.version.split()[0]}")
    return True


def get_venv_python():
    """Get the Python executable path in the virtual environment"""
    if sys.platform == 'win32':
        return Path('venv') / 'Scripts' / 'python.exe'
    else:
        return Path('venv') / 'bin' / 'python'


def get_venv_pip():
    """Get the pip executable path in the virtual environment"""
    if sys.platform == 'win32':
        return Path('venv') / 'Scripts' / 'pip.exe'
    else:
        return Path('venv') / 'bin' / 'pip'


def create_virtual_environment():
    """Create virtual environment"""
    venv_path = Path('venv')
    
    if venv_path.exists():
        print("\nVirtual environment already exists.")
        recreate = input("Do you want to recreate it? (y/n): ").lower().strip()
        if recreate == 'y':
            print("Removing existing virtual environment...")
            try:
                shutil.rmtree(venv_path)
            except Exception as e:
                print(f"Error removing existing venv: {e}")
                return False
        else:
            print("Using existing virtual environment.")
            return True
    
    print("\nCreating virtual environment...")
    try:
        subprocess.check_call([sys.executable, "-m", "venv", "venv"])
        print("✓ Virtual environment created successfully")
        return True
    except subprocess.CalledProcessError as e:
        print(f"✗ Error creating virtual environment: {e}")
        return False
    except Exception as e:
        print(f"✗ Error creating virtual environment: {e}")
        return False


def install_dependencies():
    """Install required dependencies in virtual environment"""
    venv_python = get_venv_python()
    venv_pip = get_venv_pip()
    
    if not venv_python.exists():
        print("Error: Virtual environment Python not found")
        return False
    
    print("\nUpgrading pip...")
    try:
        subprocess.check_call([str(venv_python), "-m", "pip", "install", "--upgrade", "pip"])
    except subprocess.CalledProcessError as e:
        print(f"Warning: Could not upgrade pip: {e}")
    
    print("\nInstalling dependencies...")
    try:
        subprocess.check_call([str(venv_python), "-m", "pip", "install", "-r", "requirements.txt"])
        print("✓ Dependencies installed successfully")
        return True
    except subprocess.CalledProcessError as e:
        print(f"✗ Error installing dependencies: {e}")
        return False


def check_midi_devices():
    """Check for available MIDI devices using venv Python"""
    venv_python = get_venv_python()
    
    if not venv_python.exists():
        print("Warning: Cannot check MIDI devices - virtual environment not set up")
        return False
    
    print("\nChecking for MIDI devices...")
    try:
        # Import mido using venv Python
        result = subprocess.run(
            [str(venv_python), "-c", 
             "import mido; inputs = mido.get_input_names(); outputs = mido.get_output_names(); "
             "print('INPUTS:', inputs); print('OUTPUTS:', outputs); "
             "launchpad = any('launchpad' in n.lower() or 'novation' in n.lower() "
             "for n in inputs + outputs); print('LAUNCHPAD:', launchpad)"],
            capture_output=True,
            text=True
        )
        
        if result.returncode != 0:
            print("✗ Could not check MIDI devices (mido may not be installed)")
            return False
        
        # Parse output
        lines = result.stdout.strip().split('\n')
        inputs_line = [l for l in lines if l.startswith('INPUTS:')]
        outputs_line = [l for l in lines if l.startswith('OUTPUTS:')]
        launchpad_line = [l for l in lines if l.startswith('LAUNCHPAD:')]
        
        if inputs_line:
            inputs_str = inputs_line[0].replace('INPUTS: ', '').strip('[]')
            inputs = [s.strip().strip("'\"") for s in inputs_str.split(',')] if inputs_str else []
        else:
            inputs = []
        
        if outputs_line:
            outputs_str = outputs_line[0].replace('OUTPUTS: ', '').strip('[]')
            outputs = [s.strip().strip("'\"") for s in outputs_str.split(',')] if outputs_str else []
        else:
            outputs = []
        
        print(f"\nAvailable MIDI inputs ({len(inputs)}):")
        for name in inputs:
            marker = " ← Launchpad?" if 'launchpad' in name.lower() or 'novation' in name.lower() else ""
            print(f"  - {name}{marker}")
        
        print(f"\nAvailable MIDI outputs ({len(outputs)}):")
        for name in outputs:
            marker = " ← Launchpad?" if 'launchpad' in name.lower() or 'novation' in name.lower() else ""
            print(f"  - {name}{marker}")
        
        if launchpad_line:
            launchpad_found = 'True' in launchpad_line[0]
            if launchpad_found:
                print("\n✓ Launchpad detected!")
            else:
                print("\n⚠ Launchpad not automatically detected")
                print("  Make sure your Launchpad is connected via USB")
                print("  You may need to specify the device name manually")
        
        return True
    except Exception as e:
        print(f"✗ Error checking MIDI devices: {e}")
        return False


def ensure_launchpad_type_in_config():
    """
    Determine launchpad_type for config.json: use existing if valid, otherwise prompt user
    to select from available device configs and update config.json.
    """
    project_root = Path(__file__).resolve().parent
    config_path = project_root / "config.json"

    # Import from project (launchpad_config is in project root)
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))
    try:
        from launchpad_config import get_device_config, list_available_configs
    except ImportError as e:
        print(f"⚠ Could not load launchpad configs: {e}")
        print("  Skipping launchpad_type setup. You can set it in config.json or when running the app.")
        return

    # Load existing config if present
    config = None
    if config_path.exists():
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            print(f"⚠ Could not read config.json: {e}")

    # Determine launchpad_type
    launchpad_type = (config or {}).get("launchpad_type") if isinstance(config, dict) else None
    device_config = get_device_config(launchpad_type or "", project_root) if launchpad_type else None

    if device_config:
        print(f"\n✓ Using launchpad_type: {launchpad_type} ({device_config.get('display_name', launchpad_type)}) from config.json")
        return

    # Unable to determine: list options and prompt user
    available = list_available_configs(project_root)
    if not available:
        print("\n⚠ No Launchpad device configs found in launchpad_configs/. Add .json configs and run setup again.")
        return

    print("\nSelect Launchpad type for config.json:")
    for i, (key, display_name) in enumerate(available, 1):
        print(f"  {i}) {display_name} ({key})")
    while True:
        try:
            choice = input("Enter number: ").strip()
            idx = int(choice)
            if 1 <= idx <= len(available):
                chosen_key = available[idx - 1][0]
                break
        except ValueError:
            pass
        print("Invalid choice. Try again.")

    # Merge with existing config or use defaults, then write
    if config is None or not isinstance(config, dict):
        config = json.loads(json.dumps(DEFAULT_CONFIG))
    config["launchpad_type"] = chosen_key
    try:
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2)
        display_name = next((d for k, d in available if k == chosen_key), chosen_key)
        print(f"✓ Saved launchpad_type: {chosen_key} ({display_name}) to config.json")
    except OSError as e:
        print(f"✗ Could not write config.json: {e}")


def print_instructions():
    """Print post-setup instructions"""
    print("\n" + "="*50)
    print("Setup complete!")
    print("="*50)
    
    if sys.platform == 'win32':
        activate_cmd = "venv\\Scripts\\activate"
        run_cmd = "python main.py"
    else:
        activate_cmd = "source venv/bin/activate"
        run_cmd = "python main.py"
    
    print("\nNext steps:")
    print("1. Activate the virtual environment:")
    print(f"   {activate_cmd}")
    print("\n2. Edit config.json to set up your button mappings")
    print("\n3. Run the application:")
    print(f"   {run_cmd}")
    print("\nOr use the run script:")
    if sys.platform == 'win32':
        print("   run.bat")
    else:
        print("   ./run.sh")
    print("="*50)


def main():
    """Main setup function"""
    print("="*50)
    print("Launchpad Macro Keyboard - Setup")
    print("="*50)
    
    if not check_python_version():
        sys.exit(1)
    
    # Create virtual environment
    if not create_virtual_environment():
        sys.exit(1)
    
    # Install dependencies
    print("\n" + "-"*50)
    install_choice = input("Install dependencies? (y/n): ").lower().strip()
    if install_choice == 'y':
        if not install_dependencies():
            print("\nSetup failed. Please check the errors above.")
            sys.exit(1)
    else:
        print("Skipping dependency installation")
    
    # Check MIDI devices (only if dependencies are installed)
    if install_choice == 'y':
        print("\n" + "-"*50)
        check_choice = input("Check for MIDI devices? (y/n): ").lower().strip()
        if check_choice == 'y':
            check_midi_devices()

    # Determine launchpad_type in config.json (prompt to select if missing or invalid)
    print("\n" + "-"*50)
    ensure_launchpad_type_in_config()

    print_instructions()


if __name__ == "__main__":
    main()
