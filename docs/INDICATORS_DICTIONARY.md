# Dicionário Oficial de Indicadores — EcoBI Intelligence

> Documento normativo de engenharia, governança e padronização dos indicadores Financeiros, Operacionais, Ambientais, de Inventário GEE (GHG Protocol) e Preditivos no EcoBI Intelligence.

---

## Padrões Universais de Formatação & Governança

- **Separadores numéricos (PT-BR):** milhar com ponto `.` e decimal com vírgula `,` (ex.: `R$ 1.234.567,89`, `20,73%`, `38,0149 tCO2e`, `987.400 kWh`).
- **Casas decimais padrão por grandeza:**
  - Monetário (`BRL`): **2 casas decimais** (`R$ 0,00`)
  - Percentuais (`%`): **2 casas decimais** (`0,00%`)
  - Emissões GEE e Créditos (`tCO2e`): **4 casas decimais** (`0,0000 tCO2e`)
  - Energia elétrica (`kWh`), Combustível (`L`), Entregas/Unidades (`un`): **0 casas quando inteiro exato** (ex.: `987.400 kWh`, `408.770 L`), **2 casas quando fracionário**
  - Resíduos (`kg`): **2 casas decimais** (`127.903,00 kg`)
  - Intensidade energética (`kWh/mil R$`): **2 casas decimais**
  - Intensidade de carbono (`kg/R$`): **4 casas decimais**
- **Regra de agregação de razões:** Todo indicador percentual ou de intensidade consolidado em horizonte mensal, anual ou multi-projeto é calculado sobre **somas brutas não arredondadas do período** — **nunca** por média simples de percentuais mensais.
- **Distinção `None` vs `0.0`:** Células vazias ou colunas ausentes permanecem `None` (`Indisponível`), jamais coagidas para `0.0`. Zeros reais (`0.0`) são preservados como `0.0` e nunca servem de denominador em divisões.
- **Separação GHG Protocol:** Créditos de carbono adquiridos/aposentados são estritamente mantidos em conta separada e **jamais abatidos** das emissões brutas de Escopos 1, 2 e 3.
- **Isolamento de fontes:** Tabelas dimensionais (`DimCalendario`, `DimValidacao`), previsões estatísticas (`FactPrevisoes`) e cenários hipotéticos (`FactSimulacoes`) nunca são misturados às operações históricas realizadas (`FactOperacoesMensais`).

---

## 1. Indicadores Financeiros

### 1.1. Receita Bruta Total
1. **Nome oficial:** Receita Bruta Total
2. **Identificador técnico:** `indicators.gross_revenue` / `financial_kpis.receita_bruta_total`
3. **Domínio:** Financeiro
4. **Fórmula exata:** `SUM(receita_bruta)`
5. **Colunas de origem / campos canônicos:** `ReceitaBruta` → `receita_bruta`
6. **Unidade de medida:** `BRL`
7. **Precisão / casas decimais padrão PT-BR:** 2 casas (`R$ #.##0,00`)
8. **Regra de agregação:** Soma simples sobre registros válidos do período selecionado e agrupamento anual (`annual_summary`).
9. **Fatores de conversão / emissão aplicáveis:** Nenhum.
10. **Tratamento de nulos e zeros reais:** Nulos ignorados na soma (`skipna=True`) mantendo `None` na série mensal; valor `0.0` real preservado com alerta.
11. **Condições de indisponibilidade:** `Indisponível` se `receita_bruta` ausente/não mapeada ou totalmente nula.
12. **Regras de validação associadas:** `REG-FIN-04A` (não-negatividade), `REG-FIN-08` (identidade contábil), `REG-QUAL-01..04`.
13. **Limitações metodológicas e governança:** Não mistura valores previstos (`FactPrevisoes`) ou simulados (`FactSimulacoes`).

### 1.2. Impostos e Devoluções
1. **Nome oficial:** Impostos e Devoluções
2. **Identificador técnico:** `indicators.taxes_and_returns` / `financial_kpis.impostos_devolucoes_total`
3. **Domínio:** Financeiro
4. **Fórmula exata:** `SUM(impostos_devolucoes)`
5. **Colunas de origem / campos canônicos:** `ImpostosDevolucoes` → `impostos_devolucoes`
6. **Unidade de medida:** `BRL`
7. **Precisão / casas decimais padrão PT-BR:** 2 casas (`R$ #.##0,00`)
8. **Regra de agregação:** Soma simples sobre registros válidos.
9. **Fatores aplicáveis:** Nenhum.
10. **Nulos e zeros reais:** Nulos mantidos como `None` na linha; `0.0` real preservado.
11. **Condições de indisponibilidade:** `Indisponível` quando coluna ausente/vazia; quando ausente mas `ReceitaBruta` presente, não é presumido para sobrescrever `ReceitaLiquida`.
12. **Regras de validação:** `REG-FIN-08`, `REG-QUAL-01..04`.
13. **Limitações e governança:** Deducão direta da receita bruta para apuração de receita líquida quando não informada.

