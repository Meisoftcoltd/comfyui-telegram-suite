from colorama import Fore

from .nodes import telegram
from .nodes import utils
from .nodes import converters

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

        **converters.type_mapping
    }.items()
}

NODE_DISPLAY_NAME_MAPPINGS = {
    f"TelegramSuite_{k}": f"{v} 🔽" for k, v in {
        "TelegramBot": "Telegram Bot",
        "APIMethod": "API Method",
        "SendMessage": "Send Message",
        "SendTextAsFile": "Telegram Send Text As File",
        "SendImage": "Send Image(s)",
        "SendVideo": "Send Video",
        "SendAudio": "Send Audio",
        "SendDocument": "Send File (Document)",
        "SendChatAction": "Send Chat Action",

        "EditMessageText": "Edit Message Text",
        "EditMessageCaption": "Edit Message Caption",
        "EditMessageImage": "Edit Message Image",
        "EditMessageVideo": "Edit Message Video",
        "EditMessageAudio": "Edit Message Audio",

        "ParseJSON": "Parse JSON",
        "WaitForMessage": "Wait For Message",
        "WaitForMultipleFiles": "Wait For Multiple Files",
        "SendMessageButtons": "Send Menu (Buttons)",
        "WaitForCallbackQuery": "Wait For Button Click",
        "WaitForTelegramImage": "Wait For Telegram Image",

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
