
from .utils import UINT64_MAX


bot = ("TELEGRAM_BOT", {
    "forceInput": True,
    "tooltip": "Instancia del bot de Telegram"
})

method_name = ("STRING", {
    "default": "getMe",
    "tooltip": "El mensaje de la API del bot de telegram a llamar. (insensible a mayúsculas)"
})

params = ("DICT", {
    "default": {},
    "tooltip": "Los parámetros del método."
})

chat_id = ("INT", {
    "forceInput": True,
    "tooltip": "Identificador único para el chat objetivo"
})

message_id = ("INT", {
    "forceInput": True,
    "tooltip": "Identificador único del mensaje a editar"
})

trigger = ("*", {
    "forceInput": True,
    "tooltip": "Disparador opcional para forzar el orden de ejecución"
})

text = ("STRING", {
    "multiline": True, 
    "default": "",
    "tooltip": "Texto del mensaje a enviar, 1-4096 caracteres después del análisis de entidades"
})

caption = ("STRING", {
    "multiline": True, 
    "default": "",
    "tooltip": "Leyenda de los medios, 0-1024 caracteres después del análisis de entidades"
})

parse_mode = (["None", "HTML", "Markdown", "MarkdownV2"], {
    "tooltip": "Modo para el análisis de entidades en la leyenda de la foto. "
    "See https://core.telegram.org/bots/api#formatting-options for more details."
})

show_caption_above_media = ("BOOLEAN", {
    "default": False,
    "tooltip": "Pasar True, si la leyenda debe mostrarse encima del medio del mensaje"
})

disable_notification = ("BOOLEAN", {
    "default": True,
    "tooltip": "Envía el mensaje silenciosamente. Los usuarios recibirán una notificación sin sonido."
})

has_spoiler = ("BOOLEAN", {
    "default": False,
    "tooltip": "Pasar True si el medio necesita estar cubierto con una animación de spoiler"
})

protect_content = ("BOOLEAN", {
    "default": False,
    "tooltip": "Protege el contenido del mensaje enviado de ser reenviado y guardado"
})

message_thread_id = ("INT", {
    "default": -1, 
    "min": -1, 
    "max": UINT64_MAX, 
    "tooltip": "Identificador único para el hilo de mensaje objetivo del tema del foro (-1 = Ninguno)"
})

group = ("BOOLEAN", {
    "default": True,
    "tooltip": "Pasar True para enviar múltiples medios como grupo de medios"
})

send_as_file = ("BOOLEAN", {
    "default": False,
    "tooltip": "Pasar True para enviar el medio como archivo sin compresión"
})

image_formats = (["PNG", "WEBP", "JPG"], {
    "tooltip": "formato de imagen"
})

send_video_as = (["Animation", "Video", "File"], {
    "tooltip": "Cómo enviar el video"
})

send_audio_as = (["Voice", "Audio", "File"], {
    "tooltip": "Cómo enviar el audio"
})


image = ["IMAGE", {
    "forceInput": True,
    "tooltip": "la(s) imagen(es) a enviar"
}]

video = ("VHS_FILENAMES", {
    "forceInput": True,
    "tooltip": "el video a enviar (VHS)"
})

audio = ("AUDIO", {
    "forceInput": True,
    "tooltip": "el audio a enviar"
})

chat_action = ([
    "typing",
    "upload_photo",
    "record_video",
    "upload_video",
    "record_voice",
    "upload_voice",
    "upload_document",
    "choose_sticker",
    "find_location",
    "record_video_note",
    "upload_video_note",
], {
    "tooltip": "Tipo de acción a transmitir. "
    "Elige uno, dependiendo de lo que el usuario vaya a recibir. "
})

def file_name(default: str):
    return ("STRING", {
        "default": default,
        "tooltip": "el nombre de archivo para este medio"
    })
# Para los menús de botones
buttons = ("STRING", {
    "default": "Opción 1, Opción 2, Opción 3",
    "multiline": True,
    "placeholder": "Nombre Botón 1:data1, Nombre Botón 2:data2",
    "tooltip": "Formato: 'Texto:Comando' separados por comas. Ejemplo: 'Generar:gen, Cancelar:stop'"
})

# Para controlar qué buscamos al recibir
update_type = (["All", "Text", "Photo", "Video", "Audio", "Document"], {
    "default": "All",
    "tooltip": "Filtrar el tipo de mensaje que queremos capturar."
})

menu_columns = ("INT", {
    "default": 1,
    "min": 1,
    "max": 8,
    "step": 1,
    "tooltip": "Número de columnas para el diseño del teclado en línea."
})

text_buffer_time = ("FLOAT", {
    "default": 2.0,
    "min": 0.0,
    "max": 10.0,
    "step": 0.1,
    "tooltip": "Tiempo en segundos para agrupar múltiples mensajes de texto fragmentados."
})

loop_mode = (["Ciclo 0 (Cada archivo)", "Solo Inicio de Lote", "Siempre"], {
    "default": "Ciclo 0 (Cada archivo)",
    "tooltip": "Controla cuándo se ejecuta este nodo dentro de un bucle secuencial o lote."
})