### 1.3. Receita Líquida Total
1. **Nome oficial:** Receita Líquida Total
2. **Identificador técnico:** `indicators.net_revenue` / `financial_kpis.receita_liquida_total`
3. **Domínio:** Financeiro
4. **Fórmula exata:** `SUM(receita_liquida)` quando informada diretamente, ou `SUM(receita_bruta - impostos_devolucoes)` quando derivada.
5. **Colunas de origem / campos canônicos:** `ReceitaLiquida` → `receita_liquida` (ou `ReceitaBruta`, `ImpostosDevolucoes`)
6. **Unidade de medida:** `BRL`
7. **Precisão / casas decimais padrão PT-BR:** 2 casas (`R$ #.##0,00`)
8. **Regra de agregação:** Soma direta dos períodos; soma bruta antes do cálculo de margens e intensidades.
9. **Fatores aplicáveis:** Nenhum.
10. **Nulos e zeros reais:** `None` preservado em linhas sem dado; `<= 0` bloqueia denominadores de margem e intensidade.
11. **Condições de indisponibilidade:** `Indisponível` se `receita_liquida` e `receita_bruta` estiverem ausentes.
12. **Regras de validação:** `REG-FIN-08` (`|ReceitaBruta - Impostos - ReceitaLiquida| <= 0,05`).
13. **Limitações e governança:** Denominador oficial para `Margem Operacional`, `Intensidade Energética` e `Intensidade de Carbono`.

### 1.4. Custo Fixo, Custo Variável e Custo Total
1. **Nome oficial:** Custos Fixos, Variáveis e Custo Total
2. **Identificador técnico:** `indicators.fixed_cost`, `indicators.variable_cost`, `indicators.total_cost` / `financial_kpis.custo_fixo_total`, `custo_variavel_total`, `custo_total`
3. **Domínio:** Financeiro
4. **Fórmula exata:** `CustoTotal = SUM(custo_total)` (ou `custo_fixo + custo_variavel + despesas_operacionais` quando ausente).
5. **Colunas de origem / campos canônicos:** `CustoFixo` (`custo_fixo`), `CustoVariavel` (`custo_variavel`), `CustoTotal` (`custo_total`), `despesas_operacionais`.
6. **Unidade de medida:** `BRL`
7. **Precisão PT-BR:** 2 casas (`R$ #.##0,00`)
8. **Regra de agregação:** Soma direta dos custos mensais.
9. **Fatores aplicáveis:** Nenhum.
10. **Nulos e zeros reais:** Nulos não são somados; `0.0` real preservado.
11. **Condições de indisponibilidade:** `Indisponível` se nenhuma componente de custo estiver presente.
12. **Regras de validação:** `REG-FIN-08` (`|CustoFixo + CustoVariavel (+ Despesas) - CustoTotal| <= 0,05`).
13. **Limitações e governança:** Mantém consistência exata com `Lucro Operacional = Receita Líquida - Custo Total`.

### 1.5. Lucro Operacional Total
1. **Nome oficial:** Lucro Operacional Total (nomenclatura oficial; não confundir com Lucro Líquido após IR/CSLL)
2. **Identificador técnico:** `indicators.operating_profit` / `financial_kpis.lucro_operacional_total`
3. **Domínio:** Financeiro
4. **Fórmula exata:** `SUM(lucro_operacional)` (ou `ReceitaLiquida - CustoTotal`)
5. **Colunas de origem / campos canônicos:** `LucroOperacional` → `lucro_operacional` (ou `ReceitaLiquida`, `CustoTotal`)
6. **Unidade de medida:** `BRL`
7. **Precisão PT-BR:** 2 casas (`R$ #.##0,00`)
8. **Regra de agregação:** Soma sobre os períodos válidos (ex.: consolidado 2024–2025 e por ano em `annual_summary`).
9. **Fatores aplicáveis:** Nenhum.
10. **Nulos e zeros reais:** Valores negativos (prejuízo) e zeros reais são preservados e auditados por `REG-FIN-06`.
11. **Condições de indisponibilidade:** `Indisponível` se `lucro_operacional` ausente e não houver `receita_liquida` + `custo_total`.
12. **Regras de validação:** `REG-FIN-06`, `REG-FIN-07`, `REG-FIN-08`.
13. **Limitações e governança:** Representa resultado operacional antes de juros/tributos sobre o lucro.

