from colorama import Fore

from .nodes import telegram
from .nodes import utils
from .nodes import converters
from .nodes import tools

NODE_CLASS_MAPPINGS = {
    f"TelegramSuite_{k}": v for k, v in {
        "TelegramBot": telegram.TelegramBot,
        "APIMethod": telegram.APIMethod,
        "SendMessage": telegram.SendMessage,
        "SendTextAsFile": telegram.SendTextAsFile,
        "SendImage": telegram.SendImage,
        "SendVideo": telegram.SendVideo,
        "SendAudio": telegram.SendAudio,
        "SendDocument": telegram.SendDocument,
        "SendChatAction": telegram.SendChatAction,

        "EditMessageText": telegram.EditMessageText,
        "EditMessageCaption": telegram.EditMessageCaption,
        "EditMessageImage": telegram.EditMessageImage,
        "EditMessageVideo": telegram.EditMessageVideo,
        "EditMessageAudio": telegram.EditMessageAudio,

        "ParseJSON": utils.ParseJSON,
        "WaitForMessage": telegram.WaitForMessage,
        "WaitForMultipleFiles": telegram.WaitForMultipleFiles,
        "SendMessageButtons": telegram.SendMessageButtons,
        "WaitForCallbackQuery": telegram.WaitForCallbackQuery,
        "WaitForTelegramImage": telegram.WaitForTelegramImage,
        "BatchTextFileReader": tools.BatchTextFileReader,

        **converters.type_mapping
    }.items()
}

NODE_DISPLAY_NAME_MAPPINGS = {
    f"TelegramSuite_{k}": f"{v} 🔽" for k, v in {
        "TelegramBot": "Bot de Telegram",
        "APIMethod": "Método API",
        "SendMessage": "Enviar Mensaje",
        "SendTextAsFile": "Telegram Enviar Texto Como Archivo",
        "SendImage": "Enviar Imagen(es)",
        "SendVideo": "Enviar Video",
        "SendAudio": "Enviar Audio",
        "SendDocument": "Enviar Archivo (Documento)",
        "SendChatAction": "Enviar Acción de Chat",

        "EditMessageText": "Editar Texto del Mensaje",
        "EditMessageCaption": "Editar Leyenda del Mensaje",
        "EditMessageImage": "Editar Imagen del Mensaje",
        "EditMessageVideo": "Editar Video del Mensaje",
        "EditMessageAudio": "Editar Audio del Mensaje",

        "ParseJSON": "Analizar JSON",
        "WaitForMessage": "Esperar Mensaje",
        "WaitForMultipleFiles": "Esperar Múltiples Archivos",
        "SendMessageButtons": "Enviar Menú (Botones)",
        "WaitForCallbackQuery": "Esperar Clic de Botón",
        "WaitForTelegramImage": "Esperar Imagen de Telegram",
        "BatchTextFileReader": "Batch Text File Reader 🔽",

        **converters.name_mapping
    }.items()
}

CUSTOM_NODE_INPUT_TYPES = {
    "TELEGRAM_BOT": telegram.TelegramBot,
    "MESSAGES": list[dict],
    "MESSAGE_IDS": list[int],
}

__all__ = (
    "NODE_CLASS_MAPPINGS",
    "NODE_DISPLAY_NAME_MAPPINGS",
    "CUSTOM_NODE_INPUT_TYPES",
)

print(f"\n{Fore.LIGHTCYAN_EX}[Telegram Suite 🔽] {len(NODE_CLASS_MAPPINGS)} nodes loaded!{Fore.RESET}\n")
