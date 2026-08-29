import os
import re
import sys
import ast
import shutil
import subprocess
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

# ============================================================
# CODEX++ - Modern Polyglot IDE v1.9
# Ajustes desta versão:
#   - Barra de título e de menu na cor da barra lateral (#333333)
#   - Barras de rolagem (elevadores) totalmente estilizadas em tema escuro
#   - Correção definitiva dos botões do menu superior
# ============================================================

# ------------------------------------------------------------
# TEMA DA JANELA
# ------------------------------------------------------------

def aplicar_tema_escuro_titulo(janela_tk):
    if sys.platform == "win32":
        try:
            import ctypes
            janela_tk.update()
            hwnd = ctypes.windll.user32.GetParent(janela_tk.winfo_id())
            if hwnd == 0:
                hwnd = janela_tk.winfo_id()

            # Immersive Dark Mode
            DWMWA_USE_IMMERSIVE_DARK_MODE = 20
            value = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd,
                DWMWA_USE_IMMERSIVE_DARK_MODE,
                ctypes.byref(value),
                ctypes.sizeof(value)
            )

            # Cor de fundo da barra de título (#333333 -> COLORREF 0x00333333)
            DWMWA_CAPTION_COLOR = 35
            color_value = ctypes.c_uint32(0x00333333)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd,
                DWMWA_CAPTION_COLOR,
                ctypes.byref(color_value),
                ctypes.sizeof(color_value)
            )
        except Exception:
            pass


def garantir_icone_na_barra_de_tarefas(janela_tk):
    """
    Janelas com overrideredirect(True) são tratadas pelo Windows como
    "tool windows" e por padrão NÃO recebem um ícone na barra de tarefas.
    Aqui forçamos o estilo de janela de aplicativo (WS_EX_APPWINDOW) para
    que o Codex++ apareça na barra de tarefas normalmente, como qualquer
    outro programa aberto.
    """
    if sys.platform == "win32":
        try:
            import ctypes
            GWL_EXSTYLE = -20
            WS_EX_APPWINDOW = 0x00040000
            WS_EX_TOOLWINDOW = 0x00000080

            janela_tk.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(janela_tk.winfo_id())
            if hwnd == 0:
                hwnd = janela_tk.winfo_id()

            estilo_atual = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            novo_estilo = (estilo_atual & ~WS_EX_TOOLWINDOW) | WS_EX_APPWINDOW
            ctypes.windll.user32.SetWindowLongW(hwnd, GWL_EXSTYLE, novo_estilo)

            # O Windows só aplica o novo estilo se a janela for
            # escondida e mostrada novamente
            janela_tk.withdraw()
            janela_tk.after(10, janela_tk.deiconify)
        except Exception:
            pass


# ------------------------------------------------------------
# PYGMENTS
# ------------------------------------------------------------

try:
    from pygments import lex
    from pygments.lexers import get_lexer_by_name, get_lexer_for_filename
    from pygments.util import ClassNotFound
    PYGMENTS_DISPONIVEL = True
except ImportError:
    PYGMENTS_DISPONIVEL = False

    class ClassNotFound(Exception):
        pass


# ------------------------------------------------------------
# CONFIGURAÇÃO DAS LINGUAGENS
# ------------------------------------------------------------

LINGUAGENS = {
    "Python": {"ext": ".py", "trigger": ":", "indent": "    ", "cmd": "python"},
    "JavaScript": {"ext": ".js", "trigger": "{", "indent": "    ", "cmd": "node"},
    "HTML": {"ext": ".html", "trigger": ">", "indent": "    ", "cmd": None},
    "CSS": {"ext": ".css", "trigger": "{", "indent": "  ", "cmd": None},
    "C++": {"ext": ".cpp", "trigger": "{", "indent": "    ", "cmd": "g++"},
    "Java": {"ext": ".java", "trigger": "{", "indent": "    ", "cmd": "java"}
}


# ------------------------------------------------------------
# AUTOFECHAMENTO DE SÍMBOLOS E TAGS (todas as linguagens)
# ------------------------------------------------------------

# Pares "abre -> fecha" inseridos automaticamente em qualquer linguagem
PARES_FECHAMENTO = {
    "(": ")",
    "[": "]",
    "{": "}",
    '"': '"',
    "'": "'",
    "`": "`",
}

# Conjunto dos símbolos de fechamento (usado para "pular por cima" quando
# o próprio usuário digita o símbolo de fechamento logo após o par criado)
SIMBOLOS_FECHAMENTO = set(PARES_FECHAMENTO.values())

# Tags HTML "vazias" (void elements) que nunca recebem tag de fechamento
TAGS_HTML_VAZIAS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr", "!doctype"
}


# ------------------------------------------------------------
# PALETA VS CODE DARK+
# ------------------------------------------------------------

CORES_SINTAXE = {
    "Token.Keyword.Namespace": {"fg": "#c586c0", "bold": True},
    "Token.Keyword": {"fg": "#569cd6", "bold": True},
    "Token.Name.Function": {"fg": "#dcdcaa", "bold": False},
    "Token.Name.Builtin": {"fg": "#4ec9b0", "bold": False},
    "Token.Name.Class": {"fg": "#4ec9b0", "bold": True},
    "Token.Literal.String": {"fg": "#ce9178", "bold": False},
    "Token.Comment": {"fg": "#6a9955", "italic": False},
    "Token.Number": {"fg": "#b5cea8", "bold": False},
    "Token.Operator": {"fg": "#d4d4d4", "bold": False},
    "Token.Name.Namespace": {"fg": "#4ec9b0", "bold": False},
    "Token.Name": {"fg": "#9cdcfe", "bold": False},
    "Token.Punctuation": {"fg": "#d4d4d4", "bold": False},
    "VscodeChaveAzul": {"fg": "#9cdcfe", "bold": False}
}


# ------------------------------------------------------------
# ESTADO GLOBAL
# ------------------------------------------------------------

processo_ativo = None
sidebar_aberta = True
painel_atual = "explorer"


# ------------------------------------------------------------
# UTILITÁRIOS DE INTERFACE
# ------------------------------------------------------------

def obter_aba_ativa():
    aba_atual_id = notebook.select()
    if not aba_atual_id:
        return None
    return notebook.nametowidget(aba_atual_id)


def obter_editor_ativo():
    aba = obter_aba_ativa()
    return aba.area_texto if aba else None


def atualizar_status_bar(aba_frame):
    try:
        txt_editor = aba_frame.area_texto
        lbl_status = aba_frame.lbl_status
        posicao = txt_editor.index(tk.INSERT)
        linha, coluna = posicao.split(".")
        lbl_status.config(text=f"Lin {linha}, Col {int(coluna) + 1}")
    except Exception:
        pass


def obter_lexer_atual(aba_atual):
    if not PYGMENTS_DISPONIVEL:
        return None
    lang = aba_atual.var_linguagem.get()
    try:
        return get_lexer_by_name(lang.lower())
    except ClassNotFound:
        return None


# ------------------------------------------------------------
# LINHAS / GUIAS / ROLAGEM
# ------------------------------------------------------------

def atualizar_linhas_e_guias(aba_frame, event=None):
    if not aba_frame or not aba_frame.winfo_exists():
        return

    txt_linhas = aba_frame.txt_linhas
    txt_editor = aba_frame.area_texto
    canvas_guias = aba_frame.canvas_guias

    try:
        txt_editor.update_idletasks()
        contagem_linhas = int(txt_editor.index("end-1c").split(".")[0])
        string_linhas = "\n".join(str(i) for i in range(1, contagem_linhas + 1))

        txt_linhas.config(state="normal")
        txt_linhas.delete("1.0", tk.END)
        txt_linhas.insert("1.0", string_linhas)
        txt_linhas.config(state="disabled")

        txt_linhas.yview_moveto(txt_editor.yview()[0])
        canvas_guias.delete("all")

        conteudo = txt_editor.get("1.0", tk.END)
        linhas = conteudo.split("\n")
        largura_caractere = 7.15

        for idx, linha in enumerate(linhas, start=1):
            match = re.match(r"^( {4}|\t)+", linha)
            if match:
                espacos = match.group(0)
                num_recuos = len(espacos) if "\t" in espacos and " " not in espacos else len(espacos) // 4
                dline = txt_editor.dlineinfo(f"{idx}.0")
                if dline:
                    y_topo = dline[1]
                    y_fundo = y_topo + dline[3]
                    for nivel in range(1, num_recuos + 1):
                        x_pos = (nivel - 1) * 4 * largura_caractere + 5
                        canvas_guias.create_line(x_pos, y_topo, x_pos, y_fundo, fill="#2b2b2b", width=1)

        atualizar_status_bar(aba_frame)
        if painel_atual == "outline":
            atualizar_outline()

    except tk.TclError:
        pass


