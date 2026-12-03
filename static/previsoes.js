document.addEventListener("DOMContentLoaded", () => {
    const elMapa = document.getElementById("prev-mapa");
    if (!elMapa || typeof L === "undefined") return;

    // Mesmos limites de mapa.js e do servidor (AMAZONIA em buscar_satelite.py)
    const LIMITE = L.latLngBounds([-18, -80], [6, -43]);
    const EVENTOS = ["desmatamento", "garimpo", "queimadas"];
    const NOMES = { desmatamento: "Desmatamento", garimpo: "Garimpo", queimadas: "Queimadas" };
    const MODELOS = [["mlp", "MLP"], ["lgbm", "LightGBM"], ["pers", "Persistência"]];
    const NOME_COMPLETO = { mlp: "MLP (rede neural)", lgbm: "LightGBM", pers: "Persistência (sem IA)" };
    const DESCRICAO = {
        mlp: "Rede neural treinada com o histórico de alertas do DETER.",
        lgbm: "Modelo de árvores de decisão, treinado com os mesmos dados.",
        pers: "Referência sem IA: marca as células que tiveram alerta nos últimos 12 meses.",
    };
    const VEREDITO = { supera: "supera a persistência", nao_supera: "não supera a persistência",
                       sem_avaliacao: "sem avaliação", referencia: "referência" };
    const COR = { 2: "#d70015", 1: "#ff9f0a" };
    const fmt = (v, d = 2) => Number(v).toLocaleString("pt-BR", { maximumFractionDigits: d });
    const fmtProb = (v) => (v === null || v === undefined ? "—" : v < 0.01 ? "<0,01" : v < 1 ? fmt(v, 2) : fmt(v, 1));
    const elStatus = document.getElementById("prev-status");
    const elMeta = document.getElementById("prev-meta");
    const elResultados = document.getElementById("prev-resultados");
    const btnArea = document.getElementById("prev-btn-area");
    const btnVisivel = document.getElementById("prev-btn-visivel");
    const btnCalcular = document.getElementById("prev-btn-calcular");

    function el(tag, classe, texto) {
        const e = document.createElement(tag);
        if (classe) e.className = classe;
        if (texto !== undefined) e.textContent = texto;  // sempre textContent: nunca innerHTML com texto do servidor
        return e;
    }

    const mapa = L.map(elMapa, { maxBounds: LIMITE.pad(0.1), minZoom: 4, maxZoom: 11 }).fitBounds(LIMITE);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 11, attribution: "© OpenStreetMap contributors",
    }).addTo(mapa);
    setTimeout(() => mapa.invalidateSize(), 300);
    const renderizador = L.canvas({ padding: 0.5 });

    // Linha vermelha: limite da Amazônia brasileira (bioma). Só dentro dela há previsão.
    fetch("/static/amazonia_limite.geojson")
        .then((r) => (r.ok ? r.json() : null))
        .then((g) => {
            if (!g) return;
            const linha = L.geoJSON(g, { style: { color: "#d32f2f", weight: 2.5, fill: false, interactive: false } }).addTo(mapa);
            mapa.fitBounds(linha.getBounds());
        })
        .catch(() => {});
    const legenda = el("p", "prev-legenda");
    legenda.appendChild(el("span", "prev-legenda-traco", "━━ "));
    legenda.appendChild(document.createTextNode("Limite da Amazônia brasileira: só dentro da linha vermelha há previsão."));
    elMapa.insertAdjacentElement("afterend", legenda);

    let modo = false, canto1 = null, retangulo = null, bounds = null;
    let dados = null, modelo = "mlp";
    const ativos = new Set();
    const camadas = {};

    function mostrar(texto, erro = false) {
        elStatus.textContent = texto;
        elStatus.classList.toggle("mc-erro", erro);
    }
    function recortar(b) {
        return L.latLngBounds(
            [Math.max(b.getSouth(), LIMITE.getSouth()), Math.max(b.getWest(), LIMITE.getWest())],
            [Math.min(b.getNorth(), LIMITE.getNorth()), Math.min(b.getEast(), LIMITE.getEast())]);
    }
    function removerCamadas() {
        for (const k of Object.keys(camadas)) { mapa.removeLayer(camadas[k]); delete camadas[k]; }
    }
    function limparResultados() {
        removerCamadas(); ativos.clear(); dados = null;
        elResultados.replaceChildren();
    }
    function cancelarSelecao() {
        modo = false; canto1 = null;
        elMapa.classList.remove("prev-selecionando");
    }
    function definirArea(b) {
        if (!(b.getNorth() > b.getSouth() && b.getEast() > b.getWest())) {
            mostrar("Área pequena ou fora da Amazônia. Marque outra.", true);
            return;
        }
        bounds = b;
        if (!retangulo) retangulo = L.rectangle(b, { color: "#1565c0", weight: 2, fill: false }).addTo(mapa);
        else retangulo.setBounds(b);
        const alt = (b.getNorth() - b.getSouth()) * 111.32;
        const larg = (b.getEast() - b.getWest()) * 111.32 * Math.cos(((b.getSouth() + b.getNorth()) / 2) * Math.PI / 180);
        btnCalcular.disabled = false;
        mostrar(`Área: ${larg.toFixed(0)} × ${alt.toFixed(0)} km. Clique em “Ver previsões”.`);
    }

    btnArea.addEventListener("click", () => {
        cancelarSelecao(); bounds = null; btnCalcular.disabled = true;
        if (retangulo) { mapa.removeLayer(retangulo); retangulo = null; }
        limparResultados();
        modo = true;
        elMapa.classList.add("prev-selecionando");
        mostrar("Clique no primeiro canto da área.");
    });
    btnVisivel.addEventListener("click", () => {
        cancelarSelecao();
        definirArea(recortar(mapa.getBounds()));
    });
    mapa.on("click", (e) => {
        if (!modo) return;
        if (!canto1) {
            canto1 = e.latlng;
            retangulo = L.rectangle(L.latLngBounds(canto1, canto1), { color: "#1565c0", weight: 2, fill: false }).addTo(mapa);
            mostrar("Agora clique no canto oposto.");
            return;
        }
        const b = L.latLngBounds(canto1, e.latlng);
        cancelarSelecao();
        definirArea(recortar(b));
    });
    mapa.on("mousemove", (e) => {
        if (modo && canto1 && retangulo) retangulo.setBounds(L.latLngBounds(canto1, e.latlng));
    });

    btnCalcular.addEventListener("click", async () => {
        if (!bounds) return;
        btnCalcular.disabled = true;
        mostrar("Consultando as previsões...");
        try {
            const bbox = [bounds.getSouth(), bounds.getWest(), bounds.getNorth(), bounds.getEast()]
                .map((v) => Math.round(v * 1000) / 1000);
            const resp = await fetch("/previsoes", {
                method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ bbox }),
            });
            const resposta = await resp.json().catch(() => null);
            if (!resp.ok || !resposta || !resposta.sucesso) {
                throw new Error((resposta && resposta.mensagem) || "Falha ao consultar as previsões.");
            }
            ativos.clear();
            dados = resposta;
            renderizar();
            mostrar("");
        } catch (erro) {
            mostrar(erro.message || "Falha ao consultar as previsões.", true);
        } finally {
            btnCalcular.disabled = false;
        }
    });

    const valorModelo = (ev) => (dados && dados.eventos[ev] ? dados.eventos[ev][modelo] : undefined);

    function desenhar(ev) {
        const d = valorModelo(ev);
        if (!d || !d.celulas.length) return;
        if (camadas[ev]) { mapa.removeLayer(camadas[ev]); delete camadas[ev]; }
        const grupo = L.layerGroup();
        const dLat = 2.5 / 111.32;  // meia célula de 5 km, aproximada em graus (só para desenhar)
        const rotuloProb = modelo === "pers" ? "taxa histórica" : "probabilidade bruta";
        for (const [lat, lon, nivel, pct, prob] of d.celulas) {
            const dLon = dLat / Math.cos(lat * Math.PI / 180);
            L.rectangle([[lat - dLat, lon - dLon], [lat + dLat, lon + dLon]],
                { renderer: renderizador, color: COR[nivel] || "#555", weight: 0.5, fillOpacity: 0.55 })
                .bindTooltip(`${NOMES[ev]}: ${nivel === 2 ? "alerta estrito" : "alerta amplo"} · ${rotuloProb} ${fmtProb(prob)}%`)
                .addTo(grupo);
        }
        grupo.addTo(mapa);
        camadas[ev] = grupo;
    }

    function numero(valor, legendaNum) {
        const n = el("div", "prev-numero");
        n.appendChild(el("span", "prev-valor", valor));
        n.appendChild(el("span", "prev-legenda-num", legendaNum));
        return n;
    }

    function detalhes(ev, d) {
        const det = el("details", "prev-detalhes");
        det.appendChild(el("summary", "", "Detalhes"));
        for (const a of d.avisos) {
            det.appendChild(el("p", "prev-uf", a.uf));
            const tab = el("table", "prev-tabela");
            const cab = el("tr");
            for (const t of ["Modelo", "Eventos pegos", "Acerto dos alertas", "Resultado"]) cab.appendChild(el("th", "", t));
            tab.appendChild(cab);
            for (const [id] of MODELOS) {
                const outro = dados.eventos[ev][id];
                const av = outro ? outro.avisos.find((x) => x.uf === a.uf) : undefined;
                const tr = el("tr");
                const cels = [
                    NOME_COMPLETO[id],
                    av && typeof av.recall_amplo === "number" ? `${fmt(av.recall_amplo, 0)}%` : "—",
                    av && typeof av.prec_amplo === "number" ? `${fmt(av.prec_amplo, 1)}%` : "—",
                    av ? (VEREDITO[av.rotulo] || av.rotulo) : "—",
                ];
                for (const v of cels) tr.appendChild(el("td", "", v));
                tab.appendChild(tr);
            }
            det.appendChild(tab);
            det.appendChild(el("p", "prev-nota", "Medido de 2024 a 2026 no alerta amplo (5% das células do estado de cada mês)."));
            det.appendChild(el("p", "prev-nota", a.texto));
            if (typeof a.taxa_teste === "number") {
                det.appendChild(el("p", "prev-nota",
                    `Taxa de eventos observada em ${a.uf} (2024–2026): ${fmt(a.taxa_teste)}% das células por mês.`));
            }
            if (modelo === "pers" && typeof a.taxa_com_historico === "number") {
                det.appendChild(el("p", "prev-nota",
                    `Entre as células com alerta nos 12 meses anteriores, ${fmt(a.taxa_com_historico)}% tiveram novo evento em 6 meses; sem histórico, ${fmt(a.taxa_sem_historico, 3)}%.`));
            }
        }
        if (d.celulas.length) {
            det.appendChild(el("p", "prev-uf", "Células de maior destaque"));
            const tabela = el("table", "prev-tabela");
            const cab = el("tr");
            for (const t of ["Lat.", "Long.", "Nível", modelo === "pers" ? "Taxa hist. (%)" : "Prob. bruta (%)"]) cab.appendChild(el("th", "", t));
            tabela.appendChild(cab);
            for (const [lat, lon, nivel, , prob] of d.celulas.slice(0, 10)) {
                const tr = el("tr");
                for (const v of [lat, lon, nivel === 2 ? "estrito" : "amplo", fmtProb(prob)]) tr.appendChild(el("td", "", String(v)));
                tabela.appendChild(tr);
            }
            det.appendChild(tabela);
            if (d.truncado) det.appendChild(el("p", "prev-nota", `Mostrando só as ${d.celulas.length} células de maior destaque.`));
        }
        return det;
    }

    function cartao(ev) {
        const d = valorModelo(ev);
        const c = el("article", "prev-card");
        const topo = el("div", "prev-card-topo");
        topo.appendChild(el("h3", "", NOMES[ev]));
        const chips = el("div", "prev-chips");
        if (d) {
            for (const a of d.avisos) {
                const chip = el("span", `prev-chip prev-chip-${a.rotulo}`);
                chip.appendChild(el("i", "prev-ponto"));
                chip.appendChild(document.createTextNode(`${a.uf} · ${VEREDITO[a.rotulo] || a.rotulo}`));
                chips.appendChild(chip);
            }
        }
        topo.appendChild(chips);
        c.appendChild(topo);
        if (!d || !d.calculado) {
            c.appendChild(el("p", "prev-nota", "Sem previsão calculada para esta área."));
            return c;
        }
        const nums = el("div", "prev-numeros");
        nums.appendChild(numero(String(d.contagem.estrito), "alerta estrito"));
        nums.appendChild(numero(String(d.contagem.amplo), "alerta amplo"));
        nums.appendChild(numero(`${fmtProb(d.prob_media)}%`, modelo === "pers" ? "taxa histórica média" : "probabilidade média"));
        c.appendChild(nums);
        const acoes = el("div", "prev-acoes");
        if (d.celulas.length) {
            const btn = el("button", "prev-btn", ativos.has(ev) ? "Ocultar do mapa" : "Mostrar no mapa");
            btn.type = "button";
            btn.addEventListener("click", () => {
                if (ativos.has(ev)) {
                    ativos.delete(ev);
                    if (camadas[ev]) { mapa.removeLayer(camadas[ev]); delete camadas[ev]; }
                    btn.textContent = "Mostrar no mapa";
                } else {
                    ativos.add(ev); desenhar(ev); btn.textContent = "Ocultar do mapa";
                }
            });
            acoes.appendChild(btn);
        }
        c.appendChild(acoes);
        c.appendChild(detalhes(ev, d));
        return c;
    }

    function renderizar() {
        removerCamadas();
        elResultados.replaceChildren();
        if (!dados) return;
        const m = dados.meta || {};
        elMeta.textContent = `Mês de referência: ${m.mes_ref || "?"} · Janela: ${m.janela || "?"}${m.nota ? ". " + m.nota : ""}`;
        elMeta.classList.toggle("prev-demo", Boolean(m.demo));
        if (!dados.area || dados.area.celulas === 0) {
            elResultados.appendChild(el("p", "prev-contexto", dados.mensagem || "Nenhuma célula nesta área."));
            return;
        }
        const barra = el("div", "prev-segmentos");
        barra.setAttribute("role", "group");
        barra.setAttribute("aria-label", "Modelo");
        for (const [id, nome] of MODELOS) {
            const b = el("button", "prev-segmento" + (id === modelo ? " ativo" : ""), nome);
            b.type = "button";
            b.setAttribute("aria-pressed", String(id === modelo));
            b.addEventListener("click", () => { modelo = id; renderizar(); });
            barra.appendChild(b);
        }
        elResultados.appendChild(barra);
        elResultados.appendChild(el("p", "prev-descricao", DESCRICAO[modelo]));
        elResultados.appendChild(el("p", "prev-contexto", `${dados.area.celulas.toLocaleString("pt-BR")} células do bioma na área`));
        for (const ev of EVENTOS) if (dados.eventos[ev]) elResultados.appendChild(cartao(ev));
        elResultados.appendChild(el("p", "prev-rodape",
            "Estimativas de onde os alertas tendem a ocorrer, não confirmações. A probabilidade é a saída bruta do modelo, " +
            "não é calibrada e tende a superestimar."));
        for (const ev of ativos) desenhar(ev);
    }
});
