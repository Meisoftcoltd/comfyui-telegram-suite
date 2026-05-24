import json
import io
import logging
import mimetypes
from typing import Any

import time
import os
import torch

from server import PromptServer
from aiohttp import web

import httpx

from . import utils
from . import inputs

# prevenir que httpx registre el token
logger = logging.getLogger("httpx").setLevel(logging.CRITICAL)

debug = True

# Buzón global para almacenar las llamadas de n8n
N8N_WEBHOOK_MAILBOX = []

# Caché nativo para compatibilidad con Sequential Batcher
TELEGRAM_INTERNAL_CACHE = {}

# Endpoint API de ComfyUI. Se adapta automáticamente al puerto del usuario (8188, 8189, etc.)
@PromptServer.instance.routes.post("/n8n_telegram_webhook")
async def n8n_webhook(request):
    try:
        data = await request.json()
        N8N_WEBHOOK_MAILBOX.append(data)
        return web.json_response({"status": "ok", "message": "Payload recibido por ComfyUI"})
    except Exception as e:
        return web.json_response({"status": "error", "message": str(e)}, status=400)

_CAT_SEND = "Telegram Suite 🔽/1. 📤 Enviar"
_CAT_RECEIVE = "Telegram Suite 🔽/2. 📥 Recibir"
_CAT_EDIT = "Telegram Suite 🔽/3. ✏️ Editar"
_CAT_UTILS = "Telegram Suite 🔽/4. ⚙️ Utilidades"
DEFAULT_API_URL = "https://api.telegram.org"

config = utils.load_config()

class TelegramException(Exception): ...

class TelegramBot:
    @classmethod
    def INPUT_TYPES(cls):
        api_urls = [DEFAULT_API_URL]

        if url := config.get("api_url"):
            api_urls = [url, *api_urls]

        return {
            "required": {
                "bot": (list(config.get("bots", {}).keys()), {
                    "tooltip": "Selecciona tu bot de telegram.\n"
                    f"{utils.USER_DIR}/telegram-suite/config.json"
                }),
            },
            "optional": {
                "chat": (list(config.get("chats", {}).keys()), {
                    "tooltip": "Selecciona tu chat de telegram.\n"
                    f"{utils.USER_DIR}/telegram-suite/config.json"
                }),
                "api_url": (api_urls, {
                    "tooltip": "La url de la api a usar si estás usando tu propio servidor de api de bot de telegram.\n"
                    f"{utils.USER_DIR}/telegram-suite/config.json\n"
                    "Eg. 'api_url': 'http://localhost:8081'"
                })
            }
        }

    RETURN_TYPES = ("TELEGRAM_BOT", "INT")
    RETURN_NAMES = ("bot", "chat_id")

    FUNCTION = "init_telegram_bot"
    CATEGORY = _CAT_UTILS

    @classmethod
    def IS_CHANGED(cls, *args, **kwargs):
        return float("nan")

    def init_telegram_bot(self, bot: str, chat=None, api_url="default"):
        token = config["bots"].get(bot)

        if not token:
            raise ValueError(f"Telegram bot token of bot '{bot}' was not found in {utils.USER_DIR}/telegram-suite/config.json")

        self.base_url = f"{api_url}/bot{token}"

        target_chat: int | dict = config["chats"].get(chat, 0) # type: ignore

        # TODO: tal vez implementar temas en la configuración (necesita cambio dinámico del nodo)
        topics = {}
        if isinstance(target_chat, dict):
            chat_id = target_chat["chat_id"]
            topics = target_chat.get("topics", {})
        else:
            chat_id = target_chat

        return (self, chat_id)

    def __call__(self, method_name: str, params: dict | None = None, files: dict | None = None):
        params = {
            k: json.dumps(v, ensure_ascii=False, separators=(",", ":"))
            if isinstance(v, (dict, list)) else v
            for k, v in params.items()
            if v # is not None
        } if params else None

        result = httpx.post(
            f"{self.base_url}/{method_name}",
            data=params or None,
            files=files or None,
            timeout=None
        ).json()

        if not result["ok"]:
            if debug:
                f = {k: (v[0], "<file_bytes>", v[2]) for k, v in files.items()} if files else None
                utils.log(f"{method_name}({params=}, files={f}) -> {result}")

            raise TelegramException(f"'{method_name}' was unsuccessful: ", result)

        else:
            utils.log(f"{method_name}(...) -> OK")

        return result["result"]

    def download_file(self, file_id: str):
        # 1. Obtener la ruta del archivo
        file_info = self("getFile", params={"file_id": file_id})
        file_path = file_info["file_path"]
        # 2. Descargar el archivo de los servidores de Telegram
        # Reemplazamos /bot por /file/bot en la URL de descarga
        download_url = self.base_url.replace("/bot", "/file/bot")
        resp = httpx.get(f"{download_url}/{file_path}", timeout=None)
        return resp.content, file_path.split("/")[-1]

class APIMethod:
    OUTPUT_NODE = True

    @classmethod
    def IS_CHANGED(cls, *args, **kwargs):
        return float("nan")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bot": inputs.bot,
                "method_name": inputs.method_name,
            },
            "optional": {
                "chat_id": inputs.chat_id,
                "params": inputs.params
            }
        }

    RETURN_TYPES = ("*",)
    RETURN_NAMES = ("RESULT *",)

    FUNCTION = "call_api_method"
    CATEGORY = _CAT_UTILS

    def call_api_method(self, bot: TelegramBot, method_name, chat_id=None, params=None):
        params = params if params else {}
        params["chat_id"] = chat_id
        return (bot(method_name, params=params),)


class SendGeneric:
    OUTPUT_NODE = True

    RETURN_TYPES = ("DICT", "INT", "*")
    RETURN_NAMES = ("message", "message_id", "trigger")

    CATEGORY = _CAT_SEND

    @classmethod
    def IS_CHANGED(cls, *args, **kwargs):
        return float("nan")

    @classmethod
    def VALIDATE_INPUTS(cls, input_types):
        return True

class SendMessage(SendGeneric):
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bot": inputs.bot,
                "chat_id": inputs.chat_id,
                "text": inputs.text,
                "parse_mode": inputs.parse_mode,
                "disable_notification": inputs.disable_notification,
                "protect_content": inputs.protect_content,
                "message_thread_id": inputs.message_thread_id
            },
            "optional": {
                "trigger": inputs.trigger,
                "active": ("BOOLEAN", {"default": True, "forceInput": False}),
                "current_loop_index": ("INT", {"default": 0, "forceInput": True}),
                "loop_mode": inputs.loop_mode,
            }
        }

    FUNCTION = "send_message"

    def send_message(self, bot: TelegramBot, trigger=None, active=True, current_loop_index=0, loop_mode="Ciclo 0 (Cada archivo)", **params):
        if utils.should_silence(active, current_loop_index, loop_mode):
            utils.log(f"🔇 [SendMessage] Silenciado por control de bucle ({loop_mode}).")

            return ({}, 0, trigger)

        params = utils.cleanup_params(params)

        message = bot("sendMessage", params=params)

        return message, message["message_id"], trigger

class SendTextAsFile(SendGeneric):
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bot": inputs.bot,
                "chat_id": inputs.chat_id,
                "text": inputs.text,
                "filename": ("STRING", {"default": "texto.txt"}),
            },
            "optional": {
                "trigger": inputs.trigger,
                "active": ("BOOLEAN", {"default": True, "forceInput": False}),
                "current_loop_index": ("INT", {"default": 0, "forceInput": True}),
                "loop_mode": inputs.loop_mode,
            }
        }

    FUNCTION = "send_text_as_file"

    def send_text_as_file(self, bot: TelegramBot, text, filename, trigger=None, active=True, current_loop_index=0, loop_mode="Ciclo 0 (Cada archivo)", **params):
        if utils.should_silence(active, current_loop_index, loop_mode):
            utils.log(f"🔇 [SendTextAsFile] Silenciado por control de bucle ({loop_mode}).")

            return ({}, 0, trigger)

        params = utils.cleanup_params(params)

        if not filename:
            filename = "prediccion.txt"
        elif not filename.endswith(".txt") and "." not in filename:
            filename += ".txt"

        file_obj = io.BytesIO(text.encode('utf-8'))
        file_obj.name = filename

        message = bot("sendDocument", params=params, files={"document": file_obj})

        return message, message["message_id"], trigger


