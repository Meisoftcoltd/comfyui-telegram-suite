from pathlib import Path

# Este script es para generar automáticamente el archivo converters.py.
# Agrega más tipos aquí si es necesario.
TYPES = [
    "INT",
    "FLOAT",
    "BOOLEAN",
    "STRING",
    "DICT",
    "MODEL",
    "CLIP",
    "VAE",
    "IMAGE",
    "AUDIO",
    "LATENT",
]

def main():
    script = """
class AnyToX:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "any": ("*",),
            },
        }

    FUNCTION = "convert"
    CATEGORY = "Telegram Suite 🔽/convertidores"

    def convert(self, any):
        return (any,)
"""

    type_mapping = []
    name_mapping = []

    for t in TYPES:
        type_mapping.append(f"\"AnyTo{t}\": AnyTo{t},")
        type_mapping.append(f"\"{t}ToAny\": {t}ToAny,")
        name_mapping.append(f"\"AnyTo{t}\": \"Any To {t}\",")
        name_mapping.append(f"\"{t}ToAny\": \"{t} To Any\",")

        if t == "INT":
            script += f"""
class AnyTo{t}(AnyToX):
    RETURN_TYPES = ("{t}",)
    RETURN_NAMES = ("{t}",)

    def convert(self, any):
        if any is None:
            return (0,)
        # Limpia espacios y comillas (" o ')
        clean_val = str(any).strip(' "\\'')
        if not clean_val:
            return (0,)
        try:
            # Pasamos por float primero por si el string es "1080.0"
            return (int(float(clean_val)),)
        except ValueError:
            return (0,)
"""
        elif t == "FLOAT":
            script += f"""
class AnyTo{t}(AnyToX):
    RETURN_TYPES = ("{t}",)
    RETURN_NAMES = ("{t}",)

    def convert(self, any):
        if any is None:
            return (0.0,)
        clean_val = str(any).strip(' "\\'')
        if not clean_val:
            return (0.0,)
        try:
            return (float(clean_val),)
        except ValueError:
            return (0.0,)
"""
        elif t == "BOOLEAN":
            script += f"""
class AnyTo{t}(AnyToX):
    RETURN_TYPES = ("{t}",)
    RETURN_NAMES = ("{t}",)

    def convert(self, any):
        if any is None:
            return (False,)
        clean_val = str(any).strip(' "\\'').lower()
        if not clean_val:
            return (False,)
        return (clean_val in ['true', '1', 't', 'y', 'yes', 'on'],)
"""
        elif t == "STRING":
            script += f"""
class AnyTo{t}(AnyToX):
    RETURN_TYPES = ("{t}",)
    RETURN_NAMES = ("{t}",)

    def convert(self, any):
        # Si ya es string, le quitamos las comillas residuales de JSON
        if isinstance(any, str):
            return (any.strip(' "\\''),)
        return (str(any),)
"""
        else:
            script += f"""
class AnyTo{t}(AnyToX):
    RETURN_TYPES = ("{t}",)
    RETURN_NAMES = ("{t}",)
"""

        script += f"""
class {t}ToAny:
    @classmethod
    def INPUT_TYPES(cls):
        return {{
            "required": {{
                f"{t}": (f"{t}", {{"forceInput": True}}),
            }},
        }}
    FUNCTION = "convert"
    CATEGORY = "Telegram Suite 🔽/convertidores"

    RETURN_TYPES = ("*",)
    RETURN_NAMES = ("any",)

    def convert(self, {t}):
        return ({t},)
"""
    script += """
class InvertBOOLEAN:
    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "BOOLEAN": ("BOOLEAN", {"forceInput": True}),
            },
        }
    FUNCTION = "invert"
    CATEGORY = "Telegram Suite 🔽/convertidores"

    RETURN_TYPES = ("BOOLEAN",)
    RETURN_NAMES = ("BOOLEAN",)

    def invert(self, BOOLEAN):
        return (not BOOLEAN,)
"""

    type_mapping.append("\"InvertBOOLEAN\": InvertBOOLEAN,")
    name_mapping.append("\"InvertBOOLEAN\": \"Invert BOOLEAN\",")

    script += "\ntype_mapping = {\n    " + "\n    ".join([l for l in type_mapping]) + "\n}"
    script += "\nname_mapping = {\n    " + "\n    ".join([l for l in name_mapping]) + "\n}"

    with (Path(__file__).parent.parent / "nodes" / "converters.py").open("w", encoding="utf-8") as f:
        f.write(script)

if __name__ == "__main__":
    main()
