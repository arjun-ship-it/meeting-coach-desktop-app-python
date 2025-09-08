# Meeting Coach

A desktop application for recording online meetings.

## Building from Source

1. Clone the repository:
   ```bash
   git clone https://github.com/yourusername/Desktop-Meeting-Coach.git
   cd Desktop-Meeting-Coach
   ```

2. Create and activate virtual environment:
   ```bash
   python -m venv .venv
   .venv\Scripts\activate
   ```

3. Install required packages:
   ```bash
   pip install -r requirements.txt
   pip install pyinstaller
   ```

4. Run the build script:
   ```bash
   python build.py
   ```

5. Find the executable in the `dist` folder:
   - The executable will be named `MeetingCoach.exe`
   - You can distribute this single file to users

## Installation

1. Download the latest release from the releases page
2. Run MeetingCoach.exe
3. Enable "Stereo Mix" in Windows Sound Settings if needed

## Usage

1. Click "Start Recording" to begin recording
2. Click "Stop Recording" to save the recording
3. Recordings are saved in your Documents/MeetingCoach/recordings folder
