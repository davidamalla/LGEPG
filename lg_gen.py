import json
import requests
import sys
import time
import base64
import zlib
import html

# Configuración
API_URL = 'https://lgchannels.com'
USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36'

# Nombres de archivos de salida
M3U_FILENAME = "lg_channels_es.m3u"
EPG_FILENAME = "lg_channels_es.xml"

# Datos del repositorio de GitHub
GITHUB_USERNAME = "davidamalla"
REPO_NAME = "LGEPG"
GITHUB_RAW_URL = f"https://githubusercontent.com{GITHUB_USERNAME}/{REPO_NAME}/main/{EPG_FILENAME}"

# Cabeceras adaptadas a España (ES / es)
headers = {
    'user-agent': USER_AGENT,
    'x-device-country': 'ES',
    'x-device-language': 'es',
    'accept-language': 'es-ES,es;q=0.9',
    'accept': 'application/json, text/plain, */*',
    'referer': 'https://lgchannels.com',
    'origin': 'https://lgchannels.com',
}

MAX_RETRIES = 3
RETRY_BACKOFF_SECONDS = 5


def fetch_data():
    last_error = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            response = requests.get(API_URL, headers=headers, timeout=30)
            print(
                f"Intento {attempt}: HTTP {response.status_code}, "
                f"content-type={response.headers.get('content-type')}, "
                f"body-length={len(response.content)}"
            )

            if response.status_code != 200:
                print(f"Respuesta no válida (primeros 300 caracteres): {response.text[:300]!r}")
                last_error = f"HTTP {response.status_code}"
            else:
                try:
                    return response.json()
                except json.JSONDecodeError:
                    try:
                        decompressed = zlib.decompress(base64.b64decode(response.text))
                        return json.loads(decompressed)
                    except Exception as e:
                        print(f"El cuerpo no es JSON válido ni base64+zlib (primeros 300 caracteres): {response.text[:300]!r}")
                        last_error = e

        except requests.RequestException as e:
            print(f"Error de conexión en el intento {attempt}: {e}")
            last_error = e

        if attempt < MAX_RETRIES:
            sleep_for = RETRY_BACKOFF_SECONDS * attempt
            print(f"Reintentando en {sleep_for}s...")
            time.sleep(sleep_for)

    print(f"Error al obtener los datos tras {MAX_RETRIES} intentos: {last_error}")
    return None


def generate_files(data):
    if not data or 'categories' not in data:
        print("No se encontraron categorías en la respuesta de la API.")
        return

    m3u_lines = [f'#EXTM3U x-tvg-url="{GITHUB_RAW_URL}"']
    xml_lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<tv>']
    processed_channels = set()

    for category in data.get('categories', []):
        cat_name = category.get('categoryName', 'General')

        for chan in category.get('channels', []):
            chan_id = chan.get('channelId', '')
            if not chan_id or chan_id in processed_channels:
                continue

            chan_name = chan.get('channelName', 'Desconocido')
            stream_url = chan.get('mediaStaticUrl', '').split('?')[0]
            if not stream_url:
                continue

            # Priorizar el logo del canal si existe, o usar la imagen del primer programa
            logo = chan.get('channelLogoUrl') or (
                chan['programs'][0].get('imageUrl', '') if chan.get('programs') else ""
            )

            # Línea M3U
            m3u_lines.append(
                f'#EXTINF:-1 tvg-id="{chan_id}" tvg-name="{chan_name}" tvg-logo="{logo}" group-title="{cat_name}",{chan_name}'
            )
            m3u_lines.append(stream_url)

            # Canal XMLTV (con escape seguro de caracteres especiales)
            safe_chan_name = html.escape(chan_name)
            xml_lines.append(f'  <channel id="{html.escape(str(chan_id))}">')
            xml_lines.append(f'    <display-name>{safe_chan_name}</display-name>')
            if logo:
                xml_lines.append(f'    <icon src="{html.escape(logo)}" />')
            xml_lines.append('  </channel>')

            # Programación XMLTV
            for prog in chan.get('programs', []):
                start = (
                    prog.get('startDateTime', '')
                    .replace('-', '')
                    .replace(':', '')
                    .replace('T', '')
                    .replace('Z', ' +0000')
                )
                end = (
                    prog.get('endDateTime', '')
                    .replace('-', '')
                    .replace(':', '')
                    .replace('T', '')
                    .replace('Z', ' +0000')
                )
                title = html.escape(prog.get('programTitle') or 'Sin título')
                desc = html.escape(prog.get('description') or '')

                if start and end:
                    xml_lines.append(f'  <programme start="{start}" stop="{end}" channel="{html.escape(str(chan_id))}">')
                    xml_lines.append(f'    <title lang="es">{title}</title>')
                    if desc:
                        xml_lines.append(f'    <desc lang="es">{desc}</desc>')
                    xml_lines.append('  </programme>')

            processed_channels.add(chan_id)

    xml_lines.append('</tv>')

    with open(M3U_FILENAME, "w", encoding="utf-8") as f:
        f.write("\n".join(m3u_lines))

    with open(EPG_FILENAME, "w", encoding="utf-8") as f:
        f.write("\n".join(xml_lines))

    print(f"Generados correctamente {len(processed_channels)} canales en '{M3U_FILENAME}' y '{EPG_FILENAME}'.")


if __name__ == "__main__":
    fetched = fetch_data()
    if fetched is None:
        print("Abortando: no se obtuvieron datos, los archivos existentes no se han modificado.")
        sys.exit(1)
    generate_files(fetched)
