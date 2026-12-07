#!/usr/bin/env python3
"""Gera dados.enc (dados do app trancados com senha) para o site do GitHub.

Uso: python3 -I exportar_github.py --db PASTA_DO_BANCO --senha-arquivo ARQ --out dados.enc
PASTA_DO_BANCO: cópia do banco do app (funcionarios/, lancamentos/, config/), como o ArtifactData salva com out_dir.
CPF e PIS não são exportados. Cifra: PBKDF2-SHA256 (310000) + AES-256-GCM, igual ao que o site usa para abrir.
"""
import argparse, base64, glob, json, os, datetime as dt
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
from cryptography.hazmat.primitives import hashes

ITER = 310000

def load(d):
    out = {}
    for p in glob.glob(os.path.join(d, '*.json')):
        with open(p, encoding='utf-8') as fh: x = json.load(fh)
        out[os.path.basename(p)[:-5]] = {k: v for k, v in x.items() if not k.startswith('__')}
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--db', required=True); ap.add_argument('--senha-arquivo', required=True); ap.add_argument('--out', required=True)
    a = ap.parse_args()
    funcs = load(os.path.join(a.db, 'funcionarios')); lans = load(os.path.join(a.db, 'lancamentos'))
    meta = load(os.path.join(a.db, 'config')).get('meta')
    for f in funcs.values(): f.pop('cpf', None); f.pop('pis', None)
    if meta: meta = {k: v for k, v in meta.items() if k != 'arquivos'}
    agora = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')
    dados = json.dumps({'funcs': funcs, 'lans': lans, 'meta': meta, 'versao': 'github-1', 'salvoEm': agora}, ensure_ascii=False).encode()
    senha = open(a.senha_arquivo, encoding='utf-8').read().strip().encode()
    salt = os.urandom(16); iv = os.urandom(12)
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITER).derive(senha)
    ct = AESGCM(key).encrypt(iv, dados, None)
    b = lambda x: base64.b64encode(x).decode()
    with open(a.out, 'w', encoding='utf-8') as fh:
        json.dump({'v': 1, 'iter': ITER, 'salt': b(salt), 'iv': b(iv), 'ct': b(ct), 'salvoEm': agora,
                   'apuradoAte': (meta or {}).get('apuradoAte', '')}, fh)
    print(f'{a.out}: {len(funcs)} funcionários, {len(lans)} lançamentos, apurado até {(meta or {}).get("apuradoAte")}')

if __name__ == '__main__':
    main()
