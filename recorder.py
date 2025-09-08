import sounddevice as sd
import soundfile as sf
import numpy as np
import datetime
import os
import logging
import traceback
import platform
import threading
import time

# Windows-specific imports for system audio capture (defer warnings until runtime)
WINDOWS_PYAUDIO_AVAILABLE = False
WINDOWS_PYCAW_AVAILABLE = False
if platform.system() == "Windows":
    try:
        import pyaudio
        WINDOWS_PYAUDIO_AVAILABLE = True
    except Exception as e:
        WINDOWS_PYAUDIO_AVAILABLE = False
    try:
        from pycaw.pycaw import AudioUtilities, AudioEndpointVolume  # optional
        from comtypes import CLSCTX_ALL  # optional
        WINDOWS_PYCAW_AVAILABLE = True
    except Exception:
        WINDOWS_PYCAW_AVAILABLE = False

class AudioRecorder:
    def __init__(self, recordings_dir):
        self.recording = False
        self.audio_data = []
        self.sample_rate = 44100
        self.channels = 2
        self.active_sample_rate = self.sample_rate
        self.recordings_dir = recordings_dir
        self.current_file = None
        self.recording_mode = "system"  # "system", "microphone", or "both"
        self.pyaudio_instance = None
        self.stream = None
        self.mic_stream = None  # For dual recording
        self.system_stream = None  # For dual recording
        self.mic_audio_data = []  # Separate buffer for mic data
        self.system_audio_data = []  # Separate buffer for system data
        
        # Setup more detailed logging
        logging.basicConfig(
            level=logging.DEBUG,
            format='%(asctime)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger(__name__)
        self.logger.info(f"Initializing recorder with directory: {recordings_dir}")
        
        # Initialize audio systems
        self.initialize_audio_systems()
        
    def _discover_wasapi_output_devices(self):
        """Discover Windows devices suitable for system audio recording."""
        self.wasapi_output_device_options = []  # list of (index, name)
        self.wasapi_output_device = None
        try:
            hostapis = sd.query_hostapis()
            devices = sd.query_devices()
            # Look for devices that can record system audio
            for idx, d in enumerate(devices):
                name = d.get('name', '').lower()
                # Stereo Mix devices are perfect for system audio recording
                if 'stereo mix' in name and d.get('max_input_channels', 0) > 0:
                    self.wasapi_output_device_options.append((idx, d.get('name', f'Device {idx}')))
                # WASAPI output devices can sometimes be used for loopback
                elif 'wasapi' in str(hostapis[d.get('hostapi', 0)].get('name', '')).lower() and d.get('max_output_channels', 0) > 0:
                    self.wasapi_output_device_options.append((idx, d.get('name', f'Device {idx}') + ' (WASAPI Loopback)'))
            
            # Default: prefer Stereo Mix, then first available
            default_output = None
            for idx, name in self.wasapi_output_device_options:
                if 'stereo mix' in name.lower():
                    default_output = idx
                    break
            if default_output is None and self.wasapi_output_device_options:
                default_output = self.wasapi_output_device_options[0][0]
            self.wasapi_output_device = default_output
        except Exception as e:
            self.logger.debug(f"Failed to discover system audio devices: {e}")
    
    def initialize_audio_systems(self):
        """Initialize both sounddevice and PyAudio for different recording modes"""
        # Initialize sounddevice for microphone recording
        try:
            devices = sd.query_devices()
            self.logger.debug(f"Available sounddevice devices: {devices}")
            
            # Find microphone device
            self.mic_device = None
            for idx, device in enumerate(devices):
                try:
                    if device['max_input_channels'] > 0:
                        sd.check_input_settings(
                            device=idx,
                            channels=self.channels,
                            samplerate=self.sample_rate
                        )
                        self.mic_device = idx
                        self.logger.info(f"Selected microphone device {idx}: {device['name']}")
                        break
                except Exception as e:
                    self.logger.debug(f"Skipping mic device {idx}: {e}")
                    
        except Exception as e:
            self.logger.error(f"Error initializing sounddevice: {e}")
            self.mic_device = None
        
        # Initialize PyAudio for system audio on Windows
        self.system_audio_available = False
        if platform.system() == "Windows" and WINDOWS_PYAUDIO_AVAILABLE:
            try:
                self.pyaudio_instance = pyaudio.PyAudio()
                
                # Find WASAPI loopback device (system audio)
                self.system_device_index = None
                for i in range(self.pyaudio_instance.get_device_count()):
                    device_info = self.pyaudio_instance.get_device_info_by_index(i)
                    if ("WASAPI" in device_info.get('name', '') and 
                        device_info.get('maxInputChannels', 0) > 0):
                        # Look for loopback device (system audio)
                        if "loopback" in device_info.get('name', '').lower():
                            self.system_device_index = i
                            self.system_audio_available = True
                            self.logger.info(f"Found system audio device: {device_info['name']}")
                            break
                
                # If no explicit loopback device, try to find default output device for loopback
                if not self.system_audio_available:
                    try:
                        # Get default output device info
                        default_output = self.pyaudio_instance.get_default_output_device_info()
                        # Try to use it as input for loopback
                        self.system_device_index = default_output['index']
                        self.system_audio_available = True
                        self.logger.info(f"Using default output device for system audio: {default_output['name']}")
                    except Exception as e:
                        self.logger.debug(f"Could not set up system audio loopback: {e}")
                        
            except Exception as e:
                self.logger.error(f"Error initializing PyAudio for system audio: {e}")
                self.system_audio_available = False

        # Discover WASAPI output devices for sounddevice loopback
        if platform.system() == "Windows":
            self._discover_wasapi_output_devices()

        # Fallback: try sounddevice WASAPI loopback if PyAudio not available
        if platform.system() == "Windows" and not self.system_audio_available:
            try:
                # sounddevice supports WASAPI hostapi on Windows; we can select the default output
                self.logger.debug(f"WASAPI options: {self.wasapi_output_device_options}")
                # mark available; we'll open an InputStream with loopback below
                if self.wasapi_output_device is not None:
                    self.system_audio_available = True
                    try:
                        name = next((n for i, n in self.wasapi_output_device_options if i == self.wasapi_output_device), str(self.wasapi_output_device))
                    except Exception:
                        name = str(self.wasapi_output_device)
                    self.logger.info(f"Using sounddevice WASAPI loopback on device {self.wasapi_output_device}: {name}")
            except Exception as e:
                self.logger.debug(f"WASAPI loopback fallback not available: {e}")
                
        # Summarize availability
        self.logger.info(f"System audio available: {self.system_audio_available}")
        self.logger.info(f"PyAudio available: {WINDOWS_PYAUDIO_AVAILABLE}")
        self.logger.info(f"PyCAW available: {WINDOWS_PYCAW_AVAILABLE}")
        self.logger.info(f"Microphone available: {self.mic_device is not None}")
    
    def set_recording_mode(self, mode):
        """Set recording mode: 'system', 'microphone', or 'both' for simultaneous recording"""
        if mode not in ["system", "microphone", "both"]:
            raise ValueError("Mode must be 'system', 'microphone', or 'both'")
        
        if mode == "system" and not self.system_audio_available:
            raise ValueError("System audio recording not available on this system")
        
        if mode == "microphone" and self.mic_device is None:
            raise ValueError("Microphone recording not available")
        
        if mode == "both" and (not self.system_audio_available or self.mic_device is None):
            raise ValueError("Both system audio and microphone must be available for dual recording")
            
        self.recording_mode = mode
        self.logger.info(f"Recording mode set to: {mode}")
    
    def get_available_modes(self):
        """Get list of available recording modes"""
        modes = []
        if self.system_audio_available:
            modes.append("system")
        if self.mic_device is not None:
            modes.append("microphone")
        if self.system_audio_available and self.mic_device is not None:
            modes.append("both")
        return modes

    def get_system_output_device_options(self):
        """Return list of display names for WASAPI output devices."""
        return [name for _, name in getattr(self, 'wasapi_output_device_options', [])]

    def set_system_output_device_by_name(self, name):
        """Set the WASAPI output device by its display name."""
        for idx, n in getattr(self, 'wasapi_output_device_options', []):
            if n == name:
                self.wasapi_output_device = idx
                self.logger.info(f"Selected WASAPI output device: {idx} - {name}")
                return True
        raise ValueError(f"Output device not found: {name}")
            
    def audio_callback_sounddevice(self, indata, frames, time, status):
        """Callback for sounddevice (microphone recording)"""
        try:
            if status:
                self.logger.warning(f'Audio callback status: {status}')
            if self.recording and indata is not None:
                self.logger.debug(f"Recording data shape: {indata.shape}, type: {indata.dtype}")
                self.audio_data.append(indata.copy())
        except Exception as e:
            self.logger.error(f"Error in sounddevice audio callback: {str(e)}")
    
    def audio_callback_mic_dual(self, indata, frames, time, status):
        """Callback for microphone in dual recording mode"""
        try:
            if status:
                self.logger.warning(f'Mic callback status: {status}')
            if self.recording and indata is not None:
                self.mic_audio_data.append(indata.copy())
        except Exception as e:
            self.logger.error(f"Error in mic dual callback: {str(e)}")
    
    def audio_callback_system_dual(self, indata, frames, time, status):
        """Callback for system audio in dual recording mode"""
        try:
            if status:
                self.logger.warning(f'System callback status: {status}')
            if self.recording and indata is not None:
                self.system_audio_data.append(indata.copy())
        except Exception as e:
            self.logger.error(f"Error in system dual callback: {str(e)}")
    
    def audio_callback_pyaudio(self, in_data, frame_count, time_info, status):
        """Callback for PyAudio (system audio recording)"""
        try:
            if self.recording and in_data:
                # Convert bytes to numpy array
                audio_array = np.frombuffer(in_data, dtype=np.float32)
                # Reshape for stereo if needed
                if self.channels == 2 and len(audio_array) % 2 == 0:
                    audio_array = audio_array.reshape(-1, 2)
                else:
                    audio_array = audio_array.reshape(-1, 1)
                
                self.audio_data.append(audio_array)
                self.logger.debug(f"System audio data shape: {audio_array.shape}")
        except Exception as e:
            self.logger.error(f"Error in PyAudio callback: {str(e)}")
        
        return (in_data, pyaudio.paContinue)
            
    def start_recording(self):
        try:
            self.recording = True
            self.audio_data = []
            self.mic_audio_data = []
            self.system_audio_data = []
            
            if self.recording_mode == "microphone":
                self._start_microphone_recording()
            elif self.recording_mode == "system":
                self._start_system_recording()
            elif self.recording_mode == "both":
                self._start_dual_recording()
            else:
                raise ValueError(f"Unknown recording mode: {self.recording_mode}")
                
        except Exception as e:
            self.logger.error(f"Error starting recording: {e}")
            self.recording = False
            raise
    
    def _start_microphone_recording(self):
        """Start microphone recording using sounddevice"""
        if self.mic_device is None:
            raise Exception("No microphone device available")
            
        self.active_sample_rate = self.sample_rate
        self.stream = sd.InputStream(
            device=self.mic_device,
            channels=self.channels,
            samplerate=self.sample_rate,
            callback=self.audio_callback_sounddevice
        )
        self.stream.start()
        self.logger.info(f"Microphone recording started on device {self.mic_device}")
    
    def _start_system_recording(self):
        """Start system audio recording using PyAudio WASAPI loopback or sounddevice loopback fallback"""
        if not self.system_audio_available:
            raise Exception("System audio recording not available")

        # Prefer PyAudio WASAPI loopback if available
        if self.pyaudio_instance is not None and WINDOWS_PYAUDIO_AVAILABLE and getattr(self, 'system_device_index', None) is not None:
            try:
                self.stream = self.pyaudio_instance.open(
                    format=pyaudio.paFloat32,
                    channels=self.channels,
                    rate=self.sample_rate,
                    input=True,
                    input_device_index=self.system_device_index,
                    stream_callback=self.audio_callback_pyaudio,
                    as_loopback=True
                )
                self.stream.start_stream()
                self.logger.info(f"System audio recording started on device {self.system_device_index} (PyAudio WASAPI loopback)")
                return
            except Exception as e:
                self.logger.debug(f"PyAudio WASAPI loopback open failed: {e}")

        # Fallback: sounddevice system audio recording
        try:
            target_device = getattr(self, 'wasapi_output_device', None)
            if target_device is None:
                raise Exception("No system audio device selected")
            dev_info = sd.query_devices(target_device)
            device_name = dev_info.get('name', 'Unknown')
            
            # Determine if this is a Stereo Mix device or WASAPI loopback
            is_stereo_mix = 'stereo mix' in device_name.lower()
            max_in_ch = int(dev_info.get('max_input_channels', 0) or 0)
            max_out_ch = int(dev_info.get('max_output_channels', 0) or 0)
            
            if is_stereo_mix:
                if max_in_ch <= 0:
                    raise Exception(f"Stereo Mix device has no input channels: {device_name}")
                # Use input channels for Stereo Mix
                channel_candidates = [min(2, max_in_ch), 1] if max_in_ch >= 1 else [1]
                wasapi_kwargs = {}  # No special settings needed for Stereo Mix
            else:
                if max_out_ch <= 0:
                    raise Exception(f"WASAPI device has no output channels: {device_name}")
                # Use WASAPI loopback for output devices
                channel_candidates = [min(2, max_out_ch), 1] if max_out_ch >= 1 else [1]
                wasapi_kwargs = {}
                if hasattr(sd, 'WASAPISettings'):
                    wasapi_kwargs['extra_settings'] = sd.WASAPISettings(loopback=True)

            rate_candidates = []
            try:
                rate_candidates.append(int(dev_info.get('default_samplerate')))  # may be float
            except Exception:
                pass
            for r in [48000, 44100]:
                if r not in rate_candidates:
                    rate_candidates.append(r)
            rate_candidates = [r for r in rate_candidates if r and r > 0]
            if not rate_candidates:
                rate_candidates = [self.sample_rate]

            last_error = None
            opened = False
            for rate in rate_candidates:
                for ch in channel_candidates:
                    try:
                        mode_desc = "Stereo Mix" if is_stereo_mix else "WASAPI Loopback"
                        self.logger.debug(f"Trying {mode_desc}: device={target_device}, name={device_name}, channels={ch}, rate={rate}")
                        tmp_stream = sd.InputStream(
                            device=target_device,
                            channels=ch,
                            samplerate=rate,
                            callback=self.audio_callback_sounddevice,
                            **wasapi_kwargs
                        )
                        tmp_stream.start()
                        # Success
                        self.stream = tmp_stream
                        self.channels = ch
                        self.active_sample_rate = rate
                        opened = True
                        self.logger.info(f"System audio recording started using {mode_desc} on device {target_device} ({ch} ch @ {rate} Hz)")
                        break
                    except Exception as e_try:
                        last_error = e_try
                        self.logger.debug(f"Open failed for ch={ch}, rate={rate}: {e_try}")
                if opened:
                    break
            if not opened:
                raise last_error or Exception("Failed to open system audio stream")
        except Exception as e:
            self.logger.error(f"Failed to start system audio recording: {e}")
            raise
    
    def _start_dual_recording(self):
        """Start both microphone and system audio recording simultaneously"""
        if self.mic_device is None:
            raise Exception("No microphone device available for dual recording")
        if not self.system_audio_available:
            raise Exception("System audio not available for dual recording")
        
        try:
            # Start microphone stream
            self.active_sample_rate = self.sample_rate
            self.mic_stream = sd.InputStream(
                device=self.mic_device,
                channels=self.channels,
                samplerate=self.sample_rate,
                callback=self.audio_callback_mic_dual
            )
            self.mic_stream.start()
            self.logger.info(f"Microphone stream started on device {self.mic_device}")
            
            # Start system audio stream
            target_device = getattr(self, 'wasapi_output_device', None)
            if target_device is None:
                raise Exception("No system audio device selected")
            
            dev_info = sd.query_devices(target_device)
            device_name = dev_info.get('name', 'Unknown')
            is_stereo_mix = 'stereo mix' in device_name.lower()
            
            if is_stereo_mix:
                max_in_ch = int(dev_info.get('max_input_channels', 0) or 0)
                if max_in_ch <= 0:
                    raise Exception(f"Stereo Mix device has no input channels: {device_name}")
                channel_candidates = [min(2, max_in_ch), 1] if max_in_ch >= 1 else [1]
                wasapi_kwargs = {}
            else:
                max_out_ch = int(dev_info.get('max_output_channels', 0) or 0)
                if max_out_ch <= 0:
                    raise Exception(f"WASAPI device has no output channels: {device_name}")
                channel_candidates = [min(2, max_out_ch), 1] if max_out_ch >= 1 else [1]
                wasapi_kwargs = {}
                if hasattr(sd, 'WASAPISettings'):
                    wasapi_kwargs['extra_settings'] = sd.WASAPISettings(loopback=True)
            
            # Try to match sample rate with microphone
            rate_candidates = [self.sample_rate]
            try:
                device_rate = int(dev_info.get('default_samplerate'))
                if device_rate not in rate_candidates:
                    rate_candidates.append(device_rate)
            except Exception:
                pass
            
            # Open system audio stream
            opened = False
            for rate in rate_candidates:
                for ch in channel_candidates:
                    try:
                        self.system_stream = sd.InputStream(
                            device=target_device,
                            channels=ch,
                            samplerate=rate,
                            callback=self.audio_callback_system_dual,
                            **wasapi_kwargs
                        )
                        self.system_stream.start()
                        opened = True
                        mode_desc = "Stereo Mix" if is_stereo_mix else "WASAPI Loopback"
                        self.logger.info(f"System audio stream started using {mode_desc} on device {target_device} ({ch} ch @ {rate} Hz)")
                        break
                    except Exception as e_try:
                        self.logger.debug(f"System stream open failed for ch={ch}, rate={rate}: {e_try}")
                if opened:
                    break
            
            if not opened:
                # Clean up mic stream if system failed
                self.mic_stream.stop()
                self.mic_stream.close()
                self.mic_stream = None
                raise Exception("Failed to open system audio stream for dual recording")
                
            self.logger.info("Dual recording started successfully (microphone + system audio)")
            
        except Exception as e:
            self.logger.error(f"Error starting dual recording: {e}")
            # Clean up any opened streams
            if hasattr(self, 'mic_stream') and self.mic_stream:
                try:
                    self.mic_stream.stop()
                    self.mic_stream.close()
                    self.mic_stream = None
                except:
                    pass
            if hasattr(self, 'system_stream') and self.system_stream:
                try:
                    self.system_stream.stop()
                    self.system_stream.close()
                    self.system_stream = None
                except:
                    pass
            raise
        
    def stop_recording(self):
        try:
            if self.recording:
                self.recording = False
                
                # Handle single stream recording
                if self.stream:
                    # Handle both PyAudio (stop_stream) and sounddevice (stop)
                    if hasattr(self.stream, 'stop_stream'):
                        self.stream.stop_stream()
                        self.stream.close()
                    else:
                        self.stream.stop()
                        self.stream.close()
                    self.stream = None
                
                # Handle dual stream recording
                if self.mic_stream:
                    self.mic_stream.stop()
                    self.mic_stream.close()
                    self.mic_stream = None
                
                if self.system_stream:
                    self.system_stream.stop()
                    self.system_stream.close()
                    self.system_stream = None
                
                return self.save_recording()
        except Exception as e:
            self.logger.error(f"Error stopping recording: {e}")
            return None
    
    def __del__(self):
        """Cleanup when recorder is destroyed"""
        try:
            if self.stream:
                if hasattr(self.stream, 'stop_stream'):
                    self.stream.stop_stream()
                    self.stream.close()
                else:
                    self.stream.stop()
                    self.stream.close()
            
            if self.pyaudio_instance:
                self.pyaudio_instance.terminate()
        except:
            pass  # Ignore cleanup errors
        
    def save_recording(self):
        try:
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = os.path.join(self.recordings_dir, f"recording_{timestamp}.wav")
            
            # Ensure directory exists
            os.makedirs(os.path.dirname(filename), exist_ok=True)
            
            # Handle different recording modes
            if self.recording_mode == "both":
                # Dual recording - mix microphone and system audio
                if not self.mic_audio_data and not self.system_audio_data:
                    self.logger.error("No audio data collected from either source")
                    return None
                
                audio_data = self._mix_dual_audio()
                if audio_data is None:
                    return None
                    
            else:
                # Single source recording
                if not self.audio_data:
                    self.logger.error("No audio data collected")
                    return None
                    
                self.logger.debug(f"Audio chunks collected: {len(self.audio_data)}")
                audio_data = np.concatenate(self.audio_data, axis=0)
                self.logger.debug(f"Concatenated audio shape: {audio_data.shape}")
            
            # Normalize audio data if needed
            if np.max(np.abs(audio_data)) > 1.0:
                audio_data = np.clip(audio_data, -1.0, 1.0)
            
            # Save with explicit parameters
            sf.write(
                file=filename,
                data=audio_data,
                samplerate=self.active_sample_rate,
                subtype='PCM_16',
                format='WAV'
            )
            
            # Verify file was created
            if os.path.exists(filename):
                mode_desc = "dual (mic+system)" if self.recording_mode == "both" else self.recording_mode
                self.logger.info(f"Recording saved successfully ({mode_desc}): {filename}")
                return filename
            else:
                raise Exception("File was not created after save attempt")
                
        except Exception as e:
            self.logger.error(f"Error saving recording: {str(e)}")
            self.logger.error(f"Traceback: {traceback.format_exc()}")
            return None
    
    def _mix_dual_audio(self):
        """Mix microphone and system audio data for dual recording"""
        try:
            mic_data = None
            system_data = None
            
            # Process microphone data
            if self.mic_audio_data:
                mic_data = np.concatenate(self.mic_audio_data, axis=0)
                self.logger.debug(f"Mic audio shape: {mic_data.shape}")
            
            # Process system audio data  
            if self.system_audio_data:
                system_data = np.concatenate(self.system_audio_data, axis=0)
                self.logger.debug(f"System audio shape: {system_data.shape}")
            
            # If only one source has data, use that
            if mic_data is None and system_data is not None:
                self.logger.info("Only system audio captured, using system audio only")
                return system_data
            elif system_data is None and mic_data is not None:
                self.logger.info("Only microphone captured, using microphone only")
                return mic_data
            elif mic_data is None and system_data is None:
                self.logger.error("No audio data from either source")
                return None
            
            # Both sources have data - mix them
            # Ensure both have same number of channels
            if mic_data.ndim == 1:
                mic_data = mic_data.reshape(-1, 1)
            if system_data.ndim == 1:
                system_data = system_data.reshape(-1, 1)
            
            # Match channel count (use minimum)
            target_channels = min(mic_data.shape[1], system_data.shape[1])
            if mic_data.shape[1] > target_channels:
                mic_data = mic_data[:, :target_channels]
            if system_data.shape[1] > target_channels:
                system_data = system_data[:, :target_channels]
            
            # Match length (use minimum)
            min_length = min(len(mic_data), len(system_data))
            mic_data = mic_data[:min_length]
            system_data = system_data[:min_length]
            
            # Mix with 50% each source to avoid clipping
            mixed_data = (mic_data * 0.5) + (system_data * 0.5)
            
            self.logger.info(f"Mixed dual audio: {mixed_data.shape} ({min_length} samples, {target_channels} channels)")
            return mixed_data
            
        except Exception as e:
            self.logger.error(f"Error mixing dual audio: {e}")
            return None
