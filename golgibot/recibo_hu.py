from datetime import datetime
from pathlib import Path
from fpdf import FPDF
from fpdf.enums import XPos, YPos

LOGO_PADRAO = Path(__file__).with_name("assets") / "logo_hu.png"


def _wrap(pdf, texto, largura_max):
    """Quebra um texto em várias linhas para caber em 'largura_max' (mm),
    respeitando a fonte atualmente selecionada no PDF."""
    linhas, atual = [], ""
    for palavra in str(texto).split():
        teste = (atual + " " + palavra).strip()
        if pdf.get_string_width(teste) <= largura_max:
            atual = teste
        else:
            if atual:
                linhas.append(atual)
            atual = palavra
    if atual:
        linhas.append(atual)
    return linhas or [""]


class ReciboHU(FPDF):
    def __init__(self, dados, logo=LOGO_PADRAO, **kwargs):
        super().__init__(orientation="P", unit="mm", format="A4", **kwargs)
        self.dados = dados
        self.logo = logo

    def header(self):
        # ---- Logo no lugar do antigo "hu" ----
        if self.logo and Path(self.logo).is_file():
            # mantém a proporção da imagem (108x98 -> ~1.10)
            self.image(self.logo, x=5, y=9, w=17)
        else:
            self.set_xy(5, 10)
            self.set_font("Helvetica", "B", 22)
            self.cell(14, 12, "hu", border=0)

        # Dados do hospital
        self.set_xy(24, 9)
        self.set_font("Helvetica", "", 9)
        self.set_text_color(0, 0, 0)
        self.cell(0, 4, "Hospital Universitário da USP", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_x(24)
        self.set_font("Helvetica", "", 7.5)
        self.cell(0, 3.6, "Av. Pro. Lineu Prestes, 2565 - Cidade Universitária", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_x(24)
        self.cell(0, 3.6, "São Paulo/SP - Cep 05508-900  Fone: 3039-9200 - Fax: 3812-8004", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

        # Horario atual
        agora = datetime.now()
        data_formatada = agora.strftime("%d/%m/%Y %H:%M:%S")

        # Bloco "Sistema Apolo" à direita
        self.set_xy(150, 9)
        self.set_font("Helvetica", "", 7.5)
        self.multi_cell(
            50, 3.6,
            f"Sistema Apolo\nRel: SGM-001-V01\n{data_formatada}\nP\u00e1gina {self.page_no()} de {{nb}}",
            align="L",
        )

        self.set_line_width(0.4)
        self.line(5, 28, 205, 28)

        # ---- Título ----
        self.set_xy(10, 30)
        self.set_font("Helvetica", "B", 16)
        self.cell(0, 9, "Recibo de Baixa", align="C",
                  new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.line(5, 38, 205, 38)

    def footer(self):
        # ---------- Rodapé com assinaturas ----------
        assinaturas_y = 245

        def bloco(y, rotulo, texto_lines=None):
            self.set_line_width(0.3)
            self.line(5, y, 205, y)
            self.set_xy(5, y + 2)
            self.set_font("Helvetica", "B", 9)
            self.cell(40, 5, rotulo)
            if texto_lines:
                self.set_font("Helvetica", "", 7)
                for i, t in enumerate(texto_lines):
                    self.set_xy(55, y + 2 + i * 3.2)
                    self.cell(80, 3.2, t)

        bloco(assinaturas_y + 10, "Conferido Por")
        bloco(assinaturas_y + 23, "Liberado Por")
        bloco(assinaturas_y + 36, "Recebido Por")

    def gerar_pdf(self, caminho="recibo_baixa.pdf"):
        pdf = ReciboHU(self.dados, logo=self.logo)
        pdf.set_auto_page_break(auto=False)
        pdf.set_margins(5, 5, 5)
        cols = {
            "sgm":      (15, 12),
            "item":     (27, 50),
            "paciente": (80, 38),
            "unidade":  (118, 30),
            "produto":  (142, 22),
            "um":       (168, 14),
            "qtd":      (178, 20),
        }
        pdf.alias_nb_pages()

        def iniciar_pagina():
            pdf.add_page()
            pdf.set_text_color(0, 0, 0)

            # ---------- Bloco de informações ----------
            y = 41
            pdf.set_xy(15, y)
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(16, 5, "Loja:")
            pdf.set_font("Helvetica", "", 9)
            pdf.set_xy(26, y)
            pdf.cell(0, 5, "DISP CONTROLADO")
            pdf.set_xy(150, y)
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(0, 5, f"Nº Baixa: {self.dados['num_baixa']}", align="R")

            pdf.set_line_width(0.4)
            pdf.line(5, y + 6, 205, y + 6)

            for rotulo, chave in [("Solicitante:", "solicitante"),
                                ("Operador:", "operador"),
                                ("Tipo Baixa:", "tipo_baixa")]:
                y += (9 if rotulo == "Solicitante:" else 7)
                x = (7 if rotulo == "Operador:" else 5.5 if rotulo == "Solicitante:" else 5)
                pdf.set_xy(x, y)
                pdf.set_font("Helvetica", "B", 9)
                pdf.cell(24, 5, rotulo)
                pdf.set_font("Helvetica", "", 9)
                pdf.set_xy(26, y)
                pdf.cell(0, 5, self.dados[chave])

            pdf.set_line_width(0.4)
            pdf.line(5, 73, 205, 73)

            # ---------- Cabeçalho da tabela ----------
            y_head = 78
            pdf.set_font("Helvetica", "B", 8.5)
            pdf.set_xy(cols["sgm"][0], y_head)
            pdf.cell(cols["sgm"][1], 5, "SGM")
            pdf.set_xy(cols["item"][0], y_head)
            pdf.cell(cols["item"][1], 5, "Item")
            pdf.set_xy(cols["paciente"][0], y_head)
            pdf.cell(cols["paciente"][1], 5, "Paciente")
            pdf.set_xy(cols["unidade"][0], y_head - 4)
            pdf.cell(cols["unidade"][1], 5, "Unidade")
            pdf.set_xy(cols["unidade"][0], y_head)
            pdf.cell(cols["unidade"][1], 5, "Consumo")
            pdf.set_xy(cols["produto"][0], y_head)
            pdf.cell(cols["produto"][1], 5, "Produto")
            pdf.set_xy(cols["um"][0], y_head)
            pdf.cell(cols["um"][1], 5, "U.M.")
            pdf.set_xy(cols["qtd"][0], y_head)
            pdf.cell(cols["qtd"][1], 5, "Qtd", align="R")
            pdf.set_font("Helvetica", "", 8.5)

        iniciar_pagina()
        # ---------- Linhas (dinâmicas) ----------
        line_h = 3.8
        y_inicio = 85
        y_row = y_inicio

        for it in self.dados["itens"]:
            # quebra automática conforme a largura de cada coluna
            item_lines = _wrap(pdf, it.get("item", ""), cols["item"][1] - 2)
            paciente_lines = _wrap(pdf, it.get("paciente", ""), cols["paciente"][1] - 2)
            unid_lines = _wrap(pdf, it.get("unidade", ""), cols["unidade"][1] - 2)
            prod_lines = _wrap(pdf, it.get("produto", ""), cols["produto"][1] - 2)
            um_lines = _wrap(pdf, it.get("um", ""), cols["um"][1] - 2)

            linhas = max(len(item_lines), len(unid_lines), len(prod_lines), len(um_lines), len(paciente_lines))
            altura = linhas * line_h + 2.5
            if y_inicio + altura > 253:
                raise ValueError("Um item excede o espa\u00e7o dispon\u00edvel em uma p\u00e1gina do recibo.")
            if y_row + altura > 253:
                iniciar_pagina()
                y_row = y_inicio

            pdf.set_xy(cols["sgm"][0], y_row)
            pdf.cell(cols["sgm"][1], line_h, str(it.get("sgm", "")))

            for i, t in enumerate(item_lines):
                pdf.set_xy(cols["item"][0], y_row + i * line_h)
                pdf.cell(cols["item"][1], line_h, t)

            for i, t in enumerate(paciente_lines):
                pdf.set_xy(cols["paciente"][0], y_row + i * line_h)
                pdf.cell(cols["paciente"][1], line_h, t)

            for i, t in enumerate(unid_lines):
                pdf.set_xy(cols["unidade"][0], y_row + i * line_h)
                pdf.cell(cols["unidade"][1], line_h, t)

            for i, t in enumerate(prod_lines):
                pdf.set_xy(cols["produto"][0], y_row + i * line_h)
                pdf.cell(cols["produto"][1], line_h, t)

            for i, t in enumerate(um_lines):
                pdf.set_xy(cols["um"][0], y_row + i * line_h)
                pdf.cell(cols["um"][1], line_h, t)

            pdf.set_xy(cols["qtd"][0], y_row)
            pdf.cell(cols["qtd"][1], line_h, str(it.get("qtd", "")), align="R")

            y_row += altura

            pdf.set_line_width(0.1)
            pdf.line(26, y_row - 2, 205, y_row - 2)

        pdf.output(str(caminho))
        return caminho
