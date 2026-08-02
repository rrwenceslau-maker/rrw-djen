# Suíte PPS — Análise do modelo de referência e projeto de arquitetura

> Documento de projeto. Base: leitura do *Manual do Usuário — Ferramentas InvistoDireito®, v1.0, maio/2026*
> (documento marcado como confidencial; usado aqui apenas como mapa funcional, ver §9).

---

## 1. Leitura do documento — o que o produto faz

O manual descreve **seis aplicações web que rodam inteiramente no navegador** (sem servidor, sem
banco de dados), voltadas ao consultor de Planejamento Patrimonial e Sucessório. O estado é volátil:
compartilhado entre abas na mesma sessão ("auto-sync") e persistido por **download/upload de JSON**.
Cada ferramenta produz um **entregável** (PDF ou PPTX) com a marca do assinante.

### Mapa funcional

| # | Ferramenta | Natureza real | Entrada | Saída |
|---|---|---|---|---|
| 1 | Guia de Reunião | Catálogo + carrinho | Nicho do cliente, produtos selecionados | PDF de proposta, JSON |
| 2 | Simulador Tributário PF × Holding | **Motor de cálculo** | Carteira de imóveis, ano-cenário, parâmetros | PDF com memória de cálculo + gráfico, JSON |
| 3 | Comparador JCP × Dividendos | **Motor de cálculo** | Lucro, PL, TJLP, participação do sócio | PDF comparativo com recomendação, JSON |
| 4 | Calculadora de Precificação | Motor de custeio | Profissionais, despesas fixas, atividades, margem | PDF de proposta, JSON |
| 5 | Genograma Financeiro Sucessório | **Motor jurídico** (o mais complexo) | Família até 4 gerações, bens, plano de partilha | PDF de parecer multi-página, JSON |
| 6 | Apresentação de Proposta | Compositor de documento | JSONs das ferramentas 2–5 + identidade visual | PPTX 16:9 editável, JSON |

### O que isso realmente é, tirando a embalagem

Três coisas distintas foram empacotadas como "seis ferramentas":

1. **Três motores de cálculo determinísticos** (tributário, JCP×Dividendos, sucessório) — é aqui que
   mora todo o valor e todo o risco. São funções puras: entram parâmetros, saem números **mais a
   justificativa de cada número**.
2. **Dois módulos de gestão comercial** (catálogo de produtos + precificação por custo) — CRUD com
   aritmética simples. Baixa complexidade técnica, alto valor percebido.
3. **Uma camada de saída** (PDF/PPTX com marca branca) — que é o que faz o cliente final perceber
   valor e o que amarra tudo.

### As três decisões de produto que o manual toma (e que valem copiar)

- **Memória de cálculo é entregável, não é debug.** Cada resultado vem acompanhado do passo a passo
  com fundamento normativo. É o que transforma calculadora em parecer.
- **Parâmetro controverso é escolha explícita do consultor, não default escondido.** Exemplo do
  manual: tratamento do IBS/CBS na base do IRPJ presumido tem três modos (conservador, "por fora",
  presumido líquido). A ferramenta não decide — ela oferece e registra a escolha.
- **Marca branca.** A saída é do escritório do usuário, não do fornecedor da ferramenta.

### As fragilidades do modelo de referência (onde dá para ser melhor)

| Fragilidade | Consequência | Oportunidade |
|---|---|---|
| Estado só em memória de sessão | Perder o navegador = perder o caso | Persistência local real (IndexedDB / SQLite) com histórico |
| Persistência via JSON manual | Usuário vira o backup | Autosave + versão do caso |
| Sem versionamento das regras | Mudou a lei, mudou o app inteiro | Regras como dados versionados por ano-vigência |
| Sem ITCMD no módulo sucessório | Falta o número que o cliente mais quer | Cálculo de ITCMD por UF + progressividade (EC 132/2023) |
| Sem união estável explícita | Erro grave pós-RE 878.694 | Companheiro tratado como cônjuge desde a modelagem |
| Sem trilha de auditoria | Sem defesa se o cálculo for questionado | Hash do caso + versão de regras carimbados no PDF |

---

## 2. O princípio estruturante

**Separe o núcleo de cálculo da interface, de forma absoluta.**

Isso não é preferência de estilo — é a única decisão que determina se o produto sobrevive. Motivos:

- A legislação vai mudar (a Reforma está em regulamentação). Regra de cálculo precisa ser alterável
  sem tocar em tela.
