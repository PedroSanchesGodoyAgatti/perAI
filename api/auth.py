"""Login da profissional e link de uso único do paciente.

- Senha: guardada só como hash scrypt (biblioteca padrão do Python), com sal aleatório por conta.
- Login: token aleatório num cookie httpOnly (o JavaScript da página não o lê); no banco fica só o hash do token.
- Link do paciente: token aleatório na URL; no banco fica só o hash. Vale por LINK_HORAS e só no primeiro aparelho
  que o abrir (cookie do aparelho). Depois da conclusão ou de um alerta de risco, o link deixa de valer.
- Tentativas de login: no máximo 5 erros a cada 5 minutos por e-mail."""
import re
import hashlib
import hmac
import secrets
import time
from datetime import datetime, timedelta

from fastapi import Cookie, Depends, HTTPException, Response
from sqlmodel import Session, select

from . import banco
from . import config as C
from .banco import Login, Profissional, Sessao

COOKIE_LOGIN = "bp_login"
COOKIE_APARELHO = "bp_aparelho"
_N, _R, _P = 2 ** 14, 8, 1
_erros: dict[str, list[float]] = {}


def hash_senha(senha: str) -> str:
    sal = secrets.token_bytes(16)
    h = hashlib.scrypt(senha.encode(), salt=sal, n=_N, r=_R, p=_P, dklen=32)
    return f"scrypt${_N}${_R}${_P}${sal.hex()}${h.hex()}"


def conferir_senha(senha: str, guardado: str) -> bool:
    try:
        _, n, r, p, sal, h = guardado.split("$")
        calc = hashlib.scrypt(senha.encode(), salt=bytes.fromhex(sal), n=int(n), r=int(r), p=int(p), dklen=32)
        return hmac.compare_digest(calc.hex(), h)
    except Exception:
        return False


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _agora() -> datetime:
    return datetime.now()


def bloqueado(email: str) -> bool:
    lista = [t for t in _erros.get(email, []) if time.time() - t < 300]
    _erros[email] = lista
    return len(lista) >= 5


def registrar_erro(email: str):
    _erros.setdefault(email, []).append(time.time())


def iniciar_login(s: Session, prof: Profissional, resposta: Response):
    token = secrets.token_urlsafe(32)
    s.add(Login(profissional_id=prof.id, token_hash=hash_token(token),
                expira_em=(_agora() + timedelta(hours=C.LOGIN_HORAS)).isoformat(timespec="seconds")))
    s.commit()
    resposta.set_cookie(COOKIE_LOGIN, token, httponly=True, samesite="lax", secure=C.COOKIE_SEGURO,
                        max_age=int(C.LOGIN_HORAS * 3600), path="/")


def encerrar_login(s: Session, token: str | None, resposta: Response):
    if token:
        for x in s.exec(select(Login).where(Login.token_hash == hash_token(token))):
            s.delete(x)
        s.commit()
    resposta.delete_cookie(COOKIE_LOGIN, path="/")


def profissional_do_token(s: Session, token: str | None) -> Profissional | None:
    if not token:
        return None
    lg = s.exec(select(Login).where(Login.token_hash == hash_token(token))).first()
    if not lg or lg.expira_em < _agora().isoformat(timespec="seconds"):
        return None
    return s.get(Profissional, lg.profissional_id)


def sessao_bd():
    with Session(banco.motor) as s:
        yield s


def profissional_atual(bp_login: str | None = Cookie(default=None), s: Session = Depends(sessao_bd)) -> Profissional:
    p = profissional_do_token(s, bp_login)
    if not p:
        raise HTTPException(401, "Entre com seu e-mail e senha.")
    return p


# ---------------------------------------------------------------- link do paciente
def novo_link(se: Sessao) -> str:
    token = secrets.token_urlsafe(24)
    se.link_hash = hash_token(token)
    se.link_expira_em = (_agora() + timedelta(hours=C.LINK_HORAS)).isoformat(timespec="seconds")
    se.dispositivo = None
    return token


