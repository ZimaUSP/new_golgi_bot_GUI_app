from pathlib import Path
import subprocess
import sys

FILA_IMPRESSORA = "ImpressoraRobo"


def imprimir_pdf(filepath):
    """Envia o PDF ao CUPS e retorna a identificação fornecida pelo lp."""
    if not sys.platform.startswith("linux"):
        raise RuntimeError("Salve o PDF e imprima pelo visualizador do sistema.")

    pdf = Path(filepath).resolve()
    if pdf.suffix.lower() != ".pdf" or not pdf.is_file():
        raise ValueError("O arquivo PDF a imprimir não foi encontrado.")

    try:
        resultado = subprocess.run(
            ["lp", "-d", FILA_IMPRESSORA, "--", str(pdf)],
            capture_output=True,
            text=True,
            errors="replace",
            check=True,
            timeout=10,
        )
    except FileNotFoundError as erro:
        raise RuntimeError("O comando lp está indisponível. Instale o pacote cups-client.") from erro
    except subprocess.CalledProcessError as erro:
        detalhe = (erro.stderr or erro.stdout or "").strip()
        raise RuntimeError(detalhe or f"O CUPS recusou o envio para {FILA_IMPRESSORA}.") from erro
    except subprocess.TimeoutExpired as erro:
        raise RuntimeError("O CUPS não respondeu a tempo. Confira a fila antes de tentar novamente.") from erro
    return resultado.stdout.strip()