### 1.6. Margem Operacional (%) e ROI Operacional (%)
1. **Nome oficial:** Margem Operacional (%) / Retorno Operacional sobre Custo (%)
2. **Identificador técnico:** `indicators.operating_margin_pct` (`financial_kpis.margem_operacional_pct`, alias legado `margem_liquida_pct`) e `indicators.operational_roi_pct` (`financial_kpis.roi_operacional_pct`)
3. **Domínio:** Financeiro
4. **Fórmula exata:** `Margem Operacional = (SUM_raw(lucro_operacional) / SUM_raw(receita_liquida)) * 100`; `ROI Operacional = (SUM_raw(lucro_operacional) / SUM_raw(custo_total)) * 100`.
5. **Colunas de origem / campos canônicos:** `LucroOperacional`, `ReceitaLiquida` / `CustoTotal`
6. **Unidade de medida:** `%`
7. **Precisão PT-BR:** 2 casas (`0,00%`)
8. **Regra de agregação:** **Razão entre somas brutas não arredondadas** (ex.: `2024 = 18,98%`, `2025 = 22,28%`, `Consolidado = 20,73%`). Nunca média simples das margens mensais. Em consolidação multi-projeto (`multiproject`), ponderada por `receita_liquida`.
9. **Fatores aplicáveis:** Nenhum.
10. **Nulos e zeros reais:** Proteção estrita contra divisão por zero: retorna `None` (`Indisponível`) se `ReceitaLiquida <= 0` ou `CustoTotal <= 0`.
11. **Condições de indisponibilidade:** `Indisponível` quando numerador ou denominador ausente ou `<= 0`.
12. **Regras de validação:** `REG-FIN-06`, `REG-FIN-07`, `REG-FIN-08`.
13. **Limitações e governança:** Padronizado como "Margem Operacional" na interface para eliminar ambiguidade com lucro líquido contábil.

### 1.7. Margem de Contribuição / Margem Bruta sobre Variáveis (%)
1. **Nome oficial:** Margem Bruta sobre Custos Variáveis (%)
2. **Identificador técnico:** `indicators.gross_margin_pct` / `financial_kpis.margem_bruta_pct`
3. **Domínio:** Financeiro
4. **Fórmula exata:** `((SUM_raw(receita_liquida) - SUM_raw(custo_variavel)) / SUM_raw(receita_liquida)) * 100`
5. **Colunas de origem / campos canônicos:** `ReceitaLiquida`, `CustoVariavel`
6. **Unidade de medida:** `%`
7. **Precisão PT-BR:** 2 casas (`0,00%`)
8. **Regra de agregação:** Razão sobre somas brutas acumuladas do período.
9. **Fatores aplicáveis:** Nenhum.
10. **Nulos e zeros reais:** Retorna `None` se `receita_liquida <= 0` ou `custo_variavel` ausente.
11. **Condições de indisponibilidade:** `Indisponível` quando faltar receita líquida (> 0) ou custo variável.
12. **Regras de validação:** `REG-FIN-08`.
13. **Limitações e governança:** Não confunde custo total com custo variável quando apenas custo variável é fornecido.

---

## 2. Indicadores Operacionais & Logísticos

### 2.1. Volume Total de Entregas & Devoluções Logística Reversa
1. **Nome oficial:** Volume Total de Entregas / Devoluções Logística Reversa
2. **Identificador técnico:** `indicators.delivered_volume`, `indicators.reverse_logistics_returns` / `operational_kpis.volume_total_entregas_total`, `devolucoes_logistica_reversa_total`
3. **Domínio:** Operacional
4. **Fórmula exata:** `SUM(volume_total_entregas_un)` e `SUM(devolucoes_logistica_reversa_un)`
5. **Colunas de origem / campos canônicos:** `VolumeTotalEntregasUn` (`volume_total_entregas_un`), `DevolucoesLogisticaReversaUn` (`devolucoes_logistica_reversa_un`)
6. **Unidade de medida:** `un`
7. **Precisão PT-BR:** Inteiro sem decimais quando exato (`0`); 2 casas se fracionário.
8. **Regra de agregação:** Soma do período.
9. **Fatores aplicáveis:** Proxy logístico (`0,1 t.km/entrega`) aplicável apenas em Modo 2 quando `transporte_tkm` ausente e `volume > 0`.
10. **Nulos e zeros reais:** Quando toda a coluna é `0.0` (caso real de `FactOperacoesMensais.csv`), preserva `0.0` e registra alerta (`Calculado com ressalva`).
11. **Condições de indisponibilidade:** `Indisponível` apenas quando coluna ausente ou inteiramente nula.
12. **Regras de validação:** `REG-QUAL-01`, `REG-ESG-05`.
13. **Limitações e governança:** Zeros reais não disparam divisão por zero nos cálculos de taxa.

