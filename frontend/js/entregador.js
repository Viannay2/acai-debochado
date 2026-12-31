// Área do entregador: turno com GPS, entregas do momento e conversa.
// Visual no padrão roxo suave, botões grandes p/ usar na rua.

let rastreio = null, ultimoEnvio = 0;

function estadoTurno(ligado) {
  turno.textContent = ligado
    ? "⏹️ Encerrar turno (parar localização)"
    : "▶️ Iniciar turno (compartilha sua localização)";
  turno.classList.toggle("ligado", ligado);
  document.getElementById("estadoTurno").textContent = ligado
    ? "🟢 Turno ligado — a loja vê sua posição."
    : "Turno desligado — a loja não vê sua posição.";
}

turno.onclick = async () => {
  if (rastreio !== null) {
    navigator.geolocation.clearWatch(rastreio);
    rastreio = null;
    await api("/localizacao", { method: "DELETE" });
    estadoTurno(false);
    return;
  }
  rastreio = navigator.geolocation.watchPosition(({ coords }) => {
    if (Date.now() - ultimoEnvio < 15000) return;
    ultimoEnvio = Date.now();
    api("/localizacao", json("PUT", {
      latitude: coords.latitude, longitude: coords.longitude }));
  }, () => {
    navigator.geolocation.clearWatch(rastreio);
    rastreio = null;
    estadoTurno(false);
    alert("Não consegui a localização. Permita o acesso no navegador.");
  }, { enableHighAccuracy: true });
  estadoTurno(true);
};

function el(tag, texto, classe) {
  const e = document.createElement(tag);
  if (texto != null) e.textContent = texto;
  if (classe) e.className = classe;
  return e;
}
const reais = (v) => "R$ " + Number(v).toFixed(2).replace(".", ",");
const NOMES_PAGAMENTO = {
  dinheiro: "💵 Dinheiro — receber na entrega",
  pix_online: "Pix pelo site", pix_entrega: "Pix na entrega",
  debito_entrega: "💳 Débito na maquininha",
  credito_entrega: "💳 Crédito na maquininha",
};

async function carregar() {
  const pedidos = await api("/minhas-entregas");
  if (!pedidos.length) {
    lista.replaceChildren(Object.assign(
      el("p", "Nenhuma entrega agora. 🎉\nQuando a loja liberar um " +
              "pedido p/ você, ele aparece aqui."),
      { className: "vazio" }));
    return;
  }
  lista.replaceChildren(
    el("h2", `${pedidos.length} entrega(s) p/ você`),
    ...pedidos.map(p => {
      const bloco = el("section", "", "entrega");
      const destino = encodeURIComponent(p.endereco);
      const pago = p.pagamento_status === "confirmado";
      const pagamento = el("p",
        (pago ? "✅ Já pago — " : "") +
        (NOMES_PAGAMENTO[p.pagamento] || p.pagamento) +
        " · " + reais(p.total) +
        (p.observacao ? "\nObs: " + p.observacao : ""), "pagamento");
      const rotas = el("div", "", "rotas");
      const waze = el("a", "🧭 Waze");
      waze.href = `https://waze.com/ul?q=${destino}&navigate=yes`;
      waze.target = "_blank";
      const maps = el("a", "🗺️ Google Maps");
      maps.href = `https://www.google.com/maps/dir/?api=1&destination=${destino}`;
      maps.target = "_blank";
      rotas.append(waze, maps);

      const campo = el("input");
      campo.placeholder = "Mensagem p/ cliente...";
      campo.maxLength = 500;
      const enviar = el("button", "💬 Enviar mensagem", "secundario");
      enviar.onclick = async () => {
        if (!campo.value.trim()) return;
        await api(`/minhas-entregas/${p.id}/mensagens`,
                  json("POST", { texto: campo.value.trim() }));
        campo.value = "";
        alert("Mensagem enviada!");
      };
      const botao = el("button", "✅ Entreguei!", "finalizar");
      botao.onclick = async () => {
        if (!confirm("Entregou o pedido " + p.codigo + "?")) return;
        await api(`/minhas-entregas/${p.id}/finalizar`, { method: "PUT" });
        carregar();
      };
      bloco.append(
        el("h3", "#" + p.codigo + " · " + p.cliente),
        el("p", "📞 " + p.telefone),
        el("p", "📍 " + p.endereco, "endereco"),
        ...p.itens.map(i => el("p", i, "item")),
        pagamento,
        ...(p.gorjeta > 0 ? [el("p",
          `💛 Gorjeta p/ você: ${reais(p.gorjeta)}` +
          (p.gorjeta_status === "na_entrega" ? " (receber na entrega)"
           : p.gorjeta_status === "confirmado" ? " (Pix confirmado)"
           : " (Pix aguardando confirmação da loja)"), "gorjeta")] : []),
        rotas, campo, enviar, botao);
      return bloco;
    }));
}

carregar();
setInterval(carregar, 15000);

// Meu cadastro: foto e telefone que o cliente vê na entrega
async function carregarPerfil() {
  const caixa = document.getElementById("perfil");
  if (!caixa) return;
  const eu = await api("/entregadores/meu-perfil");
  caixa.replaceChildren(el("p",
    "O cliente vê seu nome e foto no acompanhamento; o telefone só " +
    "durante a entrega."));
  if (eu.foto_url) {
    const img = document.createElement("img");
    img.src = eu.foto_url; img.alt = eu.nome;
    img.style.cssText = "width:96px;height:96px;object-fit:cover;border-radius:50%";
    caixa.append(img);
  }
  const tel = document.createElement("input");
  tel.placeholder = "Meu telefone com DDD (só números)";
  tel.value = eu.telefone || ""; tel.inputMode = "numeric";
  const salvarTel = el("button", "Salvar telefone");
  salvarTel.onclick = async () => {
    await api("/entregadores/meu-perfil",
              json("PUT", { telefone: tel.value.trim() }));
    alert("Telefone salvo!");
  };
  const foto = document.createElement("input");
  foto.type = "file"; foto.accept = "image/jpeg,image/png,image/webp";
  const enviarFoto = el("button", eu.foto_url ? "Trocar minha foto" : "Enviar minha foto");
  ligarAjusteFoto(foto, { proporcao: 1, larguraSaida: 600,
    redondo: true, titulo: "Minha foto" });
  enviarFoto.onclick = async () => {
    if (!fotoDoCampo(foto)) { alert("Escolha a foto primeiro"); return; }
    const dados = new FormData(); dados.append("foto", fotoDoCampo(foto));
    await api("/entregadores/meu-perfil/foto", { method: "PUT", body: dados });
    carregarPerfil();
  };
  caixa.append(tel, salvarTel, foto, enviarFoto);
}
carregarPerfil();
