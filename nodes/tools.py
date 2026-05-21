class BatchTextFileReader:
    @classmethod
    def INPUT_TYPES(s):
        return {
            "required": {
                "folder_path": ("STRING", {"forceInput": True, "tooltip": "Ruta a la carpeta con los archivos de texto"}),
            }
        }

    RETURN_TYPES = ("STRING", "INT")
    RETURN_NAMES = ("text_list", "file_count")
    FUNCTION = "read_files"
    CATEGORY = "🔁 Sequential Batcher/Tools"

    def read_files(self, folder_path):
        import os
        log_output = []
        def _log(msg):
            print(msg); log_output.append(str(msg))

        if not folder_path or not os.path.exists(folder_path):
            _log(f"⚠️ [BatchTextFileReader] Carpeta no válida: {folder_path}")
            return ([""], 0)

        # Filtrar solo txt y ordenar alfabéticamente
        files = sorted([f for f in os.listdir(folder_path) if f.lower().endswith('.txt')])

        texts = []
        for f in files:
            file_path = os.path.join(folder_path, f)
            try:
                with open(file_path, 'r', encoding='utf-8') as file:
                    texts.append(file.read().strip())
                _log(f"   -> 📄 Leído: {f}")
            except Exception as e:
                _log(f"   -> ❌ Error leyendo {f}: {e}")

        if not texts:
            _log("⚠️ [BatchTextFileReader] No se encontraron archivos .txt en la carpeta.")
            texts = [""]

        _log(f"✅ [BatchTextFileReader] {len(texts)} archivos cargados con éxito.")

        # Devolvemos la lista de Python nativa. El nodo receptor con INPUT_IS_LIST = True la manejará.
        return (texts, len(texts))
