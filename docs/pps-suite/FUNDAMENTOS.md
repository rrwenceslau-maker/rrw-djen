# Fundamentos normativos

Registro de **cada regra implementada → dispositivo legal → onde foi conferida**.
Este arquivo é a defesa técnica do produto. Nenhuma regra entra no código sem uma
linha aqui.

Legenda de status:

- ✅ **conferido** — texto legal lido na fonte primária, caso golden escrito.
- ⚠️ **opção** — a lei não é cogente ou a doutrina diverge; o motor oferece a escolha.
- ⏳ **pendente** — implementado a partir de fonte secundária, ainda não conferido.

---

## Módulo sucessório — implementado

| Regra | Dispositivo | Status | Onde está | Teste |
|---|---|---|---|---|
| Saisine; abertura da sucessão | CC art. 1.784 | ✅ | `sucessorio/motor.py` | `test_planejamento_em_vida_*` |
| Ordem de vocação hereditária | CC art. 1.829 | ✅ | `sucessorio/vocacao.py` | `test_vocacao.py` (todos) |
| Cônjuge não concorre — comunhão universal | CC art. 1.829, I | ✅ | `vocacao.conjuge_concorre_com_descendentes` | `test_comunhao_universal_*` |
| Cônjuge não concorre — separação obrigatória | CC art. 1.829, I c/c 1.641 | ✅ | idem | `test_separacao_obrigatoria_*` |
| Cônjuge não concorre — parcial sem particulares | CC art. 1.829, I, parte final | ✅ | idem | `test_comunhao_parcial_sem_bens_*` |
| Cônjuge **concorre** — separação convencional | CC art. 1.829, I (a contrario) | ✅ | idem | `test_separacao_convencional_*` |
| Grau mais próximo exclui o mais remoto | CC art. 1.833 | ✅ | `sucessorio/estirpe.py` | `test_todos_os_filhos_premortos_*` |
| Representação por estirpe | CC art. 1.835 | ✅ | `estirpe.cabecas_da_prole` | `test_representacao_por_estirpe` |
| Quinhão do cônjuge com descendentes; piso de 1/4 | CC art. 1.832 | ✅ | `vocacao._piso_aplicavel` | `test_piso_de_um_quarto_*` |
| Ascendentes: grau próximo exclui remoto | CC art. 1.836, §1º | ✅ | `familia.ascendentes_por_grau` | `test_avos_de_linhas_diferentes` |
| Ascendentes: metade por linha | CC art. 1.836, §2º | ✅ | `vocacao._vocacao_ascendentes` | idem |
| Cônjuge com ascendentes: 1/3 ou 1/2 | CC art. 1.837 | ✅ | idem | `test_conjuge_com_ambos_os_pais` |
| Cônjuge sobrevivente sozinho | CC arts. 1.829, III, e 1.838 | ✅ | `vocacao.calcular_vocacao` | `test_conjuge_sozinho_*` |
| Colaterais: próximo exclui remoto; representação de filhos de irmãos | CC art. 1.840 | ✅ | `vocacao._vocacao_colaterais` | `test_irmaos_bilaterais_*` |
| Irmãos bilaterais herdam o dobro | CC art. 1.841 | ✅ | idem | idem |
| Filhos de irmãos; proporção 2:1 | CC art. 1.843, §§1º e 2º | ✅ | idem | — *(falta caso golden)* |
| Herança jacente / vacante | CC arts. 1.819 e 1.844 | ✅ | idem | `test_sem_herdeiros_*` |
| Herdeiros necessários; legítima de 50% | CC arts. 1.845 e 1.846 | ✅ | `sucessorio/legitima.py` | `test_acervo_liquido_*` |
| Base de cálculo da legítima | CC art. 1.847 | ✅ | `legitima.compor_acervo` | `test_doacoes_entram_na_base_*` |
| Redução proporcional de legados | CC art. 1.967 | ✅ | `legitima.compor_acervo` | `test_legado_excedente_*` |
| Colação: dever dos descendentes | CC arts. 2.002 e 2.003 | ✅ | `motor._doacoes_por_donatario` | `test_colacao_iguala_*` |
| Dever de repor o excesso | CC art. 2.003, parágrafo único | ✅ | `motor._montar_quinhoes` | `test_doacao_acima_do_quinhao_*` |
| Dispensa de colação imputa na disponível | CC arts. 2.005 e 2.006 | ✅ | `legitima.compor_acervo` | `test_doacao_dispensada_*` |
| Doação inoficiosa | CC arts. 549 e 2.007 | ✅ | `motor.calcular` | `test_doacao_dispensada_inoficiosa` |
| Meação — comunhão universal | CC art. 1.667 | ✅ | `sucessorio/meacao.py` | `test_comunhao_universal_*` |
| Meação — comunhão parcial (aquestos) | CC arts. 1.658 a 1.660 | ✅ | idem | `test_comunhao_parcial_*` |
| Companheiro equiparado ao cônjuge | STF, RE 878.694 (Tema 809) | ✅ | `familia.conjuge_sobrevivente` | `test_companheiro_equiparado_*` |
| Regime supletivo da união estável | CC art. 1.725 | ✅ | `familia.regime_de_bens` | idem |

