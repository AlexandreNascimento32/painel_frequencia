#!/usr/bin/env python3
"""Importador diário do espelho de ponto para o Quadro de Frequência.

Uso:
  python3 -I importador.py --pdf ESPELHO.pdf --db PASTA_DO_BANCO --out PASTA_SAIDA \
      --arquivo-id ID_NO_DRIVE --arquivo-nome NOME --arquivo-data MODIFIED_TIME

PASTA_DO_BANCO: cópia do banco do app (pastas funcionarios/, lancamentos/, config/,
um JSON por documento, como o ArtifactData salva com out_dir).

Gera em PASTA_SAIDA:
  docs/*.json      documentos novos a gravar
  lote_01.json...  listas de gravações (até 50 por lote) para o ArtifactData batch
  alterados.json   funcionários existentes cujo cadastro mudou (gravar com get + update)
  meta.json        novo conteúdo de config/meta
  resumo.txt       resumo em português

O dia corrente (data da execução, horário de Brasília) nunca é apurado: entra só até ontem.
Só CRIA documentos novos (não precisa de versão). Faltas e atrasos já existentes,
anulados, descartados, ou dias com ajuste de ponto, atestado ou férias não são lançados.
O saldo do banco de horas entra só para dias que ainda não estão em nenhum saldo importado.
"""
import argparse, json, os, re, subprocess, sys, unicodedata, datetime as dt

def tmin(t):
    h, m = t.split(':'); return int(h) * 60 + int(m)

def exp_min(ts):
    s = 0
    for a, b in zip(ts[::2], ts[1::2]):
        d = tmin(b) - tmin(a); s += d if d > 0 else d + 1440
    return s

def easter(y):
    a=y%19;b=y//100;c=y%100;d=b//4;e=b%4;f=(b+8)//25;g=(b-f+1)//3;h=(19*a+b-d-g+15)%30
    i=c//4;k=c%4;l=(32+2*e+2*i-h-k)%7;m=(a+11*h+22*l)//451
    mo=(h+l-7*m+114)//31;da=((h+l-7*m+114)%31)+1
    return dt.date(y, mo, da)

def holidays(y):
    h = {f'{y}-{md}' for md in ['01-01','04-21','05-01','09-07','10-12','11-02','11-15','11-20','12-25']}
    p = easter(y)
    for off in (-48, -47, -2, 60):
        h.add((p + dt.timedelta(days=off)).isoformat())
    return h

HOL = {}
def is_hol(d):
    y = int(d[:4]); HOL.setdefault(y, holidays(y)); return d in HOL[y]

def norm(s):
    s = unicodedata.normalize('NFD', s or '').encode('ascii', 'ignore').decode().upper()
    return re.sub(r'\s+', ' ', re.sub(r'[^A-Z ]', '', s)).strip()

def pdf_text(path):
    try:
        return subprocess.run(['pdftotext', '-layout', path, '-'], check=True, capture_output=True, text=True).stdout
    except FileNotFoundError:
        sys.exit('ERRO: pdftotext não está instalado (pacote poppler-utils).')

def pairs_sum(ts):
    return sum((tmin(b) - tmin(a)) % 1440 for a, b in zip(ts[::2], ts[1::2]))

def split_row(rest):
    """Separa a linha do dia em batidas registradas, batidas da jornada realizada e duração (min).
    As registradas vêm juntas (um espaço); as realizadas ficam em colunas (3+ espaços).
    A duração é o último horário, quando ele bate com a soma dos intervalos."""
    T = re.compile(r'\b\d{2}:\d{2}\b')
    mch = re.search(r'\b\d{5}\b', rest)
    if mch: rest = rest[:mch.start()]   # depois do código do horário vêm os tratamentos (inclusões, motivo)
    groups = re.split(r'\s{3,}', rest.strip())
    if not groups or not T.search(groups[0]): return [], [], 0
    reg = T.findall(groups[0])
    after = [t for g in groups[1:] for t in T.findall(g)]
    if len(after) >= 2 and pairs_sum(after[:-1]) == tmin(after[-1]):
        return reg, after[:-1], tmin(after[-1])
    return reg, after, pairs_sum(after)