class SendImage(SendGeneric):
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bot": inputs.bot,
                "chat_id": inputs.chat_id,
                "IMAGE": inputs.image,
                "caption": inputs.caption,
                "parse_mode": inputs.parse_mode,
                "show_caption_above_media": inputs.show_caption_above_media,
                "has_spoiler": inputs.has_spoiler,
                "disable_notification": inputs.disable_notification,
                "protect_content": inputs.protect_content,
                "group": inputs.group,
                "send_as_file": inputs.send_as_file,
                "file_name": inputs.file_name("image"),
                "format": inputs.image_formats,
                "message_thread_id": inputs.message_thread_id,
            },
            "optional": {
                "trigger": inputs.trigger,
                "active": ("BOOLEAN", {"default": True, "forceInput": False}),
                "current_loop_index": ("INT", {"default": 0, "forceInput": True}),
                "loop_mode": inputs.loop_mode,
            }
        }

    FUNCTION = "send_photo"

    def send_photo(self, bot: TelegramBot, IMAGE, group, send_as_file, file_name, format, trigger=None, active=True, current_loop_index=0, loop_mode="Ciclo 0 (Cada archivo)", **params):
        if utils.should_silence(active, current_loop_index, loop_mode):
            utils.log(f"🔇 [SendImage] Silenciado por control de bucle ({loop_mode}).")

            return ({}, 0, trigger)

        id = "document" if send_as_file else "photo"

        params = utils.cleanup_params(params)

        images_bytes = utils.images_to_bytes(IMAGE, format)

        if len(images_bytes) == 1:
            # Imagen única
            image_bytes = images_bytes[0]
            params[id] = f"attach://{id}"
            file_name = file_name or "image"
            file_name = f"{file_name}.{format.lower()}"
            message = bot(
                "sendDocument" if send_as_file else "sendPhoto",
                params=params,
                files={id: (file_name, image_bytes, utils.guess_mimetype(file_name))}
            )
            return message, message["message_id"], trigger

        else:
            file_name = file_name or "image"
            mimetype = utils.guess_mimetype(f"image.{format.lower()}")
            if group:
                # Múltiples imágenes - enviar como grupo de medios
                media = []
                files = {}
                for i, b in enumerate(images_bytes):
                    name = f"{file_name}{i}.{format.lower()}"
                    files[f"{id}{i}"] = (name, b, mimetype)

                    m: dict[str, Any] = {
                        "type": "document" if send_as_file else "photo",
                        "media": f"attach://{id}{i}",
                    }
                    if params.get("caption"):
                        m["caption"] = params["caption"]
                    if params.get("parse_mode", "None") != "None":
                        m["parse_mode"] = params["parse_mode"]
                    if id != "document":
                        m["show_caption_above_media"] = (params["show_caption_above_media"] or None)

                    media.append(m)

                messages = bot(
                    "sendMediaGroup",
                    params={
                        "chat_id": params["chat_id"],
                        "media": media,
                        "disable_notification": params["disable_notification"] or None,
                        "protect_content": params["protect_content"] or None,
                    },
                    files=files
                )
                return messages[-1], messages[-1]["message_id"], trigger

            else:
                # Múltiples imágenes - enviar individualmente
                messages = []
                for index, image_bytes in enumerate(images_bytes):
                    params[id] = f"attach://{id}"
                    name = f"{file_name}_{index}.{format.lower()}"

                    if id == "document":
                        params.pop("show_caption_above_media")

                    messages.append(
                        bot(
                            "sendDocument" if send_as_file else "sendPhoto",
                            params=params,
                            files={id: (name, image_bytes, mimetype)}
                        )
                    )
                return messages[-1], messages[-1]["message_id"], trigger

class SendVideo(SendGeneric):
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bot": inputs.bot,
                "chat_id": inputs.chat_id,
                "video": inputs.video,
                "caption": inputs.caption,
                "parse_mode": inputs.parse_mode,
                "show_caption_above_media": inputs.show_caption_above_media,
                "has_spoiler": inputs.has_spoiler,
                "disable_notification": inputs.disable_notification,
                "protect_content": inputs.protect_content,
                "send_as": inputs.send_video_as,
                "message_thread_id": inputs.message_thread_id
            },
            "optional": {
                "trigger": inputs.trigger,
                "active": ("BOOLEAN", {"default": True, "forceInput": False}),
                "current_loop_index": ("INT", {"default": 0, "forceInput": True}),
                "loop_mode": inputs.loop_mode,
            }
        }

    FUNCTION = "send_video"

    def send_video(self, bot: TelegramBot, video, send_as, trigger=None, active=True, current_loop_index=0, loop_mode="Ciclo 0 (Cada archivo)", **params):
        if utils.should_silence(active, current_loop_index, loop_mode):
            utils.log(f"🔇 [SendVideo] Silenciado por control de bucle ({loop_mode}).")

            return ({}, 0, trigger)

        params = utils.cleanup_params(params)

        file_path = [v for v in video[1] if not v.endswith(".png")][0]

        file_name = file_path.rsplit("/", 1)[-1]
        mimetype = mimetypes.guess_type(file_name)[0] or "application/octet_stream"

        if send_as == "File":
            send_as = "Document"

        id = send_as.lower()

        params[id] = f"attach://{id}"

        with open(file_path, "rb") as f:
            message = bot(
                f"send{send_as}",
                params=params,
                files={id: (file_name, f.read(), mimetype)}
            )

        return message, message["message_id"], trigger

class SendAudio(SendGeneric):
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bot": inputs.bot,
                "chat_id": inputs.chat_id,
                "audio": inputs.audio,
                "caption": inputs.caption,
                "parse_mode": inputs.parse_mode,
                "show_caption_above_media": inputs.show_caption_above_media,
                "disable_notification": inputs.disable_notification,
                "protect_content": inputs.protect_content,
                "send_as": inputs.send_audio_as,
                "file_name": inputs.file_name("audio"),
                "message_thread_id": inputs.message_thread_id
            },
            "optional": {
                "trigger": inputs.trigger,
                "active": ("BOOLEAN", {"default": True, "forceInput": False}),
                "current_loop_index": ("INT", {"default": 0, "forceInput": True}),
                "loop_mode": inputs.loop_mode,
            }
        }

    FUNCTION = "send_audio"

    def send_audio(self, bot: TelegramBot, audio, send_as, file_name, trigger=None, active=True, current_loop_index=0, loop_mode="Ciclo 0 (Cada archivo)", **params):
        if utils.should_silence(active, current_loop_index, loop_mode):
            utils.log(f"🔇 [SendAudio] Silenciado por control de bucle ({loop_mode}).")

            return ({}, 0, trigger)

        params = utils.cleanup_params(params)
        params["caption"] = params["caption"] or None

        # 💡 FIX: Forzamos la extensión ogg para voz, y mp3 para Audio/File
        format = "ogg" if send_as == "Voice" else "mp3"

        wav_bytes = utils.audio_to_wav_bytes(audio)

        # 💡 FIX: Comprimimos el archivo SIEMPRE antes de mandarlo
        b = utils.convert_wav_bytes_ffmpeg(wav_bytes, format)

        file_name = file_name or "audio"
        name = f"{file_name}.{format}"

        if send_as == "File":
            params["document"] = "attach://document"
            message = bot("sendDocument", params=params, files={"document": (name, b, utils.guess_mimetype(name))})
            return message, message["message_id"], trigger

        id = "audio" if send_as == "Audio" else "voice"
        params[id] = f"attach://{id}"

        message = bot(f"send{id.capitalize()}", params=params, files={id: (name, b, utils.guess_mimetype(name))})

        return message, message["message_id"], trigger