### 2.2. Taxa de Logística Reversa (%)
1. **Nome oficial:** Taxa de Logística Reversa (%)
2. **Identificador técnico:** `indicators.reverse_logistics_rate_pct` / `operational_kpis.taxa_logistica_reversa_pct`
3. **Domínio:** Operacional
4. **Fórmula exata:** `(SUM_raw(devolucoes_logistica_reversa_un) / SUM_raw(volume_total_entregas_un)) * 100`
5. **Colunas de origem / campos canônicos:** `DevolucoesLogisticaReversaUn`, `VolumeTotalEntregasUn`
6. **Unidade de medida:** `%`
7. **Precisão PT-BR:** 2 casas (`0,00%`)
8. **Regra de agregação:** Razão sobre somas acumuladas do período.
9. **Fatores aplicáveis:** Nenhum.
10. **Nulos e zeros reais:** Se `volume_total_entregas_total == 0.0`, retorna `None` (`Indisponível` por denominador zero).
11. **Condições de indisponibilidade:** Volume total ausente ou `<= 0`, ou devoluções ausentes.
12. **Regras de validação:** `REG-FIN-08`.
13. **Limitações e governança:** Protege contra `ZeroDivisionError` e falsos `0,00%`.

### 2.3. Quantidade Produzida & Unidades Vendidas
1. **Nome oficial:** Quantidade Produzida / Unidades Vendidas
2. **Identificador técnico:** `indicators.production_quantity` / `operational_kpis.quantidade_produzida_total`, `unidades_vendidas_total`
3. **Domínio:** Operacional
4. **Fórmula exata:** `SUM(quantidade_produzida)` / `SUM(unidades_vendidas)`
5. **Colunas de origem / campos canônicos:** `quantidade_produzida`, `unidades_vendidas`
6. **Unidade de medida:** `un`
7. **Precisão PT-BR:** Inteiro quando exato; 2 casas se fracionário.
8. **Regra de agregação:** Soma simples.
9. **Fatores aplicáveis:** Nenhum.
10. **Nulos e zeros reais:** Ausência de coluna mantém `Indisponível` (nunca inferida de receita ou entregas).
11. **Condições de indisponibilidade:** Coluna ausente ou soma `<= 0` marca todos os indicadores de intensidade por unidade (`kWh/un`, `m³/un`, `tCO2e/un`, `kg/un`) como `Indisponível`.
12. **Regras de validação:** `REG-QUAL-01`.
13. **Limitações e governança:** Garante que indicadores de intensidade por unidade jamais sejam estimados sem produção real.

---

## 3. Indicadores Ambientais & Economia Circular

### 3.1. Consumo de Energia Elétrica & Combustível
1. **Nome oficial:** Consumo Total de Energia Elétrica / Combustível
2. **Identificador técnico:** `indicators.energy_consumption`, `indicators.fuel_consumption` / `esg_kpis.energia_total_kwh`, `combustivel_total_litros`
3. **Domínio:** Ambiental
4. **Fórmula exata:** `SUM(energia_kwh)` e `SUM(combustivel_litros)`
5. **Colunas de origem / campos canônicos:** `EnergiaKwh` (`energia_kwh`), `CombustivelLitros` (`combustivel_litros`)
6. **Unidade de medida:** `kWh` / `L`
7. **Precisão PT-BR:** Inteiro sem decimais quando exato (`987.400 kWh`, `408.770 L`), 2 casas se fracionário.
8. **Regra de agregação:** Soma direta do período.
9. **Fatores aplicáveis:** Base de cálculo para Escopos 1 e 2 e verificação de consistência de escala (`REG-ESG-04`).
10. **Nulos e zeros reais:** `None` preservado por mês; `>= 0` validado fisicamente.
11. **Condições de indisponibilidade:** Coluna ausente ou inteiramente nula.
12. **Regras de validação:** `REG-FIN-04B` (não-negatividade física), `REG-ESG-04`.
13. **Limitações e governança:** Unidades verificadas explicitamente em kWh e litros.

### 3.2. Intensidade Energética por Receita (kWh/mil R$)
1. **Nome oficial:** Intensidade Energética por Receita Líquida
2. **Identificador técnico:** `esg_kpis.intensidade_energetica_kwh_por_mil_brl`
3. **Domínio:** Ambiental / Eco-Eficiência
4. **Fórmula exata:** `SUM_raw(energia_kwh) / (SUM_raw(receita_liquida) / 1000)`
5. **Colunas de origem / campos canônicos:** `EnergiaKwh`, `ReceitaLiquida`
6. **Unidade de medida:** `kWh/mil R$`
7. **Precisão PT-BR:** 2 casas decimais (`0,00 kWh/mil R$`)
8. **Regra de agregação:** Razão sobre somas brutas do período.
9. **Fatores aplicáveis:** Escala monetária `/ 1.000`.
10. **Nulos e zeros reais:** Retorna `None` se `energia_kwh` ausente ou `receita_liquida <= 0`.
11. **Condições de indisponibilidade:** Ausência de energia ou receita líquida válida.
12. **Regras de validação:** `REG-FIN-08`.
13. **Limitações e governança:** Rotulada exatamente como `kWh/mil R$` (corrigindo antiga divergência visual `kWh/un`).

