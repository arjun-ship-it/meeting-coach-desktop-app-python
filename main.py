"""
Meeting Recording Application - Setup and Usage Instructions

Setup:
1. Install required packages:
   pip install -r requirements.txt

2. Enable "Stereo Mix" in Windows Sound Settings:
   - Open Sound Settings
   - Click "Sound Control Panel"
   - Enable "Stereo Mix" in Recording devices
   - If not available, you may need a virtual audio cable

3. Run the application:
   python main.py

Features:
- Records both system audio and microphone input
- Automatically detects Zoom, Teams, and Google Meet sessions
- Recordings are saved in ./recordings folder
- Modern dark theme interface

Controls:
- Click "Start Recording" to begin recording
- Click "Stop Recording" to end and save recording
- Recordings are automatically saved with timestamp filenames
"""

import customtkinter as ctk
import sounddevice as sd
import soundfile as sf
import numpy as np
import threading
import datetime
import os
import sys
from meeting_detector import MeetingDetector
from recorder import AudioRecorder

def get_base_path():
    """Get base path for resources whether running as script or frozen exe"""
    if getattr(sys, 'frozen', False):
        return sys._MEIPASS
    return os.path.dirname(os.path.abspath(__file__))

class MeetingCoachApp:
    def __init__(self):
        self.root = ctk.CTk()
        self.root.title("Meeting Coach")
        self.root.geometry("800x600")
        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")
        
        self.recording = False
        self.recordings_dir = os.path.join(os.path.expanduser('~'), 'MeetingCoach', 'recordings')
        if not os.path.exists(self.recordings_dir):
            os.makedirs(self.recordings_dir)
        
        self.recorder = AudioRecorder(self.recordings_dir)  # Pass recordings directory
        self.detector = MeetingDetector()
        
        self.base_path = get_base_path()
        
        self.setup_ui()
        
    def setup_ui(self):
        # Main frame
        self.main_frame = ctk.CTkFrame(self.root)
        self.main_frame.pack(fill="both", expand=True, padx=20, pady=20)
        
        # Title
        self.title_label = ctk.CTkLabel(
            self.main_frame, 
            text="Meeting Coach",
            font=("Helvetica", 24, "bold")
        )
        self.title_label.pack(pady=20)
        
        # Status frame
        self.status_frame = ctk.CTkFrame(self.main_frame)
        self.status_frame.pack(fill="x", padx=20, pady=10)
        
        self.status_label = ctk.CTkLabel(
            self.status_frame,
            text="Status: Not Recording",
            font=("Helvetica", 16)
        )
        self.status_label.pack(pady=10)
        
        # Add recording path display
        self.path_label = ctk.CTkLabel(
            self.status_frame,
            text=f"Recordings saved to: {self.recordings_dir}",
            font=("Helvetica", 12)
        )
        self.path_label.pack(pady=5)
        
        # Controls frame
        self.controls_frame = ctk.CTkFrame(self.main_frame)
        self.controls_frame.pack(fill="x", padx=20, pady=10)
        
        self.record_button = ctk.CTkButton(
            self.controls_frame,
            text="Start Recording",
            command=self.toggle_recording,
            width=200,
            height=40
        )
        self.record_button.pack(pady=10)
        
    def toggle_recording(self):
        if not self.recording:
            self.start_recording()
        else:
            self.stop_recording()
            
    def start_recording(self):
        self.recording = True
        self.record_button.configure(text="Stop Recording")
        self.status_label.configure(text="Status: Recording...")
        self.recorder.start_recording()
        
    def stop_recording(self):
        try:
            self.recording = False
            self.record_button.configure(text="Start Recording")
            self.status_label.configure(text="Status: Saving Recording...")
            saved_file = self.recorder.stop_recording()
            if saved_file:
                self.status_label.configure(text=f"Status: Saved - {os.path.basename(saved_file)}")
            else:
                self.status_label.configure(text="Status: Error Saving Recording")
        except Exception as e:
            self.status_label.configure(text=f"Status: Error - {str(e)}")
        
    def run(self):
        self.root.mainloop()

if __name__ == "__main__":
    app = MeetingCoachApp()
    app.run()