class SendDocument(SendGeneric):
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bot": inputs.bot,
                "chat_id": inputs.chat_id,
                "document": ("STRING", {"forceInput": True, "tooltip": "Ruta absoluta al documento/archivo a enviar"}),
                "caption": inputs.caption,
                "parse_mode": inputs.parse_mode,
                "disable_notification": inputs.disable_notification,
            },
            "optional": {
                "trigger": inputs.trigger,
                "active": ("BOOLEAN", {"default": True, "forceInput": False}),
                "current_loop_index": ("INT", {"default": 0, "forceInput": True}),
                "loop_mode": inputs.loop_mode,
            }
        }

    RETURN_TYPES = ("*",)
    RETURN_NAMES = ("trigger",)
    FUNCTION = "send_document"

    def send_document(self, bot: TelegramBot, document, trigger=None, active=True, current_loop_index=0, loop_mode="Ciclo 0 (Cada archivo)", **params):
        if utils.should_silence(active, current_loop_index, loop_mode):
            utils.log(f"🔇 [SendDocument] Silenciado por control de bucle ({loop_mode}).")

            return (trigger,)

        params = utils.cleanup_params(params)
        params["caption"] = params["caption"] or None

        if not os.path.isfile(document):
            utils.log(f"❌ Error: El archivo especificado no existe o no es válido: {document}")
            raise TelegramException(f"File not found: {document}")

        name = os.path.basename(document)

        with open(document, "rb") as f:
            file_bytes = f.read()

        params["document"] = "attach://document"

        try:
            bot("sendDocument", params=params, files={"document": (name, file_bytes, utils.guess_mimetype(name))})
            utils.log(f"✅ Archivo enviado con éxito: {name}")
        except TelegramException as e:
            utils.log(f"❌ Error al enviar archivo: {e}")
            raise e

        return (trigger,)
class EditMessageText(SendGeneric):
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bot": inputs.bot,
                "chat_id": inputs.chat_id,
                "message_id": inputs.message_id,
                "text": inputs.text,
                "parse_mode": inputs.parse_mode,
            },
            "optional": {
                "trigger": inputs.trigger
            }
        }
    CATEGORY = _CAT_EDIT
    FUNCTION = "edit_message_text"

    def edit_message_text(self, bot: TelegramBot, trigger=None, **params):
        params = utils.cleanup_params(params)

        message = bot("editMessageText", params=params)

        return message, message["message_id"], trigger

class EditMessageCaption(SendGeneric):
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bot": inputs.bot,
                "chat_id": inputs.chat_id,
                "message_id": inputs.message_id,
                "caption": inputs.caption,
                "parse_mode": inputs.parse_mode,
                "show_caption_above_media": inputs.show_caption_above_media,
            },
            "optional": {
                "trigger": ("*", {"forceInput": True})
            }
        }

    CATEGORY = _CAT_EDIT
    FUNCTION = "edit_message_caption"

    def edit_message_caption(self, bot: TelegramBot, trigger=None, **params):
        if params["parse_mode"] == "None":
            params.pop("parse_mode")

        message = bot("editMessageCaption", params=params)

        return message, message["message_id"], trigger

class EditMessageImage(SendGeneric):
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bot": inputs.bot,
                "chat_id": inputs.chat_id,
                "message_id": inputs.message_id,
                "IMAGE": inputs.image,
                "caption": inputs.caption,
                "parse_mode": inputs.parse_mode,
                "show_caption_above_media": inputs.show_caption_above_media,
                "file_name": inputs.file_name("image"),
                "format": inputs.image_formats,
                "as_file": inputs.send_as_file,
            },
            "optional": {
                "trigger": inputs.trigger
            }
        }

    CATEGORY = _CAT_EDIT
    FUNCTION = "edit_message_image"

    def edit_message_image(self, bot: TelegramBot, IMAGE, file_name, format,  as_file, trigger=None, **params):
        params = utils.cleanup_params(params)

        name = f"{file_name}.{format.lower()}"

        _params = {
            "chat_id": params["chat_id"],
            "message_id": params["message_id"],
            "media": {k: v for k, v in {
                "type": "document" if as_file else "photo",
                "media": "attach://media",
                "caption": params.get("caption"),
                "parse_mode": params.get("parse_mode"),
                "show_caption_above_media": params.get("show_caption_above_media")
            }.items() if v}
        }

        b = utils.images_to_bytes(IMAGE, format)

        files = {"media": (name, b, utils.guess_mimetype(name))}

        message = bot("editMessageMedia", params=_params, files=files)

        return message, message["message_id"], trigger

class EditMessageVideo(SendGeneric):
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bot": inputs.bot,
                "chat_id": inputs.chat_id,
                "message_id": inputs.message_id,
                "video": inputs.video,
                "caption": inputs.caption,
                "parse_mode": inputs.parse_mode,
                "show_caption_above_media": inputs.show_caption_above_media,
                "send_as": inputs.send_video_as,
            },
            "optional": {
                "trigger": inputs.trigger
            }
        }

    CATEGORY = _CAT_EDIT
    FUNCTION = "edit_message_video"

    def edit_message_video(self, bot: TelegramBot, video, send_as, trigger=None, **params):
        params = utils.cleanup_params(params)

        file_path = [v for v in video[1] if not v.endswith(".png")][0]
        file_name = file_path.rsplit("/", 1)[-1]

        if send_as == "File":
            send_as = "Document"

        id = send_as.lower()

        _params = {
            "chat_id": params["chat_id"],
            "message_id": params["message_id"],
            "media": {k: v for k, v in {
                "type": id,
                "media": "attach://media",
                "caption": params.get("caption"),
                "parse_mode": params.get("parse_mode"),
                "show_caption_above_media": params.get("show_caption_above_media")
            }.items() if v}
        }

        with open(file_path, "rb") as f:
            files = {"media": (file_name, f.read(), utils.guess_mimetype(file_name))}
            message = bot("editMessageMedia", params=_params, files=files)
            return message, message["message_id"], trigger

class EditMessageAudio(SendGeneric):
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bot": inputs.bot,
                "chat_id": inputs.chat_id,
                "message_id": inputs.message_id,
                "audio": inputs.audio,
                "caption": inputs.caption,
                "parse_mode": inputs.parse_mode,
                "show_caption_above_media": inputs.show_caption_above_media,
                "file_name": inputs.file_name("audio"),
                "as_file": inputs.send_as_file,
            },
            "optional": {
                "trigger": inputs.trigger
            }
        }

    CATEGORY = _CAT_EDIT
    FUNCTION = "edit_message_audio"

    def edit_message_audio(self, bot: TelegramBot, audio, file_name, as_file, trigger=None, **params):
        params = utils.cleanup_params(params)

        ext = "wav" if as_file else "mp3"

        name = f"{file_name}.{ext}"

        _params = {
            "chat_id": params["chat_id"],
            "message_id": params["message_id"],
            "media": {k: v for k, v in {
                "type": "document" if as_file else "audio",
                "media": "attach://media",
                "caption": params.get("caption"),
                "parse_mode": params.get("parse_mode"),
                "show_caption_above_media": params.get("show_caption_above_media")
            }.items() if v}
        }

        b = utils.audio_to_wav_bytes(audio)
        if not as_file:
            b = utils.convert_wav_bytes_ffmpeg(b)

        files = {"media": (name, b, utils.guess_mimetype(name))}

        message = bot("editMessageMedia", params=_params, files=files)

        return message, message["message_id"], trigger

