document.addEventListener("DOMContentLoaded", () => {

    /* =====================================================
       AMAZÔNIA IA
       JAVASCRIPT PRINCIPAL
    ===================================================== */

    /* =====================================================
       ELEMENTOS DO FORMULÁRIO
    ===================================================== */

    const formAnalise =
        document.getElementById("form-analise");

    const imagemAntiga =
        document.getElementById("imagem-antiga");

    const imagemNova =
        document.getElementById("imagem-nova");

    const previewAntiga =
        document.getElementById("preview-antiga");

    const previewNova =
        document.getElementById("preview-nova");

    const previewAntigaImg =
        document.getElementById("preview-antiga-img");

    const previewNovaImg =
        document.getElementById("preview-nova-img");

    const nomeAntiga =
        document.getElementById("nome-antiga");

    const nomeNova =
        document.getElementById("nome-nova");

    const botaoAnalise =
        document.getElementById("botao-analise");

    const mensagemUpload =
        document.getElementById("mensagem-upload");


    /* =====================================================
       RESULTADOS
    ===================================================== */

    const resultadoPercentual =
        document.getElementById("resultado-percentual");

    const resultadoClassificacao =
        document.getElementById("resultado-classificacao");

    const resultadoIntensidade =
        document.getElementById("resultado-intensidade");

    const resultadoNivel =
        document.getElementById("resultado-nivel");

    const resultadoStatus =
        document.getElementById("resultado-status");

    const statusPercentual =
        document.getElementById("status-percentual");

    const statusClassificacao =
        document.getElementById("status-classificacao");

    const comparacaoStatus =
        document.getElementById("comparacao-status");


    /* =====================================================
       INTERPRETAÇÃO
    ===================================================== */

    const resultadoExplicacaoPrincipal =
        document.getElementById(
            "resultado-explicacao-principal"
        );

    const causaVegetacao =
        document.getElementById("causa-vegetacao");

    const causaSolo =
        document.getElementById("causa-solo");

    const causaCondicoes =
        document.getElementById("causa-condicoes");


    /* =====================================================
       IMAGENS DOS RESULTADOS
    ===================================================== */

    const imagemResultadoAnterior =
        document.getElementById(
            "resultado-imagem-anterior"
        );

    const imagemResultadoRecente =
        document.getElementById(
            "resultado-imagem-recente"
        );

    const imagemResultadoDiferenca =
        document.getElementById(
            "resultado-imagem-diferenca"
        );

    const imagemResultadoMapa =
        document.getElementById(
            "resultado-imagem-mapa"
        );


    /* =====================================================
       IMPACTO HUMANO E AMBIENTAL
    ===================================================== */

    const impactoTitulo =
        document.getElementById("impacto-titulo");

    const impactoResumoTexto =
        document.getElementById(
            "impacto-resumo-texto"
        );

    const impactoComunidades =
        document.getElementById(
            "impacto-comunidades"
        );

    const impactoAgua =
        document.getElementById(
            "impacto-agua"
        );

    const impactoTemperatura =
        document.getElementById(
            "impacto-temperatura"
        );

    const impactoClima =
        document.getElementById(
            "impacto-clima"
        );

    const impactoBiodiversidade =
        document.getElementById(
            "impacto-biodiversidade"
        );

    const impactoSoloHumano =
        document.getElementById(
            "impacto-solo-humano"
        );


    /* =====================================================
       STATUS DOS IMPACTOS
    ===================================================== */

    const impactoComunidadesStatus =
        document.getElementById(
            "impacto-comunidades-status"
        );

    const impactoAguaStatus =
        document.getElementById(
            "impacto-agua-status"
        );

    const impactoTemperaturaStatus =
        document.getElementById(
            "impacto-temperatura-status"
        );

    const impactoClimaStatus =
        document.getElementById(
            "impacto-clima-status"
        );

    const impactoBiodiversidadeStatus =
        document.getElementById(
            "impacto-biodiversidade-status"
        );

    const impactoSoloStatus =
        document.getElementById(
            "impacto-solo-status"
        );


    /* =====================================================
       FUNÇÕES BÁSICAS
    ===================================================== */

    function mostrarMensagem(texto, tipo = "") {

        if (!mensagemUpload) {
            return;
        }

        mensagemUpload.textContent = texto;

        mensagemUpload.classList.remove(
            "sucesso",
            "erro"
        );

        if (tipo) {
            mensagemUpload.classList.add(tipo);
        }
    }


    function numeroSeguro(valor, padrao = 0) {

        const numero = Number(valor);

        return Number.isFinite(numero)
            ? numero
            : padrao;
    }


    function textoValido(valor) {

        return (
            valor !== undefined &&
            valor !== null &&
            String(valor).trim() !== ""
        );
    }


    /* =====================================================
       VALIDAR ARQUIVOS
    ===================================================== */

    function arquivoValido(arquivo) {

        if (!arquivo) {
            return false;
        }

        const extensoes = [
            ".png",
            ".jpg",
            ".jpeg",
            ".tif",
            ".tiff"
        ];

        const nome =
            arquivo.name.toLowerCase();

        return extensoes.some(
            extensao =>
                nome.endsWith(extensao)
        );
    }


    /* =====================================================
       PREVIEW
    ===================================================== */

    function mostrarPreview(
        input,
        container,
        imagem,
        nome
    ) {

        if (
            !input ||
            !container ||
            !imagem ||
            !nome
        ) {
            return;
        }

        const arquivo =
            input.files[0];

        if (!arquivo) {

            container.hidden = true;

            return;
        }

        if (!arquivoValido(arquivo)) {

            mostrarMensagem(
                "Formato inválido. Use PNG, JPG, JPEG ou TIFF.",
                "erro"
            );

            input.value = "";

            container.hidden = true;

            verificarArquivos();

            return;
        }

        nome.textContent =
            arquivo.name;

        const nomeArquivo =
            arquivo.name.toLowerCase();

        if (
            nomeArquivo.endsWith(".tif") ||
            nomeArquivo.endsWith(".tiff")
        ) {

            container.hidden = false;

            imagem.removeAttribute("src");

            nome.textContent =
                `${arquivo.name} — arquivo TIFF selecionado`;

            return;
        }

        const leitor =
            new FileReader();

        leitor.onload =
            evento => {

                imagem.src =
                    evento.target.result;

                container.hidden =
                    false;
            };

        leitor.onerror =
            () => {

                mostrarMensagem(
                    "Não foi possível carregar a pré-visualização.",
                    "erro"
                );
            };

        leitor.readAsDataURL(
            arquivo
        );
    }


    function verificarArquivos() {

        const antiga =
            imagemAntiga?.files[0];

        const nova =
            imagemNova?.files[0];

        const arquivosValidos =
            antiga &&
            nova &&
            arquivoValido(antiga) &&
            arquivoValido(nova);

        if (arquivosValidos) {

            if (botaoAnalise) {

                botaoAnalise.disabled =
                    false;
            }

            mostrarMensagem(
                "✓ As duas imagens foram selecionadas. Você já pode iniciar a análise.",
                "sucesso"
            );

        } else {

            if (botaoAnalise) {

                botaoAnalise.disabled =
                    true;
            }
        }
    }


    imagemAntiga?.addEventListener(
        "change",
        () => {

            mostrarPreview(
                imagemAntiga,
                previewAntiga,
                previewAntigaImg,
                nomeAntiga
            );

            verificarArquivos();
        }
    );


    imagemNova?.addEventListener(
        "change",
        () => {

            mostrarPreview(
                imagemNova,
                previewNova,
                previewNovaImg,
                nomeNova
            );

            verificarArquivos();
        }
    );


    /* =====================================================
       FORMATAÇÃO
    ===================================================== */

    function formatarNivel(nivel) {

        const niveis = {
            baixo: "Baixo",
            media: "Média",
            medio: "Médio",
            médio: "Médio",
            moderado: "Moderado",
            alta: "Alta",
            alto: "Alto",
            muito_alto: "Muito alto",
            "muito alto": "Muito alto",
            "mudança baixa": "Mudança baixa",
            "mudança moderada": "Mudança moderada",
            "mudança alta": "Mudança alta",
            "mudança muito alta": "Mudança muito alta"
        };

        const chave =
            String(nivel || "")
                .toLowerCase()
                .trim();

        return (
            niveis[chave] ||
            nivel ||
            "Aguardando análise"
        );
    }


    function formatarPercentual(valor) {

        const numero =
            Number(valor);

        if (!Number.isFinite(numero)) {
            return "--";
        }

        return `${numero.toFixed(2)}%`;
    }


    function gerarNivel(percentual) {

        percentual =
            numeroSeguro(percentual);

        if (percentual < 5) {
            return "Mudança baixa";
        }

        if (percentual < 20) {
            return "Mudança moderada";
        }

        if (percentual < 40) {
            return "Mudança alta";
        }

        return "Mudança muito alta";
    }


    function gerarIntensidade(percentual) {

        percentual =
            numeroSeguro(percentual);

        if (percentual < 5) {
            return "Baixa";
        }

        if (percentual < 20) {
            return "Moderada";
        }

        if (percentual < 40) {
            return "Alta";
        }

        return "Muito alta";
    }


    /* =====================================================
       CACHE BUSTER
    ===================================================== */

    function atualizarImagem(
        elemento,
        caminho
    ) {

        if (!elemento || !caminho) {
            return;
        }

        if (
            caminho.startsWith("data:") ||
            caminho.startsWith("blob:")
        ) {

            elemento.src =
                caminho;

            return;
        }

        const separador =
            caminho.includes("?")
                ? "&"
                : "?";

        elemento.src =
            `${caminho}${separador}t=${Date.now()}`;
    }


    /* =====================================================
       STATUS DO IMPACTO
    ===================================================== */

    function atualizarStatusImpacto(
        elemento,
        texto,
        classe
    ) {

        if (!elemento) {
            return;
        }

        elemento.textContent =
            texto;

        elemento.classList.remove(
            "neutro",
            "baixo",
            "moderado",
            "alto",
            "critico"
        );

        elemento.classList.add(
            classe
        );
    }


    /* =====================================================
       CLASSIFICAÇÃO DO STATUS
    ===================================================== */

    function classificarImpacto(
        valor
    ) {

        const numero =
            numeroSeguro(valor);

        if (numero < 5) {

            return {
                texto: "Baixo",
                classe: "baixo"
            };
        }

        if (numero < 20) {

            return {
                texto: "Moderado",
                classe: "moderado"
            };
        }

        if (numero < 40) {

            return {
                texto: "Alto",
                classe: "alto"
            };
        }

        return {
            texto: "Muito alto",
            classe: "critico"
        };
    }


    /* =====================================================
       GERAR IMPACTO
       BASEADO NOS DADOS REAIS DO BACKEND
    ===================================================== */

    function gerarImpactoHumano(resultado) {

        resultado = resultado || {};

        // O backend retorna os impactos dentro de resultado.impactos_reais.
        // Usamos esse objeto antes dos textos genéricos do frontend.
        const impactosBackend =
            resultado.impactos_reais ||
            resultado.impactos ||
            null;

        if (impactosBackend && typeof impactosBackend === "object") {

            const percentual = numeroSeguro(
                resultado.percentual_mudanca ??
                resultado.percentual ??
                resultado.mudanca_percentual
            );

            const classificacao =
                classificarImpacto(percentual);

            const indicadores =
                resultado.indicadores_percentuais || {};

            const percentualIndicador = chave => {
                const valor = Number(indicadores[chave]);
                return Number.isFinite(valor)
                    ? `${valor.toFixed(2)}%`
                    : "não calculado";
            };

            const descricaoComIndicador = (chave, descricao) => {
                return `Indicador calculado: ${percentualIndicador(chave)}. ${descricao || "Não informado."}`;
            };

            const item = (chave, textoPadrao) => {
                const valor = impactosBackend[chave];
                return valor && typeof valor === "object"
                    ? valor
                    : {
                        titulo: chave,
                        nivel: "Dados insuficientes",
                        descricao: textoPadrao,
                        dados: {}
                    };
            };

            const comunidades = item(
                "comunidades",
                "Não foram recebidos dados suficientes para avaliar comunidades e pessoas."
            );
            const agua = item(
                "agua",
                "Não foram recebidos dados suficientes para avaliar recursos hídricos."
            );
            const temperatura = item(
                "temperatura",
                "Não foram recebidos dados meteorológicos suficientes para avaliar a temperatura."
            );
            const clima = item(
                "clima",
                "Não foram recebidos dados climáticos suficientes para esta análise."
            );
            const biodiversidade = item(
                "biodiversidade",
                "Não foram recebidos dados suficientes para avaliar a biodiversidade."
            );
            const solo = item(
                "solo",
                "Não foram recebidos dados suficientes para avaliar o solo."
            );

            const nivelParaStatus = nivel => {
                const chave = String(nivel || "")
                    .toLowerCase()
                    .normalize("NFD")
                    .replace(/[\u0300-\u036f]/g, "")
                    .trim();

                const mapa = {
                    "baixo": { texto: "Baixo", classe: "baixo" },
                    "medio": { texto: "Médio", classe: "moderado" },
                    "moderado": { texto: "Moderado", classe: "moderado" },
                    "alto": { texto: "Alto", classe: "alto" },
                    "muito alto": { texto: "Muito alto", classe: "critico" },
                    "dados insuficientes": { texto: "Dados insuficientes", classe: "neutro" }
                };

                return mapa[chave] || classificacao;
            };

            return {
                titulo: "Resultado da análise ambiental",
                resumo: "Os impactos foram calculados com base nos resultados da comparação das imagens e nos dados ambientais disponíveis.",
                comunidades: descricaoComIndicador("comunidades", comunidades.descricao),
                agua: descricaoComIndicador("agua", agua.descricao),
                temperatura: descricaoComIndicador("temperatura", temperatura.descricao),
                clima: descricaoComIndicador("clima", clima.descricao),
                biodiversidade: descricaoComIndicador("biodiversidade", biodiversidade.descricao),
                solo: descricaoComIndicador("solo", solo.descricao),
                status: nivelParaStatus(comunidades.nivel).texto,
                classe: nivelParaStatus(comunidades.nivel).classe,
                statusPorCartao: {
                    comunidades: nivelParaStatus(comunidades.nivel),
                    agua: nivelParaStatus(agua.nivel),
                    temperatura: nivelParaStatus(temperatura.nivel),
                    clima: nivelParaStatus(clima.nivel),
                    biodiversidade: nivelParaStatus(biodiversidade.nivel),
                    solo: nivelParaStatus(solo.nivel)
                }
            };
        }

        const percentual = numeroSeguro(
            resultado.percentual_mudanca ??
            resultado.percentual ??
            resultado.mudanca_percentual
        );

        const classificacao = classificarImpacto(percentual);

        return {
            titulo: "Resultado da análise ambiental",
            resumo: "A interpretação abaixo foi gerada a partir dos indicadores disponíveis no processamento das imagens.",
            comunidades: "A análise visual não fornece, por si só, dados suficientes para determinar impactos diretos sobre comunidades.",
            agua: "Não foram identificados dados específicos sobre alteração de recursos hídricos nesta análise.",
            temperatura: "A comparação das imagens não permite estimar diretamente a temperatura local.",
            clima: "A comparação visual das imagens não permite determinar alterações climáticas de forma direta.",
            biodiversidade: "A análise visual isolada não permite determinar impactos específicos sobre espécies ou biodiversidade.",
            solo: "Não foram fornecidos indicadores específicos suficientes para caracterizar alterações no solo.",
            status: classificacao.texto,
            classe: classificacao.classe
        };
    }

    /* =====================================================
       ATUALIZAR IMPACTO HUMANO
    ===================================================== */

    function atualizarImpactoHumano(resultado) {

        const impacto =
            gerarImpactoHumano(resultado);

        if (impactoTitulo) {

            impactoTitulo.textContent =
                impacto.titulo;
        }

        if (impactoResumoTexto) {

            impactoResumoTexto.textContent =
                impacto.resumo;
        }

        if (impactoComunidades) {

            impactoComunidades.textContent =
                impacto.comunidades;
        }

        if (impactoAgua) {

            impactoAgua.textContent =
                impacto.agua;
        }

        if (impactoTemperatura) {

            impactoTemperatura.textContent =
                impacto.temperatura;
        }

        if (impactoClima) {

            impactoClima.textContent =
                impacto.clima;
        }

        if (impactoBiodiversidade) {

            impactoBiodiversidade.textContent =
                impacto.biodiversidade;
        }

        if (impactoSoloHumano) {

            impactoSoloHumano.textContent =
                impacto.solo;
        }

        const elementosStatus = [
            impactoComunidadesStatus,
            impactoAguaStatus,
            impactoTemperaturaStatus,
            impactoClimaStatus,
            impactoBiodiversidadeStatus,
            impactoSoloStatus
        ];

        const statusPorCartao = impacto.statusPorCartao || {};
        const statusCartoes = [
            [impactoComunidadesStatus, statusPorCartao.comunidades],
            [impactoAguaStatus, statusPorCartao.agua],
            [impactoTemperaturaStatus, statusPorCartao.temperatura],
            [impactoClimaStatus, statusPorCartao.clima],
            [impactoBiodiversidadeStatus, statusPorCartao.biodiversidade],
            [impactoSoloStatus, statusPorCartao.solo]
        ];

        statusCartoes.forEach(([elemento, status]) => {
            atualizarStatusImpacto(
                elemento,
                status?.texto || impacto.status,
                status?.classe || impacto.classe
            );
        });

        console.log(
            "🌍 Impacto atualizado:",
            impacto
        );
    }


    /* =====================================================
       INTERPRETAÇÃO
    ===================================================== */

    function gerarInterpretacaoPadrao(
        percentual
    ) {

        if (percentual < 5) {

            return {
                explicacao:
                    "A comparação identificou poucas diferenças visuais entre as imagens.",

                vegetacao:
                    "Não há dados suficientes para afirmar alterações específicas na cobertura vegetal.",

                solo:
                    "Não há dados suficientes para caracterizar alterações específicas no solo.",

                condicoes:
                    "Diferenças de iluminação, sombras, nuvens ou qualidade das imagens podem influenciar o resultado."
            };
        }

        if (percentual < 20) {

            return {
                explicacao:
                    "A análise identificou diferenças visuais entre os períodos analisados.",

                vegetacao:
                    "A alteração visual não confirma, isoladamente, mudança na cobertura vegetal.",

                solo:
                    "A alteração visual pode estar relacionada a diferentes características da superfície e necessita de dados adicionais.",

                condicoes:
                    "Iluminação, sombras, nuvens e diferenças entre as datas das imagens podem influenciar o resultado."
            };
        }

        return {
            explicacao:
                "A análise identificou diferenças visuais significativas entre as imagens. As áreas destacadas devem ser verificadas para identificar a origem das alterações.",

            vegetacao:
                "A presença de diferença visual não confirma automaticamente perda ou ganho de vegetação sem indicadores específicos.",

            solo:
                "Diferenças extensas na superfície devem ser verificadas com dados adicionais antes de serem classificadas como alteração do solo.",

            condicoes:
                "Mesmo com mudanças intensas, fatores como nuvens, sombras, estação do ano e qualidade das imagens devem ser considerados."
        };
    }


    function atualizarInterpretacao(resultado) {

        const percentual =
            numeroSeguro(
                resultado.percentual_mudanca ??
                resultado.percentual ??
                resultado.mudanca_percentual
            );

        const padrao =
            gerarInterpretacaoPadrao(percentual);

        if (resultadoExplicacaoPrincipal) {

            resultadoExplicacaoPrincipal.textContent =
                resultado.explicacao_principal ??
                resultado.explicacao ??
                padrao.explicacao;
        }

        if (causaVegetacao) {

            causaVegetacao.textContent =
                resultado.causa_vegetacao ??
                padrao.vegetacao;
        }

        if (causaSolo) {

            causaSolo.textContent =
                resultado.causa_solo ??
                padrao.solo;
        }

        if (causaCondicoes) {

            causaCondicoes.textContent =
                resultado.causa_condicoes ??
                padrao.condicoes;
        }
    }


    /* =====================================================
       ATUALIZAR RESULTADOS
    ===================================================== */

    function atualizarResultados(resultado) {

        if (!resultado) {

            console.error(
                "Nenhum resultado foi recebido."
            );

            return;
        }

        console.log(
            "🌳 Resultado recebido:",
            resultado
        );

        const percentual =
            numeroSeguro(
                resultado.percentual_mudanca ??
                resultado.percentual ??
                resultado.mudanca_percentual ??
                resultado.percentual_de_mudanca
            );

        const percentualFormatado =
            formatarPercentual(percentual);


        if (resultadoPercentual) {

            resultadoPercentual.textContent =
                percentualFormatado;
        }

        if (statusPercentual) {

            statusPercentual.textContent =
                percentualFormatado;
        }


        const classificacao =
            resultado.classificacao ??
            resultado.nivel ??
            gerarNivel(percentual);


        if (resultadoClassificacao) {

            resultadoClassificacao.textContent =
                classificacao;
        }

        if (statusClassificacao) {

            statusClassificacao.textContent =
                classificacao;
        }


        const intensidade =
            resultado.intensidade ??
            resultado.nivel_intensidade ??
            gerarIntensidade(percentual);


        if (resultadoIntensidade) {

            resultadoIntensidade.textContent =
                intensidade;
        }


        const nivel =
            resultado.nivel ??
            resultado.classificacao ??
            gerarNivel(percentual);


        if (resultadoNivel) {

            resultadoNivel.textContent =
                formatarNivel(nivel);
        }


        if (resultadoStatus) {

            resultadoStatus.textContent =
                "Análise concluída";
        }

        if (comparacaoStatus) {

            comparacaoStatus.textContent =
                "Análise concluída";
        }


        /* INTERPRETAÇÃO */

        atualizarInterpretacao(
            resultado
        );


        /* IMPACTO - AGORA RECEBE RESULTADO COMPLETO */

        atualizarImpactoHumano(
            resultado
        );


        /* ================================================
           IMAGEM ANTERIOR
        ================================================ */

        const imagemAnterior =
            resultado.imagem_anterior ??
            resultado.imagem_antiga ??
            resultado.url_imagem_antiga ??
            null;

        if (imagemAnterior) {

            atualizarImagem(
                imagemResultadoAnterior,
                imagemAnterior
            );

        } else if (
            previewAntigaImg?.src &&
            imagemResultadoAnterior
        ) {

            imagemResultadoAnterior.src =
                previewAntigaImg.src;
        }


        /* ================================================
           IMAGEM RECENTE
        ================================================ */

        const imagemRecente =
            resultado.imagem_recente ??
            resultado.imagem_nova ??
            resultado.url_imagem_nova ??
            null;

        if (imagemRecente) {

            atualizarImagem(
                imagemResultadoRecente,
                imagemRecente
            );

        } else if (
            previewNovaImg?.src &&
            imagemResultadoRecente
        ) {

            imagemResultadoRecente.src =
                previewNovaImg.src;
        }


        /* ================================================
           IMAGEM DIFERENÇA
        ================================================ */

        const imagemDiferenca =
            resultado.imagem_diferenca ??
            resultado.mapa_diferenca ??
            resultado.diferenca ??
            resultado.url_imagem_diferenca ??
            null;

        if (imagemDiferenca) {

            atualizarImagem(
                imagemResultadoDiferenca,
                imagemDiferenca
            );
        }


        /* ================================================
           MAPA DE MUDANÇAS
        ================================================ */

        const imagemMapa =
            resultado.imagem_mapa ??
            resultado.mapa_mudancas ??
            resultado.mapa ??
            resultado.url_imagem_mapa ??
            null;

        if (imagemMapa) {

            atualizarImagem(
                imagemResultadoMapa,
                imagemMapa
            );
        }


        /* ================================================
           COMPARADOR
        ================================================ */

        const imagemBase =
            document.querySelector(
                ".comparador-imagem--base"
            );

        const imagemCamada =
            document.querySelector(
                ".comparador-camada img"
            );


        if (imagemAnterior) {

            atualizarImagem(
                imagemBase,
                imagemAnterior
            );

        } else if (
            previewAntigaImg?.src &&
            imagemBase
        ) {

            imagemBase.src =
                previewAntigaImg.src;
        }


        if (imagemRecente) {

            atualizarImagem(
                imagemCamada,
                imagemRecente
            );

        } else if (
            previewNovaImg?.src &&
            imagemCamada
        ) {

            imagemCamada.src =
                previewNovaImg.src;
        }


        const controleAtual =
            document.querySelector(
                "[data-comparador-controle]"
            );

        if (controleAtual) {

            atualizarComparador(
                controleAtual.value
            );
        }
    }


    function obterLocalizacao() {
        return new Promise(resolve => {
            if (!navigator.geolocation) {
                resolve(null);
                return;
            }

            navigator.geolocation.getCurrentPosition(
                posicao => resolve({
                    latitude: posicao.coords.latitude,
                    longitude: posicao.coords.longitude
                }),
                erro => {
                    console.warn("Localização não autorizada ou indisponível:", erro.message);
                    resolve(null);
                },
                {
                    enableHighAccuracy: false,
                    timeout: 10000,
                    maximumAge: 300000
                }
            );
        });
    }


    /* =====================================================
       ENVIAR ANÁLISE PARA FLASK
    ===================================================== */

    formAnalise?.addEventListener(
        "submit",
        async evento => {

            evento.preventDefault();

            const arquivoAntigo =
                imagemAntiga?.files[0];

            const arquivoNovo =
                imagemNova?.files[0];


            if (
                !arquivoAntigo ||
                !arquivoNovo
            ) {

                mostrarMensagem(
                    "Selecione as duas imagens.",
                    "erro"
                );

                return;
            }


            if (
                !arquivoValido(arquivoAntigo) ||
                !arquivoValido(arquivoNovo)
            ) {

                mostrarMensagem(
                    "Um ou mais arquivos possuem formato inválido.",
                    "erro"
                );

                return;
            }


            if (botaoAnalise) {

                botaoAnalise.disabled =
                    true;

                botaoAnalise.textContent =
                    "Analisando imagens...";
            }


            mostrarMensagem(
                "🛰️ O Amazônia IA está comparando as imagens..."
            );


            try {

                const dados =
                    new FormData();

                dados.append(
                    "imagem_antiga",
                    arquivoAntigo
                );

                dados.append(
                    "imagem_nova",
                    arquivoNovo
                );

                const localizacao = await obterLocalizacao();

                if (localizacao) {
                    dados.append("latitude", localizacao.latitude);
                    dados.append("longitude", localizacao.longitude);
                    mostrarMensagem(
                        "🛰️ Imagens comparadas. Consultando temperatura, chuva e umidade da localização..."
                    );
                } else {
                    mostrarMensagem(
                        "🛰️ Imagens comparadas. Localização não autorizada; os dados meteorológicos ficarão indisponíveis."
                    );
                }


                const resposta =
                    await fetch(
                        "/analisar",
                        {
                            method: "POST",
                            body: dados
                        }
                    );


                let resultado;

                try {

                    resultado =
                        await resposta.json();

                } catch {

                    throw new Error(
                        "O servidor retornou uma resposta inválida."
                    );
                }


                if (!resposta.ok) {

                    throw new Error(
                        resultado.mensagem ??
                        resultado.erro ??
                        "Erro durante a análise."
                    );
                }


                if (
                    resultado.sucesso === false
                ) {

                    throw new Error(
                        resultado.mensagem ??
                        resultado.erro ??
                        "Erro durante a análise."
                    );
                }


                const dadosResultado =
                    resultado.resultado ??
                    resultado;


                atualizarResultados(
                    dadosResultado
                );


                mostrarMensagem(
                    resultado.mensagem ??
                    "✓ Análise concluída com sucesso!",
                    "sucesso"
                );


                if (botaoAnalise) {

                    botaoAnalise.textContent =
                        "Iniciar nova análise";

                    botaoAnalise.disabled =
                        false;
                }


                setTimeout(
                    () => {

                        document
                            .getElementById(
                                "monitoramento"
                            )
                            ?.scrollIntoView({
                                behavior: "smooth",
                                block: "start"
                            });

                    },
                    500
                );

            } catch (erro) {

                console.error(
                    "❌ Erro na análise:",
                    erro
                );

                mostrarMensagem(
                    `Erro: ${erro.message}`,
                    "erro"
                );


                if (resultadoStatus) {

                    resultadoStatus.textContent =
                        "Erro na análise";
                }


                if (comparacaoStatus) {

                    comparacaoStatus.textContent =
                        "Erro";
                }


                if (botaoAnalise) {

                    botaoAnalise.textContent =
                        "Tentar novamente";

                    botaoAnalise.disabled =
                        false;
                }
            }
        }
    );


    /* =====================================================
       COMPARADOR DE IMAGENS
    ===================================================== */

    const camada =
        document.querySelector(
            "[data-comparador-camada]"
        );

    const linha =
        document.querySelector(
            "[data-comparador-linha]"
        );

    const controle =
        document.querySelector(
            "[data-comparador-controle]"
        );


    function atualizarComparador(valor) {

        const numero =
            Number(valor);

        const valorSeguro =
            Math.min(
                100,
                Math.max(
                    0,
                    Number.isFinite(numero)
                        ? numero
                        : 50
                )
            );


        if (camada) {

            camada.style.width =
                `${valorSeguro}%`;
        }


        if (linha) {

            linha.style.left =
                `${valorSeguro}%`;
        }
    }


    if (controle) {

        atualizarComparador(
            controle.value
        );

        controle.addEventListener(
            "input",
            () => {

                atualizarComparador(
                    controle.value
                );
            }
        );
    }


    /* =====================================================
       ASSISTENTE AMAZÔNIA IA
    ===================================================== */

    const botaoAssistente =
        document.getElementById(
            "botao-assistente"
        );

    const assistente =
        document.getElementById(
            "assistente"
        );

    const fecharAssistente =
        document.getElementById(
            "fechar-assistente"
        );

    const mensagensAssistente =
        document.getElementById(
            "assistente-mensagens"
        );

    const formAssistente =
        document.getElementById(
            "form-assistente"
        );

    const entradaAssistente =
        document.getElementById(
            "entrada-assistente"
        );

    const botaoEnviar =
        document.getElementById(
            "enviar-assistente"
        );


    botaoAssistente?.addEventListener(
        "click",
        () => {

            if (!assistente) {
                return;
            }

            assistente.hidden =
                !assistente.hidden;

            botaoAssistente.setAttribute(
                "aria-expanded",
                String(!assistente.hidden)
            );

            if (!assistente.hidden) {

                setTimeout(
                    () => {

                        entradaAssistente?.focus();

                    },
                    100
                );
            }
        }
    );


    fecharAssistente?.addEventListener(
        "click",
        () => {

            if (!assistente) {
                return;
            }

            assistente.hidden =
                true;

            botaoAssistente?.setAttribute(
                "aria-expanded",
                "false"
            );
        }
    );


    function adicionarMensagem(
        texto,
        tipo = "usuario"
    ) {

        if (!mensagensAssistente) {
            return;
        }

        const mensagem =
            document.createElement("div");

        mensagem.className =
            `mensagem mensagem-${tipo}`;


        const avatar =
            document.createElement("div");

        avatar.className =
            "mensagem-avatar";

        avatar.textContent =
            tipo === "ia"
                ? "🌳"
                : "👤";


        const conteudo =
            document.createElement("div");

        conteudo.className =
            "mensagem-conteudo";


        const paragrafo =
            document.createElement("p");

        paragrafo.textContent =
            texto;


        conteudo.appendChild(
            paragrafo
        );

        mensagem.appendChild(
            avatar
        );

        mensagem.appendChild(
            conteudo
        );

        mensagensAssistente.appendChild(
            mensagem
        );

        mensagensAssistente.scrollTop =
            mensagensAssistente.scrollHeight;
    }


    function respostaLocal(pergunta) {

        const texto =
            String(pergunta || "")
                .toLowerCase();

        if (
            texto.includes("oi") ||
            texto.includes("olá") ||
            texto.includes("ola")
        ) {

            return "Olá! 🌳 Estou aqui para ajudar você a entender os resultados do Amazônia IA.";
        }

        if (texto.includes("ndvi")) {

            return "O NDVI é um índice utilizado para avaliar a presença e a intensidade da vegetação.";
        }

        if (texto.includes("desmatamento")) {

            return "Uma diferença visual entre duas imagens não confirma automaticamente a ocorrência de desmatamento.";
        }

        if (
            texto.includes("funciona") ||
            texto.includes("compar")
        ) {

            return "O Amazônia IA compara as imagens e identifica diferenças visuais entre os períodos analisados.";
        }

        if (
            texto.includes("mudança") ||
            texto.includes("mudanca") ||
            texto.includes("resultado")
        ) {

            return "Uma mudança detectada indica que existem diferenças visuais entre as imagens. São necessários indicadores adicionais para identificar automaticamente a causa.";
        }

        if (
            texto.includes("vegetação") ||
            texto.includes("vegetacao")
        ) {

            return "A identificação precisa de mudanças na vegetação pode utilizar índices espectrais, como o NDVI, quando as imagens possuem os dados necessários.";
        }

        if (texto.includes("mapa")) {

            return "O mapa de diferença destaca visualmente as regiões onde foram identificadas diferenças entre os dois períodos.";
        }

        return "Posso ajudar você a entender os resultados do Amazônia IA, mudanças detectadas, mapas, vegetação, solo e indicadores ambientais. 🌳";
    }


    async function processarPergunta(pergunta) {

        const perguntaLimpa =
            pergunta?.trim();

        if (!perguntaLimpa) {
            return;
        }


        adicionarMensagem(
            perguntaLimpa,
            "usuario"
        );


        if (entradaAssistente) {

            entradaAssistente.value =
                "";
        }


        if (botaoEnviar) {

            botaoEnviar.disabled =
                true;
        }


        try {

            const resposta =
                await fetch(
                    "/perguntar",
                    {
                        method: "POST",

                        headers: {
                            "Content-Type":
                                "application/json"
                        },

                        body:
                            JSON.stringify({
                                pergunta:
                                    perguntaLimpa
                            })
                    }
                );


            let resultado;

            try {

                resultado =
                    await resposta.json();

            } catch {

                resultado =
                    null;
            }


            if (
                resposta.ok &&
                resultado?.sucesso
            ) {

                adicionarMensagem(
                    resultado.resposta,
                    "ia"
                );

            } else {

                adicionarMensagem(
                    respostaLocal(
                        perguntaLimpa
                    ),
                    "ia"
                );
            }

        } catch (erro) {

            console.warn(
                "Assistente usando resposta local:",
                erro
            );

            adicionarMensagem(
                respostaLocal(
                    perguntaLimpa
                ),
                "ia"
            );

        } finally {

            if (botaoEnviar) {

                botaoEnviar.disabled =
                    false;
            }

            entradaAssistente?.focus();
        }
    }


    formAssistente?.addEventListener(
        "submit",
        evento => {

            evento.preventDefault();

            processarPergunta(
                entradaAssistente?.value
            );
        }
    );


    document
        .querySelectorAll(".sugestao")
        .forEach(
            botao => {

                botao.addEventListener(
                    "click",
                    () => {

                        processarPergunta(
                            botao.dataset.pergunta
                        );
                    }
                );
            }
        );


    /* =====================================================
       ESC PARA FECHAR
    ===================================================== */

    document.addEventListener(
        "keydown",
        evento => {

            if (
                evento.key === "Escape" &&
                assistente &&
                !assistente.hidden
            ) {

                assistente.hidden =
                    true;

                botaoAssistente?.setAttribute(
                    "aria-expanded",
                    "false"
                );
            }
        }
    );


    /* =====================================================
       COMPARAÇÃO MODERNA — ABAS
    ===================================================== */

    const comparacaoGrade =
        document.querySelector(
            ".comparacao-grade"
        );

    const abasComparacao =
        document.querySelectorAll(
            ".comparacao-aba"
        );


    function mudarModoComparacao(modo) {

        if (!comparacaoGrade) {
            return;
        }


        comparacaoGrade.classList.remove(
            "modo-anterior",
            "modo-recente"
        );


        abasComparacao.forEach(
            aba => {

                aba.classList.remove(
                    "ativa"
                );
            }
        );


        const abaAtiva =
            document.querySelector(
                `.comparacao-aba[data-modo="${modo}"]`
            );

        abaAtiva?.classList.add(
            "ativa"
        );


        if (modo === "anterior") {

            comparacaoGrade.classList.add(
                "modo-anterior"
            );
        }


        if (modo === "recente") {

            comparacaoGrade.classList.add(
                "modo-recente"
            );
        }
    }


    abasComparacao.forEach(
        aba => {

            aba.addEventListener(
                "click",
                () => {

                    mudarModoComparacao(
                        aba.dataset.modo
                    );
                }
            );
        }
    );


    /* =====================================================
       INICIALIZAÇÃO
    ===================================================== */

    verificarArquivos();

    console.log(
        "🌳 AMAZÔNIA IA INICIADO COM SUCESSO"
    );

});