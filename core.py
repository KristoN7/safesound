import sounddevice as sd
import numpy as np
import webrtcvad
import time
import os
import collections
import wave

# --- KONFIGURACJA URZĄDZEŃ ---
#Na podstawie arecord -l: Card 0 to wejście, Card 3 to wyjście 
INPUT_DEVICE = "hw:0,0"  
OUTPUT_DEVICE = "hw:3,0" 

# --- PARAMETRY AUDIO ---
SAMPLE_RATE = 48000      #Częstotliwość sprzętowa
VAD_SAMPLE_RATE = 16000  #Częstotliwość dla VAD i zapisu pliku
RATIO = SAMPLE_RATE // VAD_SAMPLE_RATE

CHUNK_DURATION_MS = 30
CHUNK_SIZE = int(SAMPLE_RATE * CHUNK_DURATION_MS / 1000)

# --- USTAWIENIA NAGRYWANIA ---
VAD_AGGRESSIVENESS = 3   # 0-3
SILENCE_TIMEOUT_S = 2.0  # Ile sekund ciszy kończy nagranie
PRE_BUFFER_S = 2.0       # Ile sekund dźwięku "przed" głosem zachować
MAX_RECORD_TIME_S = 60.0 # Maksymalna długość jednego pliku

class VoiceRecorder:
    def __init__(self):
        self.vad = webrtcvad.Vad(VAD_AGGRESSIVENESS)
        self.is_recording = False
        self.recorded_frames = []
        self.pre_buffer = collections.deque(maxlen=int(PRE_BUFFER_S * 1000 / CHUNK_DURATION_MS))
        self.silence_start_time = None
        self.record_start_time = None

    def save_wav(self):
        if not self.recorded_frames:
            return
        
        timestamp = time.strftime("%Y%m%d-%H%M%S")
        folder = "/home/krzysztof/safesound/recordings"
        if not os.path.exists(folder):
            os.makedirs(folder)
            
        filename = f"{folder}/speech_{timestamp}.wav"
        
        audio_data = b''.join(self.recorded_frames)
        
        with wave.open(filename, 'wb') as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2) #16-bit PCM
            wf.setframerate(VAD_SAMPLE_RATE) #16KHz
            wf.writeframes(audio_data)
        
        print(f"--- ZAPISANO NAGRANIE: {filename} ({len(audio_data)//32000}s) ---")

    def process_audio(self, frame_bytes):
        is_speech = self.vad.is_speech(frame_bytes, VAD_SAMPLE_RATE)
        now = time.time()

        if is_speech:
            if not self.is_recording:
                print(">>> Wykryto głos! Start nagrywania...")
                self.is_recording = True
                self.record_start_time = now
                self.recorded_frames = list(self.pre_buffer)
            
            self.recorded_frames.append(frame_bytes)
            self.silence_start_time = None 
            
            #W przypadku za dlugiego nagrania
            if now - self.record_start_time > MAX_RECORD_TIME_S:
                self.save_wav()
                self.recorded_frames = []
                self.record_start_time = now
        else:
            if self.is_recording:
                self.recorded_frames.append(frame_bytes)
                if self.silence_start_time is None:
                    self.silence_start_time = now
                
                #W przypadku ciszy
                if now - self.silence_start_time > SILENCE_TIMEOUT_S:
                    print("<<< Cisza. Kończenie nagrania.")
                    self.save_wav()
                    self.is_recording = False
                    self.recorded_frames = []
            else:
                #Bufor przed nagraniem
                self.pre_buffer.append(frame_bytes)

recorder = VoiceRecorder()

def audio_callback(indata, outdata, frames, time_info, status):
    if status:
        if 'underflow' not in str(status):
            print(f"Status: {status}")
    
    outdata[:] = indata
    
    # Downsampling z 48kHz do 16kHz (co 3 próbka)
    downsampled = indata[::RATIO, 0]
    # Konwersja Float32 -> Int16 PCM
    pcm_data = (downsampled * 32767).astype(np.int16).tobytes()
    
    #VAD
    recorder.process_audio(pcm_data)

print(f"SafeSound: Startuje bridge {INPUT_DEVICE} -> {OUTPUT_DEVICE}")
print("Monitoruję dźwięk... (Naciśnij Ctrl+C aby przerwać)")

try:
    with sd.Stream(device=(INPUT_DEVICE, OUTPUT_DEVICE),
                   samplerate=SAMPLE_RATE,
                   blocksize=CHUNK_SIZE,
                   dtype='float32',
                   channels=1,
                   latency='high',
                   callback=audio_callback):
        while True:
            time.sleep(0.1)
except KeyboardInterrupt:
    print("\nZatrzymano przez użytkownika.")
except Exception as e:
    print(f"Błąd krytyczny: {e}")