def sessao_do_link(s: Session, token: str, aparelho: str | None) -> tuple[Sessao, str | None]:
    """Devolve (sessão, novo_cookie_de_aparelho ou None). Recusa link vencido, encerrado ou aberto em outro aparelho."""
    se = s.exec(select(Sessao).where(Sessao.link_hash == hash_token(token))).first()
    if not se:
        raise HTTPException(404, "Este link não é válido. Peça um novo ao seu profissional.")
    mesmo = bool(aparelho) and se.dispositivo == hash_token(aparelho)
    if se.estado in ("concluida", "risco") and se.dispositivo and not mesmo:
        raise HTTPException(410, "Este link já foi usado.")
    if se.estado not in ("concluida", "risco") and se.link_expira_em and se.link_expira_em < _agora().isoformat(timespec="seconds"):
        raise HTTPException(410, "Este link venceu. Peça um novo ao seu profissional.")
    novo = None
    if not se.dispositivo:
        novo = secrets.token_urlsafe(16)
        se.dispositivo = hash_token(novo)
        s.add(se); s.commit()
    elif not mesmo:
        raise HTTPException(409, "Este link já foi aberto em outro aparelho ou numa janela anônima que foi fechada. "
                                 "Peça um novo link ao seu profissional: o que você já respondeu ficou salvo.")
    return se, novo


# Nome da profissional: nome e sobrenome, só letras (com acento), espaço, hífen, apóstrofo e ponto ("Dra.", "D'Ávila", "Ana-Clara").
_PALAVRA_NOME = re.compile(r"^[^\W\d_]+(?:['’\-][^\W\d_]+)*\.?$")
_TITULOS = {"dr.", "dra.", "dr", "dra", "prof.", "profa.", "prof", "profa", "psic.", "psic"}


def problema_no_nome(nome: str) -> str:
    """Devolve "" se o nome serve; senão, a mensagem para a tela."""
    partes = nome.split()
    if any(ch.isdigit() for ch in nome):
        return "O nome não pode ter números."
    if not all(_PALAVRA_NOME.match(p) for p in partes):
        return "Use só letras no nome (acentos, hífen e apóstrofo podem)."
    nomes = [p for p in partes if p.lower() not in _TITULOS and len(p.rstrip(".")) >= 2]
    if len(nomes) < 2:
        return "Escreva nome e sobrenome, por exemplo Ana Souza."
    return ""


_PARTICULAS = {"da", "de", "do", "das", "dos", "e", "di", "du", "van", "von", "del", "della"}


def formatar_nome(nome: str) -> str:
    """Primeira letra maiúscula em cada parte do nome; partículas (da, de, dos, e...) ficam minúsculas no meio.
    "maria-clara d'ávila dos santos" → "Maria-Clara D'Ávila dos Santos"; "DRA. ANA SOUZA" → "Dra. Ana Souza"."""
    def cap(p: str) -> str:
        return re.sub(r"(^|['’\-])(\w)", lambda m: m.group(1) + m.group(2).upper(), p.lower())
    partes = nome.split()
    return " ".join(p.lower() if 0 < i < len(partes) - 1 and p.lower() in _PARTICULAS else cap(p) for i, p in enumerate(partes))


_CRP = re.compile(r"^(?:crp)?\s*(\d{2})\s*/?\s*(\d{3,6})$", re.I)


def normalizar_crp(crp: str) -> str:
    """"CRP 06 123456", "06123456" e "06/123456" viram "06/123456". Devolve "" se não estiver no formato."""
    m = _CRP.fullmatch((crp or "").strip())
    return f"{m.group(1)}/{m.group(2)}" if m else ""


def crp_em_uso(s, crp: str) -> bool:
    """Compara já normalizado, para "06/123456" e "06123456" contarem como o mesmo CRP."""
    from .banco import Profissional
    from sqlmodel import select
    alvo = normalizar_crp(crp) or crp.strip()
    return any((normalizar_crp(p.crp) or p.crp.strip()) == alvo for p in s.exec(select(Profissional)).all() if p.crp)
