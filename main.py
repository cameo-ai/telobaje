#!/usr/bin/env python3
import os
import sys
import threading
import concurrent.futures
import subprocess
import platform
import asyncio
import aiohttp
from shazamio import Shazam
from mutagen.mp3 import MP3
from mutagen.id3 import ID3, APIC, TIT2, TPE1, TALB, error as id3_error
from mutagen.oggvorbis import OggVorbis
import customtkinter as ctk
from tkinter import filedialog
from PIL import Image, ImageTk
import yt_dlp
from ffmpeg_normalize import FFmpegNormalize
from localization import TRANSLATIONS, get_system_language
from smart_audio import SmartAudioHandler
from platforms import detect_platform, normalize_url

# Megjelenés beállítása
ctk.set_appearance_mode("Dark")  # Sötét mód a pro hatásért
ctk.set_default_color_theme("dark-blue")

def resource_path(relative_path):
    """ Get absolute path to resource, works for dev and for PyInstaller """
    try:
        # PyInstaller creates a temp folder and stores path in _MEIPASS
        base_path = sys._MEIPASS
    except Exception:
        base_path = os.path.abspath(".")

    return os.path.join(base_path, relative_path)

class _YdlLogger:
    """Envía advertencias y errores de yt-dlp al registro de la interfaz."""
    def __init__(self, log_fn):
        self._log = log_fn

    def debug(self, msg):
        pass

    def info(self, msg):
        pass

    def warning(self, msg):
        self._log(f"[yt-dlp] {msg}")

    def error(self, msg):
        self._log(f"[yt-dlp] {msg}")


class YouTubeConverterApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        
        # Nyelv beállítása
        self.lang_code = get_system_language()
        # Ha nincs a listában, angol az alapértelmezett
        self.t = TRANSLATIONS.get(self.lang_code, TRANSLATIONS["en"])

        # Ablak beállításai
        self.title(self.t["title"])
        self.geometry("900x700")
        
        # Icon beállítása
        try:
            icon_path = resource_path("ytdown.png")
            if os.path.exists(icon_path):
                img = Image.open(icon_path)
                photo = ImageTk.PhotoImage(img)
                self.wm_iconphoto(True, photo)
        except Exception as e:
            print(f"Warning: Could not load icon: {e}")

        # Bezárás esemény kezelése
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(0, weight=1)

        # Fő keret (Kártya stílus)
        self.main_frame = ctk.CTkFrame(self, corner_radius=15)
        self.main_frame.grid(row=0, column=0, padx=20, pady=20, sticky="nsew")
        self.main_frame.grid_columnconfigure(0, weight=1)
        self.main_frame.grid_rowconfigure(7, weight=1) # A log mező nyúljon meg (most már a 7. sorban van)

        # Fejléc
        self.header_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.header_frame.grid(row=0, column=0, padx=20, pady=(20, 10), sticky="ew")
        
        # Bal oldali szövegdoboz (Cím + Alcím egymás alatt)
        self.title_container = ctk.CTkFrame(self.header_frame, fg_color="transparent")
        self.title_container.pack(side="left")

        self.label_title = ctk.CTkLabel(self.title_container, text=self.t["title"], font=ctk.CTkFont(family="Roboto", size=28, weight="bold"))
        self.label_title.pack(anchor="w")
        
        self.label_subtitle = ctk.CTkLabel(self.title_container, text=self.t["subtitle"], font=ctk.CTkFont(family="Roboto", size=14), text_color="gray")
        self.label_subtitle.pack(anchor="w")

        # Jobb oldali gomb
        self.btn_update = ctk.CTkButton(self.header_frame, text=self.t["update_btn"], width=100, height=25, fg_color="gray30", command=self.update_engine)
        self.btn_update.pack(side="right", pady=5)

        # Input Szekció (Külön keretben)
        self.input_frame = ctk.CTkFrame(self.main_frame, fg_color=("gray90", "gray16"), corner_radius=10)
        self.input_frame.grid(row=1, column=0, padx=30, pady=15, sticky="ew")
        self.input_frame.grid_columnconfigure(0, weight=1)

        self.entry_url = ctk.CTkEntry(self.input_frame, placeholder_text=self.t["url_placeholder"], height=40, border_width=0, fg_color="transparent")
        self.entry_url.grid(row=0, column=0, padx=15, pady=10, sticky="ew")

        self.btn_paste = ctk.CTkButton(self.input_frame, text=self.t["paste_btn"], width=80, height=30, fg_color="gray25", hover_color="gray30", command=self.paste_from_clipboard)
        self.btn_paste.grid(row=0, column=1, padx=10, pady=10)

        # Beállítások Szekció (Formátum + Mappa)
        self.settings_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.settings_frame.grid(row=2, column=0, padx=30, pady=5, sticky="ew")
        
        # Bal oldal: Formátum
        self.label_format = ctk.CTkLabel(self.settings_frame, text=self.t["format_label"], font=ctk.CTkFont(weight="bold"))
        self.label_format.pack(side="left", padx=(0, 10))
        
        self.option_format = ctk.CTkSegmentedButton(self.settings_frame, values=["MP3", "OGG", "AAC"])
        self.option_format.pack(side="left")
        self.option_format.set("MP3")

        # Jobb oldal: Mappa
        self.btn_browse = ctk.CTkButton(self.settings_frame, text=self.t["save_to_btn"], width=100, height=30, fg_color="gray30", command=self.browse_folder)
        self.btn_browse.pack(side="right", padx=(10, 0))

        self.label_folder = ctk.CTkLabel(self.settings_frame, text="downloads/", text_color="gray")
        self.label_folder.pack(side="right")

        # Minőség választó (ÚJ)
        self.quality_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.quality_frame.grid(row=3, column=0, padx=30, pady=5, sticky="ew")

        self.label_quality = ctk.CTkLabel(self.quality_frame, text=self.t["quality_label"], font=ctk.CTkFont(weight="bold"))
        self.label_quality.pack(side="left", padx=(0, 10))

        # Csak CD minőség engedélyezése
        self.option_quality = ctk.CTkOptionMenu(self.quality_frame, values=["320 kbps (CD Quality)"], width=180)
        self.option_quality.pack(side="left")
        self.option_quality.set("320 kbps (CD Quality)")

        # Smart Mode (ÚJ)
        self.switch_smart = ctk.CTkSwitch(self.quality_frame, text=self.t["smart_mode"], onvalue=True, offvalue=False)
        self.switch_smart.pack(side="right", padx=(10, 0))
        self.switch_smart.deselect()

        # AI Mode (ÚJ)
        self.switch_ai = ctk.CTkSwitch(self.quality_frame, text=self.t.get("ai_mode", "AI Mode"), onvalue=True, offvalue=False)
        self.switch_ai.pack(side="right", padx=(10, 0))
        self.switch_ai.deselect()

        # AI Trim (ÚJ)
        self.switch_trim = ctk.CTkSwitch(self.quality_frame, text=self.t.get("ai_trim", "AI Trim"), onvalue=True, offvalue=False)
        self.switch_trim.pack(side="right", padx=(10, 0))
        self.switch_trim.deselect()

        # Cookies Mode (ÚJ)
        self.cookies_frame = ctk.CTkFrame(self.main_frame, fg_color="transparent")
        self.cookies_frame.grid(row=4, column=0, padx=30, pady=5, sticky="ew")
        
        self.switch_cookies = ctk.CTkSwitch(self.cookies_frame, text=self.t.get("use_cookies", "Use Cookies"), onvalue=True, offvalue=False, command=self.toggle_browser_select)
        self.switch_cookies.pack(side="left")
        
        self.option_browser = ctk.CTkOptionMenu(self.cookies_frame, values=["chrome", "firefox", "brave", "edge", "opera", "chromium"], width=100)
        self.option_browser.pack(side="left", padx=(10, 0))
        self.option_browser.set("chrome")
        self.option_browser.configure(state="disabled")

        # Akció Gomb
        self.btn_download = ctk.CTkButton(self.main_frame, text=self.t["download_btn"], height=50, font=ctk.CTkFont(size=16, weight="bold"), corner_radius=25, command=self.start_download_thread)
        self.btn_download.grid(row=5, column=0, padx=30, pady=20, sticky="ew")

        # Progress Bar (ÚJ)
        self.progressbar = ctk.CTkProgressBar(self.main_frame, height=15)
        self.progressbar.grid(row=6, column=0, padx=30, pady=(0, 10), sticky="ew")
        self.progressbar.set(0)

        # Log / Státusz Szekció
        self.log_frame = ctk.CTkFrame(self.main_frame, fg_color=("gray95", "black"), corner_radius=10)
        self.log_frame.grid(row=7, column=0, padx=30, pady=(0, 30), sticky="nsew")
        self.log_frame.grid_columnconfigure(0, weight=1)
        self.log_frame.grid_rowconfigure(0, weight=1)

        self.textbox_log = ctk.CTkTextbox(self.log_frame, font=ctk.CTkFont(family="Consolas", size=12), fg_color="transparent", text_color="green")
        self.textbox_log.grid(row=0, column=0, padx=10, pady=10, sticky="nsew")
        self.textbox_log.configure(state="disabled")

        # Mappa megnyitása gomb (Log kereten belül jobb alulra vagy mellé)
        self.btn_open_folder = ctk.CTkButton(self.log_frame, text=self.t["open_folder_btn"], width=100, height=25, fg_color="gray20", command=self.open_download_folder)
        self.btn_open_folder.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="e")

        # Footer (Verzió és Fejlesztő)
        self.footer_label = ctk.CTkLabel(self.log_frame, text="v3.3.0 | Developed by Pásztor Imre , Hungary", font=ctk.CTkFont(size=10), text_color="gray50")
        self.footer_label.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="w")

        self.download_folder = self.get_default_download_folder()
        if not os.path.exists(self.download_folder):
            os.makedirs(self.download_folder)
            
        # Frissítjük a címkét az alapértelmezett mappával
        display_name = os.path.basename(self.download_folder)
        self.label_folder.configure(text=f".../{display_name}")

    def toggle_browser_select(self):
        if self.switch_cookies.get():
            self.option_browser.configure(state="normal")
        else:
            self.option_browser.configure(state="disabled")

    def get_default_download_folder(self):
        home = os.path.expanduser("~")
        # Próbáljuk meg a magyar "Letöltések" mappát
        hungarian_downloads = os.path.join(home, "Letöltések")
        if os.path.exists(hungarian_downloads):
            return os.path.join(hungarian_downloads, "YT_Music")
        
        # Ha nincs, akkor a szabványos "Downloads"
        standard_downloads = os.path.join(home, "Downloads")
        return os.path.join(standard_downloads, "YT_Music")

    def open_download_folder(self):
        path = self.download_folder
        if not os.path.exists(path):
            try:
                os.makedirs(path)
            except:
                self.log(self.t["folder_create_error"])
                return

        try:
            if platform.system() == "Windows":
                os.startfile(path)
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", path])
            else:
                # Linux: xdg-open csendes módban, hogy ne spammelje a terminált
                subprocess.Popen(["xdg-open", path], stderr=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        except Exception as e:
            self.log(self.t["folder_open_error"].format(e))

    def update_engine(self):
        # TeLoBajo: la actualización automática (pip install --upgrade sin versión
        # fija) queda desactivada. Se actualiza de forma controlada editando la
        # versión fijada en requirements.txt.
        self.log(f"yt-dlp {yt_dlp.version.__version__}. Actualización automática "
                 "desactivada: cambia la versión en requirements.txt y ejecuta "
                 "'pip install -r requirements.txt'.")

    def browse_folder(self):
        folder = filedialog.askdirectory()
        if folder:
            self.download_folder = folder
            # Rövidített megjelenítés
            display_name = os.path.basename(folder)
            if not display_name: display_name = folder 
            self.label_folder.configure(text=f".../{display_name}")
            self.log(self.t["save_location"].format(folder))

    def paste_from_clipboard(self):
        try:
            # Próbáljuk meg a vágólap tartalmát beilleszteni
            content = self.clipboard_get()
            self.entry_url.delete(0, "end")
            self.entry_url.insert(0, content)
        except Exception as e:
            self.log(self.t["paste_error"].format(e))


    def log(self, message):
        self.after(0, self._log_impl, message)

    def _log_impl(self, message):
        self.textbox_log.configure(state="normal")
        self.textbox_log.insert("end", message + "\n")
        self.textbox_log.see("end")
        self.textbox_log.configure(state="disabled")

    def progress_hook(self, d):
        if d['status'] == 'downloading':
            try:
                p = d.get('_percent_str', '0%').replace('%','')
                val = float(p) / 100
                self.after(0, self.progressbar.set, val)
            except:
                pass
        elif d['status'] == 'finished':
            self.after(0, self.progressbar.set, 1)
            self.log(self.t["download_ready"])

    def start_download_thread(self):
        url = self.entry_url.get().strip()
        fmt = self.option_format.get().lower()
        quality = self.option_quality.get().split()[0] # "320", "192", "128"
        smart_mode = self.switch_smart.get()
        ai_mode = self.switch_ai.get()
        trim_mode = self.switch_trim.get()
        use_cookies = self.switch_cookies.get()
        browser = self.option_browser.get()
        
        if not url:
            self.log(self.t["error_no_link"])
            return

        # TeLoBajo: solo se aceptan enlaces de YouTube y TikTok
        url = normalize_url(url)
        platform_name = detect_platform(url)
        if platform_name is None:
            self.log(self.t.get("error_unsupported_link",
                                "Error: solo se admiten enlaces de YouTube o TikTok."))
            return
        self.log(f"Plataforma: {'YouTube' if platform_name == 'youtube' else 'TikTok'}")

        self.btn_download.configure(state="disabled")
        self.progressbar.set(0)
        self.log(self.t["start_log"].format(url, fmt.upper(), quality))
        if smart_mode: self.log(self.t["smart_mode_log"])
        if ai_mode: self.log(self.t.get("ai_mode_log", "AI Mode: ON"))
        if trim_mode: self.log(self.t.get("ai_trim_log", "AI Trim: ON"))
        if use_cookies: self.log(self.t.get("cookies_log", "Using cookies").format(browser))
        
        # Külön szálon futtatjuk, hogy ne fagyjon le az ablak
        thread = threading.Thread(target=self.process_video, args=(url, fmt, quality, smart_mode, ai_mode, trim_mode, use_cookies, browser), daemon=True)
        thread.start()

    def process_video(self, url, fmt, quality, smart_mode, ai_mode, trim_mode, use_cookies, browser):
        try:
            # 1. Letöltés
            self.log(self.t["download_meta_log"])
            files = self.download_audio(url, fmt, quality, smart_mode, use_cookies, browser)
            
            if not files:
                self.log(self.t["download_fail_log"])
                return

            # 2. Normalizálás minden fájlra
            count = len(files)
            self.log(self.t["norm_start_log"].format(count))
            
            for i, filename in enumerate(files):
                self.log(self.t["norm_item_log"].format(i+1, count, os.path.basename(filename)))
                if not self.normalize_audio(filename, fmt, quality):
                    raise RuntimeError("Falló la normalización; se conserva el audio descargado.")

            # 3. AI Trim (ÚJ)
            if trim_mode:
                self.log("AI Trim: Analyzing and trimming...")
                trimmer = SmartAudioHandler(self.log)
                for filename in files:
                    if not trimmer.trim_audio(filename, quality=quality):
                        raise RuntimeError("Falló el recorte; se conserva el audio original.")

            # 4. AI Felismerés és Tag-elés
            if ai_mode:
                self.log(self.t.get("ai_recognition_start", "Starting AI recognition..."))
                for filename in files:
                    self.run_ai_recognition(filename)
            
            self.log("-" * 30)
            self.log(self.t["success_log"])
            self.after(0, self.progressbar.set, 0)
            
            # Opcionális: Mappa megnyitása automatikusan?
            # self.open_download_folder()

        except Exception as e:
            self.log(self.t["critical_error"].format(str(e)))
        finally:
            self.after(0, lambda: self.btn_download.configure(state="normal"))

    def _choose_names(self, entries):
        """Confirm filenames on the GUI thread before downloading any media."""
        done = threading.Event()
        result = []
        def safe_name(value):
            value = ''.join('_' if c in '<>:"/\\|?*' or ord(c) < 32 else c for c in value).strip(' .')[:120].rstrip(' .')
            if not value: value = 'Audio'
            if value.split('.')[0].upper() in {'CON','PRN','AUX','NUL', *('COM'+str(i) for i in range(1,10)), *('LPT'+str(i) for i in range(1,10))}: value = '_' + value
            return value
        def show():
            win = ctk.CTkToplevel(self)
            win.title('TeLoBajo v4 - Nombres de archivos')
            win.geometry('760x520')
            win.transient(self)
            win.grab_set()
            ctk.CTkLabel(win, text='Edita los nombres antes de descargar', font=ctk.CTkFont(size=19, weight='bold')).pack(pady=12)
            panel = ctk.CTkScrollableFrame(win)
            panel.pack(fill='both', expand=True, padx=15, pady=5)
            import re
            fields = []
            originals = []
            def clean(field, mode):
                value = field.get()
                if mode in ('parentesis', 'todo'):
                    value = re.sub(r'\s*\([^()]*\)', '', value)
                if mode in ('video', 'todo'):
                    value = re.sub(r'(?i)\s*[-–—]?\s*\b(?:video oficial|official music video|official video|vídeo oficial)\b', '', value)
                field.delete(0, 'end')
                field.insert(0, value.strip(' -–—'))
            def restore(field, title):
                field.delete(0, 'end')
                field.insert(0, safe_name(title))
            for i, item in enumerate(entries):
                title = item.get('title') or item.get('id') or 'Audio'
                ctk.CTkLabel(panel, text=f'{i+1}. {title}', wraplength=650, justify='left').pack(anchor='w', padx=8, pady=(8,0))
                field = ctk.CTkEntry(panel)
                field.pack(fill='x', padx=8, pady=(0,5))
                field.insert(0, safe_name(title))
                fields.append(field)
                originals.append(title)
                tools = ctk.CTkFrame(panel, fg_color='transparent')
                tools.pack(fill='x', padx=8, pady=(0,5))
                for label, mode in [('Quitar paréntesis','parentesis'), ('Quitar Video Oficial','video'), ('Limpiar','todo')]:
                    ctk.CTkButton(tools, text=label, width=125, command=lambda f=field,m=mode: clean(f,m)).pack(side='left', padx=3)
                ctk.CTkButton(tools, text='Restaurar', width=90, command=lambda f=field,t=title: restore(f,t)).pack(side='left', padx=3)
            bulk = ctk.CTkFrame(win, fg_color='transparent')
            bulk.pack(pady=5)
            ctk.CTkButton(bulk, text='Limpiar todos', command=lambda: [clean(f,'todo') for f in fields]).pack(side='left', padx=5)
            ctk.CTkButton(bulk, text='Restaurar todos', command=lambda: [restore(f,t) for f,t in zip(fields, originals)]).pack(side='left', padx=5)
            status = ctk.CTkLabel(win, text='', text_color='orange', wraplength=700)
            status.pack()
            def close():
                win.destroy()
                done.set()
            def confirm():
                names = [safe_name(f.get()) for f in fields]
                if len({n.casefold() for n in names}) != len(names):
                    status.configure(text='Hay nombres repetidos. Cambialos antes de continuar.')
                    return
                result.extend(names)
                close()
            buttons = ctk.CTkFrame(win, fg_color='transparent')
            buttons.pack(pady=12)
            ctk.CTkButton(buttons, text='Cancelar', command=close).pack(side='left', padx=8)
            ctk.CTkButton(buttons, text='Confirmar y descargar', command=confirm).pack(side='left', padx=8)
            win.protocol('WM_DELETE_WINDOW', close)
        def guarded_show():
            try: show()
            except Exception as exc:
                self.log(f'Error al abrir nombres: {exc}')
                done.set()
        self.after(0, guarded_show)
        done.wait()
        return result

    def _named_template(self, name):
        # Escape literal percent signs in yt-dlp output templates.
        return os.path.join(self.download_folder, name).replace('%', '%%') + '.%(ext)s'

    def download_audio(self, url, fmt, quality, smart_mode, use_cookies, browser):
        # Formátum leképezése yt-dlp codec-re
        codec_map = {
            "mp3": "mp3",
            "ogg": "vorbis",
            "aac": "aac"
        }
        preferred_codec = codec_map.get(fmt, "mp3")
        platform_name = detect_platform(url)

        postprocessors = [
            {
                'key': 'FFmpegExtractAudio',
                'preferredcodec': preferred_codec,
                'preferredquality': quality,
            },
            # La portada la incrusta _embed_cover() despues: si la imagen fallaba
            # (frecuente en TikTok: WebP/HEIC) se perdia toda la descarga.
            {'key': 'FFmpegMetadata'}, # Metadata (cím, előadó) beágyazása
        ]

        # SponsorBlock solo existe para YouTube
        if smart_mode and platform_name == 'youtube':
            # Smart Mode: SponsorBlock integráció a felesleg kivágására
            categories = ['intro', 'outro', 'selfpromo', 'interaction', 'music_offtopic']
            postprocessors.append({
                'key': 'SponsorBlock',
                'categories': categories,
            })
            postprocessors.append({
                'key': 'ModifyChapters',
                'remove_sponsor_segments': categories,
            })

        # TeLoBajo: se eliminaron 'extractor_args' (player_client/player_skip) y el
        # User-Agent fijo. 'player_skip: configs' provoca en yt-dlp 2026.x el error
        # "cannot access local variable 'new_player_ytcfg'" y 'player_skip: js'
        # impide resolver las firmas de YouTube. Se dejan los valores por defecto.
        ydl_opts = {
            'format': 'bestaudio/best',
            # En TikTok el titulo es la descripcion con hashtags: autor + recorte + id.
            'outtmpl': os.path.join(
                self.download_folder,
                '%(uploader)s - %(title).80B [%(id)s].%(ext)s' if platform_name == 'tiktok'
                else '%(title)s [%(id)s].%(ext)s'),
            'overwrites': False,
            'writethumbnail': True, # Borítókép letöltése
            'postprocessors': postprocessors,
            'progress_hooks': [self.progress_hook], # Progress bar frissítése
            'quiet': True,
            'no_warnings': False,
            'noprogress': True,
            'logger': _YdlLogger(self.log),  # errores reales de yt-dlp al registro
            # Con ignoreerrors=True, extract_info devolvía None y el error real se
            # perdía ("Could not extract video info"). Ahora el error se propaga.
            'ignoreerrors': False,
            'concurrent_fragment_downloads': 5, # Gyorsabb letöltés darabolással
            # Motores JavaScript para los desafíos de YouTube (firma / "n").
            # yt-dlp solo habilita Deno por defecto; se añade Node.js.
            # El script solucionador viene del paquete fijado yt-dlp-ejs
            # (no se descargan componentes remotos).
            'js_runtimes': {'deno': {}, 'node': {}},
        }

        # Cookies: solo si el usuario activa el interruptor (nunca automático).
        if use_cookies:
            cookies_file = resource_path("cookies.txt")
            if os.path.exists(cookies_file):
                ydl_opts['cookiefile'] = cookies_file
                self.log(f"Using cookies.txt: {cookies_file}")
            else:
                ydl_opts['cookiesfrombrowser'] = (browser,)

        downloaded_files = []

        # Először ellenőrizzük, hogy playlist-e (letöltés nélkül)
        check_opts = ydl_opts.copy()
        check_opts['extract_flat'] = True
        check_opts['progress_hooks'] = [] # Itt nem kell progress

        is_playlist = False
        playlist_info = None

        with yt_dlp.YoutubeDL(check_opts) as ydl:
            try:
                info = ydl.extract_info(url, download=False)
                if info is None:
                    raise Exception("Could not extract video info")

                if info.get('_type') == 'playlist' or 'entries' in info:
                    is_playlist = True
                    playlist_info = info
            except Exception as e:
                self.log(self.t["download_error"].format(e))
                return []

        if is_playlist:
            # Ez egy Playlist - Párhuzamos letöltés
            self.log(self.t["playlist_detected"].format(playlist_info.get('title')))
            entries = [entry for entry in playlist_info['entries'] if entry]
            if not entries: return []
            names = self._choose_names(entries)
            if not names: return []
            total_items = len(entries)
            self.log(f"Playlist elemek száma: {total_items}. Párhuzamos letöltés indítása...")

            def download_entry(entry, name):
                video_url = entry.get('url') or entry.get('webpage_url')
                if not video_url and platform_name == 'youtube':
                    video_url = f"https://www.youtube.com/watch?v={entry.get('id')}"
                if not video_url:
                    return None
                thread_opts = ydl_opts.copy()
                thread_opts['progress_hooks'] = []
                thread_opts['quiet'] = True
                thread_opts['outtmpl'] = self._named_template(name)
                thread_opts['noplaylist'] = True
                try:
                    return self._download_one(thread_opts, video_url, fmt)
                except Exception as e:
                    self.log(self.t["download_error"].format(e))
                    return None

            # ThreadPoolExecutor használata
            max_workers = 5 # Egyszerre 5 videó
            completed = 0
            
            with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = [executor.submit(download_entry, entry, name) for entry, name in zip(entries, names)]
                
                for future in concurrent.futures.as_completed(futures):
                    result = future.result()
                    if result:
                        downloaded_files.append(result)
                    
                    completed += 1
                    # Progress bar frissítése (darabszám alapján)
                    progress = completed / total_items
                    self.after(0, self.progressbar.set, progress)
                    # Opcionális: logolhatnánk minden X. elemnél, de ne spammeljük tele
                    if completed % 5 == 0 or completed == total_items:
                         self.log(f"Letöltve: {completed}/{total_items}")

        else:
            # Video individual
            suggest = info
            if platform_name == 'tiktok':
                # En TikTok el titulo es la descripcion entera: se propone autor + recorte
                desc = (info.get('title') or info.get('id') or '')[:80]
                suggest = dict(info, title=f"{info.get('uploader') or 'TikTok'} - {desc}")
            names = self._choose_names([suggest])
            if not names: return []
            ydl_opts['outtmpl'] = self._named_template(names[0])
            try:
                final_filename = self._download_one(ydl_opts, url, fmt)
                if not final_filename:
                    self.log("Error: el archivo de salida no se encontro tras la conversion.")
                    return []
                downloaded_files.append(final_filename)
            except Exception as e:
                self.log(self.t["download_error"].format(e))
                return []

        return downloaded_files

    def _download_one(self, opts, url, fmt):
        """Descarga y convierte un video; despues incrusta la portada (opcional)."""
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if info is None:
                raise Exception("Could not extract video info")
            path = self._resolve_output_path(ydl, info, fmt)
        if path:
            self._embed_cover(path, info)
        return path

    def _embed_cover(self, audio_path, info):
        """Incrusta la miniatura como portada. Nunca hace fallar la descarga."""
        thumb_paths = [t.get('filepath') for t in (info.get('thumbnails') or [])
                       if t.get('filepath') and os.path.exists(t['filepath'])]
        if not thumb_paths:
            return
        try:
            import io
            jpeg = None
            try:
                with Image.open(thumb_paths[-1]) as im:
                    buf = io.BytesIO()
                    im.convert('RGB').save(buf, 'JPEG', quality=90)
                    jpeg = buf.getvalue()
            except Exception:
                res = subprocess.run(
                    ['ffmpeg', '-v', 'error', '-i', thumb_paths[-1], '-frames:v', '1',
                     '-f', 'image2', '-c:v', 'mjpeg', 'pipe:1'],
                    capture_output=True, timeout=60)
                if res.returncode == 0 and res.stdout:
                    jpeg = res.stdout
            if not jpeg:
                self.log("Aviso: portada no valida; el audio se guarda sin portada.")
                return
            ext = os.path.splitext(audio_path)[1].lower()
            if ext == '.mp3':
                audio = MP3(audio_path, ID3=ID3)
                if audio.tags is None:
                    audio.add_tags()
                audio.tags.delall('APIC')
                audio.tags.add(APIC(encoding=3, mime='image/jpeg', type=3, desc='Cover', data=jpeg))
                audio.save()
            elif ext == '.ogg':
                import base64
                from mutagen.flac import Picture
                pic = Picture()
                pic.type, pic.mime, pic.data = 3, 'image/jpeg', jpeg
                audio = OggVorbis(audio_path)
                audio['metadata_block_picture'] = [base64.b64encode(pic.write()).decode('ascii')]
                audio.save()
            elif ext in ('.m4a', '.aac', '.mp4'):
                from mutagen.mp4 import MP4, MP4Cover
                audio = MP4(audio_path)
                audio['covr'] = [MP4Cover(jpeg, imageformat=MP4Cover.FORMAT_JPEG)]
                audio.save()
        except Exception as e:
            self.log(f"Aviso: no se pudo incrustar la portada ({e}); se guarda sin ella.")
        finally:
            for p in thumb_paths:
                try:
                    os.remove(p)
                except OSError:
                    pass

    def _resolve_output_path(self, ydl, info, fmt):
        """Ruta real del archivo final (después de los postprocesadores)."""
        for d in (info.get('requested_downloads') or []):
            path = d.get('filepath')
            if path and os.path.exists(path):
                return path
        guess = self._get_final_filename(ydl.prepare_filename(info), fmt)
        return guess if os.path.exists(guess) else None

    def _get_final_filename(self, filename, fmt):
        base, _ = os.path.splitext(filename)
        if fmt == "mp3":
            return base + ".mp3"
        elif fmt == "ogg":
            return base + ".ogg"
        elif fmt == "aac":
            # Az aac codec gyakran m4a konténerbe kerül
            m4a = base + ".m4a"
            if os.path.exists(m4a): return m4a
            return base + ".aac"
        return base + ".mp3"

    def normalize_audio(self, input_file, fmt, quality):
        output_file = os.path.splitext(input_file)[0] + "_temp" + os.path.splitext(input_file)[1]
        
        # Codec kiválasztása a normalizáláshoz
        ffmpeg_codec = 'libmp3lame' # alapértelmezett
        if fmt == 'ogg':
            ffmpeg_codec = 'libvorbis'
        elif fmt == 'aac':
            ffmpeg_codec = 'aac'
            
        # Bitráta előkészítése (pl. "320" -> "320k")
        bitrate = f"{quality}k"
        
        normalizer = FFmpegNormalize(
            target_level=-13, # Kicsit hangosabb, rádió-barát szint
            true_peak=-1.0,   # Clipping elkerülése
            loudness_range_target=7.0, # Dinamika kompresszió az egységességért
            print_stats=False,
            debug=False,
            progress=False,
            audio_codec=ffmpeg_codec,
            audio_bitrate=bitrate,
            extra_output_options=['-ar', '44100'] # CD minőségű mintavételezés (44.1 kHz)
        )
        
        try:
            normalizer.add_media_file(input_file, output_file)
            normalizer.run_normalization()
            
            if not os.path.isfile(output_file) or not os.path.getsize(output_file):
                raise RuntimeError("Salida de normalización vacía")
            os.replace(output_file, input_file)
            return input_file
        except Exception as e:
            self.log(self.t["norm_error"].format(e))
            if os.path.exists(output_file):
                os.remove(output_file)
            return None

    def run_ai_recognition(self, filename):
        try:
            # Aszinkron hívás futtatása szinkron környezetben
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            result = loop.run_until_complete(self.recognize_song_async(filename))
            loop.close()

            if result and 'track' in result:
                track = result['track']
                title = track.get('title')
                artist = track.get('subtitle')
                album = None
                cover_url = None
                
                if 'sections' in track:
                    for section in track['sections']:
                        if section.get('type') == 'SONG':
                            for meta in section.get('metadata', []):
                                if meta.get('title') == 'Album':
                                    album = meta.get('text')
                
                if 'images' in track:
                    cover_url = track['images'].get('coverart')

                if title and artist:
                    self.log(self.t.get("ai_recognition_success", "Match: {} - {}").format(artist, title))
                    self.update_metadata(filename, artist, title, album, cover_url)
            else:
                self.log(self.t.get("ai_recognition_fail", "No match found."))

        except Exception as e:
            self.log(f"AI Error: {e}")

    async def recognize_song_async(self, filename):
        shazam = Shazam()
        try:
            out = await shazam.recognize_song(filename)
            return out
        except Exception as e:
            return None

    def update_metadata(self, filename, artist, title, album, cover_url):
        try:
            # Borító letöltése
            cover_data = None
            if cover_url:
                import urllib.request
                try:
                    if not cover_url.startswith("https://"):
                        raise ValueError("URL de portada no HTTPS")
                    with urllib.request.urlopen(cover_url, timeout=10) as response:
                        if not response.geturl().startswith("https://"):
                            raise ValueError("Redirección no HTTPS")
                        cover_data = response.read(5 * 1024 * 1024 + 1)
                        if len(cover_data) > 5 * 1024 * 1024:
                            cover_data = None
                except:
                    pass

            # Fájl kiterjesztés ellenőrzése
            ext = os.path.splitext(filename)[1].lower()
            
            if ext == '.mp3':
                try:
                    audio = MP3(filename, ID3=ID3)
                    try:
                        audio.add_tags()
                    except id3_error:
                        pass
                    
                    audio.tags.add(TIT2(encoding=3, text=title))
                    audio.tags.add(TPE1(encoding=3, text=artist))
                    if album:
                        audio.tags.add(TALB(encoding=3, text=album))
                    
                    if cover_data:
                        audio.tags.add(
                            APIC(
                                encoding=3, # 3 is for utf-8
                                mime='image/jpeg', # image/jpeg or image/png
                                type=3, # 3 is for the cover image
                                desc=u'Cover',
                                data=cover_data
                            )
                        )
                    audio.save()
                except Exception as e:
                    self.log(f"Tag error: {e}")
            
            elif ext == '.ogg':
                try:
                    audio = OggVorbis(filename)
                    audio['title'] = title
                    audio['artist'] = artist
                    if album:
                        audio['album'] = album
                    audio.save()
                except Exception as e:
                    self.log(f"Tag error: {e}")

            # Keep the filename confirmed by the user.

        except Exception as e:
            self.log(f"Metadata update error: {e}")

    def on_closing(self):
        """Kényszerített leállítás bezáráskor"""
        self.destroy()
        sys.exit(0)

if __name__ == "__main__":
    app = YouTubeConverterApp()
    app.mainloop()