- Cálculo jurídico-tributário **precisa de teste automatizado com casos conferidos à mão**. Só é
  testável se for função pura, sem UI.
- A interface vai ser trocada (Streamlit → web → desktop). O núcleo, não.

```
┌──────────────────────────────────────────────────────────┐
│  APRESENTAÇÃO   Streamlit / React / CLI — descartável    │
├──────────────────────────────────────────────────────────┤
│  APLICAÇÃO      orquestra casos de uso, persiste, exporta│
├──────────────────────────────────────────────────────────┤
│  NÚCLEO         motores puros: tributário, societário,   │
│                 sucessório, custeio.  Zero I/O.          │
├──────────────────────────────────────────────────────────┤
│  REGRAS         tabelas normativas versionadas (YAML)    │
└──────────────────────────────────────────────────────────┘
```

Dependências apontam **sempre para baixo**. O núcleo não importa Streamlit, não lê arquivo, não
sabe o que é um PDF.

---

## 3. Decisão de arquitetura — as três rotas

O manual vende "roda no navegador, nenhum dado sai do seu computador" como diferencial de sigilo.
Se você vai vender para outros advogados, essa promessa é praticamente obrigatória — sigilo
profissional é o primeiro filtro de compra. Se é ferramenta interna do seu escritório, ela não vale
nada e você está pagando um custo técnico alto por um argumento comercial que não vai usar.

| | **A — Python + Streamlit** | **B — TypeScript no navegador** | **C — Python empacotado (desktop)** |
|---|---|---|---|
| Stack | Python, Streamlit, Pydantic | TS, React, Vite, Zod | Python + Tauri/PyInstaller |
| Dados do cliente | Vão para o servidor | Nunca saem da máquina | Nunca saem da máquina |
| Você já domina | **Sim** (DJEN/DataJud) | Não | Parcialmente |
| Tempo até MVP dos 3 motores | ~3 semanas | ~6 semanas | ~5 semanas |
| PDF/PPTX | Trivial (`reportlab`, `python-pptx`) | Trabalhoso (`pdfmake`, `pptxgenjs`) | Trivial |
| Distribuição | URL, login | URL, arquivo estático | Instalador por usuário |
| Vender para terceiros | Fraco (sigilo, multiusuário) | **Forte** | Médio (atrito de instalação) |

**Recomendação: A para o núcleo e o MVP, com o núcleo escrito para ser portável.**

Racional: o risco do projeto não está na interface, está em acertar 100% dos cálculos sucessórios e
tributários. Gaste as primeiras semanas resolvendo isso na linguagem em que você é rápido, com
testes. Se depois a decisão for vender com promessa de sigilo, você porta um núcleo já validado —
e portar lógica coberta por 200 testes golden é trabalho mecânico, enquanto redescobrir a regra do
art. 1.832 em TypeScript não é.

**Se a promessa de sigilo é inegociável desde o dia 1**, vá direto para B — mas então escreva o
núcleo primeiro, em TS puro, sem React, com Vitest, antes de desenhar qualquer tela.

O que **não** fazer em nenhuma rota: começar pela tela. É a armadilha natural do Streamlit.

---

## 4. Estrutura do repositório (rota A)

