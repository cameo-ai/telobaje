"""Pruebas sin red: deteccion de enlaces y extractor de yt-dlp asignado."""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from platforms import detect_platform, normalize_url
from yt_dlp.extractor import gen_extractor_classes


def extractor_for(url):
    for ie in gen_extractor_classes():
        if ie.suitable(url) and ie.ie_key() != 'Generic':
            return ie.ie_key()
    return 'Generic'


CASES = [
    ("https://www.youtube.com/shorts/aqz-KE-bpKQ", "youtube", "Youtube"),
    ("https://youtu.be/aqz-KE-bpKQ", "youtube", "Youtube"),
    ("https://www.tiktok.com/@scout2015/video/6718335390845095173", "tiktok", "TikTok"),
    ("https://tiktok.com/@scout2015/video/6718335390845095173", "tiktok", "TikTok"),
    ("https://m.tiktok.com/@scout2015/video/6718335390845095173?lang=es", "tiktok", "TikTok"),
    ("tiktok.com/@scout2015/video/6718335390845095173", "tiktok", "TikTok"),
    ("https://vm.tiktok.com/ZMexample/", "tiktok", "TikTokVM"),
    ("https://vt.tiktok.com/ZSexample/", "tiktok", "TikTokVM"),
    ("https://www.tiktok.com/t/ZTexample/", "tiktok", "TikTokVM"),
    ("https://www.tiktok.com/@scout2015", "tiktok", "TikTokUser"),
    ("https://evil.example.com/tiktok.com/video/1", None, None),
    ("https://tiktok.com.evil.example/@a/video/1", None, None),
]
fails = 0
for raw, plat, ie in CASES:
    url = normalize_url(raw)
    got_p = detect_platform(url)
    got_ie = extractor_for(url) if plat else None
    ok = got_p == plat and got_ie == ie
    fails += not ok
    print(('OK  ' if ok else 'FAIL'), raw, '->', got_p, got_ie)
sys.exit(1 if fails else 0)
