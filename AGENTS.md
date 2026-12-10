# Revisão de código antes da entrega

Em toda tarefa do Codex que criar, alterar ou remover código neste repositório, o agente principal deve chamar um subagente dedicado à revisão antes de responder ao usuário. Faça isso depois de implementar e verificar a mudança, inclusive quando ela for pequena. A regra se aplica ao agente principal. O revisor devolve seu parecer diretamente, sem delegar outra revisão.

## Como acionar o revisor

Crie um subagente com a função de revisor de código. Peça que siga os critérios abaixo e apenas leia os arquivos. Informe o objetivo da tarefa, o comportamento esperado, os arquivos ou commits envolvidos e as verificações já executadas. Inclua arquivos novos e alterações já preparadas para commit. Se houver edições anteriores do usuário nos mesmos arquivos, identifique quais trechos pertencem à tarefa.

## Critérios do revisor

- Confira a implementação e seus chamadores. Procure regressões, entradas de limite e caminhos de erro que produzam resultados incorretos. Quando pertinente, confira o que acontece se uma operação de estoque, dispensação ou comunicação com o equipamento falhar parcialmente ou for repetida.
- Antes de sugerir modularização, procure a mesma regra nos módulos relacionados. Indique os dois locais e explique o que poderia divergir se um deles mudasse. Recomende reaproveitar uma função ou componente quando os comportamentos precisarem evoluir juntos. Semelhança visual ou sintática, por si só, é insuficiente.
- Verifique se as validações executadas cobrem os comportamentos alterados. Para uma lacuna relevante, descreva o cenário e o resultado esperado.
- Ordene os achados por impacto. Para cada um, dê arquivo e linha, condição em que ocorre, consequência e correção sugerida. Se nenhum problema concreto for encontrado, diga isso e registre eventuais limites da revisão.

## Fechamento pelo agente principal

Aguarde o parecer, confira os achados no código e corrija os problemas confirmados dentro do escopo. Depois de uma correção, execute as verificações afetadas e peça ao revisor que confira os trechos corrigidos. Na entrega, resuma o resultado e qualquer pendência relevante. Se a ferramenta de subagentes estiver indisponível, faça a revisão pelos mesmos critérios e informe que ela foi feita pelo próprio agente principal.

# Projeto de modernização da interface gráfica do GolgiBot

## Contexto

O GolgiBot é um sistema automatizado de dispensação de medicamentos desenvolvido para o Hospital Universitário da Universidade de São Paulo (HU-USP).

A interface gráfica é desenvolvida em Python, utilizando CustomTkinter e Tkinter. A aplicação já possui funcionalidades implementadas e operacionais, mas precisa passar por uma modernização visual e estrutural.

O objetivo é transformar a interface atual em uma aplicação desktop moderna, profissional, minimalista, consistente e adequada ao ambiente hospitalar.

## Diretrizes gerais

- Manter Python, CustomTkinter e Tkinter como tecnologias principais.
- Não migrar para React, aplicações web, Electron ou outros frameworks gráficos.
- Preservar todas as funcionalidades existentes.
- Preservar regras de negócio, permissões, validações, comunicação com o equipamento e operações de banco de dados.
- Separar, sempre que possível, a lógica de apresentação da lógica de negócio.
- Priorizar componentes gráficos reutilizáveis.
- Centralizar cores, fontes, espaçamentos e configurações visuais.
- Evitar duplicação de código.
- Utilizar layouts adaptáveis a diferentes resoluções.
- Considerar que a aplicação será executada em um computador Labrador com Linux e recursos computacionais limitados.
- Priorizar legibilidade, acessibilidade, navegação por teclado e facilidade de operação.
- Não depender de serviços externos ou conexão com a internet para carregar recursos visuais.
- Evitar animações e efeitos gráficos que comprometam o desempenho.
- Não introduzir alterações funcionais não solicitadas.

## Estilo visual desejado

A interface deverá seguir uma estética de software hospitalar moderno, utilizando:

- Fundo claro levemente acinzentado.
- Azul institucional como cor primária.
- Superfícies brancas.
- Bordas discretas.
- Cantos moderadamente arredondados.
- Ícones minimalistas.
- Tipografia consistente.
- Espaçamentos equilibrados.
- Hierarquia visual clara.
- Cores semânticas para sucesso, atenção e erro.

## Metodologia de implementação

A modernização será realizada em etapas independentes. Execute apenas a etapa solicitada em cada prompt.

Antes de modificar arquivos, analise a implementação existente e identifique os componentes que podem ser reaproveitados.

Ao concluir cada etapa, apresente:

1. Resumo das alterações realizadas.
2. Arquivos criados e modificados.
3. Decisões de arquitetura tomadas.
4. Limitações ou problemas encontrados.

Não avance automaticamente para as próximas etapas. Não execute commits sem autorização.

Sempre que possível, valide que a aplicação continua funcionando após cada alteração. Utilize exclusivamente dados fictícios e equipamentos simulados nos testes automatizados.
