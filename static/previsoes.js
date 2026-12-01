document.addEventListener("DOMContentLoaded", () => {
    const elMapa = document.getElementById("prev-mapa");
    if (!elMapa || typeof L === "undefined") return;

    // Mesmos limites de mapa.js e do servidor (AMAZONIA em buscar_satelite.py)
    const LIMITE = L.latLngBounds([-18, -80], [6, -43]);
    const NOMES = { desmatamento: "Desmatamento", garimpo: "Garimpo", queimadas: "Queimadas" };
    const COR = { 2: "#b71c1c", 1: "#f57c00" };
    const elStatus = document.getElementById("prev-status");
    const elMeta = document.getElementById("prev-meta");
    const elResultados = document.getElementById("prev-resultados");
    const btnArea = document.getElementById("prev-btn-area");
    const btnVisivel = document.getElementById("prev-btn-visivel");
    const btnCalcular = document.getElementById("prev-btn-calcular");

    const mapa = L.map(elMapa, { maxBounds: LIMITE.pad(0.1), minZoom: 4, maxZoom: 11 }).fitBounds(LIMITE);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 11, attribution: "© OpenStreetMap contributors",
    }).addTo(mapa);
    setTimeout(() => mapa.invalidateSize(), 300);
    const renderizador = L.canvas({ padding: 0.5 });

    let modo = false, canto1 = null, retangulo = null, bounds = null;
    const camadas = {};

    function el(tag, classe, texto) {
        const e = document.createElement(tag);
        if (classe) e.className = classe;
        if (texto !== undefined) e.textContent = texto;  // sempre textContent: nunca innerHTML com texto do servidor
        return e;
    }
    function mostrar(texto, erro = false) {
        elStatus.textContent = texto;
        elStatus.classList.toggle("mc-erro", erro);
    }
    function recortar(b) {
        return L.latLngBounds(
            [Math.max(b.getSouth(), LIMITE.getSouth()), Math.max(b.getWest(), LIMITE.getWest())],
            [Math.min(b.getNorth(), LIMITE.getNorth()), Math.min(b.getEast(), LIMITE.getEast())]);
    }
    function limparResultados() {
        for (const ev of Object.keys(camadas)) { mapa.removeLayer(camadas[ev]); delete camadas[ev]; }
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
            const dados = await resp.json().catch(() => null);
            if (!resp.ok || !dados || !dados.sucesso) {
                throw new Error((dados && dados.mensagem) || "Falha ao consultar as previsões.");
            }
            renderizar(dados);
            mostrar("");
        } catch (erro) {
            mostrar(erro.message || "Falha ao consultar as previsões.", true);
        } finally {
            btnCalcular.disabled = false;
        }
    });

    function desenhar(ev, celulas) {
        const grupo = L.layerGroup();
        const dLat = 2.5 / 111.32;  // meia célula de 5 km, aproximada em graus (só para desenhar)
        for (const [lat, lon, nivel, pct] of celulas) {
            const dLon = dLat / Math.cos(lat * Math.PI / 180);
            L.rectangle([[lat - dLat, lon - dLon], [lat + dLat, lon + dLon]],
                { renderer: renderizador, color: COR[nivel] || "#555", weight: 0.5, fillOpacity: 0.55 })
                .bindTooltip(`${NOMES[ev]}: ${nivel === 2 ? "alerta estrito" : "alerta amplo"} (percentil ${pct})`)
                .addTo(grupo);
        }
        grupo.addTo(mapa);
        camadas[ev] = grupo;
    }

    function cartao(ev, d) {
        const c = el("article", "prev-card");
        c.appendChild(el("h3", "", NOMES[ev]));
        if (!d.calculado) {
            c.appendChild(el("p", "prev-aviso prev-aviso-sem_avaliacao",
                "Este evento ainda não foi calculado para esta área."));
            return c;
        }
        const n = d.contagem;
        c.appendChild(el("p", "prev-contagem",
            `Alerta estrito: ${n.estrito} células | Alerta amplo: ${n.amplo} células | Sem destaque: ${n.abaixo}` +
            (n.sem_calculo ? ` | Sem cálculo: ${n.sem_calculo}` : "")));
        for (const a of d.avisos) {
            c.appendChild(el("p", `prev-aviso prev-aviso-${a.rotulo}`, `${a.uf}: ${a.texto}`));
        }
        if (d.celulas.length) {
            const btn = el("button", "hist-botao", "Mostrar no mapa");
            btn.type = "button";
            btn.addEventListener("click", () => {
                if (camadas[ev]) {
                    mapa.removeLayer(camadas[ev]); delete camadas[ev]; btn.textContent = "Mostrar no mapa";
                } else {
                    desenhar(ev, d.celulas); btn.textContent = "Ocultar do mapa";
                }
            });
            c.appendChild(btn);
            if (d.truncado) {
                c.appendChild(el("p", "prev-rodape", `Mostrando só as ${d.celulas.length} células de maior risco.`));
            }
            const tabela = el("table", "prev-tabela");
            const cab = el("tr");
            for (const t of ["Latitude", "Longitude", "Nível", "Percentil"]) cab.appendChild(el("th", "", t));
            tabela.appendChild(cab);
            for (const [lat, lon, nivel, pct] of d.celulas.slice(0, 10)) {
                const tr = el("tr");
                for (const v of [lat, lon, nivel === 2 ? "estrito" : "amplo", pct]) tr.appendChild(el("td", "", String(v)));
                tabela.appendChild(tr);
            }
            c.appendChild(tabela);
        }
        return c;
    }

    function renderizar(d) {
        limparResultados();
        const m = d.meta || {};
        elMeta.textContent = `Mês de referência: ${m.mes_ref || "?"} | Janela prevista: ${m.janela || "?"}. ${m.nota || ""}`;
        elMeta.classList.toggle("prev-demo", Boolean(m.demo));
        if (!d.area || d.area.celulas === 0) {
            elResultados.appendChild(el("p", "prev-aviso", d.mensagem || "Nenhuma célula nesta área."));
            return;
        }
        elResultados.appendChild(el("p", "prev-contagem", `Células do bioma na área: ${d.area.celulas.toLocaleString("pt-BR")}`));
        for (const ev of ["desmatamento", "garimpo", "queimadas"]) {
            if (d.eventos[ev]) elResultados.appendChild(cartao(ev, d.eventos[ev]));
        }
    }
});
