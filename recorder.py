import sounddevice as sd
import soundfile as sf
import numpy as np
import datetime
import os
import logging
import traceback

class AudioRecorder:
    def __init__(self, recordings_dir):
        self.recording = False
        self.audio_data = []
        self.sample_rate = 44100
        self.channels = 2
        self.recordings_dir = recordings_dir
        self.current_file = None
        
        # Setup more detailed logging
        logging.basicConfig(
            level=logging.DEBUG,
            format='%(asctime)s - %(levelname)s - %(message)s'
        )
        self.logger = logging.getLogger(__name__)
        self.logger.info(f"Initializing recorder with directory: {recordings_dir}")
        
        # Get default devices
        try:
            devices = sd.query_devices()
            self.logger.debug(f"Available devices: {devices}")
            
            # Find the first working input device
            self.input_device = None
            for idx, device in enumerate(devices):
                try:
                    if device['max_input_channels'] > 0:
                        sd.check_input_settings(
                            device=idx,
                            channels=self.channels,
                            samplerate=self.sample_rate
                        )
                        self.input_device = idx
                        self.logger.info(f"Selected input device {idx}: {device['name']}")
                        break
                except Exception as e:
                    self.logger.debug(f"Skipping device {idx}: {e}")
            
            if self.input_device is None:
                raise Exception("No working input device found")
                
        except Exception as e:
            self.logger.error(f"Error initializing audio devices: {e}")
            raise
            
    def audio_callback(self, indata, frames, time, status):
        try:
            if status:
                self.logger.warning(f'Audio callback status: {status}')
            if self.recording and indata is not None:
                # Debug log the audio data shape and type
                self.logger.debug(f"Recording data shape: {indata.shape}, type: {indata.dtype}")
                self.audio_data.append(indata.copy())
        except Exception as e:
            self.logger.error(f"Error in audio callback: {str(e)}")
            
    def start_recording(self):
        try:
            self.recording = True
            self.audio_data = []
            
            # Setup input stream with specific device
            self.stream = sd.InputStream(
                device=self.input_device,
                channels=self.channels,
                samplerate=self.sample_rate,
                callback=self.audio_callback
            )
            self.stream.start()
            self.logger.info(f"Recording started successfully on device {self.input_device}")
            
        except Exception as e:
            self.logger.error(f"Error starting recording: {e}")
            self.recording = False
            raise
        
    def stop_recording(self):
        try:
            if self.recording:
                self.recording = False
                self.stream.stop()
                self.stream.close()
                return self.save_recording()
        except Exception as e:
            self.logger.error(f"Error stopping recording: {e}")
            return None
        
    def save_recording(self):
        try:
            if not self.audio_data:
                self.logger.error("No audio data collected")
                return None
                
            self.logger.debug(f"Audio chunks collected: {len(self.audio_data)}")
            
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = os.path.join(self.recordings_dir, f"recording_{timestamp}.wav")
            
            # Ensure directory exists
            os.makedirs(os.path.dirname(filename), exist_ok=True)
            
            # Concatenate and check audio data
            audio_data = np.concatenate(self.audio_data, axis=0)
            self.logger.debug(f"Concatenated audio shape: {audio_data.shape}")
            
            # Normalize audio data if needed
            if np.max(np.abs(audio_data)) > 1.0:
                audio_data = np.clip(audio_data, -1.0, 1.0)
            
            # Save with explicit parameters
            sf.write(
                file=filename,
                data=audio_data,
                samplerate=self.sample_rate,
                subtype='PCM_16',
                format='WAV'
            )
            
            # Verify file was created
            if os.path.exists(filename):
                self.logger.info(f"Recording saved successfully: {filename}")
                return filename
            else:
                raise Exception("File was not created after save attempt")
                
        except Exception as e:
            self.logger.error(f"Error saving recording: {str(e)}")
            self.logger.error(f"Traceback: {traceback.format_exc()}")
            return None