### 3.3. Consumo de Água Total e por Unidade
1. **Nome oficial:** Consumo Total de Água / Água por Unidade Produzida
2. **Identificador técnico:** `indicators.water_consumption`, `indicators.water_per_unit_produced` / `esg_kpis.agua_total_m3`, `agua_por_unidade_m3`
3. **Domínio:** Ambiental
4. **Fórmula exata:** `SUM(consumo_agua_m3)` e `SUM(consumo_agua_m3) / SUM(quantidade_produzida)`
5. **Colunas de origem / campos canônicos:** `consumo_agua_m3`, `quantidade_produzida`
6. **Unidade de medida:** `m³` e `m³/un`
7. **Precisão PT-BR:** 2 casas (`m³`) / 4 casas (`m³/un`)
8. **Regra de agregação:** Soma / razão sobre somas brutas.
9. **Fatores aplicáveis:** Nenhum.
10. **Nulos e zeros reais:** Sem preenchimento artificial quando coluna inexiste.
11. **Condições de indisponibilidade:** `Indisponível` quando `consumo_agua_m3` ou `quantidade_produzida` (> 0) estão ausentes.
12. **Regras de validação:** `REG-FIN-04B`.
13. **Limitações e governança:** Ausência parcial da coluna não bloqueia demais domínios financeiros ou ESG.

### 3.4. Gestão de Resíduos (Gerados, Reciclados, Aterro, Taxa de Reciclagem e Participação em Aterro)
1. **Nome oficial:** Resíduos Gerados, Reciclados, Aterro, Taxa de Reciclagem (%) e Participação em Aterro (%)
2. **Identificador técnico:** `indicators.waste_generated`, `indicators.waste_recycled`, `indicators.waste_landfilled`, `indicators.recycling_rate_pct`, `indicators.landfill_share_pct` / `esg_kpis.*`
3. **Domínio:** Ambiental / Economia Circular
4. **Fórmula exata:** `Taxa Reciclagem = (SUM_raw(reciclados) / SUM_raw(gerados)) * 100`; `Participação Aterro = (SUM_raw(aterro) / SUM_raw(gerados)) * 100`.
5. **Colunas de origem / campos canônicos:** `ResiduosGeradosKg` (`residuos_gerados_kg`), `ResiduosRecicladosKg` (`residuos_reciclados_kg`), `ResiduosAterroKg` (`residuos_aterro_kg`).
6. **Unidade de medida:** `kg` / `%`
7. **Precisão PT-BR:** 2 casas (`#.##0,00 kg` e `0,00%`)
8. **Regra de agregação:** Soma simples para massas e razão sobre somas brutas para taxas percentuais.
9. **Fatores aplicáveis:** Nenhum.
10. **Nulos e zeros reais:** `ResiduosAterroKg` informado na base é preservado diretamente (sem sobrescrita silenciosa) tanto no analytics quanto na exportação Power BI.
11. **Condições de indisponibilidade:** Taxas ficam `Indisponível` se `residuos_gerados_kg <= 0`.
12. **Regras de validação:** `REG-FIN-04B`, `REG-FIN-05` (conservação de massa: `reciclados <= gerados`).
13. **Limitações e governança:** Garante que `Reciclados + Aterro <= Gerados` e detecta desvios de massa.

---

## 4. Inventário de Emissões GHG Protocol

### 4.1. Emissões Escopo 1 (Combustão Direta / Frota)
1. **Nome oficial:** Emissões Diretas — Escopo 1
2. **Identificador técnico:** `indicators.scope1_emissions` / `esg_kpis.scope1_co2e_tons`
3. **Domínio:** GHG Protocol
4. **Fórmula exata:** Modo 1: `SUM(scope1_co2e_tons)` (normalizado `/1000` apenas se detectada escala `1000x` em `auto`); Modo 2: `SUM(combustivel_litros) * fator_diesel`.
5. **Colunas de origem / campos canônicos:** `Scope1CO2eTons` (`scope1_co2e_tons`) e/ou `CombustivelLitros` (`combustivel_litros`).
6. **Unidade de medida:** `tCO2e`
7. **Precisão PT-BR:** 4 casas (`#.##0,0000 tCO2e`)
8. **Regra de agregação:** Soma simples mensal/anual em `tCO2e`.
9. **Fatores de conversão / emissão aplicáveis:** Diesel / Combustão Móvel: `0,00268 tCO2e/L` (GHG Protocol Brasil / IPCC).
10. **Nulos e zeros reais:** Nulos preservados; nunca soma Modo 1 e Modo 2 juntos (evita dupla contagem).
11. **Condições de indisponibilidade:** Ausência de coluna informada (Modo 1) ou combustível/fator (Modo 2).
12. **Regras de validação:** `REG-ESG-01`, `REG-ESG-03`, `REG-ESG-04`.
13. **Limitações e governança:** Reconciliação cruzada disponível entre valor informado e atividade.

