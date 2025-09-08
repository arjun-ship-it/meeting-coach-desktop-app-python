import psutil
import win32gui
import win32process

class MeetingDetector:
    def __init__(self):
        self.meeting_apps = {
            'zoom.exe': 'Zoom',
            'teams.exe': 'Microsoft Teams',
            'meet.google.com': 'Google Meet'
        }
        
    def get_active_meeting(self):
        for proc in psutil.process_iter(['pid', 'name']):
            try:
                if proc.info['name'].lower() in self.meeting_apps:
                    return self.meeting_apps[proc.info['name'].lower()]
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass
                
        # Check for browser-based meetings
        def callback(hwnd, extra):
            if win32gui.IsWindowVisible(hwnd):
                _, pid = win32process.GetWindowThreadProcessId(hwnd)
                try:
                    title = win32gui.GetWindowText(hwnd)
                    if 'meet.google.com' in title.lower():
                        extra['meeting'] = 'Google Meet'
                except:
                    pass
        
        extra = {'meeting': None}
        win32gui.EnumWindows(callback, extra)
        return extra['meeting']