```
pps-suite/
├─ core/                          # ZERO dependência de UI, I/O ou rede
│  ├─ money.py                    # Decimal, arredondamento ABNT, tipo Dinheiro
│  ├─ trace.py                    # infraestrutura da memória de cálculo
│  ├─ models/
│  │  ├─ caso.py                  # agregado raiz: Caso
│  │  ├─ pessoa.py                # Pessoa, Relacionamento, RegimeBens
│  │  ├─ patrimonio.py            # Bem, Natureza, valores mercado/histórico
│  │  └─ escritorio.py            # Profissional, CustoFixo, Atividade
│  ├─ sucessorio/
│  │  ├─ meacao.py                # § separa meação ANTES da herança
│  │  ├─ vocacao.py               # arts. 1.829–1.844: quem herda
│  │  ├─ estirpe.py               # art. 1.835: representação
│  │  ├─ colacao.py               # arts. 2.002–2.012
│  │  ├─ legitima.py              # arts. 1.846–1.847
│  │  ├─ legados.py               # art. 1.967: redução proporcional
│  │  ├─ partilha.py              # atribuição bem a bem + tornas
│  │  └─ itcmd.py                 # por UF, progressivo (EC 132/2023)
│  ├─ tributario/
│  │  ├─ pf_carne_leao.py         # regime atual
│  │  ├─ pf_reforma.py            # IBS/CBS na PF (LC 214/2025, art. 251, I)
│  │  ├─ holding_presumido.py     # IRPJ 15% + adicional + CSLL + IBS/CBS
│  │  ├─ cronograma.py            # transição 2026–2033
│  │  └─ comparativo.py           # os 3 cenários lado a lado
│  ├─ societario/
│  │  ├─ jcp.py                   # Lei 9.249/95 art. 9º: limite TJLP × PL
│  │  ├─ dividendos.py            # tributação na PF (Lei 15.270/2025)
│  │  └─ decisao.py               # otimização do líquido consolidado
│  └─ precificacao/
│     ├─ custo_hora.py            # ponderada técnica + rateio de estrutura
│     └─ preco.py                 # margem, repasse, parcelamento
│
├─ rules/                         # REGRAS COMO DADOS — sem código aqui
│  ├─ tributario/2026.yaml
│  ├─ tributario/2027.yaml  ...   ├─ até 2033
│  ├─ irpf/tabela_2026.yaml
│  ├─ itcmd/SP.yaml  MG.yaml  ...
│  └─ CHANGELOG.md                # o que mudou, quando, com base em quê
│
├─ app/                           # camada de aplicação
│  ├─ repositorio.py              # persistência de Caso (SQLite local)
│  ├─ importar_exportar.py        # JSON versionado + migrações de schema
│  └─ servicos/                   # um caso de uso por arquivo
│
├─ relatorios/
│  ├─ base.py                     # tema, cores, logo do escritório
│  ├─ parecer_sucessorio.py       # PDF multi-página
│  ├─ relatorio_tributario.py
│  ├─ proposta_comercial.py
│  └─ deck_pptx.py                # python-pptx, 12 slides
│
├─ ui/                            # Streamlit — fina, sem lógica de negócio
│  ├─ Home.py
│  └─ pages/1_Genograma.py  2_Tributario.py  ...
│
├─ tests/
│  ├─ golden/                     # casos conferidos à mão, um YAML cada
│  │  ├─ sucessorio/conjuge_comunhao_parcial_3_filhos.yaml
│  │  ├─ sucessorio/neto_por_representacao.yaml
│  │  └─ tributario/pf_4_imoveis_2027.yaml
│  ├─ test_sucessorio.py
│  └─ test_tributario.py
│
└─ docs/
   ├─ ARQUITETURA.md              # este arquivo
   └─ FUNDAMENTOS.md              # cada regra → dispositivo legal → fonte
```

---

## 5. Modelo de dados — o `Caso` como agregado único

O erro estrutural do modelo de referência é ter seis estados separados que se "sincronizam". Faça
o contrário: **um caso, vários módulos lendo e escrevendo nele**.

```python
class Caso(BaseModel):
    schema_versao: int = 1
    id: UUID
    criado_em: datetime
    atualizado_em: datetime

    escritorio: Escritorio          # nome, logo, cores, contato  (marca branca)
    cliente: DadosCliente           # nome, nicho, contato

    # Módulo sucessório
    familia: Familia | None         # titular, cônjuge/companheiro, descendentes,
                                    # ascendentes, colaterais, legatários
    acervo: list[Bem]               # acervo atual OU mutação proposta via holding
    plano_partilha: PlanoPartilha | None

    # Módulo tributário
    carteira_imoveis: list[ImovelLocado]
    parametros_cenario: ParametrosTributarios   # ano, alíquota, IPCA, modo IBS/CBS

    # Módulo societário
    dados_societarios: DadosSocietarios | None  # lucro, PL, TJLP, sócios

    # Módulo comercial
    orcamento: Orcamento | None     # produtos escolhidos + valores
    precificacao: Precificacao | None

    versao_regras: str              # ex.: "rules@2026.2" — carimbado em todo PDF
```

Ganhos diretos:

- O "auto-sync" deixa de ser um mecanismo e passa a ser uma consequência: todo módulo lê o mesmo objeto.
- Um caso = um arquivo = um cliente. Arquivável, versionável, revisável por outro advogado.
- `schema_versao` + migrações significa que caso salvo hoje abre daqui a dois anos.

### Modelagem da família — o ponto onde a maioria erra

Não modele "filhos", "netos", "cônjuge" como listas separadas. Modele **um grafo**:

