"""
Macro Handler
Handles application launching and macro execution
"""
import subprocess
import os
import json
from typing import Dict, Optional, List
from pathlib import Path


class MacroHandler:
    """Manages macro actions (application launching, etc.)"""
    
    def __init__(self, config_path: str = "config.json"):
        """
        Initialize macro handler
        
        Args:
            config_path: Path to configuration JSON file
        """
        self.config_path = config_path
        self.macros: Dict[int, Dict] = {}
        self.load_config()
    
    def load_config(self):
        """Load macro configuration from JSON file"""
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, 'r') as f:
                    config = json.load(f)
                    self.macros = config.get('macros', {})
                    # Convert string keys to integers
                    self.macros = {int(k): v for k, v in self.macros.items()}
                print(f"Loaded {len(self.macros)} macro mappings from {self.config_path}")
            except Exception as e:
                print(f"Error loading config: {e}")
                self.macros = {}
        else:
            print(f"Config file not found: {self.config_path}. Using empty configuration.")
            self.macros = {}
    
    def save_config(self):
        """Save macro configuration to JSON file"""
        try:
            config = {
                'macros': {str(k): v for k, v in self.macros.items()}
            }
            with open(self.config_path, 'w') as f:
                json.dump(config, f, indent=2)
            print(f"Saved configuration to {self.config_path}")
        except Exception as e:
            print(f"Error saving config: {e}")
    
    def add_macro(self, note: int, action_type: str, action_data: Dict):
        """
        Add or update a macro mapping
        
        Args:
            note: MIDI note number
            action_type: Type of action ('app', 'script', 'command')
            action_data: Dictionary with action details
        """
        self.macros[note] = {
            'type': action_type,
            **action_data
        }
        self.save_config()
    
    def remove_macro(self, note: int):
        """Remove a macro mapping"""
        if note in self.macros:
            del self.macros[note]
            self.save_config()
    
    def execute_macro(self, note: int) -> bool:
        """
        Execute macro for a given note
        
        Args:
            note: MIDI note number
            
        Returns:
            True if macro was executed, False if not found
        """
        if note not in self.macros:
            return False
        
        macro = self.macros[note]
        action_type = macro.get('type', 'app')
        
        try:
            if action_type == 'app':
                return self._launch_application(macro)
            elif action_type == 'script':
                return self._run_script(macro)
            elif action_type == 'command':
                return self._run_command(macro)
            else:
                print(f"Unknown action type: {action_type}")
                return False
        except Exception as e:
            print(f"Error executing macro for note {note}: {e}")
            return False
    
    def _launch_application(self, macro: Dict) -> bool:
        """
        Launch an application
        
        Args:
            macro: Macro dictionary with 'path' key
            
        Returns:
            True if successful
        """
        app_path = macro.get('path')
        if not app_path:
            print("No application path specified")
            return False
        
        # Expand user path and environment variables
        app_path = os.path.expanduser(os.path.expandvars(app_path))
        
        if not os.path.exists(app_path):
            print(f"Application not found: {app_path}")
            return False
        
        try:
            # Use os.startfile on Windows for better compatibility
            if os.name == 'nt':  # Windows
                os.startfile(app_path)
            else:
                # Unix-like systems
                subprocess.Popen([app_path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            
            print(f"Launched application: {app_path}")
            return True
        except Exception as e:
            print(f"Failed to launch application: {e}")
            return False
    
    def _run_script(self, macro: Dict) -> bool:
        """
        Run a script file
        
        Args:
            macro: Macro dictionary with 'path' and optional 'args' keys
            
        Returns:
            True if successful
        """
        script_path = macro.get('path')
        if not script_path:
            print("No script path specified")
            return False
        
        script_path = os.path.expanduser(os.path.expandvars(script_path))
        args = macro.get('args', [])
        
        try:
            if script_path.endswith('.py'):
                subprocess.Popen(['python', script_path] + args, 
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif script_path.endswith('.bat') or script_path.endswith('.cmd'):
                subprocess.Popen([script_path] + args, shell=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            elif script_path.endswith('.ps1'):
                subprocess.Popen(['powershell', '-File', script_path] + args,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                subprocess.Popen([script_path] + args,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            
            print(f"Executed script: {script_path}")
            return True
        except Exception as e:
            print(f"Failed to run script: {e}")
            return False
    
    def _run_command(self, macro: Dict) -> bool:
        """
        Run a shell command
        
        Args:
            macro: Macro dictionary with 'command' key
            
        Returns:
            True if successful
        """
        command = macro.get('command')
        if not command:
            print("No command specified")
            return False
        
        try:
            if os.name == 'nt':  # Windows
                subprocess.Popen(command, shell=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                subprocess.Popen(command, shell=True,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            
            print(f"Executed command: {command}")
            return True
        except Exception as e:
            print(f"Failed to run command: {e}")
            return False
    
    def get_macro_info(self, note: int) -> Optional[Dict]:
        """Get information about a macro"""
        return self.macros.get(note)
