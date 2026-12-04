# Quadro de Frequência

App de controle de frequência: faltas, atestados, atrasos, ajustes de ponto, banco de horas e férias, com calendário do mês, painel, apontamentos por intervalo de batidas e relatório em PDF.

**Abrir o app:** https://alexandrenascimento32.github.io/painel_frequencia/

- `index.html` — versão que roda direto no navegador (GitHub Pages). Os dados ficam salvos só no navegador de quem usa; use **Restaurar backup** para carregar um arquivo de backup e **Importar espelho de ponto (PDF)** para atualizar.
- `app-claude.html` — versão usada no Claude, ligada ao banco de dados e à rotina diária das 7:35.
- `rotina/importador.py` — importador do espelho de ponto (PDF do RHiD) usado na atualização diária.

Regras: o dia corrente nunca é apurado (dados só até ontem, horário de Brasília); atraso a partir de 10 minutos; faltas e atrasos importados entram como "a revisar".

Os dados dos funcionários **não** fazem parte deste repositório.
