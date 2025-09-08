import os
import sys
import winreg
import shutil
import win32com.client
from pathlib import Path

def create_shortcut(target_path, shortcut_path):
    shell = win32com.client.Dispatch("WScript.Shell")
    shortcut = shell.CreateShortCut(shortcut_path)
    shortcut.Targetpath = target_path
    shortcut.WorkingDirectory = os.path.dirname(target_path)
    shortcut.save()

def install():
    # Application paths
    app_name = "MeetingCoach"
    install_dir = os.path.join(os.environ["ProgramFiles"], app_name)
    exe_path = os.path.join(install_dir, "MeetingCoach.exe")
    
    # Create install directory
    os.makedirs(install_dir, exist_ok=True)
    
    # Copy executable
    current_exe = sys.executable if getattr(sys, 'frozen', False) else "dist/MeetingCoach.exe"
    shutil.copy2(current_exe, exe_path)
    
    # Create shortcuts
    desktop_path = os.path.join(os.environ["USERPROFILE"], "Desktop")
    start_menu_path = os.path.join(os.environ["ProgramData"], "Microsoft", "Windows", "Start Menu", "Programs")
    
    create_shortcut(exe_path, os.path.join(desktop_path, f"{app_name}.lnk"))
    create_shortcut(exe_path, os.path.join(start_menu_path, f"{app_name}.lnk"))
    
    # Add to registry for uninstall
    key_path = f"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\{app_name}"
    try:
        key = winreg.CreateKeyEx(winreg.HKEY_LOCAL_MACHINE, key_path, 0, winreg.KEY_WRITE)
        winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, app_name)
        winreg.SetValueEx(key, "UninstallString", 0, winreg.REG_SZ, exe_path)
        winreg.CloseKey(key)
    except Exception as e:
        print(f"Error adding to registry: {e}")

if __name__ == "__main__":
    if not getattr(sys, 'frozen', False):
        print("Please run the installer from the compiled exe")
        sys.exit(1)
    
    try:
        install()
        print("Installation completed successfully!")
    except Exception as e:
        print(f"Installation failed: {e}")
        sys.exit(1)
