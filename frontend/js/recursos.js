api("/loja/publica").then(loja => {
  aviso.textContent = !loja.aberta ? "🔴 Fechada no momento"
    : loja.pausada ? "🟡 " + (loja.aviso_pausa || "Pausados por alguns minutos")
    : "🟢 Aberta agora · entrega em " +
      ((loja.tempo_entrega && loja.tempo_entrega.texto) ||
       ("~" + (loja.tempo_estimado_min || 40) + " min"));
});

api("/recursos").then(r => { compartilhar.hidden = !r.compartilhar; });

compartilhar.onclick = () => {
  const texto = encodeURIComponent("Olha esse açaí! " + location.href);
  window.open("https://wa.me/?text=" + texto, "_blank");
};

api("/banners").then(banners => {
  banners.forEach(b => {
    const quadro = document.createElement("figure");
    quadro.style.cssText = "flex:0 0 100%;margin:0;scroll-snap-align:start";
    const img = document.createElement("img");
    img.src = b.foto_url;
    img.alt = b.titulo;
    const legenda = document.createElement("figcaption");
    legenda.textContent = b.titulo;
    quadro.append(img, legenda);
    carrossel.append(quadro);
  });
  let atual = 0;
  if (banners.length > 1) setInterval(() => {
    atual = (atual + 1) % banners.length;
    carrossel.scrollTo({ left: atual * carrossel.clientWidth, behavior: "smooth" });
  }, 4000);
});