def sincronizar_rolagem(*args, aba_frame=None):
    try:
        aba_frame.area_texto.yview(*args)
        aba_frame.txt_linhas.yview(*args)
        atualizar_linhas_e_guias(aba_frame)
    except tk.TclError:
        pass


def sincronizar_rolagem_mouse(event, aba_frame):
    try:
        movimento = int(-1 * (event.delta / 120))
        aba_frame.area_texto.yview_scroll(movimento, "units")
        aba_frame.txt_linhas.yview_moveto(aba_frame.area_texto.yview()[0])
        atualizar_linhas_e_guias(aba_frame)
    except tk.TclError:
        pass
    return "break"


def sincronizar_rolagem_teclado(aba_frame):
    try:
        posicao_topo = aba_frame.area_texto.yview()
        aba_frame.txt_linhas.yview_moveto(posicao_topo[0])
        atualizar_linhas_e_guias(aba_frame)
    except tk.TclError:
        pass


# ------------------------------------------------------------
# COLORAÇÃO DE SINTAXE
# ------------------------------------------------------------

def colorir_codigo(event=None):
    if not PYGMENTS_DISPONIVEL:
        return

    try:
        aba_atual = obter_aba_ativa()
        if not aba_atual:
            return

        txt = aba_atual.area_texto
        for tag in CORES_SINTAXE:
            txt.tag_remove(tag, "1.0", tk.END)

        conteudo = txt.get("1.0", tk.END)
        lexer = obter_lexer_atual(aba_atual)
        if not lexer:
            return

        txt.mark_set("range_start", "1.0")

        for token, valor in lex(conteudo, lexer):
            comprimento = len(valor)
            inicio = txt.index("range_start")
            fim = txt.index(f"range_start + {comprimento} chars")
            tipo_token = str(token)

            for chave_cor in CORES_SINTAXE:
                if tipo_token.startswith(chave_cor):
                    txt.tag_add(chave_cor, inicio, fim)
                    break

            txt.mark_set("range_start", fim)

        padrao_chaves = r'(\".*?\"|\'.*?\')\s*:'
        for match in re.finditer(padrao_chaves, conteudo):
            inicio_chave = match.start(1)
            fim_chave = match.end(1)
            txt.tag_remove("Token.Literal.String", f"1.0 + {inicio_chave} chars", f"1.0 + {fim_chave} chars")
            txt.tag_add("VscodeChaveAzul", f"1.0 + {inicio_chave} chars", f"1.0 + {fim_chave} chars")

    except Exception:
        pass


def disparar_eventos(event, aba_frame):
    colorir_codigo()
    atualizar_linhas_e_guias(aba_frame)


# ------------------------------------------------------------
# AUTO INDENTAÇÃO
# ------------------------------------------------------------

def auto_indentacao(event, aba_frame):
    txt = event.widget
    lang = aba_frame.var_linguagem.get()
    config = LINGUAGENS.get(lang, {"trigger": "", "indent": "    "})

    linha_atual = txt.get("insert linestart", "insert")
    recuo_existente = ""

    for char in linha_atual:
        if char in (" ", "\t"):
            recuo_existente += char
        else:
            break

    texto_depois_cursor = txt.get("insert", "insert lineend")

    # Verifica se o cursor está "no meio" de um par que acabou de ser
    # autofechado (ex.: <div>|</div>  ou  {|}) para então quebrar em
    # 3 linhas -- abertura, conteúdo indentado, fechamento -- no mesmo
    # estilo do VS Code, em vez de empurrar o fechamento para a mesma
    # linha do recuo.
    fechamento_par = None

    if lang == "HTML":
        match_tag = re.search(r"<\s*([a-zA-Z][\w\-]*)[^<>]*>$", linha_atual)
        if match_tag:
            fechamento_tag = f"</{match_tag.group(1)}>"
            if texto_depois_cursor.startswith(fechamento_tag):
                fechamento_par = fechamento_tag

    if fechamento_par is None:
        caractere_anterior = linha_atual[-1:] if linha_atual else ""
        fechamento_esperado = PARES_FECHAMENTO.get(caractere_anterior)
        if fechamento_esperado and texto_depois_cursor.startswith(fechamento_esperado):
            fechamento_par = fechamento_esperado

    if fechamento_par:
        recuo_interno = recuo_existente + config["indent"]
        txt.insert("insert", "\n" + recuo_interno)
        posicao_meio = txt.index("insert")
        txt.insert("insert", "\n" + recuo_existente)
        txt.mark_set("insert", posicao_meio)
    else:
        txt.insert("insert", "\n" + recuo_existente)
        if linha_atual.strip().endswith(config["trigger"]):
            txt.insert("insert", config["indent"])

    txt.see("insert")
    atualizar_linhas_e_guias(aba_frame)
    return "break"


def ao_pressionar_tecla(event, aba_frame):
    """
    Autofechamento universal:
      - Insere automaticamente o símbolo de fechamento correspondente
        ( ) [ ] { } " " ' ' ` ` para todas as linguagens.
      - Ao digitar o símbolo de fechamento já existente logo à frente,
        apenas "pula" por cima dele em vez de duplicar.
      - Em HTML, ao fechar uma tag de abertura com ">", insere
        automaticamente a tag de fechamento correspondente.
      Em ambos os casos o cursor fica posicionado no centro do par
      recém-criado.
    """
    txt = event.widget
    ch = event.char

    if not ch:
        return None

    # Ignora combinações com Ctrl / Alt (não são digitação de texto)
    if event.state & 0x0004 or event.state & 0x0008 or event.state & 0x20000:
        return None

    # ---- 0) Envolver texto selecionado com o par (igual ao VS Code) ----
    # Ex.: selecionar "texto" e digitar " -> "texto" vira "texto" (com aspas)
    if ch in PARES_FECHAMENTO:
        try:
            sel_inicio = txt.index("sel.first")
            sel_fim = txt.index("sel.last")
        except tk.TclError:
            sel_inicio = None

        if sel_inicio is not None:
            fechamento = PARES_FECHAMENTO[ch]
            txt.insert(sel_fim, fechamento)   # fecha depois do texto selecionado
            txt.insert(sel_inicio, ch)        # abre antes do texto selecionado
            novo_inicio = f"{sel_inicio}+1c"
            novo_fim = f"{sel_fim}+1c"
            txt.tag_remove("sel", "1.0", "end")
            txt.tag_add("sel", novo_inicio, novo_fim)
            txt.mark_set("insert", f"{novo_fim}+1c")
            txt.see("insert")
            return "break"

    # ---- 1) Fechamento automático de TAGs em HTML ----
    if ch == ">" and aba_frame.var_linguagem.get() == "HTML":
        texto_antes_cursor = txt.get("1.0", "insert")
        match = re.search(r"<\s*([a-zA-Z][\w\-]*)([^<>]*)$", texto_antes_cursor)
        if match:
            nome_tag = match.group(1)
            atributos = match.group(2)
            eh_autofechavel = atributos.strip().endswith("/") or nome_tag.lower() in TAGS_HTML_VAZIAS
            if not eh_autofechavel:
                txt.insert("insert", ">")
                posicao_meio = txt.index("insert")
                txt.insert("insert", f"</{nome_tag}>")
                txt.mark_set("insert", posicao_meio)
                txt.see("insert")
                return "break"
        return None  # deixa o ">" comum ser inserido normalmente

    # ---- 2) Pular por cima de um fechamento já existente ----
    if ch in SIMBOLOS_FECHAMENTO:
        proximo_char = txt.get("insert", "insert +1c")
        if proximo_char == ch:
            txt.mark_set("insert", "insert +1c")
            txt.see("insert")
            return "break"

    # ---- 3) Inserção automática do par abertura/fechamento ----
    if ch in PARES_FECHAMENTO:
        # Para aspas, evita duplicar quando o cursor está "colado"
        # a uma palavra (ex.: escrevendo dentro de outra palavra)
        if ch in ('"', "'", "`"):
            caractere_anterior = txt.get("insert -1c", "insert")
            if caractere_anterior.isalnum() or caractere_anterior == "\\":
                return None

        fechamento = PARES_FECHAMENTO[ch]
        txt.insert("insert", ch + fechamento)
        txt.mark_set("insert", "insert -1c")
        txt.see("insert")
        return "break"

    return None


def ao_apagar_tecla(event, aba_frame):
    """
    Complementa o autofechamento: ao apagar (Backspace) um símbolo de
    abertura logo seguido do seu par de fechamento (ex.: cursor entre
    "(" e ")"), remove os dois de uma só vez.
    """
    txt = event.widget
    caractere_anterior = txt.get("insert -1c", "insert")
    proximo_caractere = txt.get("insert", "insert +1c")

    if caractere_anterior and PARES_FECHAMENTO.get(caractere_anterior) == proximo_caractere:
        txt.delete("insert -1c", "insert +1c")
        atualizar_linhas_e_guias(aba_frame)
        return "break"

    return None


