"""Voz para texto, no próprio computador (Vosk). Nada de áudio vai para serviços de terceiros.

O navegador envia o áudio do microfone em pedaços (PCM 16 bits, 16 kHz, mono) por WebSocket; o servidor devolve o texto
parcial enquanto a pessoa fala e o texto final de cada frase. O texto cai numa caixa EDITÁVEL: nada é enviado sem a pessoa
tocar em "Enviar". Sem o Vosk instalado ou sem o modelo em VOSK_MODELO, o botão de microfone não aparece.

Instalação: pip install vosk  e baixe um modelo em português (ex.: vosk-model-small-pt-0.3) de alphacephei.com/vosk/models,
depois aponte VOSK_MODELO para a pasta."""
import json
import os
from functools import lru_cache

from . import config as C

TAXA = 16000


def disponivel() -> bool:
    if not C.VOSK_MODELO or not os.path.isdir(C.VOSK_MODELO):
        return False
    try:
        import vosk  # noqa: F401
        return True
    except ImportError:
        return False


@lru_cache
def _modelo():
    import vosk
    vosk.SetLogLevel(-1)
    return vosk.Model(C.VOSK_MODELO)


class Reconhecedor:
    def __init__(self, fabrica=None):
        if fabrica:
            self._r = fabrica()
        else:
            import vosk
            self._r = vosk.KaldiRecognizer(_modelo(), TAXA)

    def receber(self, audio: bytes) -> dict:
        """Devolve {"final": "..."} quando fecha uma frase, ou {"parcial": "..."} enquanto a pessoa fala."""
        if self._r.AcceptWaveform(audio):
            return {"final": json.loads(self._r.Result()).get("text", "")}
        return {"parcial": json.loads(self._r.PartialResult()).get("partial", "")}

    def terminar(self) -> dict:
        return {"final": json.loads(self._r.FinalResult()).get("text", "")}
