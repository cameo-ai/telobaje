"""Prueba sin interfaz: python tests/probar_flujo.py <carpeta_codigo> <URL> <carpeta_salida> <smart 0|1> <trim 0|1>"""
import os, sys, types
sys.path.insert(0, sys.argv[1])          # carpeta del código
# Sin pantalla: sustituimos solo los módulos de interfaz (no afectan a la descarga)
_ctk = types.ModuleType('customtkinter'); _ctk.CTk = object
_ctk.set_appearance_mode = _ctk.set_default_color_theme = lambda *a, **k: None
sys.modules['customtkinter'] = _ctk
_tk = types.ModuleType('tkinter'); _tk.filedialog = types.ModuleType('tkinter.filedialog')
sys.modules['tkinter'] = _tk; sys.modules['tkinter.filedialog'] = _tk.filedialog
_itk = types.ModuleType('PIL.ImageTk'); sys.modules['PIL.ImageTk'] = _itk
import PIL; PIL.ImageTk = _itk
import main                               # noqa
from localization import TRANSLATIONS

url, out_dir, smart, trim = sys.argv[2], sys.argv[3], sys.argv[4] == '1', sys.argv[5] == '1'
os.makedirs(out_dir, exist_ok=True)

class Stub:
    pass
s = Stub()
s.t = TRANSLATIONS['es'] if 'es' in TRANSLATIONS else TRANSLATIONS['en']
s.download_folder = out_dir
s.log = lambda m: print('LOG:', m)
s.after = lambda ms, fn, *a: fn(*a)
s.progressbar = types.SimpleNamespace(set=lambda v: None)
for name in ('download_audio', '_download_one', '_embed_cover', '_named_template', '_resolve_output_path', '_get_final_filename',
             'normalize_audio', 'progress_hook'):
    setattr(s, name, types.MethodType(getattr(main.YouTubeConverterApp, name), s))

# Sin ventana: se aceptan los nombres propuestos
import re as _re
s._choose_names = lambda entries: [_re.sub(r'[<>:"/\\|?*#%]', '_', str(e.get('title') or e.get('id') or 'Audio'))[:80].strip(' .') or 'Audio' for e in entries]
files = s.download_audio(url, 'mp3', '320', smart, False, 'chrome')
print('FILES:', files)
assert files, 'no se descargó nada'
for f in files:
    assert s.normalize_audio(f, 'mp3', '320'), 'falló normalización'
    if trim:
        assert main.SmartAudioHandler(s.log).trim_audio(f), 'falló recorte'
print('OK')
