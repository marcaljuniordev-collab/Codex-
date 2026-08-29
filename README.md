# Codex++ ✦ Modern Polyglot IDE

IDE de código feita em Python (Tkinter), com tema escuro no estilo VS Code, suporte a múltiplas linguagens (Python, JavaScript, HTML, CSS, C++, Java), realce de sintaxe via Pygments, autofechamento de símbolos e tags, e execução de código integrada.

## Recursos

- Tema escuro personalizado, com barra de título própria (minimizar, maximizar/restaurar, fechar)
- Realce de sintaxe (Pygments)
- Autofechamento de parênteses, colchetes, chaves e aspas
- Autofechamento de tags HTML, com indentação automática ao pressionar Enter
- Explorador de projetos, busca no código, painel de Git, extensões, outline e problemas
- Execução de código diretamente pelo editor (Python, Node.js, C++, Java)

## Como rodar

```bash
pip install pygments
python main.py
```

## Como gerar o executável (Windows)

```bash
pyinstaller --clean --onefile --noconsole --icon="codex++.ico" --name="Codex++" --add-data "codex++.ico;." main.py
```

O executável final fica em `dist/Codex++.exe`.

## Licença

Defina aqui a licença do projeto (ex.: MIT, GPL-3.0, ou "Todos os direitos reservados").
