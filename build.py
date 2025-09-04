import PyInstaller.__main__
import os
from PIL import Image

def create_icon():
    # Create a simple icon if it doesn't exist
    icon_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'app_icon.ico')
    if not os.path.exists(icon_path):
        img = Image.new('RGB', (256, 256), color='blue')
        img.save(icon_path, format='ICO')
    return icon_path

def build_main_app():
    PyInstaller.__main__.run([
        'main.py',
        '--name=MeetingCoach',
        '--onefile',
        '--windowed',
        '--icon=app_icon.ico',
        '--add-data=README.md;.'
    ])

def build_installer():
    PyInstaller.__main__.run([
        'installer.py',
        '--name=MeetingCoachSetup',
        '--onefile',
        '--uac-admin',  # Request admin rights
        '--icon=app_icon.ico'
    ])

# Create icon first
icon_path = create_icon()

# Get the current directory
current_dir = os.path.dirname(os.path.abspath(__file__))

if __name__ == "__main__":
    build_main_app()
    build_installer()