# ------------------------------------------------------------
# TERMINAL
# ------------------------------------------------------------

def escrever_console(aba, texto, tag=None):
    def _escrever():
        try:
            if not aba.winfo_exists():
                return
            txt_console = aba.txt_console
            txt_console.config(state="normal")
            if tag:
                txt_console.insert(tk.END, texto, tag)
            else:
                txt_console.insert(tk.END, texto)
            txt_console.see(tk.END)
            txt_console.config(state="disabled")
        except tk.TclError:
            pass
    janela.after(0, _escrever)


def atualizar_dica(aba, texto):
    def _atualizar():
        try:
            if aba.winfo_exists():
                aba.lbl_dica.config(text=texto)
        except tk.TclError:
            pass
    janela.after(0, _atualizar)


def executar_codigo_thread(caminho_arquivo, cmd_interpretador, aba):
    global processo_ativo
    try:
        escrever_console(aba, "\n--- Nova Execução ---\n")
        processo_ativo = subprocess.Popen(
            [cmd_interpretador, caminho_arquivo],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            creationflags=(subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
        )
        stdout, stderr = processo_ativo.communicate()

        if stdout:
            escrever_console(aba, stdout)
        if stderr:
            escrever_console(aba, stderr, "erro_critico")
            match_linha = re.search(r"(?:line|linha)\s+(\d+)", stderr, re.IGNORECASE)
            if match_linha:
                atualizar_dica(aba, f"[DICA DA IDE]: Possível falha na Linha {match_linha.group(1)}.")

        if not stdout and not stderr:
            escrever_console(aba, "\nProcesso finalizado sem saída.\n")

    except FileNotFoundError:
        escrever_console(aba, f"\nInterpretador '{cmd_interpretador}' não foi encontrado no PATH.\n", "erro_critico")
        atualizar_dica(aba, f"Instale/configure: {cmd_interpretador}")
    except Exception as e:
        escrever_console(aba, f"\nFalha interna ao executar: {e}\n", "erro_critico")
    finally:
        processo_ativo = None


def disparar_run():
    aba_atual = obter_aba_ativa()
    if not aba_atual:
        return

    lang = aba_atual.var_linguagem.get()
    config_lang = LINGUAGENS.get(lang, {"cmd": None, "ext": ".txt"})

    if not config_lang["cmd"]:
        messagebox.showinfo("Codex++", f"A linguagem {lang} não possui interpretador executável configurado.")
        
        return

    caminho_temp = os.path.join(os.environ.get("TEMP", os.getcwd()), f"codex_build{config_lang['ext']}")
    conteudo_codigo = aba_atual.area_texto.get("1.0", tk.END)

    try:
        with open(caminho_temp, "w", encoding="utf-8") as arquivo:
            arquivo.write(conteudo_codigo)

        threading.Thread(
            target=executar_codigo_thread,
            args=(caminho_temp, config_lang["cmd"], aba_atual),
            daemon=True
        ).start()
    except Exception as e:
        messagebox.showerror("Codex++", f"Não foi possível preparar a execução:\n{e}")


def disparar_pausa():
    messagebox.showinfo("Run Status", "Pausa em execução não suportada nativamente pelo interpretador.")


def disparar_parar():
    global processo_ativo
    if processo_ativo:
        try:
            processo_ativo.terminate()
        except Exception:
            pass
        processo_ativo = None
        aba = obter_aba_ativa()
        if aba:
            escrever_console(aba, "\n--- Execução interrompida ---\n", "erro_critico")
            atualizar_dica(aba, "Execução interrompida.")
    else:
        messagebox.showinfo("Codex++", "Nenhum processo em execução no momento.")


def limpar_console():
    aba = obter_aba_ativa()
    if not aba:
        return
    aba.txt_console.config(state="normal")
    aba.txt_console.delete("1.0", tk.END)
    aba.lbl_dica.config(text="")
    aba.txt_console.config(state="disabled")


# ------------------------------------------------------------
# BUSCA E SUBSTITUIÇÃO
# ------------------------------------------------------------

def buscar_texto_no_editor():
    termo = ent_busca.get()
    if not termo:
        return

    editor = obter_editor_ativo()
    if not editor:
        return

    editor.tag_remove("highlight", "1.0", tk.END)
    idx = "1.0"
    ocorrencias = 0

    while True:
        idx = editor.search(termo, idx, stopindex=tk.END, nocase=True)
        if not idx:
            break
        lastidx = f"{idx}+{len(termo)}c"
        editor.tag_add("highlight", idx, lastidx)
        ocorrencias += 1
        idx = lastidx

    editor.tag_config("highlight", background="#515c6b", foreground="#ffffff")
    lbl_status_busca.config(text=f"{ocorrencias} ocorrência(s) encontrada(s)")


# ------------------------------------------------------------
# SISTEMA DE PROBLEMAS / VERIFICAR ERROS
# ------------------------------------------------------------

def limpar_problemas():
    tree_problemas.delete(*tree_problemas.get_children())


def adicionar_problema(linha, coluna, tipo, mensagem):
    tree_problemas.insert("", "end", text=tipo, values=(linha, coluna, mensagem))


def ir_para_problema(event=None):
    item = tree_problemas.focus()
    if not item:
        return
    valores = tree_problemas.item(item, "values")
    if not valores:
        return

    try:
        linha = int(valores[0])
        coluna = int(valores[1])
    except (ValueError, TypeError):
        return

    aba = obter_aba_ativa()
    if not aba:
        return

    aba.area_texto.see(f"{linha}.{max(0, coluna - 1)}")
    aba.area_texto.mark_set("insert", f"{linha}.{max(0, coluna - 1)}")
    aba.area_texto.focus_set()
    atualizar_status_bar(aba)


def verificar_python(caminho):
    problemas = []
    try:
        with open(caminho, "r", encoding="utf-8") as arquivo:
            codigo = arquivo.read()
        ast.parse(codigo, filename=caminho)
    except SyntaxError as e:
        problemas.append((e.lineno or 1, e.offset or 1, "Erro", e.msg))
    except Exception as e:
        problemas.append((1, 1, "Erro", str(e)))
    return problemas


def verificar_erros():
    aba = obter_aba_ativa()
    if not aba:
        messagebox.showwarning("Codex++", "Não há uma aba ativa.")
        return

    limpar_problemas()
    lang = aba.var_linguagem.get()
    codigo = aba.area_texto.get("1.0", "end-1c")
    extensao = LINGUAGENS.get(lang, {"ext": ".txt"})["ext"]

    caminho = os.path.join(os.environ.get("TEMP", os.getcwd()), f"codex_verify{extensao}")

    try:
        with open(caminho, "w", encoding="utf-8") as arquivo:
            arquivo.write(codigo)
    except Exception as e:
        adicionar_problema(1, 1, "Erro", f"Não foi possível criar arquivo temporário: {e}")
        alternar_painel_lateral("problems")
        return

    if lang == "Python":
        problemas = verificar_python(caminho)
    else:
        problemas = []

    for problema in problemas:
        adicionar_problema(*problema)

    alternar_painel_lateral("problems")

    if not problemas:
        aba.lbl_dica.config(text="✓ Nenhum erro encontrado.")
        escrever_console(aba, "\n✓ Verificação concluída: nenhum erro encontrado.\n")
    else:
        qtd_e = sum(1 for p in problemas if p[2] == "Erro")
        qtd_a = sum(1 for p in problemas if p[2] == "Aviso")
        aba.lbl_dica.config(text=f"{qtd_e} erro(s), {qtd_a} aviso(s)")
        escrever_console(aba, f"\n⚠ Verificação concluída: {qtd_e} erro(s), {qtd_a} aviso(s).\n", "erro_critico")


# ------------------------------------------------------------
# EXPLORADOR DE ARQUIVOS
# ------------------------------------------------------------

def carregar_diretorio_arvore(caminho, no_pai=""):
    try:
        itens = sorted(
            os.listdir(caminho),
            key=lambda x: (not os.path.isdir(os.path.join(caminho, x)), x.lower())
        )
        for item in itens:
            caminho_completo = os.path.join(caminho, item)
            eh_pasta = os.path.isdir(caminho_completo)
            texto_exibicao = f"📁 {item}" if eh_pasta else f"📄 {item}"

            no_atual = tree_arquivos.insert(
                no_pai, "end", text=texto_exibicao, open=False, values=(caminho_completo,)
            )

            if eh_pasta:
                tree_arquivos.insert(no_atual, "end", text="carregando...")
    except Exception:
        pass


def expandir_no_arvore(event=None):
    no_selecionado = tree_arquivos.focus()
    if not no_selecionado:
        return

    values = tree_arquivos.item(no_selecionado, "values")
    if not values:
        return

    caminho_completo = values[0]
    filhos = tree_arquivos.get_children(no_selecionado)

    if filhos and tree_arquivos.item(filhos[0], "text") == "carregando...":
        tree_arquivos.delete(filhos[0])
        carregar_diretorio_arvore(caminho_completo, no_selecionado)


def duplo_clique_arvore(event=None):
    no_selecionado = tree_arquivos.focus()
    if not no_selecionado:
        return

    values = tree_arquivos.item(no_selecionado, "values")
    if not values:
        return

    caminho_completo = values[0]
    if not os.path.isfile(caminho_completo):
        return

    try:
        with open(caminho_completo, "r", encoding="utf-8") as arquivo:
            conteudo = arquivo.read()
    except Exception as e:
        messagebox.showerror("Codex++", f"Não foi possível abrir o arquivo:\n{e}")
        return

    nome_arquivo = os.path.basename(caminho_completo)
    lang = detectar_linguagem(caminho_completo)
    criar_aba(titulo=nome_arquivo, conteudo=conteudo, linguagem=lang)


def detectar_linguagem(caminho):
    extensao = os.path.splitext(caminho)[1].lower()
    mapa = {
        ".py": "Python", ".js": "JavaScript", ".html": "HTML",
        ".css": "CSS", ".cpp": "C++", ".java": "Java"
    }
    return mapa.get(extensao, "Python")


def abrir_pasta_projeto():
    caminho_pasta = filedialog.askdirectory()
    if caminho_pasta:
        tree_arquivos.delete(*tree_arquivos.get_children())
        carregar_diretorio_arvore(caminho_pasta)


# ------------------------------------------------------------
# OUTLINE
# ------------------------------------------------------------

def atualizar_outline():
    tree_outline.delete(*tree_outline.get_children())
    aba_atual = obter_aba_ativa()
    if not aba_atual:
        return

    conteudo = aba_atual.area_texto.get("1.0", tk.END)
    linhas = conteudo.split("\n")

    for idx, linha in enumerate(linhas, start=1):
        match_func = re.match(r"^\s*(def|function|void|int|double|String|char|class)\s+([a-zA-Z0-9_]+)", linha)
        if match_func:
            tipo, nome = match_func.groups()
            icone = "📦" if tipo == "class" else "ƒ"
            tree_outline.insert("", "end", text=f"{icone} {nome}", values=(idx,))


def ir_para_linha_outline(event=None):
    no_selecionado = tree_outline.focus()
    if not no_selecionado:
        return
    valores = tree_outline.item(no_selecionado, "values")
    if not valores:
        return

    num_linha = valores[0]
    aba = obter_aba_ativa()
    if not aba:
        return

    aba.area_texto.see(f"{num_linha}.0")
    aba.area_texto.mark_set("insert", f"{num_linha}.0")
    aba.area_texto.focus_set()
    atualizar_status_bar(aba)


# ------------------------------------------------------------
# ACTIVITY BAR / SIDEBAR
# ------------------------------------------------------------

def atualizar_botoes_activity():
    botoes = {
        "explorer": btn_act_explorer,
        "search": btn_act_search,
        "git": btn_act_git,
        "extensions": btn_act_extensions,
        "outline": btn_act_outline,
        "problems": btn_act_problems,
    }

    for nome, botao in botoes.items():
        if nome == painel_atual and sidebar_aberta:
            botao.config(bg="#37373d", fg="#ffffff")
        else:
            botao.config(bg="#333333", fg="#858585")


def alternar_painel_lateral(view_target):
    global sidebar_aberta, painel_atual

    if sidebar_aberta and painel_atual == view_target:
        painel_principal_split.forget(conteiner_tree)
        sidebar_aberta = False
        atualizar_botoes_activity()
        return

    if not sidebar_aberta:
        painel_principal_split.add(conteiner_tree, minsize=220, before=notebook)
        sidebar_aberta = True

    painel_atual = view_target

    tree_arquivos.pack_forget()
    tree_outline.pack_forget()
    tree_problemas.pack_forget()
    frame_busca.pack_forget()
    frame_git.pack_forget()
    frame_extensions.pack_forget()

    if view_target == "explorer":
        lbl_titulo_sidebar.config(text="  EXPLORADOR DE PROJETOS")
        tree_arquivos.pack(fill="both", expand=True, padx=2, pady=2)

    elif view_target == "search":
        lbl_titulo_sidebar.config(text="  LOCALIZAR E SUBSTITUIR")
        frame_busca.pack(fill="both", expand=True, padx=5, pady=5)

    elif view_target == "git":
        lbl_titulo_sidebar.config(text="  CONTROLE DE VERSÃO (GIT)")
        frame_git.pack(fill="both", expand=True, padx=5, pady=5)

    elif view_target == "extensions":
        lbl_titulo_sidebar.config(text="  EXTENSÕES / PLUGINS")
        frame_extensions.pack(fill="both", expand=True, padx=5, pady=5)

    elif view_target == "outline":
        lbl_titulo_sidebar.config(text="  ESTRUTURA DE CÓDIGO")
        tree_outline.pack(fill="both", expand=True, padx=2, pady=2)
        atualizar_outline()

    elif view_target == "problems":
        lbl_titulo_sidebar.config(text="  PROBLEMAS")
        tree_problemas.pack(fill="both", expand=True, padx=2, pady=2)

    atualizar_botoes_activity()


def mostrar_configuracoes():
    messagebox.showinfo(
        "Codex++",
        "Configurações da IDE:\n\n- Tema: VS Code Dark+\n- Tab Size: 4 Espaços\n- Indentação Automática: Ativada"
    )


def exibir_sobre():
    messagebox.showinfo(
        "Sobre o Codex++",
        "Codex++ ✦ Modern Polyglot IDE v1.9\n\n"
        "IDE multipropósito com suporte nativo a menus integrados, elevadores em tema escuro e personalização visual avançada.\n\n"
        "© 2026 Todos os direitos reservados."
    )


# ------------------------------------------------------------
# EDITOR E AÇÕES DE TEXTO
# ------------------------------------------------------------

def disparar_desfazer(event=None):
    editor = obter_editor_ativo()
    if editor:
        try:
            editor.edit_undo()
        except tk.TclError:
            pass
    return "break"


def disparar_refazer(event=None):
    editor = obter_editor_ativo()
    if editor:
        try:
            editor.edit_redo()
        except tk.TclError:
            pass
    return "break"


def disparar_recortar():
    editor = obter_editor_ativo()
    if editor:
        editor.event_generate("<<Cut>>")


def disparar_copiar():
    editor = obter_editor_ativo()
    if editor:
        editor.event_generate("<<Copy>>")


def disparar_colar():
    editor = obter_editor_ativo()
    if editor:
        editor.event_generate("<<Paste>>")


def disparar_selecionar_tudo(event=None):
    editor = obter_editor_ativo()
    if editor:
        editor.tag_add("sel", "1.0", "end-1c")
    return "break"


def fechar_aba_especifica(aba_frame=None):
    if not aba_frame:
        aba_frame = obter_aba_ativa()
    if not aba_frame:
        return

    if len(notebook.tabs()) > 1:
        notebook.forget(aba_frame)
    else:
        messagebox.showwarning("Codex++", "Você não pode fechar a única aba aberta!")


def mudar_linguagem_menu(lang):
    aba = obter_aba_ativa()
    if not aba:
        return
    aba.var_linguagem.set(lang)
    notebook.tab(aba, text=f" {aba.titulo_arquivo} ")
    colorir_codigo()


# ------------------------------------------------------------
# CRIAÇÃO DE ABA
# ------------------------------------------------------------

def criar_aba(titulo="Sem Título", conteudo="", linguagem="Python"):
    aba = ttk.Frame(notebook)
    aba.var_linguagem = tk.StringVar(value=linguagem)
    aba.titulo_arquivo = titulo

    barra_controle = tk.Frame(aba, bg="#1e1e1e", height=30)
    barra_controle.pack(fill="x", side="top")
    barra_controle.pack_propagate(False)

    tk.Frame(barra_controle, bg="#2d2d2d", height=1).pack(fill="x", side="bottom")

    conteiner_info = tk.Frame(barra_controle, bg="#1e1e1e")
    conteiner_info.pack(side="left", padx=10, pady=2)

    tk.Label(conteiner_info, text="Linguagem: ", bg="#1e1e1e", fg="#888888", font=("Segoe UI", 9)).pack(side="left")
    tk.Label(conteiner_info, textvariable=aba.var_linguagem, bg="#1e1e1e", fg="#4ec9b0", font=("Segoe UI", 9, "bold")).pack(side="left")

    btn_fechar = tk.Button(
        barra_controle, text="✕", bg="#1e1e1e", fg="#888888", activebackground="#c42b1c",
        activeforeground="#ffffff", relief="flat", font=("Segoe UI", 8), width=3, cursor="hand2",
        command=lambda: fechar_aba_especifica(aba)
    )
    btn_fechar.pack(side="right", padx=2, pady=2)

    btn_run = tk.Button(
        barra_controle, text="▶", bg="#0e639c", fg="#ffffff", activebackground="#1177bb",
        activeforeground="#ffffff", relief="flat", font=("Segoe UI", 10, "bold"), width=3, cursor="hand2",
        command=disparar_run
    )
    btn_run.pack(side="right", padx=2, pady=2)

    barra_status = tk.Frame(aba, bg="#252526", height=22)
    barra_status.pack(fill="x", side="bottom")
    barra_status.pack_propagate(False)

    lbl_status = tk.Label(barra_status, text="Lin 1, Col 1", bg="#252526", fg="#cccccc", font=("Consolas", 9))
    lbl_status.pack(side="right", padx=15)
    aba.lbl_status = lbl_status

    painel_inferior = tk.PanedWindow(aba, orient=tk.VERTICAL, bd=1, bg="#333333", sashwidth=5, sashrelief="flat")
    painel_inferior.pack(fill="both", expand=True, side="bottom")
    aba.painel_inferior = painel_inferior

    conteiner_editor = tk.Frame(painel_inferior, bg="#1e1e1e")

    txt_linhas = tk.Text(
        conteiner_editor, width=4, font=("Consolas", 11, "bold"), bg="#1e1e1e",
        fg="#858585", bd=0, highlightthickness=0, padx=5, state="disabled"
    )
    txt_linhas.pack(side="left", fill="y")
    aba.txt_linhas = txt_linhas

    scrollbar_editor = ttk.Scrollbar(conteiner_editor, style="Dark.Vertical.TScrollbar")
    scrollbar_editor.pack(side="right", fill="y")

    painel_texto_guias = tk.Frame(conteiner_editor, bg="#1e1e1e")
    painel_texto_guias.pack(side="left", expand=True, fill="both")

    canvas_guias = tk.Canvas(painel_texto_guias, bg="#1e1e1e", bd=0, highlightthickness=0)
    canvas_guias.place(x=0, y=0, relwidth=1.0, relheight=1.0)
    aba.canvas_guias = canvas_guias

    area_texto = tk.Text(
        painel_texto_guias, font=("Consolas", 11, "bold"), bg="#1e1e1e", fg="#d4d4d4",
        undo=True, maxundo=100, insertbackground="white", selectbackground="#264f78",
        selectforeground="#ffffff", bd=0, highlightthickness=0, yscrollcommand=scrollbar_editor.set
    )
    area_texto.place(x=5, y=0, relwidth=1.0, relheight=1.0)
    aba.area_texto = area_texto

    scrollbar_editor.config(command=lambda *args: sincronizar_rolagem(*args, aba_frame=aba))

    # Console / Terminal
    conteiner_console = tk.Frame(painel_inferior, bg="#1e1e1e")
    aba.conteiner_console = conteiner_console

    barra_cabecalho_console = tk.Frame(conteiner_console, bg="#252526", height=24)
    barra_cabecalho_console.pack(fill="x", side="top")
    barra_cabecalho_console.pack_propagate(False)

    tk.Label(barra_cabecalho_console, text="Terminal de Saída (Output)", bg="#252526", fg="#cccccc", font=("Consolas", 10, "bold"), anchor="w").pack(side="left", padx=8, fill="y")

    lbl_dica = tk.Label(barra_cabecalho_console, text="", bg="#252526", fg="#f44336", font=("Consolas", 9, "bold"), anchor="e")
    lbl_dica.pack(side="right", padx=8, fill="y")
    aba.lbl_dica = lbl_dica

    scrollbar_console = ttk.Scrollbar(conteiner_console, style="Dark.Vertical.TScrollbar")
    scrollbar_console.pack(side="right", fill="y")

    txt_console = tk.Text(
        conteiner_console, bg="#1e1e1e", fg="#d4d4d4", font=("Consolas", 10, "bold"),
        bd=0, highlightthickness=0, state="disabled", yscrollcommand=scrollbar_console.set
    )
    txt_console.pack(fill="both", expand=True, padx=5, pady=2)
    scrollbar_console.config(command=txt_console.yview)
    txt_console.tag_config("erro_critico", foreground="#f44336")
    aba.txt_console = txt_console

    painel_inferior.add(conteiner_editor, minsize=120)
    painel_inferior.add(conteiner_console, minsize=120)

    for token_tipo, configs in CORES_SINTAXE.items():
        estilo_fonte = ["Consolas", 11]
        if configs.get("bold"): estilo_fonte.append("bold")
        if configs.get("italic"): estilo_fonte.append("italic")
        area_texto.tag_config(token_tipo, foreground=configs["fg"], font=tuple(estilo_fonte))

    area_texto.bind("<KeyRelease>", lambda e: disparar_eventos(e, aba))
    area_texto.bind("<Return>", lambda e: auto_indentacao(e, aba))
    area_texto.bind("<KeyPress>", lambda e: ao_pressionar_tecla(e, aba))
    area_texto.bind("<BackSpace>", lambda e: ao_apagar_tecla(e, aba))
    area_texto.bind("<Button-1>", lambda e: janela.after(1, lambda: [sincronizar_rolagem_teclado(aba), atualizar_status_bar(aba)]))
    area_texto.bind("<MouseWheel>", lambda e: sincronizar_rolagem_mouse(e, aba))
    txt_linhas.bind("<MouseWheel>", lambda e: sincronizar_rolagem_mouse(e, aba))

    if conteudo:
        area_texto.insert(tk.END, conteudo)

    notebook.add(aba, text=f" {titulo} ")
    notebook.select(aba)

    def ajustar_terminal():
        try:
            altura = painel_inferior.winfo_height()
            if altura > 200:
                painel_inferior.sash_place(0, 0, int(altura * 0.70))
        except tk.TclError:
            pass

    janela.after(100, ajustar_terminal)
    atualizar_linhas_e_guias(aba)
    colorir_codigo()


# ------------------------------------------------------------
# OPERAÇÕES DE ARQUIVOS
# ------------------------------------------------------------

def novo_arquivo(event=None):
    criar_aba()
    return "break"


def abrir_arquivo(event=None):
    caminho = filedialog.askopenfilename(
        filetypes=[
            ("Todos os Arquivos", "*.*"), ("Python", "*.py"),
            ("JavaScript", "*.js"), ("HTML", "*.html"),
            ("CSS", "*.css"), ("C++", "*.cpp"), ("Java", "*.java")
        ]
    )

    if caminho:
        try:
            with open(caminho, "r", encoding="utf-8") as arquivo:
                conteudo_lido = arquivo.read()

            nome_arquivo = os.path.basename(caminho)
            criar_aba(titulo=nome_arquivo, conteudo=conteudo_lido, linguagem=detectar_linguagem(caminho))
        except Exception as e:
            messagebox.showerror("Codex++", f"Não foi possível abrir o arquivo:\n{e}")

    return "break"


def salvar_arquivo(event=None):
    aba = obter_aba_ativa()
    if not aba:
        return "break"

    lang_atual = aba.var_linguagem.get()
    extensao_padrao = LINGUAGENS.get(lang_atual, {"ext": ".txt"})["ext"]

    caminho = filedialog.asksaveasfilename(
        defaultextension=extensao_padrao,
        filetypes=[(f"Arquivos {lang_atual}", f"*{extensao_padrao}"), ("Todos os Arquivos", "*.*")]
    )

    if caminho:
        try:
            texto = aba.area_texto.get("1.0", tk.END)
            with open(caminho, "w", encoding="utf-8") as arquivo:
                arquivo.write(texto)

            nome_arquivo = os.path.basename(caminho)
            aba.titulo_arquivo = nome_arquivo
            notebook.tab(aba, text=f" {nome_arquivo} ")
        except Exception as e:
            messagebox.showerror("Codex++", f"Não foi possível salvar:\n{e}")

    return "break"


# ------------------------------------------------------------
# JANELA PRINCIPAL
# ------------------------------------------------------------

def caminho_recurso(nome_arquivo):
    """
    Resolve o caminho de um arquivo (ex.: o ícone) tanto ao rodar
    'python main.py' diretamente quanto quando o programa está
    empacotado em um .exe pelo PyInstaller com --onefile.

    No modo --onefile, o PyInstaller extrai os arquivos incluídos via
    --add-data para uma pasta temporária em tempo de execução, cujo
    caminho fica disponível em sys._MEIPASS. Sem isso, um caminho
    relativo simples ("codex++.ico") não é encontrado dentro do .exe.
    """
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base_path, nome_arquivo)


