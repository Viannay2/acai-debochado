/* Ajustador de foto: arrastar p/ centralizar, pinça ou controle de zoom,
   prévia no formato final e recorte de verdade no arquivo enviado.
   Sem biblioteca: canvas + pointer events. A orientação da foto de
   câmera (EXIF) é respeitada ao decodificar. */
(function () {
  "use strict";

  var ESTILO = [
    ".ajuste-veu{position:fixed;inset:0;background:rgba(42,21,64,.72);",
    "z-index:90;display:flex;align-items:center;justify-content:center;",
    "padding:14px}",
    ".ajuste-caixa{background:#fff;border-radius:22px;padding:16px;",
    "width:100%;max-width:460px;max-height:94vh;overflow-y:auto}",
    ".ajuste-caixa h2{margin:0 0 4px;font-size:21px}",
    ".ajuste-dica{color:#6d5b8f;font-size:14px;margin:0 0 12px}",
    ".ajuste-moldura{position:relative;overflow:hidden;background:#2a1540;",
    "border-radius:16px;margin:0 auto;touch-action:none;cursor:grab}",
    ".ajuste-moldura.redonda{border-radius:50%}",
    ".ajuste-moldura img{position:absolute;max-width:none;border-radius:0;",
    "user-select:none;-webkit-user-drag:none;pointer-events:none}",
    ".ajuste-zoom{display:flex;align-items:center;gap:10px;margin:12px 0 4px;",
    "font-weight:800;color:#4c1d95}",
    ".ajuste-zoom input{flex:1;margin:0;padding:0;accent-color:#7c3aed}",
    ".ajuste-botoes{display:flex;flex-direction:column;gap:8px;margin-top:10px}",
    ".ajuste-botoes button{margin:0}",
    ".ajuste-linha{display:flex;gap:8px}",
    ".ajuste-linha button{flex:1}",
    ".foto-previa{display:block;width:120px;height:90px;object-fit:cover;",
    "border-radius:14px;margin:8px 0}",
    ".foto-previa.redonda{width:90px;border-radius:50%}",
    ".foto-previa.banner{width:180px;height:75px}",
  ].join("");

  function garantirEstilo() {
    if (document.getElementById("ajuste-foto-estilo")) return;
    var estilo = document.createElement("style");
    estilo.id = "ajuste-foto-estilo";
    estilo.textContent = ESTILO;
    document.head.append(estilo);
  }

  // Decodifica já com a orientação do EXIF aplicada.
  async function decodificar(arquivo) {
    if (window.createImageBitmap) {
      try {
        return await createImageBitmap(arquivo,
          { imageOrientation: "from-image" });
      } catch (e) { /* cai p/ <img>, que também respeita o EXIF */ }
    }
    var url = URL.createObjectURL(arquivo);
    try {
      var img = new Image();
      img.src = url;
      await img.decode();
      return img;
    } finally {
      setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
    }
  }

  function larguraDe(img) { return img.naturalWidth || img.width; }
  function alturaDe(img) { return img.naturalHeight || img.height; }

  /* Abre o ajustador. Resolve com o arquivo recortado (JPEG), com o
     arquivo original ("usar sem ajustar") ou null (cancelou). */
  async function ajustarFoto(arquivo, opcoes) {
    opcoes = opcoes || {};
    var proporcao = opcoes.proporcao || 4 / 3;      // largura / altura
    var saidaLargura = opcoes.larguraSaida || 800;
    var titulo = opcoes.titulo || "Ajustar foto";
    garantirEstilo();

    var imagem;
    try {
      imagem = await decodificar(arquivo);
    } catch (e) {
      return arquivo; // não deu p/ abrir aqui: envia como está, sem travar
    }

    return new Promise(function (resolver) {
      var veu = document.createElement("div");
      veu.className = "ajuste-veu";
      veu.setAttribute("role", "dialog");
      veu.setAttribute("aria-label", titulo);

      var caixa = document.createElement("div");
      caixa.className = "ajuste-caixa";
      var cabecalho = document.createElement("h2");
      cabecalho.textContent = titulo;
      var dica = document.createElement("p");
      dica.className = "ajuste-dica";
      dica.textContent = "Arraste a foto com o dedo para centralizar e " +
        "use a pinça ou o controle para dar zoom. É assim que ela " +
        "vai aparecer.";

      var moldura = document.createElement("div");
      moldura.className = "ajuste-moldura" + (opcoes.redondo ? " redonda" : "");
      var foto = document.createElement("img");
      foto.alt = "";
      moldura.append(foto);

      var linhaZoom = document.createElement("label");
      linhaZoom.className = "ajuste-zoom";
      var zoom = document.createElement("input");
      zoom.type = "range";
      zoom.min = "1"; zoom.max = "3"; zoom.step = "0.01"; zoom.value = "1";
      zoom.setAttribute("aria-label", "Zoom da foto");
      linhaZoom.append(document.createTextNode("−"), zoom,
                       document.createTextNode("+"));

      var botoes = document.createElement("div");
      botoes.className = "ajuste-botoes";
      var usar = document.createElement("button");
      usar.type = "button";
      usar.textContent = "✅ Usar esta foto";
      var linha = document.createElement("div");
      linha.className = "ajuste-linha";
      var trocar = document.createElement("button");
      trocar.type = "button"; trocar.className = "secundario";
      trocar.textContent = "🔄 Trocar foto";
      var cancelar = document.createElement("button");
      cancelar.type = "button"; cancelar.className = "secundario";
      cancelar.textContent = "Cancelar";
      linha.append(trocar, cancelar);
      var semAjustar = document.createElement("button");
      semAjustar.type = "button"; semAjustar.className = "secundario";
      semAjustar.textContent = "Usar sem ajustar";
      botoes.append(usar, linha, semAjustar);

      var seletor = document.createElement("input");
      seletor.type = "file";
      seletor.accept = "image/jpeg,image/png,image/webp";
      seletor.hidden = true;

      caixa.append(cabecalho, dica, moldura, linhaZoom, botoes, seletor);
      veu.append(caixa);
      document.body.append(veu);

      // Estado do enquadramento, em pixels da moldura na tela.
      var molduraL = 0, molduraA = 0, escalaMin = 1, escala = 1;
      var posX = 0, posY = 0, urlAtual = null;

      function limitar() {
        var w = larguraDe(imagem) * escala, h = alturaDe(imagem) * escala;
        posX = Math.min(0, Math.max(molduraL - w, posX));
        posY = Math.min(0, Math.max(molduraA - h, posY));
      }
      function desenhar() {
        limitar();
        foto.style.width = (larguraDe(imagem) * escala) + "px";
        foto.style.height = (alturaDe(imagem) * escala) + "px";
        foto.style.left = posX + "px";
        foto.style.top = posY + "px";
        zoom.value = String(escala / escalaMin);
      }
      function enquadrar() {
        var disponivel = Math.min(caixa.clientWidth - 32, 428);
        molduraL = disponivel;
        molduraA = disponivel / proporcao;
        var teto = window.innerHeight * 0.52;
        if (molduraA > teto) {
          molduraA = teto;
          molduraL = teto * proporcao;
        }
        moldura.style.width = molduraL + "px";
        moldura.style.height = molduraA + "px";
        escalaMin = Math.max(molduraL / larguraDe(imagem),
                             molduraA / alturaDe(imagem));
        escala = escalaMin;
        posX = (molduraL - larguraDe(imagem) * escala) / 2;
        posY = (molduraA - alturaDe(imagem) * escala) / 2;
        desenhar();
      }
      function mostrar(arquivoNovo, imagemNova) {
        arquivo = arquivoNovo;
        imagem = imagemNova;
        if (urlAtual) URL.revokeObjectURL(urlAtual);
        urlAtual = URL.createObjectURL(arquivo);
        foto.src = urlAtual;
        enquadrar();
      }
      mostrar(arquivo, imagem);

      function aplicarZoom(novaEscala, centroX, centroY) {
        novaEscala = Math.min(escalaMin * 3,
                              Math.max(escalaMin, novaEscala));
        var cx = centroX == null ? molduraL / 2 : centroX;
        var cy = centroY == null ? molduraA / 2 : centroY;
        posX = cx - (cx - posX) * (novaEscala / escala);
        posY = cy - (cy - posY) * (novaEscala / escala);
        escala = novaEscala;
        desenhar();
      }
      zoom.oninput = function () {
        aplicarZoom(escalaMin * Number(zoom.value));
      };

      // Arrastar com um dedo/mouse e pinça com dois dedos.
      var ponteiros = new Map();
      var pincaDist = 0, pincaEscala = 1;
      moldura.addEventListener("pointerdown", function (e) {
        moldura.setPointerCapture(e.pointerId);
        ponteiros.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (ponteiros.size === 2) {
          var p = Array.from(ponteiros.values());
          pincaDist = Math.hypot(p[0].x - p[1].x, p[0].y - p[1].y);
          pincaEscala = escala;
        }
      });
      moldura.addEventListener("pointermove", function (e) {
        if (!ponteiros.has(e.pointerId)) return;
        var anterior = ponteiros.get(e.pointerId);
        ponteiros.set(e.pointerId, { x: e.clientX, y: e.clientY });
        if (ponteiros.size === 1) {
          posX += e.clientX - anterior.x;
          posY += e.clientY - anterior.y;
          desenhar();
        } else if (ponteiros.size === 2 && pincaDist > 0) {
          var p = Array.from(ponteiros.values());
          var dist = Math.hypot(p[0].x - p[1].x, p[0].y - p[1].y);
          var ret = moldura.getBoundingClientRect();
          aplicarZoom(pincaEscala * dist / pincaDist,
                      (p[0].x + p[1].x) / 2 - ret.left,
                      (p[0].y + p[1].y) / 2 - ret.top);
        }
      });
      function soltar(e) { ponteiros.delete(e.pointerId); }
      moldura.addEventListener("pointerup", soltar);
      moldura.addEventListener("pointercancel", soltar);

      function fechar(resultado) {
        if (urlAtual) URL.revokeObjectURL(urlAtual);
        veu.remove();
        resolver(resultado);
      }
      cancelar.onclick = function () { fechar(null); };
      semAjustar.onclick = function () { fechar(arquivo); };
      trocar.onclick = function () { seletor.click(); };
      seletor.onchange = async function () {
        var novo = seletor.files[0];
        seletor.value = "";
        if (!novo) return;
        try {
          mostrar(novo, await decodificar(novo));
        } catch (e) { /* mantém a foto atual */ }
      };
      usar.onclick = function () {
        var saidaAltura = Math.round(saidaLargura / proporcao);
        var tela = document.createElement("canvas");
        tela.width = saidaLargura;
        tela.height = saidaAltura;
        var ctx = tela.getContext("2d");
        ctx.fillStyle = "#fff";
        ctx.fillRect(0, 0, saidaLargura, saidaAltura);
        ctx.drawImage(imagem,
          -posX / escala, -posY / escala,
          molduraL / escala, molduraA / escala,
          0, 0, saidaLargura, saidaAltura);
        tela.toBlob(function (blob) {
          if (!blob) { fechar(arquivo); return; }
          var nome = (arquivo.name || "foto").replace(/\.[^.]+$/, "") +
                     ".jpg";
          fechar(new File([blob], nome, { type: "image/jpeg" }));
        }, "image/jpeg", 0.88);
      };
      usar.focus();
    });
  }

  /* Liga o ajustador num <input type=file>: ao escolher a foto abre o
     ajustador, guarda o arquivo recortado no próprio campo (p/ o envio
     usar) e mostra uma prévia ao lado. Cancelar limpa a escolha. */
  function ligarAjusteFoto(campo, opcoes) {
    if (!campo || campo.dataset.ajusteLigado) return;
    campo.dataset.ajusteLigado = "1";
    garantirEstilo();
    var previa = document.createElement("img");
    previa.className = "foto-previa" +
      (opcoes && opcoes.redondo ? " redonda"
       : opcoes && opcoes.proporcao > 2 ? " banner" : "");
    previa.alt = "Foto escolhida";
    previa.hidden = true;
    campo.after(previa);
    if (campo.form) campo.form.addEventListener("reset", function () {
      campo.fotoAjustada = null;
      previa.hidden = true;
    });
    campo.addEventListener("change", async function () {
      var escolhido = campo.files[0];
      campo.fotoAjustada = null;
      if (!escolhido) { previa.hidden = true; return; }
      var resultado = await ajustarFoto(escolhido, opcoes);
      if (!resultado) {
        campo.value = "";
        previa.hidden = true;
        return;
      }
      campo.fotoAjustada = resultado;
      try { // troca o arquivo do campo quando o navegador permite
        var transferencia = new DataTransfer();
        transferencia.items.add(resultado);
        campo.files = transferencia.files;
      } catch (e) { /* o envio usa campo.fotoAjustada */ }
      if (previa.src) URL.revokeObjectURL(previa.src);
      previa.src = URL.createObjectURL(resultado);
      previa.hidden = false;
    });
  }

  // Arquivo que deve ir no envio: o recortado, se houver.
  function fotoDoCampo(campo) {
    return (campo && (campo.fotoAjustada || campo.files[0])) || null;
  }

  window.ajustarFoto = ajustarFoto;
  window.ligarAjusteFoto = ligarAjusteFoto;
  window.fotoDoCampo = fotoDoCampo;
})();