class SendChatAction:
    @classmethod
    def IS_CHANGED(cls, *args, **kwargs):
        return float("nan")

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bot": inputs.bot,
                "chat_id": inputs.chat_id,
                "action": inputs.chat_action,
            },
            "optional": {
                "message_thread_id": inputs.message_thread_id,
                "trigger": inputs.trigger,
                "active": ("BOOLEAN", {"default": True, "forceInput": False}),
                "current_loop_index": ("INT", {"default": 0, "forceInput": True}),
                "loop_mode": inputs.loop_mode,
            }
        }

    RETURN_TYPES = ("BOOL", "*")
    RETURN_NAMES = ("True", "trigger")

    FUNCTION = "send_chat_action"
    CATEGORY = _CAT_SEND

    def send_chat_action(self, bot: TelegramBot, trigger=None, active=True, current_loop_index=0, loop_mode="Ciclo 0 (Cada archivo)", **params):
        if utils.should_silence(active, current_loop_index, loop_mode):
            utils.log(f"🔇 [SendChatAction] Silenciado por control de bucle ({loop_mode}).")

            return True, trigger

        params = utils.cleanup_params(params)

        result = bot("sendChatAction", params=params)
        return result, trigger

    def get_return_types(self, trigger_type, **kwargs):
        return ("BOOL", trigger_type)


# 📝 Helper para leer texto de documentos (con importaciones seguras)
def extract_text_from_document(file_path):
    ext = file_path.lower().split('.')[-1]
    text_content = ""
    try:
        if ext in ['txt', 'json', 'csv', 'md', 'xml']:
            with open(file_path, 'r', encoding='utf-8', errors='ignore') as f:
                text_content = f.read()
        elif ext == 'pdf':
            try:
                import PyPDF2
                with open(file_path, 'rb') as f:
                    reader = PyPDF2.PdfReader(f)
                    text_content = "\n".join([page.extract_text() or "" for page in reader.pages])
            except ImportError:
                utils.log("⚠️ PyPDF2 no instalado. Ignorando extracción de texto de PDF. Usa: pip install PyPDF2")
        elif ext in ['doc', 'docx']:
            try:
                import docx
                doc = docx.Document(file_path)
                text_content = "\n".join([para.text for para in doc.paragraphs])
            except ImportError:
                utils.log("⚠️ python-docx no instalado. Ignorando extracción de texto de DOCX. Usa: pip install python-docx")
    except Exception as e:
        utils.log(f"⚠️ Error al intentar extraer texto del documento: {e}")

    return text_content.strip()