def parse(text):
    periodo = None; emps = []
    T = re.compile(r'\b\d{2}:\d{2}\b')
    for p in text.split('\f'):
        pm = re.search(r'DE\s+(\d{2})/(\d{2})/(\d{4})\s+AT[ÉE]\s+(\d{2})/(\d{2})/(\d{4})', p)
        if pm and not periodo:
            periodo = {'ini': f'{pm[3]}-{pm[2]}-{pm[1]}', 'fim': f'{pm[6]}-{pm[5]}-{pm[4]}'}
        m = re.search(r'NOME:\s*(.+?)\s{2,}PIS', p)
        if not m: continue
        g = lambda rx: (re.search(rx, p) or [None, ''])[1].strip()
        adm = g(r'ADMISS[ÃA]O:\s*(\d{2}/\d{2}/\d{4})')
        e = {'nome': m[1].strip().rstrip('.'), 'pis': g(r'PIS/PASEP:\s*(\d+)'), 'cpf': g(r'CPF:\s*(\d+)'),
             'matricula': g(r'MATR[ÍI]CULA:[ \t]*(\d*)'), 'admissao': '-'.join(reversed(adm.split('/'))) if adm else '',
             'sch': {}, 'days': []}
        sec = re.split(r'C[ÓO]DIGO DO HOR[ÁA]RIO', p)
        if len(sec) > 1:
            for l in sec[1].splitlines():
                mm = re.match(r'\s*(\d{5})\s+(.*)', l)
                if mm and T.findall(mm[2]): e['sch'][mm[1]] = T.findall(mm[2])
        for l in p.splitlines():
            mm = re.match(r'\s*(\d{2})/(\d{2})/(\d{2})\s*-\s*([A-ZÁÉ]{3})(.*)$', l)
            if not mm: continue
            rest = mm[5]; ch = re.findall(r'\b\d{5}\b', rest)
            reg, real, dur = split_row(rest)
            mch = re.search(r'\b\d{5}\b', rest)
            trat = re.sub(r'\s{2,}', ' · ', rest[mch.end():].strip()) if mch else ''
            e['days'].append({'date': f'20{mm[3]}-{mm[2]}-{mm[1]}', 'ch': ch[0] if ch else None, 't': reg + real, 'real': real, 'dur': dur, 'trat': trat})
        emps.append(e)
    return periodo, emps

def load(dbdir, col):
    d = os.path.join(dbdir, col); out = {}
    if os.path.isdir(d):
        for f in os.listdir(d):
            if f.endswith('.json'):
                with open(os.path.join(d, f), encoding='utf-8') as fh: out[f[:-5]] = json.load(fh)
    return out

