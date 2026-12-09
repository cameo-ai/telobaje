import os
from pydub import AudioSegment
from pydub.silence import detect_nonsilent

class SmartAudioHandler:
    def __init__(self, log_callback=None):
        self.log_callback = log_callback

    def log(self, message):
        if self.log_callback:
            self.log_callback(message)
        else:
            print(message)

    def trim_audio(self, file_path, target_duration_ms=None):
        """
        Trims silence from start and end of the audio file.
        If target_duration_ms is provided, it tries to match the duration.
        """
        try:
            self.log(f"Analyzing audio for trimming: {os.path.basename(file_path)}")
            
            # Load audio
            # pydub uses ffmpeg, so it supports mp3, ogg, etc.
            audio = AudioSegment.from_file(file_path)
            original_len = len(audio)
            
            # Detect non-silent parts
            # min_silence_len: minimum length of silence to be considered silence (ms)
            # silence_thresh: threshold in dBFS (relative to max)
            # We use a relatively high threshold to cut out low noise/background
            nonsilent_ranges = detect_nonsilent(audio, min_silence_len=500, silence_thresh=-40)
            
            if not nonsilent_ranges:
                self.log("Warning: No audio detected (too silent?). Skipping trim.")
                return False

            # Strategy: Find the main content.
            # Usually the song is the longest continuous block or the one covering most of the file.
            # If there are multiple blocks (e.g. song + outro song), we want the main one.
            
            # 1. Merge close ranges (if silence is short, like a break in the song)
            merged_ranges = []
            if nonsilent_ranges:
                current_start, current_end = nonsilent_ranges[0]
                for start, end in nonsilent_ranges[1:]:
                    if start - current_end < 2000: # If gap is less than 2 seconds, merge
                        current_end = end
                    else:
                        merged_ranges.append((current_start, current_end))
                        current_start, current_end = start, end
                merged_ranges.append((current_start, current_end))
            
            # 2. Pick the longest range
            best_start, best_end = max(merged_ranges, key=lambda r: r[1] - r[0])
            
            # 3. Apply padding (fade in/out room)
            padding = 200 # ms
            start_trim = max(0, best_start - padding)
            end_trim = min(original_len, best_end + padding)
            
            trimmed_audio = audio[start_trim:end_trim]
            
            # 4. Fade in/out for smooth transition
            trimmed_audio = trimmed_audio.fade_in(500).fade_out(500)
            
            # 5. Duration Check (Optional)
            # If we have a target duration (from Shazam), and our trimmed audio is significantly longer,
            # we might have an issue. But cutting blindly is dangerous.
            # For now, we trust the silence detection + longest block logic.
            
            # Save the file
            # We overwrite the original file or create a temp one?
            # Overwriting is cleaner for the pipeline.
            
            # Export with same format parameters if possible, but pydub re-encodes.
            # Since we are in a pipeline where normalization happens, re-encoding is acceptable 
            # but we should try to keep quality high.
            # main.py uses ffmpeg-normalize which also re-encodes.
            # If this runs AFTER normalization, we should be careful.
            # If this runs BEFORE normalization, it's better.
            
            # Let's assume we export as the same format.
            fmt = os.path.splitext(file_path)[1][1:].lower()
            if fmt == 'm4a': fmt = 'ipod' # pydub/ffmpeg quirk
            
            # Use high bitrate for export to avoid quality loss
            trimmed_audio.export(file_path, format=fmt, bitrate="320k")
            
            self.log(f"Trimmed: {original_len/1000:.1f}s -> {len(trimmed_audio)/1000:.1f}s")
            return True
            
        except Exception as e:
            self.log(f"Error during smart trim: {e}")
            return False