### Parâmetros oferecidos como opção do consultor

| Questão | Padrão adotado | Fundamento do padrão | Alternativas |
|---|---|---|---|
| Base da colação | mercado | CPC art. 639, par. único | histórico (CC art. 2.004) |
| Piso de 1/4 na filiação híbrida | não incide | Enunciado 527 da CJF | sempre; proporcional |
| Concorrência na comunhão parcial | só bens particulares | STJ, REsp 1.368.123/SP | toda a herança |
| Cônjuge colaciona | não | CC art. 2.002 (dever dos descendentes) | sim |
| Súmula 377/STF na separação obrigatória | não aplicada | — | aplicada |
| Cônjuge separado de fato | não herda | CC art. 1.830 | herda (exceção do art. 1.830) |

### Simplificações declaradas

1. **Rateio de dívidas entre massa comum e particular.** As dívidas do espólio
   são rateadas proporcionalmente ao valor de cada massa. A rigor, cada dívida se
   imputa à massa que a originou. Para precisão, o modelo precisa ganhar vínculo
   dívida→bem.
2. **Participação final nos aquestos** é tratada como comunhão parcial para fins
   de meação. É aproximação: o regime tem apuração própria (CC arts. 1.672+).
3. **Colaterais além do 3º grau** não são calculados. O motor devolve VACANTE, o
   que é falso positivo quando há primos ou tios-avós vivos.

---

## Módulo tributário — a conferir antes de qualquer linha de código

⚠️ Todos os valores abaixo vieram do manual de referência e **não foram
verificados na fonte primária**. Não implemente nenhum antes de conferir.

| Regra | Dispositivo apontado | Status |
|---|---|---|
| IBS/CBS — regime dual, cronograma 2026–2033 | LC 214/2025; EC 132/2023 | ⏳ |
| Alíquota de referência 26,5% | LC 214/2025 | ⏳ |
| Redutor de 70% na locação residencial e comercial | LC 214/2025 | ⏳ |
| Redutor de 40% na locação por curta temporada | LC 214/2025 | ⏳ |
| PF contribuinte: mais de 3 imóveis **e** receita > R$ 240 mil | LC 214/2025, art. 251, I | ⏳ |
| Correção do limiar pelo IPCA desde 16/01/2025 | LC 214/2025 | ⏳ |
| Redutor social residencial (R$ 600/mês/imóvel) | LC 214/2025, art. 261-A | ⏳ |
| Redutor do IRPF; isenção até R$ 5.000/mês em 2026 | Lei 15.270/2025 | ⏳ |
| Transição linear da isenção até R$ 7.350/mês | Lei 15.270/2025 | ⏳ |
| IRPFM sobre dividendos: 0% até R$ 600 mil; progressivo até 10% | Lei 15.270/2025 | ⏳ |
| Lucro presumido: 32% locação, IRPJ 15% + adicional 10%, CSLL 9% | Lei 9.249/1995; Lei 9.430/1996 | ⏳ |
| JCP: dedutível, limite TJLP × PL, IRRF 17,5% | Lei 9.249/1995, art. 9º | ⏳ |
| Não equiparação da locação habitual a PJ | RIR/2018, art. 162 | ⏳ |
| Tratamento do IBS/CBS na base do IRPJ presumido | sem disposição cogente | ⚠️ opção |

### ITCMD — extensão prevista, ainda não modelada

| Regra | Dispositivo | Status |
|---|---|---|
| Progressividade obrigatória | EC 132/2023 | ⏳ |
| Competência na sucessão de bens móveis (domicílio do de cujus) | CF art. 155, §1º, II | ⏳ |
| Alíquotas e faixas por UF | legislação estadual | ⏳ |