class WaitForMessage:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bot": inputs.bot,
                "filter": inputs.update_type,
                "mode": (["long_polling", "n8n_webhook"], {"default": "long_polling", "tooltip": "Usa n8n_webhook si compartes el token del bot con n8n."}),
                "timeout": ("INT", {"default": 600, "min": 10, "max": 3600, "step": 1, "tooltip": "Tiempo máximo de espera en segundos"}),
            },
            "optional": {
                "text_buffer_time": inputs.text_buffer_time,
                "trigger": inputs.trigger,
                "active": ("BOOLEAN", {"default": True, "forceInput": False}),
                "current_loop_index": ("INT", {"default": 0, "forceInput": True}),
                "loop_mode": inputs.loop_mode,
            },
            "hidden": {
                "unique_id": "UNIQUE_ID"
            }
        }

    RETURN_TYPES = ("STRING", "IMAGE", "STRING", "INT", "*", "AUDIO", "STRING", "STRING")
    RETURN_NAMES = ("text", "image", "video_path", "chat_id", "trigger", "audio", "document_path", "file_name")
    FUNCTION = "wait_for_msg"
    CATEGORY = _CAT_RECEIVE

    def wait_for_msg(self, bot: TelegramBot, filter, mode, timeout, text_buffer_time=2.0, trigger=None, active=True, current_loop_index=0, loop_mode="Ciclo 0 (Cada archivo)", unique_id="0"):
        if not active:
            utils.log(f"🔇 [WaitForMessage] Silenciado (active=False). Omitiendo espera y devolviendo valores vacíos.")
            return ("", torch.zeros((1, 64, 64, 3)), "", 0, trigger, {"waveform": torch.zeros((1, 1, 1024), dtype=torch.float32), "sample_rate": 44100}, "", "")

        global TELEGRAM_INTERNAL_CACHE
        if utils.should_use_cache(current_loop_index, loop_mode) and unique_id in TELEGRAM_INTERNAL_CACHE:
            utils.log(f"♻️ [Telegram Cache] Bypass nativo activado ({loop_mode}).")
            return TELEGRAM_INTERNAL_CACHE[unique_id]

        start_time = time.time()

        buffered_text = ""
        last_text_received_time = None
        buffer_chat_id = None
        buffer_user_id = None

        if mode == "n8n_webhook":
            utils.log(f"⏳ [n8n Mode] Waiting for message via /n8n_telegram_webhook... (Timeout: {timeout}s)")
            N8N_WEBHOOK_MAILBOX.clear()

            while True:
                current_time = time.time()
                if last_text_received_time and (current_time - last_text_received_time > text_buffer_time):
                    utils.log(f"✅ Text buffer expired. Returning combined text for chat {buffer_chat_id}.")
                    result = (buffered_text, torch.zeros((1, 64, 64, 3)), "", buffer_chat_id, trigger, {"waveform": torch.zeros((1, 1, 1024), dtype=torch.float32), "sample_rate": 44100}, "", "")
                    idx = current_loop_index[0] if isinstance(current_loop_index, list) else current_loop_index
                    if idx == 0:
                        TELEGRAM_INTERNAL_CACHE[unique_id] = result
                    return result

                if len(N8N_WEBHOOK_MAILBOX) > 0:
                    data = N8N_WEBHOOK_MAILBOX.pop(0)

                    text = data.get("text", "")
                    chat_id = data.get("chat_id", 0)
                    user_id = data.get("user_id", chat_id) # En n8n usaríamos chat_id como fallback si no hay user_id
                    photo_file_id = data.get("photo_file_id", "")
                    video_file_id = data.get("video_file_id", "")
                    audio_file_id = data.get("audio_file_id", "")
                    document_file_id = data.get("document_file_id", "")
                    original_file_name = data.get("file_name", "")

                    has_text = bool(text)
                    has_photo = bool(photo_file_id)
                    has_video = bool(video_file_id)
                    has_audio = bool(audio_file_id)
                    has_document = bool(document_file_id)

                    if filter == "Text" and not has_text: continue
                    if filter == "Photo" and not has_photo: continue
                    if filter == "Video" and not has_video: continue
                    if filter == "Audio" and not has_audio: continue
                    if filter == "Document" and not has_document: continue

                    is_pure_text = has_text and not (has_photo or has_video or has_audio or has_document)

                    if is_pure_text and filter in ["All", "Text"]:
                        if not last_text_received_time:
                            buffer_chat_id = chat_id
                            buffer_user_id = user_id
                            buffered_text = text
                            last_text_received_time = time.time()
                            utils.log(f"✅ Text received. Starting {text_buffer_time}s buffer...")
                        elif buffer_chat_id == chat_id and buffer_user_id == user_id:
                            buffered_text += (" " + text) if buffered_text else text
                            last_text_received_time = time.time()
                            utils.log(f"✅ Text appended to buffer. Restarting timer...")
                        else:
                            utils.log(f"⚠️ Message from another user. Returning current buffer and keeping message for next poll.")
                            # Volver a meter el mensaje en la cola para el próximo ciclo
                            N8N_WEBHOOK_MAILBOX.insert(0, data)
                            result = (buffered_text, torch.zeros((1, 64, 64, 3)), "", buffer_chat_id, trigger, {"waveform": torch.zeros((1, 1, 1024), dtype=torch.float32), "sample_rate": 44100}, "", "")
                            idx = current_loop_index[0] if isinstance(current_loop_index, list) else current_loop_index
                            if idx == 0:
                                TELEGRAM_INTERNAL_CACHE[unique_id] = result
                            return result
                        continue

                    # Si llegamos aquí, es porque tiene multimedia o el filtro no permitía el texto puro.
                    # Si estábamos buffereando texto del mismo usuario, lo concatenamos
                    if last_text_received_time and buffer_chat_id == chat_id and buffer_user_id == user_id:
                        text = f"{buffered_text} {text}".strip() if text else buffered_text
                        last_text_received_time = None # Detenemos el buffer
                        buffered_text = ""
                    elif last_text_received_time:
                        utils.log(f"⚠️ Media from another user. Returning current buffer and keeping message for next poll.")
                        # Volver a meter el mensaje en la cola para el próximo ciclo
                        N8N_WEBHOOK_MAILBOX.insert(0, data)
                        result = (buffered_text, torch.zeros((1, 64, 64, 3)), "", buffer_chat_id, trigger, {"waveform": torch.zeros((1, 1, 1024), dtype=torch.float32), "sample_rate": 44100}, "", "")
                        idx = current_loop_index[0] if isinstance(current_loop_index, list) else current_loop_index
                        if idx == 0:
                            TELEGRAM_INTERNAL_CACHE[unique_id] = result
                        return result

                    image = torch.zeros((1, 64, 64, 3))
                    video_path = ""
                    audio_dict = {"waveform": torch.zeros((1, 1, 1024), dtype=torch.float32), "sample_rate": 44100}
                    document_path = ""
                    file_name_out = ""

                    if has_photo and filter in ["All", "Photo"]:
                        b, name = bot.download_file(photo_file_id)
                        image = utils.bytes_to_image(b)
                        name = original_file_name if original_file_name else (name if name else f"photo_{int(time.time())}.jpg")
                        file_name_out = name

                    if has_video and filter in ["All", "Video"]:
                        b, name = bot.download_file(video_file_id)
                        name = original_file_name if original_file_name else (name if name else f"video_{int(time.time())}.mp4")
                        temp_path = utils.get_temp_path(name)
                        os.makedirs(os.path.dirname(temp_path), exist_ok=True)
                        with open(temp_path, "wb") as f:
                            f.write(b)
                        video_path = temp_path
                        file_name_out = name

                    if has_audio and filter in ["All", "Audio"]:
                        b, name = bot.download_file(audio_file_id)
                        name = original_file_name if original_file_name else (name if name else f"audio_{int(time.time())}.ogg")
                        temp_path = utils.get_temp_path(name)
                        os.makedirs(os.path.dirname(temp_path), exist_ok=True)
                        with open(temp_path, "wb") as f:
                            f.write(b)
                        try:
                            import torchaudio
                            waveform, sample_rate = torchaudio.load(temp_path)
                            audio_dict = {"waveform": waveform.unsqueeze(0), "sample_rate": sample_rate}
                        except Exception as e:
                            utils.log(f"❌ Error loading audio: {e}")
                        file_name_out = name

                    if has_document and filter in ["All", "Document"]:
                        b, name = bot.download_file(document_file_id)
                        name = original_file_name if original_file_name else (name if name else f"document_{int(time.time())}")
                        temp_path = utils.get_temp_path(name)
                        os.makedirs(os.path.dirname(temp_path), exist_ok=True)
                        with open(temp_path, "wb") as f:
                            f.write(b)
                        document_path = temp_path

                        file_name_out = name
                        # 🧠 EXTRAER TEXTO DEL DOCUMENTO
                        extracted = extract_text_from_document(document_path)
                        if extracted:
                            text = f"{text}\n\n{extracted}".strip() if text else extracted

                    utils.log(f"✅ [n8n] Message processed for chat {chat_id}")
                    result = (text, image, video_path, chat_id, trigger, audio_dict, document_path, file_name_out)
                    idx = current_loop_index[0] if isinstance(current_loop_index, list) else current_loop_index
                    if idx == 0:
                        TELEGRAM_INTERNAL_CACHE[unique_id] = result
                    return result

                if time.time() - start_time > timeout:
                    utils.log("❌ Timeout: No message received from n8n.")
                    return ("", torch.zeros((1, 64, 64, 3)), "", 0, trigger, {"waveform": torch.zeros((1, 1, 1024), dtype=torch.float32), "sample_rate": 44100}, "", "")
                time.sleep(0.1)

        else: # long_polling mode
            utils.log(f"⏳ [Polling Mode] Waiting for direct Telegram message... (Timeout: {timeout}s)")
            latest = bot("getUpdates", params={"limit": 1, "offset": -1})
            next_offset = (latest[0]["update_id"] + 1) if latest else None

            while True:
                current_time = time.time()
                if last_text_received_time and (current_time - last_text_received_time > text_buffer_time):
                    utils.log(f"✅ Text buffer expired. Returning combined text for chat {buffer_chat_id}.")
                    result = (buffered_text, torch.zeros((1, 64, 64, 3)), "", buffer_chat_id, trigger, {"waveform": torch.zeros((1, 1, 1024), dtype=torch.float32), "sample_rate": 44100}, "", "")
                    idx = current_loop_index[0] if isinstance(current_loop_index, list) else current_loop_index
                    if idx == 0:
                        TELEGRAM_INTERNAL_CACHE[unique_id] = result
                    return result

                poll_timeout = 30
                if last_text_received_time:
                    elapsed = current_time - last_text_received_time
                    remaining = text_buffer_time - elapsed
                    poll_timeout = max(1, int(remaining))

                params = {"timeout": poll_timeout, "allowed_updates": ["message"]}
                if next_offset: params["offset"] = next_offset

                updates = bot("getUpdates", params=params)

                if updates:
                    for update in updates:
                        next_offset = update["update_id"] + 1
                        msg = update.get("message", {})

                        if not msg: continue

                        has_text = "text" in msg or "caption" in msg
                        has_photo = "photo" in msg
                        has_video = "video" in msg
                        has_audio = "audio" in msg or "voice" in msg
                        has_document = "document" in msg

                        if filter == "Text" and not has_text: continue
                        if filter == "Photo" and not has_photo: continue
                        if filter == "Video" and not has_video: continue
                        if filter == "Audio" and not has_audio: continue
                        if filter == "Document" and not has_document: continue

                        chat_id = msg.get("chat", {}).get("id", 0)
                        user_id = msg.get("from", {}).get("id", chat_id)
                        text = msg.get("text", msg.get("caption", ""))
                        msg_id = msg.get("message_id", int(time.time()))

                        is_pure_text = has_text and not (has_photo or has_video or has_audio or has_document)

                        if is_pure_text and filter in ["All", "Text"]:
                            if not last_text_received_time:
                                buffer_chat_id = chat_id
                                buffer_user_id = user_id
                                buffered_text = text
                                last_text_received_time = time.time()
                                utils.log(f"✅ Text received. Starting {text_buffer_time}s buffer...")
                            elif buffer_chat_id == chat_id and buffer_user_id == user_id:
                                buffered_text += (" " + text) if buffered_text else text
                                last_text_received_time = time.time()
                                utils.log(f"✅ Text appended to buffer. Restarting timer...")
                            else:
                                utils.log(f"⚠️ Message from another user. Returning current buffer and keeping message for next poll.")
                                result = (buffered_text, torch.zeros((1, 64, 64, 3)), "", buffer_chat_id, trigger, {"waveform": torch.zeros((1, 1, 1024), dtype=torch.float32), "sample_rate": 44100}, "", "")
                                next_offset -= 1 # Rewind offset to fetch this update again next time
                                return result
                            continue

                        if last_text_received_time and buffer_chat_id == chat_id and buffer_user_id == user_id:
                            text = f"{buffered_text} {text}".strip() if text else buffered_text
                            last_text_received_time = None
                            buffered_text = ""
                        elif last_text_received_time:
                            utils.log(f"⚠️ Media from another user. Returning current buffer and keeping message for next poll.")
                            result = (buffered_text, torch.zeros((1, 64, 64, 3)), "", buffer_chat_id, trigger, {"waveform": torch.zeros((1, 1, 1024), dtype=torch.float32), "sample_rate": 44100}, "", "")
                            next_offset -= 1 # Rewind offset to fetch this update again next time
                            return result

                        image = torch.zeros((1, 64, 64, 3))
                        video_path = ""
                        audio_dict = {"waveform": torch.zeros((1, 1, 1024), dtype=torch.float32), "sample_rate": 44100}
                        document_path = ""
                        file_name_out = ""

                        if has_photo and filter in ["All", "Photo"]:
                            file_id = msg["photo"][-1]["file_id"]
                            b, name = bot.download_file(file_id)
                            image = utils.bytes_to_image(b)
                            file_name_out = name if name else f"photo_{msg_id}.jpg"

                        if has_video and filter in ["All", "Video"]:
                            file_id = msg["video"]["file_id"]
                            b, name = bot.download_file(file_id)
                            # anular el nombre por defecto si existe en el objeto de video
                            name = msg["video"].get("file_name", name)
                            temp_path = utils.get_temp_path(name)
                            os.makedirs(os.path.dirname(temp_path), exist_ok=True)
                            with open(temp_path, "wb") as f:
                                f.write(b)
                            video_path = temp_path
                            file_name_out = name if name else f"video_{msg_id}.mp4"

                        if has_audio and filter in ["All", "Audio"]:
                            audio_obj = msg.get("audio", msg.get("voice"))
                            file_id = audio_obj["file_id"]
                            b, name = bot.download_file(file_id)
                            name = audio_obj.get("file_name", name)
                            temp_path = utils.get_temp_path(name)
                            os.makedirs(os.path.dirname(temp_path), exist_ok=True)
                            with open(temp_path, "wb") as f:
                                f.write(b)
                            try:
                                import torchaudio
                                waveform, sample_rate = torchaudio.load(temp_path)
                                audio_dict = {"waveform": waveform.unsqueeze(0), "sample_rate": sample_rate}
                            except Exception as e:
                                utils.log(f"❌ Error loading audio: {e}")

                            ext = ".ogg" if "voice" in msg else ".mp3"
                            file_name_out = name if name else f"audio_{msg_id}{ext}"

                        if has_document and filter in ["All", "Document"]:
                            file_id = msg["document"]["file_id"]
                            b, name = bot.download_file(file_id)
                            name = msg["document"].get("file_name", name)
                            temp_path = utils.get_temp_path(name)
                            os.makedirs(os.path.dirname(temp_path), exist_ok=True)
                            with open(temp_path, "wb") as f:
                                f.write(b)
                            document_path = temp_path
                            file_name_out = name if name else f"document_{msg_id}"

                            # 🧠 EXTRAER TEXTO DEL DOCUMENTO
                            extracted = extract_text_from_document(document_path)
                            if extracted:
                                text = f"{text}\n\n{extracted}".strip() if text else extracted

                        utils.log(f"✅ [Polling] Message captured from chat {chat_id}")
                        result = (text, image, video_path, chat_id, trigger, audio_dict, document_path, file_name_out)
                        idx = current_loop_index[0] if isinstance(current_loop_index, list) else current_loop_index
                        if idx == 0:
                            TELEGRAM_INTERNAL_CACHE[unique_id] = result
                        return result

                if time.time() - start_time > timeout:
                    utils.log("❌ Timeout: No direct messages in Telegram.")
                    return ("", torch.zeros((1, 64, 64, 3)), "", 0, trigger, {"waveform": torch.zeros((1, 1, 1024), dtype=torch.float32), "sample_rate": 44100}, "", "")
                time.sleep(0.1)