### 4.2. Emissões Escopo 2 (Energia Elétrica Adquirida)
1. **Nome oficial:** Emissões Indiretas de Energia — Escopo 2
2. **Identificador técnico:** `indicators.scope2_emissions` / `esg_kpis.scope2_co2e_tons`
3. **Domínio:** GHG Protocol
4. **Fórmula exata:** `(Energia consumida no mês em kWh / 1.000) * Fator de emissão oficial do SIN do período (tCO2/MWh)`. O total consolidado é a soma das emissões mensais calculadas período a período. Quando a base informar `Scope2CO2eTons` com anomalia de escala `1.000x` (`razão >= 100x` sobre o esperado ou `>= 0,01/kWh`), em `emissions_mode="auto"` o sistema corrige e recalcula automaticamente para os fatores SIN do período efetivo.
5. **Colunas de origem / campos canônicos:** `Scope2CO2eTons` (`scope2_co2e_tons`), `EnergiaKwh` (`energia_kwh`), `Periodo` (`periodo`).
6. **Unidade de medida:**
   - **Unidade original do fator do SIN (MCTI / SIRENE):** `tCO2/MWh` (normalizada internamente para `tCO2/kWh`, com `1 tCO2/MWh = 0,001 tCO2/kWh`), contemplando **exclusivamente CO2 da geração elétrica** no SIN (não incorpora CH4 nem N2O no fator médio publicado pelo MCTI).
   - **Unidade de apresentação do inventário GEE consolidado:** `tCO2e` (adotando `GWP = 1` para o CO2, logo `1 tCO2 = 1 tCO2e` para a parcela de CO2 da geração elétrica, somada aos Escopos 1 e 3 em `tCO2e`).
7. **Precisão PT-BR:** 4 casas (`#.##0,0000 tCO2e`).
8. **Regra de agregação:** Soma das emissões mensais calculadas em precisão interna `float64` (`2024: 25,199850000000` -> exibido `25,1998 tCO2e`; `2025: 24,319730000000` -> exibido `24,3197 tCO2e`; soma exata interna em `FactOperacoesMensais.csv`: `49,519580000000` -> exibido `49,5196 tCO2e`, diferença interna entre soma dos subtotais anuais e consolidado `7,105e-15`, substituindo o valor distorcido original `38.014,9000`). A diferença de `0,0001` entre `25,1998 + 24,3197 = 49,5195` e `49,5196` decorre exclusivamente do arredondamento de apresentação para 4 casas decimais (*round-half-to-even* IEEE-754 sobre `25,19985`).
9. **Fatores de conversão / emissão aplicáveis:**
   - **Catálogo oficial MCTI / SIRENE em `tCO2/MWh`** (CO2 da geração elétrica) aplicado por `Periodo` (`YYYY-MM`):
     - **2024** (`MCTI-SIN-2024-mensal`, média anual `0,0545 tCO2/MWh`): `01=0,0421`, `02=0,0376`, `03=0,0278`, `04=0,0195`, `05=0,0283`, `06=0,0365`, `07=0,0571`, `08=0,0739`, `09=0,0917`, `10=0,1127`, `11=0,0701`, `12=0,0564`.
     - **2025** (`MCTI-SIN-2025-mensal-ONS-aprimorado`, média anual `0,0461 tCO2/MWh`): `01=0,0237`, `02=0,0248`, `03=0,0215`, `04=0,0289`, `05=0,0309`, `06=0,0455`, `07=0,0603`, `08=0,0667`, `09=0,0563`, `10=0,0680`, `11=0,0778`, `12=0,0486`.
     - **2026 parcial (jan–out)** (`MCTI-SIN-2026-mensal-jan-out`, arquivo oficial `Inventario_2026_janout.xlsx`): `01=0,0458`, `02=0,0490`, `03=0,0486`, `04=0,0331`, `05=0,0312`, `06=0,0453`, `07=0,0517`, `08=0,0471`, `09=0,0462`, `10=0,0493`. Os meses `2026-11`, `2026-12` e a média anual `2026` ainda não foram publicados no catálogo oficial e permanecem classificados como `Incompleto` (sem preenchimento ou fallback entre anos).
     - **2023** (`0,0385 tCO2/MWh`): restrito exclusivamente ao ano-base 2023; **proibido** como padrão para 2024+.
   - Quando os fatores mensais de determinado ano não estiverem cadastrados no catálogo, aplica-se o fator anual do mesmo ano apenas como alternativa metodológica explícita com status `Calculado com ressalva` e registro de limitação.
