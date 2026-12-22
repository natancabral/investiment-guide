"""Proteção de memória para os modelos locais (Ollama, Whisper e FinBERT).

Antes de carregar um modelo, confere a RAM disponível e deixa sempre uma reserva para o sistema. Sem espaço,
levanta LowMemory: a fila de IAs passa para a próxima (Claude, OpenAI...) e o Whisper troca por um modelo menor,
em vez de a máquina travar trocando memória com o disco. Só um modelo local pesado carrega por vez.
"""

from __future__ import annotations

import contextlib
import logging
import threading
from collections.abc import Iterator

from analyzer.config import app_config, env, setting

log = logging.getLogger(__name__)
MB = 1024 * 1024
DEFAULTS = {"reserve_mb": 1024, "ollama_num_ctx": 4096, "ollama_keep_alive": "5m"}
# o tamanho do arquivo já é um teto: carregado com num_ctx 4096, o gemma3:4b (3,2 GB no disco, com a parte de
# imagens) ocupou 2,2 GB. O contexto maior (ollama_num_ctx) soma memória além disso.
OLLAMA_OVERHEAD = 1.0
# memória aproximada de cada modelo do faster-whisper em int8 na CPU, do maior para o menor
WHISPER_MB = {"large-v3": 3500, "medium": 2000, "small": 900, "base": 450, "tiny": 250}
FINBERT_MB = 900  # BERT base em fp32 + o torch

_heavy = threading.Lock()


class LowMemory(RuntimeError):
    """Pouca memória livre para carregar um modelo local agora."""


def config(key: str):
    """resources.<key> do app.yaml, que a tela de configurações e o ambiente (INVEST_<KEY>) podem trocar."""
    default = (app_config().get("resources") or {}).get(key, DEFAULTS[key])
    return setting(f"resources_{key}", env(f"INVEST_{key.upper()}") or default)


def reserve_mb() -> float:
    return float(config("reserve_mb"))


def available_mb() -> float | None:
    """RAM que pode ser usada sem trocar com o disco; None se não der para medir (aí não bloqueia nada)."""
    try:
        import psutil

        return psutil.virtual_memory().available / MB
    except Exception:
        pass
    try:  # Linux sem psutil
        with open("/proc/meminfo") as f:
            info = dict(line.split(":", 1) for line in f)
        return int(info["MemAvailable"].split()[0]) / 1024
    except Exception:
        return None


def room_for(need_mb: float) -> bool:
    free = available_mb()
    return free is None or free - need_mb >= reserve_mb()


def require(need_mb: float, what: str) -> None:
    free = available_mb()
    if free is not None and free - need_mb < reserve_mb():
        raise LowMemory(f"memória insuficiente para {what}: precisa de ~{need_mb:.0f} MB, há {free:.0f} MB livres "
                        f"e {reserve_mb():.0f} MB ficam reservados para o sistema")


@contextlib.contextmanager
def heavy(what: str, need_mb: float = 0) -> Iterator[None]:
    """Um modelo local pesado por vez; confere a memória depois de esperar a vez (o anterior já liberou)."""
    with _heavy:
        if need_mb:
            require(need_mb, what)
        yield


def pick_whisper(preferred: str) -> str:
    """O maior modelo do Whisper, até o configurado, que cabe na memória livre agora."""
    names = list(WHISPER_MB)
    start = names.index(preferred) if preferred in names else names.index("small")
    for name in names[start:]:
        if room_for(WHISPER_MB[name]):
            if name != preferred:
                log.warning("pouca memória: Whisper %s no lugar de %s", name, preferred)
            return name
    require(WHISPER_MB["tiny"], "a transcrição local (Whisper)")
    return "tiny"