janela = tk.Tk()
janela.title("Codex++ ✦ Modern Polyglot IDE v1.9")

# Ícone do programa
try:
    janela.iconbitmap(caminho_recurso("codex++.ico"))
except tk.TclError:
    pass  # segue sem travar caso o arquivo não seja encontrado

janela.geometry("1200x850")
janela.minsize(900, 600)
janela.configure(bg="#1e1e1e")

# 1. Oculta a moldura e a barra de título nativas do sistema
janela.overrideredirect(True)

# 1.1. Garante que o ícone continue aparecendo na barra de tarefas
#      (overrideredirect por padrão esconde a janela da barra de tarefas)
garantir_icone_na_barra_de_tarefas(janela)

# 2. Cria a barra de título customizada com a cor da barra lateral (#333333)
barra_titulo_custom = tk.Frame(janela, bg="#333333", height=30)
barra_titulo_custom.pack(side="top", fill="x")
barra_titulo_custom.pack_propagate(False)

# Ícone e Título
lbl_titulo = tk.Label(
    barra_titulo_custom, 
    text=" Codex++ ✦ Modern Polyglot IDE v1.9", 
    bg="#333333", fg="#cccccc", font=("Segoe UI", 9)
)
lbl_titulo.pack(side="left", padx=8)

# Botões de controle da janela (Minimizar, Maximizar/Restaurar, Fechar)
btn_fechar_janela = tk.Button(
    barra_titulo_custom, text="✕", bg="#333333", fg="#ffffff",
    activebackground="#c42b1c", activeforeground="#ffffff",
    relief="flat", bd=0, width=4, command=janela.destroy
)
btn_fechar_janela.pack(side="right", fill="y")