10. **Nulos e zeros reais:** Valor bruto original da planilha preservado em `ghg_reconciliation.reported.scope2_co2e_tons`.
11. **Condições de indisponibilidade:** `Indisponível` se coluna e atividade ausentes; `Calculado com ressalva` se houve normalização de escala ou uso de alternativa anual; `Incompleto` quando não houver fator SIN compatível para algum período da base (nunca inventa fatores ou reutiliza 2023).
12. **Regras de validação:** `REG-ESG-01`, `REG-ESG-03` (`WARNING` se alternativa anual), `REG-ESG-04` (`FAILED` / `REJEITADO` se anomalia de escala `1.000x` permanecer sem correção em modo `reported` forçado).
13. **Limitações e governança (Estrutura do Catálogo de Fatores):** A tabela `emission_factors` (`backend/database.py`) persiste **15 colunas** por registro oficial: **5 campos estruturais/controle** (`id`, `scope`, `category`, `unit`, `created_at`) e **10 atributos metodológicos e de catálogo** (`valid_period`, `factor_value`, `original_unit`, `normalized_unit`, `normalized_factor_value`, `source`, `obtained_at`, `version`, `methodology`, `granularity`). Cada dicionário emitido por `build_official_sin_emission_factors()` (`backend/services/sin_emission_factors.py`) contém **14 chaves** (todas as 15 colunas exceto `created_at`, preenchida no `INSERT`), e `resolve_sin_factor_for_period()` acrescenta **4 campos derivados em tempo de execução** (`reference_period`, `factor_tco2_mwh`, `factor_tco2_kwh`, `used_annual_fallback`).

### 4.3. Emissões Escopo 3 (Cadeia de Valor, Logística & Resíduos)
1. **Nome oficial:** Emissões Indiretas da Cadeia — Escopo 3
2. **Identificador técnico:** `indicators.scope3_emissions` / `esg_kpis.scope3_co2e_tons`
3. **Domínio:** GHG Protocol
4. **Fórmula exata:** Modo 1: `SUM(scope3_co2e_tons)`; Modo 2: `transporte_tkm * fator_transporte` (ou `volume_entregas * 0,1 * fator` como proxy explícito).
5. **Colunas de origem / campos canônicos:** `Scope3CO2eTons` (`scope3_co2e_tons`), `transporte_tkm`, `VolumeTotalEntregasUn`.
6. **Unidade de medida:** `tCO2e`
7. **Precisão PT-BR:** 4 casas (`#.##0,0000 tCO2e`)
8. **Regra de agregação:** Soma simples em `tCO2e`.
9. **Fatores aplicáveis:** `0,000062 tCO2e/t.km` (quando calculado por atividade).
10. **Nulos e zeros reais:** Quando `scope3_co2e_tons > 0` mas `VolumeTotalEntregasUn == 0` e `transporte_tkm` ausente, mantém o valor reportado com status `Calculado com ressalva` e alerta explícito.
11. **Condições de indisponibilidade:** Ausência de coluna informada e de atividade de transporte.
12. **Regras de validação:** `REG-ESG-01`, `REG-ESG-05` (ressalva de proveniência metodológica sem atividade positiva).
13. **Limitações e governança:** Proveniência declarada é sinalizada para auditoria externa antes de reporte regulatório.

### 4.4. Total de Emissões Brutas (GEE) & Intensidade de Carbono
1. **Nome oficial:** Total de Emissões Brutas (Escopos 1 + 2 + 3) e Intensidade de Carbono
2. **Identificador técnico:** `indicators.total_gross_emissions` (`esg_kpis.total_gross_emissions_co2e_tons`) e `esg_kpis.carbon_intensity_kg_per_brl_revenue`
3. **Domínio:** GHG Protocol
4. **Fórmula exata:** `Emissões Brutas = Escopo 1 + Escopo 2 + Escopo 3` (recalculada sobre escopos normalizados se houve correção `1/1000`); `Intensidade Carbono = (Emissões Brutas_raw * 1000) / ReceitaLíquida_raw`.
5. **Colunas de origem / campos canônicos:** `TotalGrossEmissionsCO2eTons`, `Scope1..3CO2eTons`, `ReceitaLiquida`
6. **Unidade de medida:** `tCO2e` e `kgCO2e/R$`
7. **Precisão PT-BR:** 4 casas (`tCO2e` e `kg/R$`)
8. **Regra de agregação:** Soma em precisão interna `float64` dos escopos normalizados (`2024: 615,439150000000` -> exibido `615,4391 tCO2e`; `2025: 542,039830000000` -> exibido `542,0398 tCO2e`; soma consolidada exata: `1.157,478980000000` -> exibido `1.157,4790 tCO2e`, diferença interna `0,0`; ex.: `1.095,5036 + 49,5196 + 12,4558 = 1.157,4790 tCO2e`; intensidade de carbono `0,0403 kg/R$`). A diferença de `0,0001` entre `615,4391 + 542,0398 = 1.157,4789` e `1.157,4790` decorre exclusivamente do arredondamento de apresentação para 4 casas decimais (*round-half-to-even* IEEE-754 sobre `615,43915`).
9. **Fatores aplicáveis:** Conversão métrica `1 tCO2e = 1.000 kgCO2e`.
10. **Nulos e zeros reais:** **Jamais deduz créditos de carbono.**
11. **Condições de indisponibilidade:** Nenhuma fonte de escopo/total presente; intensidade indisponível se `receita_liquida <= 0`.
12. **Regras de validação:** `REG-ESG-01`, `REG-ESG-02` (vedação de compensação), `REG-ESG-04`.
13. **Limitações e governança:** Reconciliação exata exigida com a soma da `monthly_series` na exportação `.pbip` (`< 1e-4`).

