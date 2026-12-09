import os
import tempfile
from pydub import AudioSegment
from pydub.silence import detect_nonsilent

class SmartAudioHandler:
    def __init__(self, log_callback=None):
        self.log_callback = log_callback or print

    def log(self, message):
        self.log_callback(message)

    def trim_audio(self, file_path, target_duration_ms=None, quality="320"):
        temp = None
        try:
            audio = AudioSegment.from_file(file_path)
            ranges = detect_nonsilent(audio, min_silence_len=500, silence_thresh=-50)
            if not ranges:
                self.log("Sin señal suficiente; se omite el recorte.")
                return True
            start = max(0, ranges[0][0] - 300)
            end = min(len(audio), ranges[-1][1] + 300)
            if start == 0 and end == len(audio):
                return True
            ext = os.path.splitext(file_path)[1].lower()
            fmt = {".m4a": "ipod", ".aac": "adts", ".ogg": "ogg", ".mp3": "mp3"}[ext]
            fd, temp = tempfile.mkstemp(suffix=ext, dir=os.path.dirname(os.path.abspath(file_path)))
            os.close(fd)
            with audio[start:end].export(temp, format=fmt, bitrate=f"{int(quality)}k"):
                pass
            if ext == ".mp3":
                from mutagen.id3 import ID3, ID3NoHeaderError
                try:
                    ID3(file_path).save(temp)
                except ID3NoHeaderError:
                    pass
            elif ext == ".ogg":
                from mutagen.oggvorbis import OggVorbis
                src, dst = OggVorbis(file_path), OggVorbis(temp)
                for key, value in src.items():
                    dst[key] = value
                dst.save()
            if not os.path.getsize(temp):
                raise RuntimeError("Salida vacía")
            # El recorte es una copia separada; nunca sustituye el original.
            base = os.path.splitext(file_path)[0]
            n = 0
            while True:
                dest = f"{base}_recorte{('_' + str(n)) if n else ''}{ext}"
                try:
                    os.link(temp, dest)
                    break
                except FileExistsError:
                    n += 1
            self.log(f"Recorte guardado: {dest}")
            return True
        except Exception as e:
            self.log(f"Error de recorte: {e}")
            return False
        finally:
            if temp and os.path.exists(temp):
                os.remove(temp)
