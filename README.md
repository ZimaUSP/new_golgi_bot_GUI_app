# GolgiBot

## Windows (PowerShell)

Use Python 3.11 com Tcl/Tk. Na pasta do repositório, confirme que `python -m tkinter` abre uma janela, feche-a e execute os comandos de instalação.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Execute o comando de cada aplicativo que quiser abrir. Para usar a API com a interface de prescrição, mantenha a API em outro terminal.

```powershell
.\.venv\Scripts\python.exe main.py
.\.venv\Scripts\python.exe api.py
.\.venv\Scripts\python.exe prescricao.py
```

## Linux (Debian/Ubuntu)

Use Python 3.11 ou superior. Em uma sessão gráfica, na pasta do repositório, execute:

```bash
sudo apt update
sudo apt install python3 python3-venv python3-tk
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Execute o comando de cada aplicativo que quiser abrir. Para usar a API com a interface de prescrição, mantenha a API em outro terminal.

```bash
.venv/bin/python main.py
.venv/bin/python api.py
.venv/bin/python prescricao.py
```

Se quiser instalar as dependências e adicionar um atalho ao menu de aplicativos, execute `bash install.sh` na pasta do repositório. O atalho aponta para essa pasta. `bash uninstall.sh` remove o atalho.

## Atualizar uma instalação existente

Execute novamente o comando `pip install -r requirements.txt` usando o Python da `.venv`, conforme o exemplo do seu sistema acima. Esse comando instala o CustomTkinter para o GolgiBot e o simulador de prescrição.

Em telas pequenas, use a roda do mouse para percorrer os formulários. No estoque, use a barra horizontal da matriz ou **Shift + roda do mouse** para ver as demais colunas.

## Galeria de componentes

Na raiz do repositório, com a `.venv` ativada, execute:

```bash
python -m ui.component_gallery
```

A galeria abre uma janela independente com dados fictícios. Use Tab e Enter para testar a navegação por teclado, valide os campos, abra o diálogo de confirmação e clique nos cabeçalhos para ordenar a tabela.

## Modo de demonstração

O GolgiBot usa o banco operacional `golgibot.db` por padrão e autentica as contas já cadastradas. Para exibir as credenciais de teste e o botão de preparação de dados fictícios na tela de login, inicie o aplicativo com `GOLGI_DEMO=1`.

```bash
GOLGI_DEMO=1 .venv/bin/python main.py
```

```powershell
$env:GOLGI_DEMO = "1"
.\.venv\Scripts\python.exe main.py
Remove-Item Env:GOLGI_DEMO
```

O modo de demonstração usa o arquivo separado `golgibot-demo.db`. Para enviar prescrições simuladas, inicie também `prescricao.py` com `GOLGI_DEMO=1`. O simulador usa a API quando ela confirma o mesmo modo. Se a API estiver indisponível ou em modo operacional, o simulador usa a base local de demonstração. Para compartilhar a mesma base via API, inicie `api.py` com `GOLGI_DEMO=1`.

## Endereço da API

A API inicia em `http://127.0.0.1:5000`. Se a interface de prescrição precisar acessar outro endereço, defina `GOLGI_API_URL` no terminal antes de iniciar `prescricao.py`.

```powershell
$env:GOLGI_API_URL = "http://127.0.0.1:5000"
```

```bash
export GOLGI_API_URL="http://127.0.0.1:5000"
```

## Dimensões da matriz do dispensador

A matriz usa `stock_grid_rows` e `stock_grid_columns` da tabela de configurações `settings` quando definidos. Instalações sem esses valores usam a grade original de 10 linhas e 20 colunas. Posições já cadastradas ou calibradas continuam visíveis mesmo quando ficam fora desses limites. A configuração da grade não cria nem altera coordenadas de calibração.

## Configurar a impressora Wi-Fi na Labrador (Debian)

1. Conecte a impressora e a Labrador à mesma rede local. Use a banda de 2,4 GHz caso a impressora não suporte 5 GHz. Anote o endereço IP da impressora, disponível no painel ou na página de configuração de rede dela.
2. Instale o CUPS e os utilitários de impressão. O pacote `hplip` faz parte da configuração usada com a impressora HP da Labrador.

   ```bash
   sudo apt update
   sudo apt install cups cups-client hplip
   sudo systemctl enable --now cups
   ```

3. Cadastre a impressora diretamente pelo IPP e defina a fila padrão. Troque `192.168.1.50` pelo IP que você anotou. Mantenha o nome `ImpressoraRobo`, que a interface usa ao enviar PDFs.

   ```bash
   sudo lpadmin -p ImpressoraRobo -E -v ipp://192.168.1.50/ipp/print -m everywhere
   sudo lpadmin -d ImpressoraRobo
   lpstat -p ImpressoraRobo -d
   ```

4. Envie uma página de teste e confira a fila. O retorno de `lp` confirma o envio ao CUPS. Verifique também se a folha saiu na impressora.

   ```bash
   printf '%s\n' 'Teste de impressao do GolgiBot' | lp -d ImpressoraRobo
   lpstat -o ImpressoraRobo
   ```

Na interface, abra uma prescrição e selecione **Relatórios da dispensação → Recibo institucional HU**. Use **Salvar PDF** para gerar o arquivo ou **Imprimir** para enviá-lo à fila da Labrador. A tela **Relatórios e rastreabilidade** também permite salvar ou imprimir o PDF filtrado. No Windows, salve o PDF e imprima pelo visualizador.

[Comandos de impressão do CUPS](https://www.cups.org/doc/man-lp.html)