```python
class Pessoa(BaseModel):
    id: UUID
    nome: str
    sexo: Sexo
    nascimento: date | None
    obito: date | None              # preenchido = pré-morto ou o próprio de cujus
    
class Vinculo(BaseModel):
    tipo: TipoVinculo               # FILIACAO | CONJUGAL | ADOCAO | SOCIOAFETIVA
    de: UUID
    para: UUID
    regime: RegimeBens | None       # só em vínculo conjugal
    situacao: SituacaoConjugal | None  # casado, união estável, separado, divorciado, viúvo
    inicio: date | None
    fim: date | None
```

Um grafo resolve de graça o que listas fixas não resolvem: representação por estirpe em qualquer
profundidade, filhos de relacionamentos distintos (que muda a aplicação do art. 1.832), irmãos
bilaterais × unilaterais (art. 1.841), e as convenções gráficas de McGoldrick para o desenho.

---

## 6. Os motores, um a um

### 6.1 Motor sucessório — o mais difícil, faça primeiro

Este é o coração e é onde está o risco de erro que compromete um planejamento. Sequência correta,
que é justamente a que se erra na planilha:

```
1. MEAÇÃO         separar a meia do cônjuge conforme regime — NÃO é herança
2. ACERVO         patrimônio - dívidas - funeral                  (art. 1.847)
3. COLAÇÃO        + doações em vida sujeitas a conferência        (arts. 2.002+)
   └─ decisão do consultor: base histórica ou de mercado
4. LEGÍTIMA       50% do resultado = herdeiros necessários        (art. 1.846)
   DISPONÍVEL     50% = testamento, legados, doações dispensadas
5. VOCAÇÃO        determinar a classe chamada                     (art. 1.829)
6. QUINHÕES       dividir a legítima entre os chamados
7. LEGADOS        imputar na disponível; reduzir proporcionalmente se exceder (art. 1.967)
8. PARTILHA       atribuir bem a bem; calcular tornas
9. CRÍTICA        alertar herdeiro necessário com legítima invadida
10. ITCMD         por UF, sobre cada quinhão                      (extensão)
```

Casos que **precisam** estar nos testes golden desde o começo:

- Cônjuge em comunhão parcial **sem** bens particulares do falecido → não concorre (art. 1.829, I)
- Cônjuge em comunhão universal → só meação, não concorre
- Cônjuge em separação convencional → **concorre** (≠ separação obrigatória)
- Cônjuge com descendentes **comuns** → mínimo de 1/4 (art. 1.832)
- Cônjuge com descendentes **exclusivos do falecido** → sem o piso de 1/4
- Filiação híbrida (comuns + exclusivos) → controvérsia; a ferramenta deve **oferecer o modo** e registrar a escolha
- Filho pré-morto com dois netos → representação por estirpe (art. 1.835)
- Ascendentes de linhas diferentes → 1/2 paterna, 1/2 materna (art. 1.836, §2º)
- Cônjuge com ascendente de 1º grau → 1/3; com um só ou grau maior → 1/2 (art. 1.837)
- Irmãos bilaterais e unilaterais → proporção 2:1 (art. 1.841)
- **Companheiro em união estável → equiparado ao cônjuge** (RE 878.694, Tema 809). O manual de
  referência não menciona; é omissão relevante.
- Legado que estoura a disponível → redução proporcional
- Doação dispensada de colação → imputa na disponível, não na legítima

### 6.2 Motor tributário — regras como dados, sempre

Nada de `if ano == 2027:` espalhado pelo código. Uma tabela por ano:

```yaml
# rules/tributario/2027.yaml
vigencia: {inicio: 2027-01-01, fim: 2027-12-31}
fundamento: "LC 214/2025; EC 132/2023"
verificado_em: 2026-08-01
ibs_cbs:
  aliquota_cheia_pct: 26.5          # parametrizável pelo consultor
  transicao_pct: 100                # % da alíquota vigente no ano
  redutores:
    locacao_residencial_pct: 70
    locacao_comercial_pct: 70
    curta_temporada_pct: 40
  redutor_social_mensal_por_imovel: 600.00
  limiar_contribuinte_pf:
    qtd_imoveis_min: 4              # "mais de 3"
    receita_anual: 240000.00
    correcao: IPCA
    correcao_desde: 2025-01-16
lucro_presumido:
  presuncao_locacao_pct: 32
  irpj_pct: 15
  irpj_adicional_pct: 10
  irpj_adicional_limite_anual: 240000.00
  csll_pct: 9
irpf:
  redutor_lei_15270:
    isencao_ate_mensal: 5000.00
    transicao_ate_mensal: 7350.00
```

