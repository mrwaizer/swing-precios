# Descarga los canales publicos de Telegram (t.me/s/...) y escribe noticias.txt
# con fecha y hora exactas (hora Andorra) de cada mensaje de las ultimas 24 h.
#
# v2 (04-dic-2026): arregla los "atascos" de noticias.
#   - La pagina base t.me/s/canal a veces llega cacheada (antigua) durante horas.
#   - Ahora se pide con parametro anti-cache y cabeceras no-cache.
#   - Despues se piden los mensajes POSTERIORES al ultimo leido (?after=ID)
#     hasta que no haya mas, asi aunque la pagina base este atrasada se
#     recuperan los mensajes nuevos.
#   - Se eliminan duplicados por ID y el ESTADO indica la hora del mensaje mas
#     reciente de cada canal y el retraso en minutos (para detectar atascos).
import re, html, time, random, datetime as dt
import requests
from zoneinfo import ZoneInfo

AND = ZoneInfo("Europe/Andorra")
HORAS = 24          # ventana que se guarda
MAX_PAG = 25        # paginas maximas hacia atras por canal (20 mensajes cada una)
MAX_AFTER = 15      # paginas maximas hacia delante (?after=)
HDR = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/124.0 Safari/537.36",
    "Cache-Control": "no-cache, no-store, max-age=0",
    "Pragma": "no-cache",
    "Accept-Language": "en-US,en;q=0.9",
}

def canales():
    out = []
    for l in open("canales.txt", encoding="utf-8"):
        l = l.split("#")[0].strip()
        if l:
            out.append(l.replace("https://t.me/s/", "").replace("https://t.me/", "").strip("/@ "))
    return out

def limpiar(t):
    t = re.sub(r"<br\s*/?>", " ", t)
    t = re.sub(r"<[^>]+>", "", t)
    return re.sub(r"\s+", " ", html.unescape(t)).strip()

def pagina(ch, before=None, after=None):
    params = {"_": f"{int(time.time())}{random.randint(100, 999)}"}   # anti-cache
    if before:
        params["before"] = before
    if after:
        params["after"] = after
    r = requests.get(f"https://t.me/s/{ch}", params=params, headers=HDR, timeout=20)
    r.raise_for_status()
    msgs = []
    for bloque in r.text.split('class="tgme_widget_message_wrap')[1:]:
        m_id = re.search(r'data-post="[^"/]+/(\d+)"', bloque)
        m_t = re.search(r'<time[^>]*datetime="([^"]+)"', bloque)
        m_x = re.search(r'class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', bloque, re.S)
        if not (m_id and m_t):
            continue
        msgs.append((int(m_id.group(1)), dt.datetime.fromisoformat(m_t.group(1)),
                     limpiar(m_x.group(1)) if m_x else "[sin texto: foto/video]"))
    return msgs

def leer_canal(ch, corte):
    vistos = {}                     # id -> (fecha, texto)
    # 1) Pagina base y hacia atras hasta cubrir la ventana
    before = None
    for _ in range(MAX_PAG):
        ms = pagina(ch, before=before)
        if not ms:
            break
        for mid, t, x in ms:
            vistos[mid] = (t, x)
        before = min(mid for mid, _, _ in ms)
        if min(t for _, t, _ in ms) < corte:
            break
    # 2) Hacia delante desde el ultimo mensaje conocido (por si la base estaba cacheada)
    if vistos:
        ultimo = max(vistos)
        for _ in range(MAX_AFTER):
            ms = [m for m in pagina(ch, after=ultimo) if m[0] > ultimo]
            if not ms:
                break
            for mid, t, x in ms:
                vistos[mid] = (t, x)
            ultimo = max(mid for mid, _, _ in ms)
    return vistos

def main():
    ahora_utc = dt.datetime.now(dt.timezone.utc)
    corte = ahora_utc - dt.timedelta(hours=HORAS)
    todos, estado = [], []
    for ch in canales():
        n, viejo, nuevo, err = 0, None, None, ""
        try:
            vistos = leer_canal(ch, corte)
            if vistos:
                fechas = [t for t, _ in vistos.values()]
                viejo, nuevo = min(fechas), max(fechas)
            for mid, (t, x) in vistos.items():
                if t >= corte:
                    todos.append((t, ch, x)); n += 1
        except Exception as e:
            err = f" ERROR {type(e).__name__}"
        v = viejo.astimezone(AND).strftime("%d/%m %H:%M") if viejo else "-"
        if nuevo:
            ret = int((ahora_utc - nuevo).total_seconds() // 60)
            u = f"{nuevo.astimezone(AND).strftime('%d/%m %H:%M')} (hace {ret} min)"
        else:
            u = "-"
        estado.append(f"{ch}: {n} mensajes en {HORAS}h, mas antiguo leido {v}, mas reciente {u}{err}")
    todos.sort(key=lambda a: a[0], reverse=True)
    ahora = dt.datetime.now(AND).strftime("%Y-%m-%d %H:%M")
    with open("noticias.txt", "w", encoding="utf-8") as f:
        f.write(f"NOTICIAS TELEGRAM generadas {ahora} (hora Andorra). Ventana {HORAS} h. Mas nuevas arriba.\n")
        f.write("Formato: dd/mm HH:MM (hora Andorra) | canal | texto\n")
        f.write("ESTADO: " + " ; ".join(estado) + "\n\n")
        for t, ch, x in todos:
            f.write(f"{t.astimezone(AND).strftime('%d/%m %H:%M')} | {ch} | {x[:600]}\n")

if __name__ == "__main__":
    main()