# Guarda o estado de maximização e a geometria anterior para poder restaurar
janela._maximizada = False
janela._geometria_anterior = "1200x850+100+50"

def obter_area_util_da_tela():
    """
    Retorna (largura, altura, x, y) da área ÚTIL da tela, ou seja,
    descontando a barra de tarefas do Windows. Isso evita que a janela
    maximizada cubra a barra de tarefas.
    Em sistemas que não sejam Windows, cai de volta para o tamanho
    cheio da tela (winfo_screenwidth/height).
    """
    if sys.platform == "win32":
        try:
            import ctypes

            class RECT(ctypes.Structure):
                _fields_ = [
                    ("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)
                ]

            SPI_GETWORKAREA = 0x0030
            area_trabalho = RECT()
            ctypes.windll.user32.SystemParametersInfoW(
                SPI_GETWORKAREA, 0, ctypes.byref(area_trabalho), 0
            )
            largura = area_trabalho.right - area_trabalho.left
            altura = area_trabalho.bottom - area_trabalho.top
            return largura, altura, area_trabalho.left, area_trabalho.top
        except Exception:
            pass

    return janela.winfo_screenwidth(), janela.winfo_screenheight(), 0, 0


def alternar_maximizar_janela():
    if janela._maximizada:
        # Restaura o tamanho/posição que a janela tinha antes de maximizar
        janela.geometry(janela._geometria_anterior)
        janela._maximizada = False
        btn_maximizar.config(text="❐")
    else:
        # Guarda a geometria atual e ocupa a área útil da tela
        # (sem cobrir a barra de tarefas)
        janela._geometria_anterior = janela.geometry()
        largura, altura, x, y = obter_area_util_da_tela()
        janela.geometry(f"{largura}x{altura}+{x}+{y}")
        janela._maximizada = True
        btn_maximizar.config(text="🗗")

btn_maximizar = tk.Button(
    barra_titulo_custom, text="❐", bg="#333333", fg="#ffffff",
    activebackground="#37373d", activeforeground="#ffffff",
    relief="flat", bd=0, width=4, font=("Segoe UI Symbol", 9),
    command=alternar_maximizar_janela
)
btn_maximizar.pack(side="right", fill="y")

def minimizacao_custom():
    janela.update_idletasks()
    janela.overrideredirect(False)
    janela.iconify()

btn_minimizar = tk.Button(
    barra_titulo_custom, text="─", bg="#333333", fg="#ffffff",
    activebackground="#37373d", activeforeground="#ffffff",
    relief="flat", bd=0, width=4, command=minimizacao_custom
)
btn_minimizar.pack(side="right", fill="y")

# 3. Lógica para arrastar a janela ao clicar na barra de título
def iniciar_arraste(event):
    # Se a janela estiver maximizada, restaura o tamanho normal antes de
    # arrastar (mesmo comportamento do VS Code / Windows)
    if janela._maximizada:
        alternar_maximizar_janela()
    janela._x_drag = event.x
    janela._y_drag = event.y

def executar_arraste(event):
    x = janela.winfo_pointerx() - janela._x_drag
    y = janela.winfo_pointery() - janela._y_drag
    janela.geometry(f"+{x}+{y}")

barra_titulo_custom.bind("<Button-1>", iniciar_arraste)
barra_titulo_custom.bind("<B1-Motion>", executar_arraste)
barra_titulo_custom.bind("<Double-Button-1>", lambda e: alternar_maximizar_janela())
lbl_titulo.bind("<Button-1>", iniciar_arraste)
lbl_titulo.bind("<B1-Motion>", executar_arraste)
lbl_titulo.bind("<Double-Button-1>", lambda e: alternar_maximizar_janela())

# Restaura o overrideredirect caso a janela volte de um estado minimizado
def restaurar_foco(event):
    if not janela.overrideredirect():
        janela.overrideredirect(True)

janela.bind("<FocusIn>", restaurar_foco)


def caixa_mensagem_escura(titulo, mensagem, tipo="info"):
    """
    Exibe uma janela de mensagem personalizada no tema escuro (#1e1e1e / #333333).
    tipo: 'info', 'warning', 'error', ou 'yesno'
    Retorna True/False para 'yesno', e True para os outros tipos.
    """
    dlg = tk.Toplevel(janela)
    dlg.configure(bg="#1e1e1e")
    dlg.overrideredirect(True)
    dlg.transient(janela)
    dlg.grab_set()

    # Centraliza em relação à janela principal
    dlg.geometry("380x180")
    janela.update_idletasks()
    x = janela.winfo_x() + (janela.winfo_width() // 2) - 190
    y = janela.winfo_y() + (janela.winfo_height() // 2) - 90
    dlg.geometry(f"+{x}+{y}")

    # Barra de título da mensagem
    barra = tk.Frame(dlg, bg="#333333", height=28)
    barra.pack(side="top", fill="x")
    barra.pack_propagate(False)

    lbl_t = tk.Label(barra, text=titulo, bg="#333333", fg="#cccccc", font=("Segoe UI", 9, "bold"))
    lbl_t.pack(side="left", padx=10)

    # Cores de destaque conforme o tipo de alerta
    cores_icone = {
        "info": "#007acc",
        "warning": "#d7ba7d",
        "error": "#f44747",
        "yesno": "#007acc"
    }
    cor_destaque = cores_icone.get(tipo, "#007acc")

    # Borda visual colorida
    borda_topo = tk.Frame(dlg, bg=cor_destaque, height=2)
    borda_topo.pack(side="top", fill="x")

    # Conteúdo da Mensagem
    container = tk.Frame(dlg, bg="#1e1e1e", padx=15, pady=15)
    container.pack(expand=True, fill="both")

    lbl_msg = tk.Label(
        container, text=mensagem, bg="#1e1e1e", fg="#d4d4d4",
        font=("Segoe UI", 9), wraplength=340, justify="left"
    )
    lbl_msg.pack(expand=True, anchor="w")

    # Botões
    area_botoes = tk.Frame(dlg, bg="#1e1e1e", pady=10)
    area_botoes.pack(side="bottom", fill="x")

    resposta = {"valor": False}

    def fechar(val):
        resposta["valor"] = val
        dlg.destroy()

    if tipo == "yesno":
        btn_sim = tk.Button(
            area_botoes, text="Sim", bg="#007acc", fg="#ffffff",
            activebackground="#005999", activeforeground="#ffffff",
            relief="flat", bd=0, width=10, command=lambda: fechar(True)
        )
        btn_sim.pack(side="right", padx=(5, 15))

        btn_nao = tk.Button(
            area_botoes, text="Não", bg="#333333", fg="#cccccc",
            activebackground="#3e3e42", activeforeground="#ffffff",
            relief="flat", bd=0, width=10, command=lambda: fechar(False)
        )
        btn_nao.pack(side="right", padx=5)
    else:
        btn_ok = tk.Button(
            area_botoes, text="OK", bg="#007acc", fg="#ffffff",
            activebackground="#005999", activeforeground="#ffffff",
            relief="flat", bd=0, width=10, command=lambda: fechar(True)
        )
        btn_ok.pack(side="right", padx=15)

    dlg.wait_window()
    return resposta["valor"]


# ------------------------------------------------------------
# ESTILIZAÇÃO TTK (INCLUINDO ELEVADORES/SCROLLBARS ESCUROS)
# ------------------------------------------------------------

estilo = ttk.Style()
estilo.theme_use("default")

# Configuração das barras de rolagem/elevadores no Tema Escuro
estilo.configure(
    "Dark.Vertical.TScrollbar",
    background="#3e3e42",
    troughcolor="#1e1e1e",
    bordercolor="#1e1e1e",
    arrowcolor="#888888",
    relief="flat"
)
estilo.map(
    "Dark.Vertical.TScrollbar",
    background=[("active", "#4f4f54"), ("pressed", "#007acc")]
)

estilo.configure("TNotebook", background="#1e1e1e", borderwidth=0)
estilo.configure("TNotebook.Tab", background="#2d2d2d", foreground="#999999", borderwidth=1, bordercolor="#1e1e1e", padding=(12, 5), font=("Segoe UI", 9))
estilo.map("TNotebook.Tab", background=[("selected", "#1e1e1e")], foreground=[("selected", "#ffffff")], bordercolor=[("selected", "#007acc")])

estilo.configure("Treeview", background="#252526", foreground="#d4d4d4", fieldbackground="#252526", font=("Consolas", 10), rowheight=23)
estilo.map("Treeview", background=[("selected", "#37373d")], foreground=[("selected", "#ffffff")])


# ------------------------------------------------------------
# BARRA DE MENU NA COR DA BARRA LATERAL (#333333)
# ------------------------------------------------------------

MENU_BG = "#2d2d2d"
MENU_FG = "#ffffff"
MENU_ACTIVE_BG = "#37373d"
MENU_ACTIVE_FG = "#ffffff"
MENU_DISABLED_FG = "#666666"

menu_kwargs = {
    "tearoff": 0,
    "bg": MENU_BG,
    "fg": MENU_FG,
    "activebackground": MENU_ACTIVE_BG,
    "activeforeground": MENU_ACTIVE_FG,
    "disabledforeground": MENU_DISABLED_FG,
    "borderwidth": 1,
    "relief": "flat",
    "font": ("Segoe UI", 9)
}

# Barra de menus com a mesma cor da Activity Bar (#333333)
barra_menu_frame = tk.Frame(janela, bg="#333333")
barra_menu_frame.pack(side="top", fill="x")

def exibir_menu(mb, menu):
    x = mb.winfo_rootx()
    y = mb.winfo_rooty() + mb.winfo_height()
    menu.post(x, y)

def criar_menu_item(parent_frame, texto):
    mb = tk.Menubutton(
        parent_frame, text=texto, bg="#333333", fg="#cccccc",
        activebackground="#37373d", activeforeground="#ffffff",
        relief="flat", font=("Segoe UI", 9), padx=8, pady=3
    )
    mb.pack(side="left")
    
    menu = tk.Menu(mb, **menu_kwargs)
    mb.config(menu=menu)
    mb.bind("<Button-1>", lambda event: exibir_menu(mb, menu))
    
    return menu

# Menu Arquivo
menu_arquivo = criar_menu_item(barra_menu_frame, "Arquivo")
menu_arquivo.add_command(label="Novo", accelerator="Ctrl+N", command=novo_arquivo)
menu_arquivo.add_command(label="Abrir...", accelerator="Ctrl+O", command=abrir_arquivo)
menu_arquivo.add_command(label="Abrir Pasta de Projeto...", command=abrir_pasta_projeto)
menu_arquivo.add_command(label="Salvar", accelerator="Ctrl+S", command=salvar_arquivo)
menu_arquivo.add_separator()
menu_arquivo.add_command(label="Fechar Aba", accelerator="Ctrl+W", command=fechar_aba_especifica)
menu_arquivo.add_separator()
menu_arquivo.add_command(label="Sair", command=janela.quit)

# Menu Editar
menu_editar = criar_menu_item(barra_menu_frame, "Editar")
menu_editar.add_command(label="Desfazer", accelerator="Ctrl+Z", command=disparar_desfazer)
menu_editar.add_command(label="Refazer", accelerator="Ctrl+Y", command=disparar_refazer)
menu_editar.add_separator()
menu_editar.add_command(label="Recortar", accelerator="Ctrl+X", command=disparar_recortar)
menu_editar.add_command(label="Copiar", accelerator="Ctrl+C", command=disparar_copiar)
menu_editar.add_command(label="Colar", accelerator="Ctrl+V", command=disparar_colar)
menu_editar.add_separator()
menu_editar.add_command(label="Selecionar Tudo", accelerator="Ctrl+A", command=disparar_selecionar_tudo)

# Menu Exibir
menu_exibir = criar_menu_item(barra_menu_frame, "Exibir")
menu_exibir.add_command(label="Explorador", command=lambda: alternar_painel_lateral("explorer"))
menu_exibir.add_command(label="Busca", command=lambda: alternar_painel_lateral("search"))
menu_exibir.add_command(label="Git", command=lambda: alternar_painel_lateral("git"))
menu_exibir.add_command(label="Extensões", command=lambda: alternar_painel_lateral("extensions"))
menu_exibir.add_command(label="Outline", command=lambda: alternar_painel_lateral("outline"))
menu_exibir.add_command(label="Problemas", command=lambda: alternar_painel_lateral("problems"))

# Menu Run
menu_run = criar_menu_item(barra_menu_frame, "Run")
menu_run.add_command(label="Run", accelerator="F5", command=disparar_run)
menu_run.add_command(label="Pause", command=disparar_pausa)
menu_run.add_command(label="Stop", accelerator="Shift+F5", command=disparar_parar)
menu_run.add_separator()
menu_run.add_command(label="Verificar Erros", accelerator="F7", command=verificar_erros)
menu_run.add_command(label="Limpar Console", command=limpar_console)

# Menu Linguagem
menu_linguagem = criar_menu_item(barra_menu_frame, "Linguagem")
for lang in LINGUAGENS:
    menu_linguagem.add_command(label=lang, command=lambda l=lang: mudar_linguagem_menu(l))

# Menu Ajuda
menu_ajuda = criar_menu_item(barra_menu_frame, "Ajuda")
menu_ajuda.add_command(label="Sobre", command=exibir_sobre)


# ------------------------------------------------------------
# CONTAINER GLOBAL E ACTIVITY BAR
# ------------------------------------------------------------

conteiner_global = tk.Frame(janela, bg="#1e1e1e")
conteiner_global.pack(fill="both", expand=True)

activity_bar = tk.Frame(conteiner_global, bg="#333333", width=52)
activity_bar.pack(side="left", fill="y")
activity_bar.pack_propagate(False)

def criar_botao_activity(simbolo, comando, tooltip):
    botao = tk.Button(
        activity_bar, text=simbolo, bg="#333333", fg="#858585", activebackground="#37373d",
        activeforeground="#ffffff", relief="flat", bd=0, font=("Segoe UI Symbol", 14), cursor="hand2", command=comando
    )
    botao.pack(fill="x", ipady=6)
    return botao


# ------------------------------------------------------------
# SPLIT PRINCIPAL
# ------------------------------------------------------------

painel_principal_split = tk.PanedWindow(conteiner_global, orient=tk.HORIZONTAL, bd=1, bg="#333333", sashwidth=4, sashrelief="flat")
painel_principal_split.pack(fill="both", expand=True, side="right")

conteiner_tree = tk.Frame(painel_principal_split, bg="#252526", width=250)

lbl_titulo_sidebar = tk.Label(
    conteiner_tree, text="  EXPLORADOR DE PROJETOS", bg="#2d2d2d",
    fg="#cccccc", font=("Consolas", 9, "bold"), anchor="w", height=2
)
lbl_titulo_sidebar.pack(fill="x", side="top")


# ------------------------------------------------------------
# PAINÉIS DA BARRA LATERAL
# ------------------------------------------------------------

# 1. Explorador
tree_arquivos = ttk.Treeview(conteiner_tree, show="tree", selectmode="browse")
tree_arquivos.pack(fill="both", expand=True, padx=2, pady=2)

# 2. Localizar / Busca
frame_busca = tk.Frame(conteiner_tree, bg="#252526")
tk.Label(frame_busca, text="Localizar no Código:", bg="#252526", fg="#cccccc", font=("Segoe UI", 9)).pack(anchor="w", pady=2)
ent_busca = tk.Entry(frame_busca, bg="#1e1e1e", fg="#ffffff", insertbackground="white", relief="flat")
ent_busca.pack(fill="x", pady=5)
btn_exec_busca = tk.Button(frame_busca, text="Buscar", bg="#0e639c", fg="#ffffff", relief="flat", command=buscar_texto_no_editor)
btn_exec_busca.pack(fill="x", pady=2)
lbl_status_busca = tk.Label(frame_busca, text="", bg="#252526", fg="#888888", font=("Segoe UI", 8))
lbl_status_busca.pack(anchor="w", pady=5)

# 3. Git / Controle de Versão
frame_git = tk.Frame(conteiner_tree, bg="#252526")
tk.Label(frame_git, text="Repositório Ativo: NENHUM", bg="#252526", fg="#888888", font=("Segoe UI", 8)).pack(anchor="w", pady=5)
btn_git_init = tk.Button(frame_git, text="Inicializar Git", bg="#37373d", fg="#ffffff", relief="flat")
btn_git_init.pack(fill="x", pady=2)

# 4. Extensões
frame_extensions = tk.Frame(conteiner_tree, bg="#252526")
tk.Label(frame_extensions, text="Extensões Instaladas:", bg="#252526", fg="#cccccc", font=("Segoe UI", 9)).pack(anchor="w", pady=5)
for ext in ["Pygments Syntax Engine", "Python Linter", "Node.js Runner"]:
    tk.Label(frame_extensions, text=f"• {ext}", bg="#252526", fg="#4ec9b0", font=("Segoe UI", 8)).pack(anchor="w", pady=2)

# 5. Outline
tree_outline = ttk.Treeview(conteiner_tree, show="tree", selectmode="browse")

# 6. Problemas
tree_problemas = ttk.Treeview(conteiner_tree, columns=("linha", "coluna", "mensagem"), show="tree headings", selectmode="browse")
tree_problemas.heading("#0", text="Tipo")
tree_problemas.heading("linha", text="Linha")
tree_problemas.heading("coluna", text="Col.")
tree_problemas.heading("mensagem", text="Descrição")
tree_problemas.column("#0", width=70, stretch=False)
tree_problemas.column("linha", width=55, stretch=False)
tree_problemas.column("coluna", width=45, stretch=False)
tree_problemas.column("mensagem", width=350, stretch=True)


# ------------------------------------------------------------
# NOTEBOOK E MONTAGEM
# ------------------------------------------------------------

notebook = ttk.Notebook(painel_principal_split)
painel_principal_split.add(conteiner_tree, minsize=220)
painel_principal_split.add(notebook, minsize=450)


# ------------------------------------------------------------
# BOTÕES ACTIVITY BAR
# ------------------------------------------------------------

btn_act_explorer = criar_botao_activity("📁", lambda: alternar_painel_lateral("explorer"), "Explorador")
btn_act_search = criar_botao_activity("🔍", lambda: alternar_painel_lateral("search"), "Localizar")
btn_act_git = criar_botao_activity("🌿", lambda: alternar_painel_lateral("git"), "Controle de Versão")
btn_act_extensions = criar_botao_activity("🧩", lambda: alternar_painel_lateral("extensions"), "Extensões")
btn_act_outline = criar_botao_activity("≡", lambda: alternar_painel_lateral("outline"), "Outline")
btn_act_problems = criar_botao_activity("⚠", lambda: alternar_painel_lateral("problems"), "Problemas")

tk.Frame(activity_bar, bg="#444444", height=1).pack(fill="x", padx=8, pady=6)

btn_act_check = criar_botao_activity("✓", verificar_erros, "Verificar erros")
btn_act_run = criar_botao_activity("▶", disparar_run, "Executar")
btn_act_stop = criar_botao_activity("■", disparar_parar, "Parar")

tk.Frame(activity_bar, bg="#444444", height=1).pack(fill="x", padx=8, pady=6)

btn_act_settings = criar_botao_activity("⚙", mostrar_configuracoes, "Configurações")
btn_act_about = criar_botao_activity("ⓘ", exibir_sobre, "Sobre")


# ------------------------------------------------------------
# INICIALIZAÇÃO
# ------------------------------------------------------------

pasta_documentos = os.path.expanduser("~/Documents")
if not os.path.exists(pasta_documentos):
    pasta_documentos = os.getcwd()

no_documentos = tree_arquivos.insert("", "end", text="📁 Meus Documentos", open=False, values=(pasta_documentos,))
tree_arquivos.insert(no_documentos, "end", text="carregando...")

tree_arquivos.bind("<<TreeviewOpen>>", expandir_no_arvore)
tree_arquivos.bind("<Double-1>", duplo_clique_arvore)
tree_outline.bind("<Double-1>", ir_para_linha_outline)
tree_problemas.bind("<Double-1>", ir_para_problema)

# Atalhos de teclado
janela.bind("<F5>", lambda e: disparar_run())
janela.bind("<F7>", lambda e: verificar_erros())
janela.bind("<Shift-F5>", lambda e: disparar_parar())
janela.bind("<Control-n>", novo_arquivo)
janela.bind("<Control-o>", abrir_arquivo)
janela.bind("<Control-s>", salvar_arquivo)
janela.bind("<Control-w>", lambda e: fechar_aba_especifica())
janela.bind("<Control-a>", disparar_selecionar_tudo)
janela.bind("<Control-z>", disparar_desfazer)
janela.bind("<Control-y>", disparar_refazer)

criar_aba()
atualizar_botoes_activity()


# ------------------------------------------------------------
# BORDAS DE REDIMENSIONAMENTO
# ------------------------------------------------------------
# overrideredirect(True) remove as bordas nativas que permitiriam
# arrastar para redimensionar a janela. Como o Codex++ precisa continuar
# redimensionável, criamos 8 "alças" invisíveis (4 lados + 4 cantos).
# Elas são criadas por último, de propósito, para ficarem acima de todo
# o conteúdo já montado (caso contrário o painel principal cobriria as
# bordas e bloquearia os cliques de redimensionamento).

ESPESSURA_BORDA = 5
ESPESSURA_CANTO = 10

def iniciar_redimensionamento(event, direcao):
    if janela._maximizada:
        janela._redim_direcao = None
        return
    janela._redim_direcao = direcao
    janela._redim_x_inicial = event.x_root
    janela._redim_y_inicial = event.y_root
    janela._redim_largura_inicial = janela.winfo_width()
    janela._redim_altura_inicial = janela.winfo_height()
    janela._redim_x_janela_inicial = janela.winfo_x()
    janela._redim_y_janela_inicial = janela.winfo_y()

def executar_redimensionamento(event):
    direcao = getattr(janela, "_redim_direcao", None)
    if not direcao:
        return

    dx = event.x_root - janela._redim_x_inicial
    dy = event.y_root - janela._redim_y_inicial

    x = janela._redim_x_janela_inicial
    y = janela._redim_y_janela_inicial
    largura = janela._redim_largura_inicial
    altura = janela._redim_altura_inicial

    if "e" in direcao:
        largura = janela._redim_largura_inicial + dx
    if "s" in direcao:
        altura = janela._redim_altura_inicial + dy
    if "w" in direcao:
        largura = janela._redim_largura_inicial - dx
        x = janela._redim_x_janela_inicial + dx
    if "n" in direcao:
        altura = janela._redim_altura_inicial - dy
        y = janela._redim_y_janela_inicial + dy

    largura_min, altura_min = janela.minsize()
    largura = max(largura, largura_min)
    altura = max(altura, altura_min)

    janela.geometry(f"{largura}x{altura}+{x}+{y}")

def parar_redimensionamento(event):
    janela._redim_direcao = None

def criar_alca_redimensionamento(cursor, direcao, **opcoes_place):
    alca = tk.Frame(janela, bg="#1e1e1e", cursor=cursor)
    alca.place(**opcoes_place)
    alca.bind("<Button-1>", lambda e: iniciar_redimensionamento(e, direcao))
    alca.bind("<B1-Motion>", executar_redimensionamento)
    alca.bind("<ButtonRelease-1>", parar_redimensionamento)
    return alca

# Lados
criar_alca_redimensionamento("sb_v_double_arrow", "n", relx=0, rely=0, relwidth=1.0, height=ESPESSURA_BORDA)
criar_alca_redimensionamento("sb_v_double_arrow", "s", relx=0, rely=1.0, anchor="sw", relwidth=1.0, height=ESPESSURA_BORDA)
criar_alca_redimensionamento("sb_h_double_arrow", "w", relx=0, rely=0, relheight=1.0, width=ESPESSURA_BORDA)
criar_alca_redimensionamento("sb_h_double_arrow", "e", relx=1.0, rely=0, anchor="ne", relheight=1.0, width=ESPESSURA_BORDA)

# Cantos (criados por último para ficarem acima das alças de lado)
criar_alca_redimensionamento("size_nw_se", "nw", relx=0, rely=0, width=ESPESSURA_CANTO, height=ESPESSURA_CANTO)
criar_alca_redimensionamento("size_ne_sw", "ne", relx=1.0, rely=0, anchor="ne", width=ESPESSURA_CANTO, height=ESPESSURA_CANTO)
criar_alca_redimensionamento("size_ne_sw", "sw", relx=0, rely=1.0, anchor="sw", width=ESPESSURA_CANTO, height=ESPESSURA_CANTO)
criar_alca_redimensionamento("size_nw_se", "se", relx=1.0, rely=1.0, anchor="se", width=ESPESSURA_CANTO, height=ESPESSURA_CANTO)

janela.mainloop()