document.addEventListener("DOMContentLoaded", () => {
    const elMapa = document.getElementById("mc-mapa");
    if (!elMapa || typeof L === "undefined") return;

    // Mesmos limites do servidor (buscar_satelite.py); o servidor valida de novo
    const LIMITE = L.latLngBounds([-18, -80], [6, -43]);
    const AREA_MAX_KM2 = 950;
    const LADO_MAX_KM = 35;
    const TEMPO_MAX_MS = 90000;

    const elStatus = document.getElementById("mc-status");
    const elInfo = document.getElementById("mc-info");
    const elDataAntes = document.getElementById("mc-data-antes");
    const elDataDepois = document.getElementById("mc-data-depois");
    const btnArea = document.getElementById("mc-btn-area");
    const btnCapturar = document.getElementById("mc-btn-capturar");
    const btnUsar = document.getElementById("mc-btn-usar");
    const elPreview = document.getElementById("mc-preview");

    const hoje = new Date(Date.now() - new Date().getTimezoneOffset() * 60000)
        .toISOString().slice(0, 10);
    for (const el of [elDataAntes, elDataDepois]) {
        el.min = "2015-12-01";
        el.max = hoje;
    }

    const mapa = L.map(elMapa, { maxBounds: LIMITE.pad(0.1), minZoom: 4, maxZoom: 12 })
        .fitBounds(LIMITE);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 12,
        attribution: "© OpenStreetMap contributors",
    }).addTo(mapa);
    setTimeout(() => mapa.invalidateSize(), 200);

    let modoSelecao = false;
    let canto1 = null;
    let retangulo = null;
    let bounds = null;
    let capturas = null;

    function mostrar(texto, erro = false) {
        elStatus.textContent = texto;  // sempre textContent: nunca innerHTML com texto do servidor
        elStatus.classList.toggle("mc-erro", erro);
    }

    function limparCapturas() {
        capturas = null;
        elPreview.replaceChildren();
        btnUsar.disabled = true;
    }

    function kmDe(b) {
        const latMedia = (b.getSouth() + b.getNorth()) / 2;
        const alt = (b.getNorth() - b.getSouth()) * 111.32;
        const larg = (b.getEast() - b.getWest()) * 111.32 * Math.cos(latMedia * Math.PI / 180);
        return { alt, larg, area: alt * larg };
    }

    function areaInvalida(b) {
        if (!b) return "Selecione uma área no mapa.";
        const { alt, larg, area } = kmDe(b);
        if (area > AREA_MAX_KM2 || Math.max(alt, larg) > LADO_MAX_KM) {
            return "Área grande demais (máx. ~950 km², lado de até 35 km).";
        }
        if (!LIMITE.contains(b)) return "A área precisa estar dentro da Amazônia.";
        return null;
    }

    function atualizarInfo() {
        const erro = areaInvalida(bounds);
        if (retangulo) retangulo.setStyle({ color: erro ? "#c62828" : "#2e7d32" });
        if (!bounds) {
            elInfo.textContent = "";
            return;
        }
        const { alt, larg, area } = kmDe(bounds);
        elInfo.textContent = `Área: ${larg.toFixed(1)} × ${alt.toFixed(1)} km (${Math.round(area)} km²)`;
        mostrar(erro || "Área selecionada. Escolha as datas e clique em “Capturar imagens”.", Boolean(erro));
    }

    btnArea.addEventListener("click", () => {
        modoSelecao = true;
        canto1 = null;
        bounds = null;
        if (retangulo) {
            mapa.removeLayer(retangulo);
            retangulo = null;
        }
        limparCapturas();
        elInfo.textContent = "";
        mapa.getContainer().classList.add("mc-selecionando");
        mostrar("Clique no primeiro canto da área.");
    });

    mapa.on("click", (e) => {
        if (!modoSelecao) return;
        if (!canto1) {
            canto1 = e.latlng;
            retangulo = L.rectangle(L.latLngBounds(canto1, canto1), { color: "#2e7d32", weight: 2 }).addTo(mapa);
            mostrar("Agora clique no canto oposto.");
            return;
        }
        bounds = L.latLngBounds(canto1, e.latlng);
        retangulo.setBounds(bounds);
        modoSelecao = false;
        canto1 = null;
        mapa.getContainer().classList.remove("mc-selecionando");
        atualizarInfo();
    });

    mapa.on("mousemove", (e) => {
        if (modoSelecao && canto1 && retangulo) {
            retangulo.setBounds(L.latLngBounds(canto1, e.latlng));
        }
    });

    async function capturarUma(data) {
        const ctrl = new AbortController();
        const t = setTimeout(() => ctrl.abort(), TEMPO_MAX_MS);
        try {
            const resp = await fetch("/capturar", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                    bbox: [bounds.getSouth(), bounds.getWest(), bounds.getNorth(), bounds.getEast()],
                    data,
                }),
                signal: ctrl.signal,
            });
            const dados = await resp.json().catch(() => null);
            if (!resp.ok || !dados || !dados.sucesso) {
                throw new Error((dados && dados.mensagem) || "Falha ao capturar a imagem.");
            }
            return dados;
        } finally {
            clearTimeout(t);
        }
    }

    function figura(rotulo, c) {
        const fig = document.createElement("figure");
        const img = document.createElement("img");
        img.src = c.url;
        img.alt = `Imagem de satélite (${rotulo})`;
        const legenda = document.createElement("figcaption");
        legenda.textContent =
            `${rotulo}: pedida ${c.data_pedida}, usada ${c.data_usada}, nuvem ~${Math.round(c.nuvem * 100)}%`;
        fig.append(img, legenda);
        return fig;
    }

    btnCapturar.addEventListener("click", async () => {
        const erro = areaInvalida(bounds);
        if (erro) return mostrar(erro, true);
        const dAntes = elDataAntes.value;
        const dDepois = elDataDepois.value;
        if (!dAntes || !dDepois) return mostrar("Escolha as duas datas.", true);
        if (dAntes >= dDepois) return mostrar("A data anterior precisa vir antes da recente.", true);

        btnCapturar.disabled = true;
        limparCapturas();
        try {
            mostrar("Capturando imagem 1/2 (pode levar ~15 s)…");
            const antes = await capturarUma(dAntes);
            mostrar("Capturando imagem 2/2…");
            const depois = await capturarUma(dDepois);
            if (antes.data_usada === depois.data_usada) {
                throw new Error("As duas capturas caíram no mesmo dia. Afaste as datas.");
            }
            capturas = { antes, depois };
            elPreview.replaceChildren(figura("Antes", antes), figura("Depois", depois));
            mostrar("Confira datas e nuvem e clique em “Usar estas imagens”.");
            btnUsar.disabled = false;
        } catch (err) {
            mostrar(err.name === "AbortError" ? "Tempo esgotado. Tente novamente." : err.message, true);
        } finally {
            btnCapturar.disabled = false;
        }
    });

    async function arquivoDe(c, rotulo) {
        const resp = await fetch(c.url);
        if (!resp.ok) throw new Error("Não foi possível baixar a imagem capturada.");
        const blob = await resp.blob();
        return new File([blob], `satelite_${rotulo}_${c.data_usada}.png`, { type: "image/png" });
    }

    function preencher(idInput, arquivo) {
        const input = document.getElementById(idInput);
        if (!input) throw new Error("Campo de upload não encontrado.");
        const dt = new DataTransfer();
        dt.items.add(arquivo);
        input.files = dt.files;
        input.dispatchEvent(new Event("change", { bubbles: true }));
    }

    btnUsar.addEventListener("click", async () => {
        if (!capturas || !bounds) return;
        btnUsar.disabled = true;
        try {
            preencher("imagem-antiga", await arquivoDe(capturas.antes, "antes"));
            preencher("imagem-nova", await arquivoDe(capturas.depois, "depois"));
            const centro = bounds.getCenter();
            window.localizacaoMapa = { latitude: centro.lat, longitude: centro.lng };
            mostrar("Imagens carregadas no formulário abaixo.");
            document.getElementById("form-analise")?.scrollIntoView({ behavior: "smooth" });
        } catch (err) {
            mostrar(err.message, true);
        } finally {
            btnUsar.disabled = false;
        }
    });
});