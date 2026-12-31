// Comanda p/ impressora térmica (58/80mm) pela janela de impressão
// do navegador — é o caminho real sem instalar nada: a impressora
// (USB ou rede) instalada no computador da loja, como padrão,
// recebe a comanda. Não há integração direta navegador->impressora.
const NOMES_PAGAMENTO_COMANDA = {
  dinheiro: "Dinheiro", pix_online: "Pix pelo site",
  pix_entrega: "Pix", debito_entrega: "Débito",
  credito_entrega: "Crédito",
};

function textoComanda(p, nomeLoja) {
  const reais = (v) => "R$ " + Number(v).toFixed(2).replace(".", ",");
  const hora = p.criado_em
    ? new Date(p.criado_em).toLocaleString("pt-BR")
    : new Date().toLocaleString("pt-BR");
  const linhas = [
    (nomeLoja || "Açaí Debochado").toUpperCase(),
    "COMANDA #" + p.codigo,
    hora,
    "-".repeat(32),
  ];
  if (p.canal === "presencial") {
    linhas.push("🏪 PRESENCIAL" +
      (p.identificacao ? " · " + p.identificacao : ""));
  } else {
    linhas.push("🛵 DELIVERY");
    if (p.cliente) linhas.push(p.cliente +
      (p.telefone ? " (" + p.telefone + ")" : ""));
    if (p.endereco) linhas.push(p.endereco);
  }
  linhas.push("-".repeat(32));
  (p.itens || []).forEach(i => linhas.push(
    typeof i === "string" ? i
      : `${i.quantidade}x ${i.nome}` +
        (i.detalhes ? `\n   ${i.detalhes}` : "") +
        `\n   ${reais(i.preco * i.quantidade)}`));
  linhas.push("-".repeat(32));
  if (p.taxa_entrega) linhas.push("Taxa de entrega: " + reais(p.taxa_entrega));
  linhas.push("TOTAL: " + reais(p.total));
  linhas.push("Pagamento: " +
    (NOMES_PAGAMENTO_COMANDA[p.pagamento || p.forma_pagamento]
     || p.pagamento || p.forma_pagamento || ""));
  if (p.troco_para)
    linhas.push(`Troco para ${reais(p.troco_para)}` +
                ` (devolver ${reais(p.troco_para - p.total)})`);
  if (p.gorjeta > 0) linhas.push("Gorjeta motoboy: " + reais(p.gorjeta));
  if (p.observacao) linhas.push("Obs: " + p.observacao);
  if (p.agendado)
    linhas.push("⏰ AGENDADO: " + new Date(p.agendado).toLocaleString("pt-BR"));
  return linhas.join("\n");
}

function imprimirComanda(p, larguraMm, nomeLoja) {
  const largura = Number(larguraMm) === 58 ? 58 : 80;
  const texto = textoComanda(p, nomeLoja)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;");
  const quadro = document.createElement("iframe");
  quadro.style.cssText = "position:fixed;right:0;bottom:0;width:0;height:0;border:0";
  document.body.append(quadro);
  const doc = quadro.contentWindow.document;
  doc.open();
  doc.write(`<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    @page { size:${largura}mm auto; margin:2mm; }
    body { width:${largura - 4}mm; margin:0; font-family:'Courier New',monospace;
           font-size:${largura === 58 ? 11 : 13}px; line-height:1.35; }
    pre { white-space:pre-wrap; word-break:break-word; margin:0;
          font-family:inherit; }
  </style></head><body><pre>${texto}</pre></body></html>`);
  doc.close();
  quadro.contentWindow.focus();
  quadro.contentWindow.print();
  setTimeout(() => quadro.remove(), 60000);
}
