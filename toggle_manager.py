"""
Toggle Manager
Handles system tray icon and hotkey for easy toggling
"""
import threading
import pystray
from PIL import Image, ImageDraw
import pynput
from pynput import keyboard


class ToggleManager:
    """Manages system tray icon and hotkey for toggling macro keyboard"""
    
    def __init__(self, app_instance):
        """
        Initialize toggle manager
        
        Args:
            app_instance: LaunchpadMacroApp instance to control
        """
        self.app = app_instance
        self.icon = None
        self.hotkey_listener = None
        self.tray_thread = None
        self.running = False
        
    def create_icon_image(self, active: bool) -> Image.Image:
        """
        Create system tray icon image
        
        Args:
            active: Whether macro keyboard is active
            
        Returns:
            PIL Image object
        """
        # Create a simple icon: green circle if active, red if inactive
        size = 64
        image = Image.new('RGB', (size, size), color='white')
        draw = ImageDraw.Draw(image)
        
        # Draw circle
        margin = 8
        if active:
            # Green for active
            draw.ellipse([margin, margin, size-margin, size-margin], 
                        fill='green', outline='darkgreen', width=2)
            # Draw "M" for Macro
            draw.text((size//2-8, size//2-8), "M", fill='white')
        else:
            # Red/gray for inactive
            draw.ellipse([margin, margin, size-margin, size-margin], 
                        fill='gray', outline='darkgray', width=2)
            # Draw "X" for disabled
            draw.text((size//2-6, size//2-8), "X", fill='white')
        
        return image
    
    def setup_menu(self, active: bool) -> pystray.Menu:
        """
        Create system tray menu
        
        Args:
            active: Whether macro keyboard is currently active
            
        Returns:
            pystray.Menu object
        """
        status_text = f"Status: {'ACTIVE' if active else 'INACTIVE'}"
        toggle_text = "Deactivate" if active else "Activate"
        
        menu = pystray.Menu(
            pystray.MenuItem(
                status_text,
                lambda: None,
                enabled=False
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                toggle_text,
                self.toggle,
                default=True
            ),
            pystray.MenuItem(
                "Hotkey: Ctrl+Shift+L",
                lambda: None,
                enabled=False
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Exit",
                self.exit_app
            )
        )
        return menu
    
    def toggle(self, icon=None, item=None):
        """Toggle macro keyboard on/off"""
        if self.app.is_active():
            self.app.deactivate()
        else:
            self.app.activate()
        self.update_icon()
    
    def exit_app(self, icon=None, item=None):
        """Exit the application"""
        self.stop()
        self.app.shutdown()
        if self.icon:
            self.icon.stop()
    
    def update_icon(self):
        """Update system tray icon based on current state"""
        if self.icon:
            active = self.app.is_active()
            self.icon.icon = self.create_icon_image(active)
            self.icon.menu = self.setup_menu(active)
    
    def on_hotkey_press(self):
        """Handle hotkey press"""
        self.toggle()
    
    def start(self):
        """Start system tray and hotkey listener"""
        if self.running:
            return
        
        self.running = True
        
        # Create initial icon
        active = self.app.is_active() if hasattr(self.app, 'is_active') else False
        icon_image = self.create_icon_image(active)
        menu = self.setup_menu(active)
        
        # Create system tray icon
        self.icon = pystray.Icon("Launchpad Macro", icon_image, "Launchpad Macro Keyboard", menu)
        
        # Start system tray in separate thread
        self.tray_thread = threading.Thread(target=self.icon.run, daemon=True)
        self.tray_thread.start()
        
        # Set up global hotkey (Ctrl+Shift+L)
        def on_activate():
            self.on_hotkey_press()
        
        try:
            hotkey = keyboard.HotKey(
                keyboard.HotKey.parse('<ctrl>+<shift>+l'),
                on_activate
            )
            
            def on_press(key):
                hotkey.press(key)
            
            def on_release(key):
                hotkey.release(key)
            
            self.hotkey_listener = keyboard.Listener(
                on_press=on_press,
                on_release=on_release
            )
            self.hotkey_listener.start()
            print("Hotkey registered: Ctrl+Shift+L (toggle macro keyboard)")
        except Exception as e:
            print(f"Warning: Could not register hotkey: {e}")
            print("You can still toggle via system tray icon")
    
    def stop(self):
        """Stop system tray and hotkey listener"""
        self.running = False
        if self.hotkey_listener:
            self.hotkey_listener.stop()
        if self.icon:
            self.icon.stop()
