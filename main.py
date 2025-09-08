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
        
        # Audio source selection
        self.audio_source_frame = ctk.CTkFrame(self.status_frame)
        self.audio_source_frame.pack(fill="x", pady=10)
        
        self.source_label = ctk.CTkLabel(
            self.audio_source_frame,
            text="Audio Source:",
            font=("Helvetica", 14, "bold")
        )
        self.source_label.pack(pady=5)
        
        # Get available recording modes
        available_modes = self.recorder.get_available_modes()
        
        # Create radio buttons for audio source selection
        # Prefer 'both' if available, then 'system', then first available
        default_mode = "microphone"
        if "both" in available_modes:
            default_mode = "both"
        elif "system" in available_modes:
            default_mode = "system"
        elif available_modes:
            default_mode = available_modes[0]
        
        self.audio_source_var = ctk.StringVar(value=default_mode)
        
        if "system" in available_modes:
            self.system_radio = ctk.CTkRadioButton(
                self.audio_source_frame,
                text="System Audio (Videos, Music, etc.)",
                variable=self.audio_source_var,
                value="system",
                command=self.on_audio_source_change
            )
            self.system_radio.pack(pady=2)
        
        if "microphone" in available_modes:
            self.mic_radio = ctk.CTkRadioButton(
                self.audio_source_frame,
                text="Microphone Input",
                variable=self.audio_source_var,
                value="microphone",
                command=self.on_audio_source_change
            )
            self.mic_radio.pack(pady=2)
        
        if "both" in available_modes:
            self.both_radio = ctk.CTkRadioButton(
                self.audio_source_frame,
                text="Both (System + Microphone)",
                variable=self.audio_source_var,
                value="both",
                command=self.on_audio_source_change
            )
            self.both_radio.pack(pady=2)
        
        # Show warning if no audio sources available
        if not available_modes:
            self.warning_label = ctk.CTkLabel(
                self.audio_source_frame,
                text="⚠️ No audio sources available",
                font=("Helvetica", 12),
                text_color="orange"
            )
            self.warning_label.pack(pady=5)
        
        # Set initial recording mode
        if available_modes:
            self.recorder.set_recording_mode(self.audio_source_var.get())
            
        # If system audio available, add output device dropdown
        if "system" in available_modes:
            self.device_label = ctk.CTkLabel(
                self.audio_source_frame,
                text="System Output Device:",
                font=("Helvetica", 12)
            )
            self.device_label.pack(pady=4)
            
            device_options = self.recorder.get_system_output_device_options()
            if not device_options:
                device_options = ["(no WASAPI outputs found)"]
            self.device_var = ctk.StringVar(value=device_options[0])
            
            def on_device_change(choice):
                if choice and choice != "(no WASAPI outputs found)" and not self.recording:
                    try:
                        self.recorder.set_system_output_device_by_name(choice)
                    except Exception as e:
                        self.status_label.configure(text=f"Error selecting device: {e}")
            
            self.device_menu = ctk.CTkOptionMenu(
                self.audio_source_frame,
                values=device_options,
                variable=self.device_var,
                command=on_device_change
            )
            self.device_menu.pack(pady=2)
        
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
    
    def on_audio_source_change(self):
        """Called when user changes audio source selection"""
        try:
            if not self.recording:  # Only allow changes when not recording
                selected_mode = self.audio_source_var.get()
                self.recorder.set_recording_mode(selected_mode)
                self.status_label.configure(text=f"Status: Ready - {selected_mode.title()} Audio")
            else:
                # If recording, revert to previous selection
                current_mode = self.recorder.recording_mode
                self.audio_source_var.set(current_mode)
                self.status_label.configure(text="Cannot change audio source while recording")
        except Exception as e:
            self.status_label.configure(text=f"Error: {str(e)}")
        
    def toggle_recording(self):
        if not self.recording:
            self.start_recording()
        else:
            self.stop_recording()
            
    def start_recording(self):
        try:
            self.recording = True
            self.record_button.configure(text="Stop Recording")
            
            # Show which audio source is being used
            if self.recorder.recording_mode == "both":
                audio_source = "System + Microphone"
            else:
                audio_source = self.recorder.recording_mode.title()
            self.status_label.configure(text=f"Status: Recording {audio_source} Audio...")
            
            self.recorder.start_recording()
        except Exception as e:
            self.recording = False
            self.record_button.configure(text="Start Recording")
            self.status_label.configure(text=f"Error starting recording: {str(e)}")
        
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