> ⚠️ **Todos os valores acima vieram do manual de referência e estão marcados como não verificados.**
> Antes de qualquer linha de código, cada um precisa ser conferido no texto legal e a fonte anotada
> em `docs/FUNDAMENTOS.md`. Um erro aqui é erro em todos os pareceres emitidos.

O parâmetro sensível (tratamento do IBS/CBS na base presumida) vira um enum explícito na entrada,
nunca um default silencioso:

```python
class TratamentoIbsCbsIrpj(StrEnum):
    CONSERVADOR = "conservador"        # não afeta a base
    POR_FORA = "por_fora"              # deduz da receita antes da presunção
    PRESUMIDO_LIQUIDO = "presumido_liquido"
```

E o resultado carrega qual modo foi usado, para o PDF poder dizê-lo.

### 6.3 Motor JCP × Dividendos

O mais simples dos três, e o de melhor relação valor/esforço. Um detalhe conceitual que costuma
ser feito errado: a comparação correta é do **líquido consolidado** (PJ + sócio), não do líquido do
sócio isolado. O JCP é dedutível no IRPJ/CSLL — a economia na PJ frequentemente supera o IRRF de
17,5% na PF. Modele os dois lados e o limite `TJLP × PL` como restrição de otimização.

### 6.4 Precificação

Aritmética simples, valor comercial alto:

```
custo_hora_tecnica   = Σ(custo_hora_i × horas_i) / Σ(horas_i)      # média ponderada
custo_hora_estrutura = despesas_fixas_mensais / horas_produtivas_mes
custo_projeto        = Σ(atividades × horas) × (técnica + estrutura) + terceiros
preco                = custo_projeto × (1 + margem_alvo) / (1 - repasse_parceiro)
```

Vale acrescentar ao que o modelo de referência faz: **preço mínimo de aceitação** (abaixo do qual o
projeto destrói margem) e comparação com a hora ociosa do escritório.

### 6.5 Catálogo comercial

CRUD sobre um `catalogo.yaml` versionado com produtos por nicho e papel comercial
(atração / principal / upsell / cross-sell), escopo, entregáveis, prazo e faixa de honorário.
Nenhuma dificuldade técnica — a dificuldade é **de conteúdo**, e o conteúdo é seu diferencial real.
Sementeie com os produtos do seu escritório, não com uma lista genérica.

### 6.6 Camada de saída

- **PDF**: `reportlab` com um `Template` único (capa, cabeçalho, rodapé com versão de regras e hash
  do caso). `weasyprint` (HTML→PDF) é alternativa se você quiser iterar layout mais rápido.
- **PPTX**: `python-pptx`. Um deck-modelo `.pptx` com layouts nomeados; o código só preenche
  placeholders. Nunca desenhe slide por coordenada no código — vira inmanutenível.
- **Gráficos**: matplotlib em PNG para embutir. Plotly só na tela.
- **Marca branca** por configuração: logo, 4 cores hex, nome, contato — nada hardcoded.

---

## 7. Camadas transversais

### 7.1 Memória de cálculo como cidadã de primeira classe

Não gere a explicação depois. Faça o cálculo **produzir** a explicação:

```python
@dataclass(frozen=True)
class Passo:
    descricao: str          # "Quinhão do cônjuge — piso do art. 1.832"
    formula: str            # "max(herança/4, herança/(n_filhos+1))"
    valores: dict[str, Decimal]
    resultado: Decimal
    fundamento: str         # "CC, art. 1.832"

@dataclass(frozen=True)
class Resultado[T]:
    valor: T
    passos: list[Passo]
```

Todo motor retorna `Resultado`. O PDF renderiza `passos` sem saber nada de direito. Testes conferem
`valor` **e** verificam que todo passo tem fundamento preenchido. Esse único padrão é o que separa
uma calculadora de um instrumento de trabalho jurídico defensável.

### 7.2 Dinheiro

`Decimal` sempre, `float` nunca. Um tipo `Dinheiro` com arredondamento explícito
(`ROUND_HALF_UP`, 2 casas) e proibição de operar com `float`. Erro de centavo em partilha de
R$ 40 milhões é o tipo de coisa que o cliente encontra e você não.

### 7.3 Testes golden

