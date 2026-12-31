// Lógica da área do entregador (fase 2).


let rastreio = null, ultimoEnvio = 0;

turno.onclick = async () => {
  if (rastreio !== null) {
    navigator.geolocation.clearWatch(rastreio);
    rastreio = null;
    await api("/localizacao", { method: "DELETE" });
    turno.textContent = "Iniciar turno (compartilha sua localização)";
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
    turno.textContent = "Iniciar turno (compartilha sua localização)";
    alert("Não consegui a localização. Permita o acesso no navegador.");
  }, { enableHighAccuracy: true });
  turno.textContent = "Encerrar turno (parar localização)";
};

function el(tag, texto) {
  const e = document.createElement(tag);
  e.textContent = texto;
  return e;
}

function link(texto, url) {
  const a = el("a", texto);
  a.href = url;
  a.target = "_blank";
  a.style.cssText = "display:block;padding:8px 0";
  return a;
}

async function carregar() {
  const pedidos = await api("/minhas-entregas");
  lista.replaceChildren(el("h2", `${pedidos.length} entrega(s)`), ...pedidos.map(p => {
    const bloco = el("section", "");
    const destino = encodeURIComponent(p.endereco);
    const botao = el("button", "Finalizar entrega");
    botao.onclick = async () => {
      if (!confirm("Entregou o pedido " + p.codigo + "?")) return;
      await api(`/minhas-entregas/${p.id}/finalizar`, { method: "PUT" });
      carregar();
    };
    const campo = el("input", "");
    campo.placeholder = "Mensagem p/ cliente...";
    campo.maxLength = 500;
    const enviar = el("button", "Enviar mensagem");
    enviar.onclick = async () => {
      if (!campo.value.trim()) return;
      await api(`/minhas-entregas/${p.id}/mensagens`,
                json("POST", { texto: campo.value.trim() }));
      campo.value = "";
      alert("Mensagem enviada!");
    };
    bloco.append(
      el("h3", "#" + p.codigo),
      el("p", `${p.cliente} (${p.telefone})`),
      el("p", p.endereco),
      ...p.itens.map(i => el("p", i)),
      el("p", `R$ ${p.total.toFixed(2)} - ${p.pagamento}. ${p.observacao}`),
      ...(p.gorjeta > 0 ? [el("p",
        `💛 Gorjeta p/ você: R$ ${p.gorjeta.toFixed(2)}` +
        (p.gorjeta_status === "na_entrega" ? " (receber na entrega)" :
         p.gorjeta_status === "confirmado" ? " (Pix confirmado)" :
         " (Pix aguardando confirmação da loja)"))] : []),
      link("Abrir no Waze", `https://waze.com/ul?q=${destino}&navigate=yes`),
      link("Abrir no Google Maps",
           `https://www.google.com/maps/dir/?api=1&destination=${destino}`),
      campo, enviar, botao);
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
  caixa.replaceChildren(el("h2", "Meu cadastro (o cliente vê na entrega)"));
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
  enviarFoto.onclick = async () => {
    if (!foto.files[0]) { alert("Escolha a foto primeiro"); return; }
    const dados = new FormData(); dados.append("foto", foto.files[0]);
    await api("/entregadores/meu-perfil/foto", { method: "PUT", body: dados });
    carregarPerfil();
  };
  caixa.append(tel, salvarTel, foto, enviarFoto);
}
carregarPerfil();
