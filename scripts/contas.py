"""Contas das profissionais, pelo terminal de quem instalou (não há cadastro aberto na tela de login, de propósito:
qualquer pessoa com o endereço poderia criar uma conta e ver atendimentos).

    .venv/bin/python scripts/contas.py listar
    .venv/bin/python scripts/contas.py criar
    .venv/bin/python scripts/contas.py nova-senha email@exemplo.com

A senha é digitada sem aparecer na tela e guardada só como hash (scrypt). Nunca vai para o histórico do terminal.
"""
import getpass
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlmodel import Session, select  # noqa: E402

from api import auth, banco  # noqa: E402
from api.banco import Login, Profissional  # noqa: E402

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _senha() -> str:
    while True:
        s1 = getpass.getpass("Senha (pelo menos 10 caracteres): ")
        if len(s1) < 10:
            print("Curta demais.")
            continue
        if getpass.getpass("Repita a senha: ") != s1:
            print("As senhas não conferem.")
            continue
        return s1


def listar(s: Session):
    contas = list(s.exec(select(Profissional).order_by(Profissional.id)))
    if not contas:
        print("Nenhuma conta ainda: a tela de login vai pedir para criar a primeira.")
    for p in contas:
        print(f"- {p.nome} · {p.email}" + (f" · CRP {p.crp}" if p.crp else ""))


def criar(s: Session):
    nome = input("Nome: ").strip()
    email = input("E-mail: ").strip().lower()
    crp = input("CRP (região/número, ex.: 06/123456): ").strip()
    if (msg := auth.problema_no_nome(nome)):
        sys.exit(msg)
    nome = auth.formatar_nome(" ".join(nome.split()))
    if not (crp := auth.normalizar_crp(crp)):
        sys.exit("CRP inválido. Use o formato região/número, por exemplo 06/123456.")
    if auth.crp_em_uso(s, crp):
        sys.exit("Já existe uma conta com este CRP.")
    if not EMAIL.match(email):
        sys.exit("E-mail inválido. Escreva o e-mail completo, por exemplo nome@clinica.com.br.")
    if s.exec(select(Profissional).where(Profissional.email == email)).first():
        sys.exit("Já existe uma conta com esse e-mail. Para trocar a senha: nova-senha " + email)
    s.add(Profissional(nome=nome, email=email, crp=crp, senha_hash=auth.hash_senha(_senha())))
    s.commit()
    print("Conta criada. Cada profissional só vê os próprios atendimentos.")


def nova_senha(s: Session, email: str):
    p = s.exec(select(Profissional).where(Profissional.email == email.strip().lower())).first()
    if not p:
        sys.exit("Não há conta com esse e-mail. Veja as contas com: listar")
    p.senha_hash = auth.hash_senha(_senha())
    for login in s.exec(select(Login).where(Login.profissional_id == p.id)):
        s.delete(login)                                    # encerra as sessões abertas com a senha antiga
    s.add(p); s.commit()
    print("Senha trocada. As sessões abertas foram encerradas.")


if __name__ == "__main__":
    banco.criar_tabelas()
    comando = sys.argv[1] if len(sys.argv) > 1 else "listar"
    with Session(banco.motor) as s:
        if comando == "listar":
            listar(s)
        elif comando == "criar":
            criar(s)
        elif comando == "nova-senha" and len(sys.argv) > 2:
            nova_senha(s, sys.argv[2])
        else:
            sys.exit(__doc__)
