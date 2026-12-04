# Quadro de Frequência

App de controle de frequência: faltas, atestados, atrasos, ajustes de ponto, banco de horas e férias, com calendário do mês, painel, apontamentos por intervalo de batidas e relatório em PDF.

- `index.html` — o app (página única; usa pdf.js, jsPDF e jsPDF-AutoTable via CDN).
- `rotina/importador.py` — importador do espelho de ponto (PDF do RHiD) usado na atualização diária. Uso:

```bash
python3 rotina/importador.py --pdf espelho.pdf --db pasta_do_banco --out saida --hoje AAAA-MM-DD
```

Regras: o dia corrente nunca é apurado (dados só até ontem, horário de Brasília); atraso a partir de 10 minutos; faltas e atrasos importados entram como "a revisar".

Os dados dos funcionários não fazem parte deste repositório.
