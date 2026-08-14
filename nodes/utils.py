import io
import os
import mimetypes
import json
import subprocess
from typing import NotRequired, TypedDict, Any
from pathlib import Path

import torch
import numpy as np
from PIL import Image, ImageOps

UINT64_MIN = -9223372036854775808
UINT64_MAX = 9223372036854775807

USER_DIR = Path.cwd() / "user" / "default"

_CATEGORY = "Telegram Suite 🔽/4. ⚙️ Utilidades"

class Chat(TypedDict):
    chat_id: int
    topics: NotRequired[dict[str, int]]

class Config(TypedDict):
    bots: dict[str, str]
    chats: dict[str, int | Chat]
    api_url: NotRequired[str]


def load_config() -> Config:
    tg_dir = USER_DIR / "telegram-suite"
    if not tg_dir.exists():
        tg_dir.mkdir(parents=True)
    config_path = tg_dir / "config.json"
    if not config_path.exists():
        cfg = {
            "bots": {
                "<YourBotName>": "<YourToken>"
            },
            "chats": {
                "<YourChatName>": 0
            }
        }
        write_json(config_path, cfg)
        log(f"You need to add a bot to the config file at {config_path}.")
        return cfg # type: ignore

    log("Reading config")
    return read_json(config_path) # type: ignore

def log(message: str) -> None:
    print(f"[Telegram Suite 🔽]: {message}")

def cleanup_params(params: dict[str, Any]) -> dict[str, Any]:
    if params.get("parse_mode") == "None":
        params.pop("parse_mode")

    if params.get("message_thread_id") and params["message_thread_id"] < 0:
        params.pop("message_thread_id")

    # Convertir chat_id a entero si es string (común cuando viene de n8n)
    if "chat_id" in params and isinstance(params["chat_id"], str):
        try:
            params["chat_id"] = int(params["chat_id"])
        except ValueError:
            pass  # Si no se puede convertir, dejar como está

    return params

def read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as f:
        return json.load(f)

def write_json(path: Path, data: dict, *, indent=4) -> None:
    with path.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=indent)

def is_batch_advancing():
    import sys
    for mod_name, mod in sys.modules.items():
        if mod_name.endswith('loop') and hasattr(mod, 'global_is_batch_advancing'):
            return getattr(mod, 'global_is_batch_advancing', False)
    return False

def should_silence(active, current_loop_index, loop_mode="Ciclo 0 (Cada archivo)"):
    if not active:
        return True
    idx = current_loop_index[0] if isinstance(current_loop_index, list) else current_loop_index
    if loop_mode == "Siempre":
        return False
    if loop_mode == "Solo Inicio de Lote":
        return idx > 0 or is_batch_advancing()
    return idx > 0

def should_use_cache(current_loop_index, loop_mode="Ciclo 0 (Cada archivo)"):
    idx = current_loop_index[0] if isinstance(current_loop_index, list) else current_loop_index
    if loop_mode == "Siempre":
        return False
    if loop_mode == "Solo Inicio de Lote":
        return idx > 0 or is_batch_advancing()
    return idx > 0

def guess_mimetype(file_name: str) -> str:
    return mimetypes.guess_type(file_name)[0] or "application/octet-stream"

def get_temp_path(name: str) -> str:
    """
    Sanea un nombre de archivo y devuelve una ruta segura dentro del directorio 'temp'.
    Previene el salto de ruta asegurando que el resultado esté siempre dentro de 'temp'.
    """
    # 1. Saneamiento básico de separadores de ruta
    clean_name = os.path.basename(name.replace("\\", os.sep))

    # 2. Prevenir nombres especiales que aún podrían escapar o ser inválidos
    if clean_name in [".", "..", ""]:
        import uuid
        clean_name = f"file_{uuid.uuid4().hex[:8]}"

    # 3. Unir con el directorio temporal absoluto
    return os.path.join(os.getcwd(), "temp", clean_name)

def images_to_bytes(images, format="PNG") -> list[bytes]:
    bytes_images = []
    for image in images:
        i = 255. * image.cpu().numpy()
        img = Image.fromarray(np.clip(i, 0, 255).astype(np.uint8))
        buf = io.BytesIO()
        img.save(buf, format=format)
        b = buf.getvalue()
        buf.close()
        bytes_images.append(b)

    return bytes_images