class WaitForMultipleFiles:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bot": inputs.bot,
                "filter": inputs.update_type,
                "mode": (["long_polling", "n8n_webhook"], {"default": "long_polling", "tooltip": "Usa n8n_webhook si compartes el token del bot con n8n."}),
                "timeout": ("INT", {"default": 600, "min": 10, "max": 3600, "step": 1, "tooltip": "Tiempo máximo de espera en segundos para el primer archivo"}),
            },
            "optional": {
                "trigger": inputs.trigger,
                "active": ("BOOLEAN", {"default": True, "forceInput": False}),
                "current_loop_index": ("INT", {"default": 0, "forceInput": True}),
                "loop_mode": inputs.loop_mode,
            },
            "hidden": {
                "unique_id": "UNIQUE_ID"
            }
        }

    RETURN_TYPES = ("STRING", "STRING", "INT", "*")
    RETURN_NAMES = ("folder_path", "file_names", "file_count", "trigger")
    FUNCTION = "wait_for_multiple_files"
    CATEGORY = _CAT_RECEIVE

    def wait_for_multiple_files(self, bot: TelegramBot, filter, mode, timeout, trigger=None, active=True, current_loop_index=0, loop_mode="Ciclo 0 (Cada archivo)", unique_id="0"):
        if not active:
            utils.log(f"🔇 [WaitForMultipleFiles] Silenciado (active=False). Omitiendo espera y devolviendo valores vacíos.")
            return ("", "", 0, trigger)

        global TELEGRAM_INTERNAL_CACHE
        if utils.should_use_cache(current_loop_index, loop_mode) and unique_id in TELEGRAM_INTERNAL_CACHE:
            utils.log(f"♻️ [Telegram Cache] Bypass nativo activado ({loop_mode}).")
            return TELEGRAM_INTERNAL_CACHE[unique_id]

        start_time = time.time()
        buffer_time = 20.0
        last_file_received_time = None

        import uuid
        folder_id = uuid.uuid4().hex
        out_folder_path = os.path.join(os.getcwd(), "temp", f"batch_{folder_id}")

        files_collected = []

        if mode == "n8n_webhook":
            utils.log(f"⏳ [n8n Mode] Waiting for multiple files via /n8n_telegram_webhook... (Timeout: {timeout}s)")
            N8N_WEBHOOK_MAILBOX.clear()

            while True:
                current_time = time.time()

                # Comprobar tiempo de espera antes del primer archivo
                if not last_file_received_time and (current_time - start_time > timeout):
                    utils.log("❌ Timeout: No message received from n8n.")
                    return ("", "", 0, trigger)

                # Comprobar caducidad del búfer después del primer archivo
                if last_file_received_time and (current_time - last_file_received_time > buffer_time):
                    break

                if len(N8N_WEBHOOK_MAILBOX) > 0:
                    data = N8N_WEBHOOK_MAILBOX.pop(0)

                    photo_file_id = data.get("photo_file_id", "")
                    video_file_id = data.get("video_file_id", "")
                    audio_file_id = data.get("audio_file_id", "")
                    document_file_id = data.get("document_file_id", "")
                    original_file_name = data.get("file_name", "")

                    has_photo = bool(photo_file_id)
                    has_video = bool(video_file_id)
                    has_audio = bool(audio_file_id)
                    has_document = bool(document_file_id)

                    if filter == "Photo" and not has_photo: continue
                    if filter == "Video" and not has_video: continue
                    if filter == "Audio" and not has_audio: continue
                    if filter == "Document" and not has_document: continue

                    if not (has_photo or has_video or has_audio or has_document): continue

                    # El archivo pasó el filtro, podemos iniciar el búfer si no ha comenzado
                    if not last_file_received_time:
                        last_file_received_time = time.time()
                        os.makedirs(out_folder_path, exist_ok=True)
                        utils.log(f"✅ First file received. Starting 20s buffer...")

                    ts = int(time.time() * 1000)
                    media_group_id = data.get("media_group_id", "")
                    prefix = f"{media_group_id}_{len(files_collected)}" if media_group_id else f"{ts}_{len(files_collected)}"

                    if has_photo and filter in ["All", "Photo"]:
                        b, name = bot.download_file(photo_file_id)
                        name = original_file_name if original_file_name else (name if name else f"photo_{ts}.jpg")
                        temp_path = os.path.join(out_folder_path, name)
                        with open(temp_path, "wb") as f:
                            f.write(b)
                        files_collected.append(name)
                        last_file_received_time = time.time()

                    if has_video and filter in ["All", "Video"]:
                        b, name = bot.download_file(video_file_id)
                        name = original_file_name if original_file_name else (name if name else f"video_{ts}.mp4")
                        temp_path = os.path.join(out_folder_path, name)
                        with open(temp_path, "wb") as f:
                            f.write(b)
                        files_collected.append(name)
                        last_file_received_time = time.time()

                    if has_audio and filter in ["All", "Audio"]:
                        b, name = bot.download_file(audio_file_id)
                        name = original_file_name if original_file_name else (name if name else f"audio_{ts}.ogg")
                        temp_path = os.path.join(out_folder_path, name)
                        with open(temp_path, "wb") as f:
                            f.write(b)
                        files_collected.append(name)
                        last_file_received_time = time.time()

                    if has_document and filter in ["All", "Document"]:
                        b, name = bot.download_file(document_file_id)
                        name = original_file_name if original_file_name else (name if name else f"document_{ts}")
                        temp_path = os.path.join(out_folder_path, name)
                        with open(temp_path, "wb") as f:
                            f.write(b)
                        files_collected.append(name)
                        last_file_received_time = time.time()

                time.sleep(0.1)

        else: # long_polling mode
            utils.log(f"⏳ [Polling Mode] Waiting for multiple direct Telegram files... (Timeout: {timeout}s)")
            latest = bot("getUpdates", params={"limit": 1, "offset": -1})
            next_offset = (latest[0]["update_id"] + 1) if latest else None

            while True:
                current_time = time.time()

                # Comprobar tiempo de espera antes del primer archivo
                if not last_file_received_time and (current_time - start_time > timeout):
                    utils.log("❌ Timeout: No direct messages in Telegram.")
                    return ("", "", 0, trigger)

                # Comprobar caducidad del búfer después del primer archivo
                if last_file_received_time and (current_time - last_file_received_time > buffer_time):
                    break

                params = {"timeout": 30 if not last_file_received_time else 1, "allowed_updates": ["message"]}
                if next_offset: params["offset"] = next_offset

                updates = bot("getUpdates", params=params)

                if updates:
                    for update in updates:
                        next_offset = update["update_id"] + 1
                        msg = update.get("message", {})

                        if not msg: continue

                        has_photo = "photo" in msg
                        has_video = "video" in msg
                        has_audio = "audio" in msg or "voice" in msg
                        has_document = "document" in msg

                        if filter == "Photo" and not has_photo: continue
                        if filter == "Video" and not has_video: continue
                        if filter == "Audio" and not has_audio: continue
                        if filter == "Document" and not has_document: continue

                        if not (has_photo or has_video or has_audio or has_document): continue

                        # El archivo pasó el filtro, podemos iniciar el búfer si no ha comenzado
                        if not last_file_received_time:
                            last_file_received_time = time.time()
                            os.makedirs(out_folder_path, exist_ok=True)
                            utils.log(f"✅ First file received. Starting 20s buffer...")

                        msg_id = msg.get("message_id", int(time.time()))
                        media_group_id = msg.get("media_group_id", "")
                        prefix = f"{media_group_id}_" if media_group_id else f"{msg_id}_"

                        if has_photo and filter in ["All", "Photo"]:
                            file_id = msg["photo"][-1]["file_id"]
                            b, name = bot.download_file(file_id)
                            name = name if name else f"photo_{prefix}.jpg"
                            temp_path = os.path.join(out_folder_path, name)
                            with open(temp_path, "wb") as f:
                                f.write(b)
                            files_collected.append(name)
                            last_file_received_time = time.time()

                        if has_video and filter in ["All", "Video"]:
                            file_id = msg["video"]["file_id"]
                            b, name = bot.download_file(file_id)
                            name = msg["video"].get("file_name", name)
                            name = name if name else f"video_{prefix}.mp4"
                            temp_path = os.path.join(out_folder_path, name)
                            with open(temp_path, "wb") as f:
                                f.write(b)
                            files_collected.append(name)
                            last_file_received_time = time.time()

                        if has_audio and filter in ["All", "Audio"]:
                            audio_obj = msg.get("audio", msg.get("voice"))
                            file_id = audio_obj["file_id"]
                            b, name = bot.download_file(file_id)
                            name = audio_obj.get("file_name", name)
                            ext = ".ogg" if "voice" in msg else ".mp3"
                            name = name if name else f"audio_{prefix}{ext}"
                            temp_path = os.path.join(out_folder_path, name)
                            with open(temp_path, "wb") as f:
                                f.write(b)
                            files_collected.append(name)
                            last_file_received_time = time.time()

                        if has_document and filter in ["All", "Document"]:
                            file_id = msg["document"]["file_id"]
                            b, name = bot.download_file(file_id)
                            name = msg["document"].get("file_name", name)
                            name = name if name else f"document_{prefix}"
                            temp_path = os.path.join(out_folder_path, name)
                            with open(temp_path, "wb") as f:
                                f.write(b)
                            files_collected.append(name)
                            last_file_received_time = time.time()

                time.sleep(0.1)

        utils.log(f"📦 Batch collection finished. Captured {len(files_collected)} file(s).")
        file_names_str = ", ".join(files_collected)

        result = (out_folder_path if files_collected else "", file_names_str, len(files_collected), trigger)

        idx = current_loop_index[0] if isinstance(current_loop_index, list) else current_loop_index
        if idx == 0:
            TELEGRAM_INTERNAL_CACHE[unique_id] = result
        return result