O ativo mais valioso do projeto. Cada caso é um YAML: entrada + saída esperada + **quem conferiu e
quando**. Você resolve o caso à mão uma vez; o teste o defende para sempre. Meta realista: 40 casos
sucessórios e 25 tributários antes de qualquer uso em cliente real.

```yaml
# tests/golden/sucessorio/conjuge_comunhao_parcial_bens_particulares.yaml
conferido_por: "RRW"
conferido_em: 2026-08-05
fundamento: "CC arts. 1.829 I, 1.832, 1.846"
entrada: {...}
esperado:
  classe_chamada: DESCENDENTES_COM_CONJUGE
  quinhoes:
    conjuge:  {pct: 25.0,  valor: 250000.00}
    filho_1:  {pct: 25.0,  valor: 250000.00}
```

### 7.4 Persistência e "auto-sync"

Rota A: SQLite local, um registro por caso, autosave a cada mudança, mais export/import JSON para
transferir e arquivar. Rota B: IndexedDB com o mesmo contrato. Em qualquer caso, **`schema_versao`
e migrações desde o primeiro commit** — é barato agora e impagável depois.

### 7.5 Rastreabilidade

Todo documento gerado carimba no rodapé: versão do app, versão do pacote de regras, hash do caso,
data/hora. Se o cliente voltar em 2029 questionando um número, você reproduz exatamente o cálculo
de 2026.

---

## 8. Roadmap

**Fase 0 — Fundação (semana 1).** `core/money`, `core/trace`, modelos Pydantic do `Caso`, esqueleto
de `rules/`, CI com pytest. Zero interface. Ao fim: `pytest` verde e um `Caso` que serializa e
desserializa.

**Fase 1 — Motor sucessório (semanas 2–4).** Meação → vocação → estirpe → legítima → colação →
legados → partilha → tornas. 40 casos golden. Ainda sem interface: valide por teste.

**Fase 2 — Motor tributário (semanas 5–6).** Tabelas 2026–2033, três cenários, memória de cálculo.
25 casos golden. Verificação de cada regra contra a fonte primária, registrada em `FUNDAMENTOS.md`.

**Fase 3 — Interface + parecer em PDF (semanas 7–8).** Streamlit sobre os dois motores prontos.
O parecer sucessório em PDF é o entregável que justifica o projeto sozinho.

**Fase 4 — JCP × Dividendos + Precificação (semanas 9–10).** Baratos, entram rápido.

**Fase 5 — Catálogo comercial + PPTX (semanas 11–12).** Fecha o fluxo ponta a ponta.

**Fase 6 — Decisão de distribuição.** Com tudo validado, decidir: uso interno, produto para
terceiros (e aí porte o núcleo), ou desktop empacotado.

O ponto de corte útil: **ao fim da Fase 3 você já tem um produto que substitui a tarde inteira de
trabalho sucessório.** Tudo depois é ampliação de margem.

---

## 9. Riscos — técnicos, jurídicos e de propriedade intelectual

**Propriedade intelectual.** O manual está marcado como confidencial. Funcionalidade, método de
cálculo e a legislação em si não são protegidos por direito autoral — você pode construir ferramenta
que faz as mesmas coisas. O que **não** pode ser reaproveitado: texto do manual, estrutura de
redação, identidade visual, nome, marca `InvistoDireito®`, e código-fonte (se houver acesso). Se
existir contrato de assinatura com cláusula de não concorrência ou de uso restrito, ela vincula
independentemente do direito autoral — vale reler antes de investir. **Recomendação prática:
construa a partir da lei, não a partir do manual.** Para cada regra, vá ao dispositivo legal, anote
a fonte em `FUNDAMENTOS.md`, e implemente dali. Isso resolve o risco jurídico e melhora o produto,
porque você vai encontrar as regras que o manual não cobre (união estável, ITCMD, filiação híbrida).

**Risco técnico principal:** erro de cálculo em parecer entregue a cliente. Mitigação: testes golden
com conferência manual documentada, versionamento de regras, rastreabilidade no rodapé de cada PDF.

**Risco de responsabilidade profissional:** a ferramenta produz peça que leva sua assinatura.
Mantenha, como no modelo de referência, a ressalva de que o material não substitui análise do caso
concreto — e mantenha o consultor como decisor de todo parâmetro controverso, com a escolha
registrada no documento.

**Risco de escopo:** seis ferramentas é muito para uma primeira entrega. O motor sucessório sozinho
é 60% do valor. Entregue-o completo antes de começar o segundo.
