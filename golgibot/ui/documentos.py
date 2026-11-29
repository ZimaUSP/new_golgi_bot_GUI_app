from pathlib import Path
from tempfile import TemporaryDirectory
from tkinter import filedialog, messagebox

from golgibot.comunicacao.impressora import FILA_IMPRESSORA, imprimir_pdf


def processar_pdf(parent, nome, gerar, *, imprimir=False):
    """Salva o PDF no caminho escolhido ou o envia à fila de impressão."""
    if not imprimir:
        destino = filedialog.asksaveasfilename(
            parent=parent,
            initialfile=nome,
            defaultextension=".pdf",
            filetypes=[("Documento PDF", "*.pdf")],
        )
        if not destino:
            return
    try:
        if imprimir:
            with TemporaryDirectory(prefix="golgibot_pdf_") as pasta:
                arquivo = Path(pasta) / nome
                gerar(str(arquivo))
                protocolo = imprimir_pdf(arquivo)
            mensagem = f"PDF enviado à fila {FILA_IMPRESSORA}."
            if protocolo:
                mensagem += f"\n{protocolo}"
            messagebox.showinfo("Impressão solicitada", mensagem, parent=parent)
        else:
            gerar(destino)
            messagebox.showinfo("PDF salvo", destino, parent=parent)
    except Exception as erro:
        titulo = "Falha na impressão" if imprimir else "Falha ao salvar PDF"
        messagebox.showerror(titulo, str(erro), parent=parent)