class SendMessageButtons(SendGeneric):
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bot": inputs.bot,
                "chat_id": inputs.chat_id,
                "text": inputs.text,
                "buttons": inputs.buttons,
                "columns": inputs.menu_columns,
            },
            "optional": {
                "trigger": inputs.trigger,
                "active": ("BOOLEAN", {"default": True, "forceInput": False}),
                "current_loop_index": ("INT", {"default": 0, "forceInput": True}),
                "loop_mode": inputs.loop_mode,
            }
        }

    FUNCTION = "send_menu"

    def send_menu(self, bot: TelegramBot, text, buttons, columns, chat_id, trigger=None, active=True, current_loop_index=0, loop_mode="Ciclo 0 (Cada archivo)", **kwargs):
        if utils.should_silence(active, current_loop_index, loop_mode):
            utils.log(f"🔇 [SendMessageButtons] Silenciado por control de bucle ({loop_mode}).")

            return ({}, 0, trigger)

        # 1. Extraemos todos los botones en una lista plana
        flat_buttons = []
        for btn in buttons.split(","):
            if ":" in btn:
                # Usamos split(":", 1) por si los datos contienen más de dos puntos
                label, data = btn.split(":", 1)
                flat_buttons.append({"text": label.strip(), "callback_data": data.strip()})

        # 2. Agrupamos la lista plana en filas según el número de columnas (Chunking)
        keyboard = [flat_buttons[i:i + columns] for i in range(0, len(flat_buttons), columns)]

        params = {
            "chat_id": chat_id,
            "text": text,
            "reply_markup": {"inline_keyboard": keyboard}
        }

        message = bot("sendMessage", params=params)
        return message, message["message_id"], trigger