def audio_to_wav_bytes(audio, format="WAV") -> bytes:
    waveform = audio['waveform']
    sample_rate = int(audio.get("sample_rate", 44100))

    # Normaliza dimensiones: [C, T] o [1, C, T] -> [C, T]
    if waveform.ndim == 3:
        waveform = waveform.squeeze(0)
    if waveform.ndim != 2:
        waveform = waveform.view(waveform.shape[0], -1)

    # Conserva canales originales y sample rate
    wav_np = waveform.detach().cpu().numpy()
    if wav_np.shape[0] <= 2:
        wav_np = wav_np.T
    else:
        wav_np = wav_np.T

    # Escala a int16 sin recortar dinámica, preservando pico
    max_val = np.max(np.abs(wav_np))
    if max_val > 0 and max_val > 1.0:
        scale = 32767.0 / max_val
        wav_np = wav_np * scale

    wav_np = np.clip(wav_np, -32768, 32767).astype(np.int16)

    buf = io.BytesIO()
    buf.name = "audio.wav"

    try:
        from scipy.io import wavfile
        wavfile.write(buf, sample_rate, wav_np)
    except Exception as e:
        raise RuntimeError(f"No se pudo escribir WAV con SciPy: {e}")

    buf.seek(0)
    b = buf.getvalue()
    buf.close()
    return b

def convert_wav_bytes_ffmpeg(input_bytes: bytes, output_format: str = "mp3") -> bytes:
    cmd = [
        "ffmpeg",
        "-y",
        "-f", "wav",
        "-i", "pipe:0",
    ]

    if output_format == "ogg":
        # Telegram requiere Opus en un contenedor Ogg (f=opus).
        # Usamos libopus explícitamente para asegurar la compatibilidad.
        cmd += ["-acodec", "libopus", "-f", "opus"]
    else:
        cmd += ["-f", output_format]

    cmd.append("pipe:1")

    result = subprocess.run(
        cmd,
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE
    )

    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg audio conversion failed: {result.stderr.decode()}")

    return result.stdout

class ParseJSON:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "json_string": ("STRING", {"multiline": True}),
            },
        }

    RETURN_TYPES = ("DICT",)
    RETURN_NAMES = ("DICT",)

    FUNCTION = "parse_json"
    CATEGORY = _CATEGORY

    def parse_json(self, json_string):
        return (json.loads(json_string),)


def bytes_to_image(image_bytes: bytes):
    img = Image.open(io.BytesIO(image_bytes))
    img = ImageOps.exif_transpose(img)
    image = img.convert("RGB")
    image = np.array(image).astype(np.float32) / 255.0
    image = torch.from_numpy(image)[None,]
    return image

class BatchTextFileReader:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "folder_path": ("STRING", {"forceInput": True, "tooltip": "Ruta a la carpeta con los archivos de texto"}),
            }
        }

    RETURN_TYPES = ("STRING", "STRING", "INT")
    RETURN_NAMES = ("text_list", "file_names", "file_count")
    FUNCTION = "read_files"
    CATEGORY = _CATEGORY

    def read_files(self, folder_path):
        import os
        log_output = []
        def _log(msg):
            print(msg); log_output.append(str(msg))

        if not folder_path or not os.path.exists(folder_path):
            _log(f"⚠️ [BatchTextFileReader] Carpeta no válida: {folder_path}")
            return ([""], [""], 0)

        files = sorted([f for f in os.listdir(folder_path) if f.lower().endswith('.txt')])

        texts = []
        valid_files = []
        for f in files:
            file_path = os.path.join(folder_path, f)
            try:
                with open(file_path, 'r', encoding='utf-8') as file:
                    texts.append(file.read().strip())
                    valid_files.append(f)
                _log(f"   -> 📄 Leído: {f}")
            except Exception as e:
                _log(f"   -> ❌ Error leyendo {f}: {e}")

        if not texts:
            _log("⚠️ [BatchTextFileReader] No se encontraron archivos .txt en la carpeta.")
            texts = [""]
            valid_files = [""]

        _log(f"✅ [BatchTextFileReader] {len(texts)} archivos cargados con éxito.")

        return (texts, valid_files, len(texts))