### 4.5. Créditos de Carbono (Conta Separada) & Proporção Créditos / Emissões Brutas
1. **Nome oficial:** Créditos de Carbono Adquiridos/Aposentados e Proporção Informativa Créditos / Bruto
2. **Identificador técnico:** `indicators.carbon_credits` (`esg_kpis.carbon_credits_acquired_tco2e`) e `indicators.credits_to_gross_ratio_pct` (`esg_kpis.credits_to_gross_emissions_ratio_pct`)
3. **Domínio:** GHG Protocol (Conta Separada)
4. **Fórmula exata:** `Créditos = SUM(creditos_carbono_tco2e)`; `Proporção Informativa (%) = (SUM_raw(creditos) / SUM_raw(total_gross_emissions)) * 100`.
5. **Colunas de origem / campos canônicos:** `CreditosCarbonoTCO2e` (`creditos_carbono_tco2e`), `TotalGrossEmissionsCO2eTons`
6. **Unidade de medida:** `tCO2e` / `%`
7. **Precisão PT-BR:** 4 casas (`tCO2e`) / 2 casas (`%`, ex.: `79,64%`)
8. **Regra de agregação:** Soma simples de créditos; razão sobre totais brutos normalizados.
9. **Fatores aplicáveis:** Nenhum.
10. **Nulos e zeros reais:** Indisponível se coluna ausente ou bruto `<= 0`.
11. **Condições de indisponibilidade:** Sem registro de créditos ou emissões brutas nulas.
12. **Regras de validação:** `REG-ESG-02`.
13. **Limitações e governança:** A proporção percentual tem caráter **estritamente informativo** e não configura neutralização, compensação contábil ou alegação de *Net Zero* sem auditoria de adicionalidade e aposentadoria de registros.

---

## 5. Indicadores Preditivos & Auditoria de Forecast

### 5.1. Previsões Estatísticas (Valor Previsto, IC 90%, WAPE Modelo e WAPE Baseline)
1. **Nome oficial:** Previsão Pontual, Limites de Confiança 90% e Erro Ponderado WAPE
2. **Identificador técnico:** `ValorPrevisto`, `LimiteInferior90`, `LimiteSuperior90`, `WAPE_Modelo`, `WAPE_Baseline` (`FactPrevisoes`)
3. **Domínio:** Preditivo ML
4. **Fórmula exata:** `WAPE = SUM(|y_real - y_previsto|) / SUM(|y_real|)`; intervalos `LimiteInferior90 <= ValorPrevisto <= LimiteSuperior90`.
5. **Colunas de origem / campos canônicos:** Série temporal histórica (`FactOperacoesMensais` + `FactPrevisoes`)
6. **Unidade de medida:** Unidade da variável-alvo (`BRL` ou `tCO2e`); WAPE adimensional/percentual (`0,00%`).
7. **Precisão PT-BR:** 2 casas (monetário/percentual) ou 4 casas (`tCO2e`/`WAPE`).
8. **Regra de agregação:** Nunca somar previsões de múltiplos modelos ou cenários sobre o mesmo `(Periodo, Target)`. Preserva `IdAnalise` e `Modelo` em exportação.
9. **Fatores aplicáveis:** Nenhuma extrapolação com `.bfill()` (imputação causal apenas `.ffill()` em variáveis exógenas defasadas).
10. **Nulos e zeros reais:** Divisão WAPE protegida contra soma real igual a zero.
11. **Condições de indisponibilidade:** Série histórica com `< 12` pontos é bloqueada por `REG-PRED-01`.
12. **Regras de validação:** `REG-PRED-01` (suficiência amostral), `REG-PRED-02` (corte temporal estrito sem *data leakage*), `REG-PRED-03` (`WAPE_Modelo < WAPE_Baseline`), `REG-PRED-04` (controle de viés).
13. **Limitações e governança:** Quando `FactPrevisoes.csv` contém combinações repetidas de `(Periodo, Target)` ou duplicatas exatas sem coluna explícita de `Modelo`/`Cenário`, o motor de qualidade sinaliza `ambiguity_detected = True` em `forecast_audit` sem descartar nem consolidar silenciosamente.