class WaitForTelegramImage:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bot": inputs.bot,
                "chat_id": inputs.chat_id,
                "mode": (["long_polling", "n8n_webhook"], {"default": "long_polling", "tooltip": "Usa long_polling si este bot es exclusivo de ComfyUI. Usa n8n_webhook si compartes el bot."}),
                "timeout": ("INT", {"default": 300, "min": 10, "max": 3600, "step": 1, "tooltip": "Tiempo máximo de espera en segundos"}),
            },
            "optional": {
                "trigger": inputs.trigger,
                "active": ("BOOLEAN", {"default": True, "forceInput": False}),
                "current_loop_index": ("INT", {"default": 0, "forceInput": True}),
                "loop_mode": inputs.loop_mode,
            },
            "hidden": {
                "unique_id": "UNIQUE_ID"
            }
        }

    RETURN_TYPES = ("IMAGE", "MASK", "*")
    RETURN_NAMES = ("IMAGE", "MASK", "trigger")
    FUNCTION = "wait_for_image"
    CATEGORY = _CAT_RECEIVE

    def wait_for_image(self, bot: TelegramBot, chat_id, mode, timeout, trigger=None, active=True, current_loop_index=0, loop_mode="Ciclo 0 (Cada archivo)", unique_id="0"):
        if not active:
            utils.log(f"🔇 [WaitForTelegramImage] Silenciado (active=False). Omitiendo espera y devolviendo tensores vacíos.")
            return (torch.zeros((1, 64, 64, 3)), torch.ones((1, 64, 64)), trigger)

        global TELEGRAM_INTERNAL_CACHE
        if utils.should_use_cache(current_loop_index, loop_mode) and unique_id in TELEGRAM_INTERNAL_CACHE:
            utils.log(f"♻️ [Telegram Cache] Bypass nativo activado ({loop_mode}).")
            return TELEGRAM_INTERNAL_CACHE[unique_id]

        start_time = time.time()

        if mode == "n8n_webhook":
            utils.log(f"⏳ [Modo n8n] Esperando imagen en el endpoint /n8n_telegram_webhook... (Timeout: {timeout}s)")
            N8N_WEBHOOK_MAILBOX.clear()

            while True:
                if len(N8N_WEBHOOK_MAILBOX) > 0:
                    for i, data in enumerate(N8N_WEBHOOK_MAILBOX):
                        photo_file_id = data.get("photo_file_id", "")
                        sender_chat_id = data.get("chat_id", 0)

                        if sender_chat_id == chat_id and photo_file_id:
                            N8N_WEBHOOK_MAILBOX.pop(i)
                            utils.log(f"✅ [n8n] Imagen recibida: {photo_file_id}")
                            b, _ = bot.download_file(photo_file_id)
                            image = utils.bytes_to_image(b)
                            mask = torch.ones((1, image.shape[1], image.shape[2]))
                            result = (image, mask, trigger)
                            idx = current_loop_index[0] if isinstance(current_loop_index, list) else current_loop_index
                            if idx == 0:
                                TELEGRAM_INTERNAL_CACHE[unique_id] = result
                            return result

                if time.time() - start_time > timeout:
                    utils.log("❌ Timeout: No se recibió ninguna imagen de Telegram.")
                    raise Exception("Timeout: No se recibió ninguna imagen de Telegram")
                time.sleep(0.1)

        else: # Modo long_polling
            utils.log(f"⏳ [Modo Polling] Esperando imagen directa de Telegram... (Timeout: {timeout}s)")
            latest = bot("getUpdates", params={"limit": 1, "offset": -1})
            next_offset = (latest[0]["update_id"] + 1) if latest else None

            while True:
                params = {"timeout": 30, "allowed_updates": ["message"]}
                if next_offset: params["offset"] = next_offset

                updates = bot("getUpdates", params=params)

                if updates:
                    for update in updates:
                        next_offset = update["update_id"] + 1
                        msg = update.get("message", {})

                        if not msg: continue

                        sender_chat_id = msg.get("chat", {}).get("id", 0)
                        if sender_chat_id == chat_id and "photo" in msg:
                            file_id = msg["photo"][-1]["file_id"]
                            utils.log(f"📸 [Polling] Imagen detectada: {file_id}")
                            b, _ = bot.download_file(file_id)
                            image = utils.bytes_to_image(b)
                            mask = torch.ones((1, image.shape[1], image.shape[2]))
                            result = (image, mask, trigger)
                            idx = current_loop_index[0] if isinstance(current_loop_index, list) else current_loop_index
                            if idx == 0:
                                TELEGRAM_INTERNAL_CACHE[unique_id] = result
                            return result

                if time.time() - start_time > timeout:
                    utils.log("❌ Timeout: No se recibió ninguna imagen de Telegram.")
                    raise Exception("Timeout: No se recibió ninguna imagen de Telegram")
                time.sleep(0.1)

class WaitForCallbackQuery:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "bot": inputs.bot,
                "mode": (["long_polling", "n8n_webhook"], {"default": "long_polling", "tooltip": "Usa long_polling si este bot es exclusivo de ComfyUI. Usa n8n_webhook si compartes el bot."}),
                "timeout": ("INT", {"default": 600, "min": 10, "max": 3600, "step": 1, "tooltip": "Tiempo máximo de espera en segundos"}),
            },
            "optional": {
                "trigger": inputs.trigger, # Entrada de activación obligatoria para frenar el flujo
                "active": ("BOOLEAN", {"default": True, "forceInput": False}),
                "current_loop_index": ("INT", {"default": 0, "forceInput": True}),
                "loop_mode": inputs.loop_mode,
            },
            "hidden": {
                "unique_id": "UNIQUE_ID"
            }
        }

    RETURN_TYPES = ("STRING", "INT", "DICT", "*")
    RETURN_NAMES = ("button_data", "chat_id", "raw_update", "trigger")
    FUNCTION = "wait_for_click"
    CATEGORY = _CAT_RECEIVE

    def wait_for_click(self, bot: TelegramBot, mode, timeout, trigger=None, active=True, current_loop_index=0, loop_mode="Ciclo 0 (Cada archivo)", unique_id="0"):
        if not active:
            utils.log(f"🔇 [WaitForCallbackQuery] Silenciado (active=False). Omitiendo espera y devolviendo dict vacío.")
            return ("", 0, {}, trigger)

        global TELEGRAM_INTERNAL_CACHE
        if utils.should_use_cache(current_loop_index, loop_mode) and unique_id in TELEGRAM_INTERNAL_CACHE:
            utils.log(f"♻️ [Telegram Cache] Bypass nativo activado ({loop_mode}).")
            return TELEGRAM_INTERNAL_CACHE[unique_id]

        start_time = time.time()

        if mode == "n8n_webhook":
            utils.log(f"⏳ [Modo n8n] Esperando señal en el endpoint /n8n_telegram_webhook... (Timeout: {timeout}s)")
            N8N_WEBHOOK_MAILBOX.clear()

            while True:
                if len(N8N_WEBHOOK_MAILBOX) > 0:
                    data = N8N_WEBHOOK_MAILBOX.pop(0)
                    button_data = data.get("button_data", "")
                    chat_id = data.get("chat_id", 0)
                    utils.log(f"✅ [n8n] Clic recibido: {button_data}")
                    result = (button_data, chat_id, data, trigger)
                    idx = current_loop_index[0] if isinstance(current_loop_index, list) else current_loop_index
                    if idx == 0:
                        TELEGRAM_INTERNAL_CACHE[unique_id] = result
                    return result

                if time.time() - start_time > timeout:
                    utils.log("❌ Timeout: n8n no respondió.")
                    return ("TIMEOUT", 0, {}, trigger)
                time.sleep(0.1)

        else: # Modo long_polling original
            utils.log(f"⏳ [Modo Polling] Esperando clic directo de Telegram... (Timeout: {timeout}s)")
            latest = bot("getUpdates", params={"limit": 1, "offset": -1})
            next_offset = (latest[0]["update_id"] + 1) if latest else None

            while True:
                params = {"timeout": 30, "allowed_updates": ["callback_query"]}
                if next_offset: params["offset"] = next_offset

                updates = bot("getUpdates", params=params)

                if updates:
                    for update in updates:
                        next_offset = update["update_id"] + 1
                        if "callback_query" in update:
                            query = update["callback_query"]
                            data = query.get("data", "")
                            chat_id = query.get("message", {}).get("chat", {}).get("id", 0)
                            bot("answerCallbackQuery", params={"callback_query_id": query["id"]})
                            utils.log(f"🔘 [Polling] Clic detectado: {data}")
                            result = (data, chat_id, query, trigger)
                            idx = current_loop_index[0] if isinstance(current_loop_index, list) else current_loop_index
                            if idx == 0:
                                TELEGRAM_INTERNAL_CACHE[unique_id] = result
                            return result

                if time.time() - start_time > timeout:
                    utils.log("❌ Timeout: No hubo clics en Telegram.")
                    return ("TIMEOUT", 0, {}, trigger)
                time.sleep(0.1)
