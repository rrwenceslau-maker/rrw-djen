# pps-suite — núcleo de cálculo

Motores de cálculo para consultoria em Planejamento Patrimonial e Sucessório.

**Zero dependências de runtime.** Só stdlib. É deliberado: o núcleo precisa ser
portável para o navegador (TypeScript) sem arrastar ecossistema junto, e precisa
rodar em qualquer lugar sem instalação.

## Estado atual

| Módulo | Situação |
|---|---|
| `core/` — dinheiro exato, memória de cálculo | pronto |
| `models/` — família como grafo, patrimônio | pronto |
| `sucessorio/` — meação, vocação, estirpe, legítima, colação, legados | pronto |
| `sucessorio/partilha` — atribuição bem a bem, tornas | pendente |
| `sucessorio/itcmd` | pendente |
| `tributario/`, `societario/`, `precificacao/` | pendente |
| `relatorios/` — PDF e PPTX | pendente |

## Rodar os testes

```bash
python -m pytest
```

## Uso

```python
from pps.builder import CasoBuilder
from pps.models.enums import OrigemBem, RegimeBens
from pps.sucessorio.motor import calcular

familia, acervo = (
    CasoBuilder("João")
    .conjuge("Maria", regime=RegimeBens.COMUNHAO_PARCIAL)
    .filho("Ana").filho("Bruno")
    .bem("3000000", origem=OrigemBem.COMUM, descricao="Apartamento")
    .bem("2000000", origem=OrigemBem.PARTICULAR, descricao="Fazenda herdada")
    .doacao("Ana", "500000")
    .construir()
)

resultado = calcular(familia, acervo)

print(resultado.como_texto())          # memória de cálculo com fundamentos
for q in resultado.valor.quinhoes:
    print(q.nome, q.percentual_heranca, q.a_receber.formatado())
for a in resultado.valor.alertas:
    print(a.severidade, a.mensagem)
```

Para **planejamento em vida**, construa com `CasoBuilder("João", obito=None)`.
Mesma engrenagem, sem bifurcação de lógica.

## Regras da casa

1. **`Decimal` sempre, `float` nunca.** `Dinheiro` recusa `float` no construtor.
2. **Frações exatas** (`Fraction`) até o último passo; dinheiro só na conversão
   final, via `Dinheiro.ratear`, que garante que a soma das partes é o todo.
3. **Todo passo de cálculo carrega fundamento normativo.** `Passo` recusa
   fundamento vazio — use `"critério do consultor"` quando a escolha for
   discricionária.
4. **Onde a lei não é cogente, o motor não decide em silêncio.** Vira campo em
   `OpcoesSucessorias`, com padrão declarado e registro no resultado.
5. **Regra nova só entra com caso golden e linha em `docs/pps-suite/FUNDAMENTOS.md`.**
6. **O núcleo não importa UI, não lê arquivo, não acessa rede.**

## Nota de ambiente (Windows)

O console do Windows usa cp1252 por padrão e quebra ao imprimir a memória de
cálculo (que tem `→`, `×`, `−`). Para rodar scripts de exemplo:

```bash
set PYTHONIOENCODING=utf-8
```

## Documentação

- [`docs/pps-suite/ARQUITETURA.md`](../docs/pps-suite/ARQUITETURA.md) — projeto, decisões e roadmap
- [`docs/pps-suite/FUNDAMENTOS.md`](../docs/pps-suite/FUNDAMENTOS.md) — regra → dispositivo → status