MESES = ['janeiro','fevereiro','março','abril','maio','junho','julho','agosto','setembro','outubro','novembro','dezembro']

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pdf', required=True); ap.add_argument('--db', required=True); ap.add_argument('--out', required=True)
    ap.add_argument('--arquivo-id', default=''); ap.add_argument('--arquivo-nome', default=''); ap.add_argument('--arquivo-data', default='')
    ap.add_argument('--hoje', default='', help='data de hoje (AAAA-MM-DD); padrão: hoje no horário de Brasília')
    a = ap.parse_args()
    # o dia corrente não é apurado: entra só até ontem (horário de Brasília)
    hoje = a.hoje or dt.datetime.now(dt.timezone(dt.timedelta(hours=-3))).date().isoformat()
    funcs = load(a.db, 'funcionarios'); lans = load(a.db, 'lancamentos'); meta = load(a.db, 'config').get('meta') or {}
    periodo, emps = parse(pdf_text(a.pdf))
    if not emps: sys.exit('ERRO: nenhum funcionário encontrado. O PDF não parece ser um "Espelho de Ponto Eletrônico".')
    now = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.000Z')
    stamp = dt.datetime.now(dt.timezone.utc).strftime('%Y%m%d%H%M')
    by_cpf = {re.sub(r'\D', '', f.get('cpf') or ''): k for k, f in funcs.items() if f.get('cpf')}
    by_name = {norm(f.get('nome')): k for k, f in funcs.items()}
    os.makedirs(os.path.join(a.out, 'docs'), exist_ok=True)
    writes = []; alterados = []; novos = []; n_falta = n_atraso = n_dias = 0
    def add(col, doc_id, data):
        path = os.path.abspath(os.path.join(a.out, 'docs', doc_id + '.json'))
        with open(path, 'w', encoding='utf-8') as fh: json.dump(data, fh, ensure_ascii=False)
        writes.append({'op': 'set', 'collection': col, 'doc_id': doc_id, 'file_path': path})
    for idx, e in enumerate(emps):
        fid = by_cpf.get(e['cpf']) or by_name.get(norm(e['nome']))
        chs = sorted({d['ch'] for d in e['days'] if d['ch'] and d['ch'] in e['sch']})
        horario = ' / '.join(', '.join(f"{t[i]}–{t[i+1]}" for i in range(0, len(t) - 1, 2)) for t in (e['sch'][c] for c in chs))
        old = funcs.get(fid) if fid else None
        data = dict(old or {'ativo': True})
        data.update({'nome': e['nome'], 'cpf': e['cpf'], 'pis': e['pis'], 'matricula': e['matricula'],
                     'admissao': e['admissao'] or (old or {}).get('admissao', ''),
                     'horario': horario or (old or {}).get('horario', ''),
                     'jornadaMin': max([exp_min(e['sch'][c]) for c in chs]) if chs else (old or {}).get('jornadaMin', 528)})
        if not fid:
            fid = f'f{stamp}{idx:02d}'; add('funcionarios', fid, data); novos.append(e['nome'])
        elif any(str(old.get(k, '')) != str(data.get(k, '')) for k in ['nome','cpf','pis','matricula','admissao','horario','jornadaMin']):
            alterados.append({'doc_id': fid, 'nome': e['nome'], 'data': {k: data[k] for k in ['nome','cpf','pis','matricula','admissao','horario','jornadaMin']}})
        mine = [l for l in lans.values() if l.get('funcId') == fid]
        def ajustado(d): return any(l.get('tipo') == 'ajuste' and l.get('inicio') == d and l.get('status') not in ('anulado', 'descartado') for l in mine)
        def covered(d): return ajustado(d) or any(l.get('tipo') in ('falta','atestado','ferias') and l.get('inicio','') <= d <= (l.get('fim') or l.get('inicio','')) for l in mine)
        def has(tipo, d): return ajustado(d) or any(l.get('tipo') == tipo and l.get('inicio') == d for l in mine)
        dias_ja = set()
        for l in mine:
            if l.get('tipo') == 'banco' and l.get('origem') == 'ponto': dias_ja.update((l.get('dias') or {}).keys())
        novos_dias = {}; prevs = {}; batidas = {}; trats = {}
        adm = data.get('admissao') or ''
        for d in e['days']:
            day = d['date']
            if (adm and day < adm) or (periodo and day > periodo['fim']) or day >= hoje or is_hol(day): continue
            sch = e['sch'].get(d['ch']) if d['ch'] else None
            if sch and not d['t']:
                if not covered(day):
                    add('lancamentos', f'pt-falta-{fid}-{day}', {'funcId': fid, 'tipo': 'falta', 'inicio': day, 'fim': day, 'minutos': exp_min(sch),
                        'obs': 'Sem marcação no espelho de ponto', 'status': 'revisar', 'origem': 'ponto', 'criadoEm': now}); n_falta += 1
                continue
            if not d['t']: continue
            if day not in dias_ja:
                novos_dias[day] = d['dur'] - (exp_min(sch) if sch else 0); prevs[day] = exp_min(sch) if sch else 0
                batidas[day] = d['real'] or d['t']
                if d['trat']: trats[day] = d['trat']
            if sch:
                first = (d['real'] or d['t'])[0]
                late = tmin(first) - tmin(sch[0])
                if 10 < late < 240 and not has('atraso', day):
                    add('lancamentos', f'pt-atraso-{fid}-{day}', {'funcId': fid, 'tipo': 'atraso', 'inicio': day, 'fim': day, 'minutos': late,
                        'obs': f"Entrada {first} (previsto {sch[0]})", 'status': 'revisar', 'origem': 'ponto', 'criadoEm': now}); n_atraso += 1
        por_mes = {}
        for day, v in novos_dias.items(): por_mes.setdefault(day[:7], {})[day] = v
        for ym, dd in por_mes.items():
            ks = sorted(dd); n_dias += len(ks)
            add('lancamentos', f'pt-banco-{fid}-{ym}-{stamp}', {'funcId': fid, 'tipo': 'banco', 'inicio': ks[-1], 'fim': ks[-1],
                'minutos': sum(dd.values()), 'dias': dd, 'prev': {k: prevs[k] for k in ks}, 'batidas': {k: batidas[k] for k in ks}, 'tratamentos': {k: trats[k] for k in ks if k in trats},
                'obs': f"Saldo do espelho de ponto, {ks[0][8:]}–{ks[-1][8:]}/{ym[5:]} ({len(ks)} dia(s))", 'status': 'ok', 'origem': 'ponto', 'criadoEm': now})
    arquivos = dict(meta.get('arquivos') or {})
    if a.arquivo_id: arquivos[a.arquivo_id] = a.arquivo_data or now
    ate = min(periodo['fim'], (dt.date.fromisoformat(hoje) - dt.timedelta(days=1)).isoformat()) if periodo else ''
    new_meta = dict(meta); new_meta.update({'apuradoAte': ate, 'periodo': periodo, 'importadoEm': now, 'fonte': 'rotina diária', 'arquivo': a.arquivo_nome, 'arquivos': arquivos,
        'ultimoResumo': {'novos': len(novos), 'alterados': len(alterados), 'faltas': n_falta, 'atrasos': n_atraso, 'diasBanco': n_dias}})
    with open(os.path.join(a.out, 'meta.json'), 'w', encoding='utf-8') as fh: json.dump(new_meta, fh, ensure_ascii=False)
    with open(os.path.join(a.out, 'alterados.json'), 'w', encoding='utf-8') as fh: json.dump(alterados, fh, ensure_ascii=False, indent=1)
    lotes = [writes[i:i + 50] for i in range(0, len(writes), 50)]
    for i, lote in enumerate(lotes, 1):
        with open(os.path.join(a.out, f'lote_{i:02d}.json'), 'w', encoding='utf-8') as fh: json.dump(lote, fh, ensure_ascii=False)
    per = f"{periodo['ini'][8:]}/{periodo['ini'][5:7]} a {periodo['fim'][8:]}/{periodo['fim'][5:7]}/{periodo['fim'][:4]}" if periodo else '?'
    resumo = (f"Espelho {a.arquivo_nome or os.path.basename(a.pdf)} (período {per}, apurado até {ate[8:]}/{ate[5:7]}/{ate[:4]}): {len(emps)} funcionários lidos.\n"
              f"Novos no cadastro: {len(novos)}{(' (' + ', '.join(novos) + ')') if novos else ''}\n"
              f"Cadastros alterados: {len(alterados)}{(' (' + ', '.join(x['nome'] for x in alterados) + ')') if alterados else ''}\n"
              f"Faltas novas (a revisar): {n_falta}\nAtrasos novos (a revisar): {n_atraso}\n"
              f"Dias novos no banco de horas: {n_dias}\nLotes de gravação: {len(lotes)}\n")
    with open(os.path.join(a.out, 'resumo.txt'), 'w', encoding='utf-8') as fh: fh.write(resumo)
    print(resumo)

if __name__ == '__main__':
    main()
