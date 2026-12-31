// PDV — venda presencial (balcão/mesa). Mesmas regras de montagem
// do servidor (backend/routes/pedidos.py: montar_item).
let dados = null;
let comanda = [];  // {produto_id, nome, complementos, excluidos, detalhes, preco, quantidade}
let categoriaAtiva = null;

const dinheiro = (v) => "R$ " + Number(v).toFixed(2).replace(".", ",");
function el(tag, texto, classe) {
  const e = document.createElement(tag);
  if (texto != null) e.textContent = texto;
  if (classe) e.className = classe;
  return e;
}
const semAcento = (t) => (t || "").toLowerCase()
  .normalize("NFD").replace(/[\u0300-\u036f]/g, "");

function calcular(p, selecionados, excluidos) {
  const comps = p.complementos.filter(c => selecionados.includes(c.id));
  let preco = Number(p.preco);
  const partes = [];
  if (p.tipo === "acai") {
    const caldas = comps.filter(c => c.grupo === "calda");
    const meio = comps.filter(c => c.grupo === "meio");
    const cima = comps.filter(c => ["cima", "acompanhamento"].includes(c.grupo));
    const outros = comps.filter(c => ![...meio, ...cima, ...caldas].includes(c));
    const gratis = p.itens_gratis ?? dados.itens_gratis;
    const precoExtra = p.preco_extra ?? dados.preco_extra;
    const extras = gratis < 0 ? 0 : Math.max(meio.length + cima.length - gratis, 0);
    preco += Number(precoExtra) * extras;
    preco += [...caldas, ...outros].reduce((s, c) => s + Number(c.preco), 0);
    if (meio.length) partes.push("No meio: " + meio.map(c => c.nome).join(", "));
    if (cima.length) partes.push("Em cima: " + cima.map(c => c.nome).join(", "));
    partes.push("Calda: " + (caldas.length ? caldas[0].nome : "sem calda"));
    if (outros.length) partes.push(outros.map(c => c.nome).join(", "));
    if (extras) partes.push(`(${extras} item(ns) extra(s))`);
  } else if (p.tipo === "hamburguer") {
    const sem = p.complementos.filter(c => excluidos.includes(c.id));
    const extras = comps.filter(c => c.grupo === "extra");
    const outros = comps.filter(c => !["extra", "ingrediente"].includes(c.grupo));
    preco += [...extras, ...outros].reduce((s, c) => s + Number(c.preco), 0);
    partes.push(sem.length ? "Sem: " + sem.map(c => c.nome).join(", ") : "Completo");
    if (extras.length) partes.push("Extra: " + extras.map(c => c.nome).join(", "));
    if (outros.length) partes.push(outros.map(c => c.nome).join(", "));
  } else {
    preco += comps.reduce((s, c) => s + Number(c.preco), 0);
    if (comps.length) partes.push(comps.map(c => c.nome).join(", "));
  }
  return { preco, detalhes: partes.join(" | ") };
}

function adicionar(p, selecionados, excluidos) {
  const { preco, detalhes } = calcular(p, selecionados, excluidos);
  const igual = comanda.find(i => i.produto_id === p.id
    && JSON.stringify(i.complementos) === JSON.stringify(selecionados)
    && JSON.stringify(i.excluidos) === JSON.stringify(excluidos));
  if (igual) igual.quantidade++;
  else comanda.push({ produto_id: p.id, nome: p.nome,
                      complementos: selecionados, excluidos,
                      detalhes, preco, quantidade: 1 });
  desenharComanda();
}

// Janela de montar (mesmo desenho do cardápio do cliente)
function abrirMontagem(p) {
  const selecionados = new Set(), excluidos = new Set();
  janela.replaceChildren(el("h2", p.nome), el("p", p.descricao || "", "dica"));
  const precoBox = el("div", "", "");
  precoBox.id = "precoMontagem";
  const atualizar = () => {
    precoBox.textContent = dinheiro(
      calcular(p, [...selecionados], [...excluidos]).preco);
  };
  function grupo(titulo, dica, comps, tipo) {
    if (!comps.length) return;
    janela.append(el("h3", titulo));
    if (dica) janela.append(el("p", dica, "dica"));
    if (tipo === "calda") {
      const rotulo = el("label");
      const radio = el("input");
      radio.type = "radio"; radio.name = "calda"; radio.checked = true;
      radio.onchange = () => {
        comps.forEach(c => selecionados.delete(c.id)); atualizar();
      };
      rotulo.append(radio, "Sem calda");
      janela.append(rotulo);
    }
    comps.forEach(c => {
      const rotulo = el("label");
      const caixa = el("input");
      if (tipo === "calda") {
        caixa.type = "radio"; caixa.name = "calda";
        caixa.onchange = () => {
          comps.forEach(x => selecionados.delete(x.id));
          selecionados.add(c.id); atualizar();
        };
      } else if (tipo === "ingrediente") {
        caixa.type = "checkbox"; caixa.checked = true;
        caixa.onchange = () => {
          caixa.checked ? excluidos.delete(c.id) : excluidos.add(c.id);
          atualizar();
        };
      } else {
        caixa.type = "checkbox";
        caixa.onchange = () => {
          caixa.checked ? selecionados.add(c.id) : selecionados.delete(c.id);
          atualizar();
        };
      }
      rotulo.append(caixa, c.nome);
      if (Number(c.preco)) rotulo.append(el("span", "+" + dinheiro(c.preco), "valor"));
      janela.append(rotulo);
    });
  }
  if (p.tipo === "acai") {
    const gratis = p.itens_gratis ?? dados.itens_gratis;
    const precoExtra = p.preco_extra ?? dados.preco_extra;
    grupo("No meio", gratis < 0 ? "Itens ilimitados, sem custo extra."
          : `${gratis} itens grátis; a mais custa ${dinheiro(precoExtra)}.`,
          p.complementos.filter(c => c.grupo === "meio"), "check");
    grupo("Em cima", "", p.complementos.filter(
      c => ["cima", "acompanhamento"].includes(c.grupo)), "check");
    grupo("Calda (escolha 1)", "",
          p.complementos.filter(c => c.grupo === "calda"), "calda");
    grupo("Outros", "", p.complementos.filter(
      c => !["meio", "cima", "acompanhamento", "calda"].includes(c.grupo)), "check");
  } else if (p.tipo === "hamburguer") {
    grupo("Ingredientes (já vem completo)", "Desmarque o que o cliente não quer.",
          p.complementos.filter(c => c.grupo === "ingrediente"), "ingrediente");
    grupo("Adicionar extra", "",
          p.complementos.filter(c => c.grupo === "extra"), "check");
    grupo("Outros", "", p.complementos.filter(
      c => !["ingrediente", "extra"].includes(c.grupo)), "check");
  } else {
    grupo("Complementos", "", p.complementos, "check");
  }
  const rodape = el("div", "", "rodape");
  const cancelar = el("button", "Voltar", "secundario");
  cancelar.onclick = () => { veu.hidden = true; };
  const confirmar = el("button", "Adicionar à comanda");
  confirmar.onclick = () => {
    adicionar(p, [...selecionados], [...excluidos]);
    veu.hidden = true;
  };
  rodape.append(cancelar, precoBox, confirmar);
  janela.append(rodape);
  atualizar();
  veu.hidden = false;
  janela.scrollTop = 0;
}
veu.onclick = (e) => { if (e.target === veu) veu.hidden = true; };

function tocar(p) {
  const podeMontar = p.tipo === "acai" ? dados.montar_acai
    : p.tipo === "hamburguer" ? dados.montar_hamburguer : true;
  if (podeMontar && p.complementos.length) abrirMontagem(p);
  else adicionar(p, [], []);
}

function botaoItem(p) {
  const b = el("button", "", "item-pdv");
  b.append(el("b", p.nome),
           el("span", dinheiro(p.preco), "preco-pdv"),
           el("span", p.canal === "presencial" ? "🏪 só presencial"
                      : "🛵🏪 delivery + presencial", "canal"));
  b.onclick = () => tocar(p);
  return b;
}

function desenharItens() {
  const termo = semAcento(buscaPdv.value.trim());
  const visiveis = dados.produtos.filter(p =>
    (categoriaAtiva === null || p.categoria_id === categoriaAtiva)
    && semAcento(p.nome + " " + (p.descricao || "")).includes(termo));
  const grade = el("div", "", "grade-pdv");
  grade.append(...visiveis.map(botaoItem));
  itensPdv.replaceChildren(...(visiveis.length ? [grade]
    : [Object.assign(el("p", "Nenhum item encontrado. 🔎"),
                     { className: "vazio" })]));
  // Mais vendidos só sem busca, p/ toque rápido no balcão
  const mais = dados.mais_vendidos
    .map(id => dados.produtos.find(p => p.id === id)).filter(Boolean);
  if (mais.length && !termo) {
    const gradeMais = el("div", "", "grade-pdv");
    gradeMais.append(...mais.map(botaoItem));
    maisVendidos.replaceChildren(el("h2", "⭐ Mais vendidos"), gradeMais);
  } else {
    maisVendidos.replaceChildren();
  }
}

function desenharComanda() {
  if (!comanda.length) {
    linhasComanda.replaceChildren(Object.assign(
      el("p", "Comanda vazia — toque num item acima."), { className: "vazio" }));
  } else {
    linhasComanda.replaceChildren(...comanda.map((i, indice) => {
      const linha = el("div", "", "linha-comanda");
      const desc = el("div", "", "desc");
      desc.append(el("b", `${i.quantidade}x ${i.nome}`),
                  ...(i.detalhes ? [el("div", i.detalhes)] : []),
                  el("div", dinheiro(i.preco * i.quantidade)));
      const menos = el("button", "−", "secundario");
      menos.onclick = () => {
        if (--i.quantidade <= 0) comanda.splice(indice, 1);
        desenharComanda();
      };
      const mais = el("button", "+");
      mais.onclick = () => { i.quantidade++; desenharComanda(); };
      linha.append(desc, menos, mais);
      return linha;
    }));
  }
  const total = comanda.reduce((s, i) => s + i.preco * i.quantidade, 0);
  totalPdv.textContent = dinheiro(total);
}

async function carregar() {
  dados = await api("/painel/pdv/produtos");
  const chips = [[null, "Todos"],
                 ...dados.categorias.map(c => [c.id, c.nome])];
  catsPdv.replaceChildren(...chips.map(([id, nome]) => {
    const b = el("button", nome);
    b.className = id === categoriaAtiva ? "ativa" : "";
    b.onclick = () => { categoriaAtiva = id; carregarChips(); desenharItens(); };
    return b;
  }));
  function carregarChips() {
    [...catsPdv.children].forEach((b, i) =>
      b.className = chips[i][0] === categoriaAtiva ? "ativa" : "");
  }
  const pg = dados.pagamentos;
  const opcoes = [
    ["dinheiro", "💵 Dinheiro", pg.dinheiro],
    ["pix_entrega", "Pix na loja", pg.pix],
    ["pix_online", "Pix pelo site (QR com valor)", pg.pix_online],
    ["debito_entrega", "💳 Débito na maquininha", pg.debito_entrega],
    ["credito_entrega", "💳 Crédito na maquininha", pg.credito_entrega],
  ].filter(([, , aceita]) => aceita);
  formaPagamento.replaceChildren(
    ...opcoes.map(([valor, rotulo]) => new Option(rotulo, valor)));
  formaPagamento.onchange = () => {
    trocoPara.hidden = formaPagamento.value !== "dinheiro";
  };
  formaPagamento.onchange();
  desenharItens();
  desenharComanda();
}

buscaPdv.oninput = desenharItens;

fecharVenda.onclick = async () => {
  if (!comanda.length) return alert("Adicione um item à comanda");
  fecharVenda.disabled = true;
  try {
    const r = await api("/painel/pdv/venda", json("POST", {
      identificacao: identificacao.value.trim(),
      forma_pagamento: formaPagamento.value,
      troco_para: formaPagamento.value === "dinheiro" && trocoPara.value
        ? Number(trocoPara.value) : null,
      observacao: obsPdv.value.trim(),
      itens: comanda.map(i => ({ produto_id: i.produto_id,
                                 complementos: i.complementos,
                                 excluidos: i.excluidos,
                                 quantidade: i.quantidade })),
    }));
    const partes = [el("div",
      `✅ Venda #${r.codigo} registrada — ${dinheiro(r.total)}` +
      (r.troco != null ? ` · troco ${dinheiro(r.troco)}` : ""))];
    if (r.pix) {
      partes.push(el("div", "Mostre o QR p/ o cliente pagar o Pix:"));
      const qr = el("div");
      qr.innerHTML = r.pix.qr_svg;
      const copia = el("input");
      copia.value = r.pix.copia_e_cola;
      copia.readOnly = true;
      partes.push(qr, copia);
    }
    const imprimir = el("button", "🖨️ Imprimir comanda");
    const venda = { codigo: r.codigo, canal: "presencial",
      identificacao: identificacao.value.trim(),
      itens: comanda.map(i => ({ ...i })), total: r.total,
      forma_pagamento: formaPagamento.value,
      troco_para: formaPagamento.value === "dinheiro" && trocoPara.value
        ? Number(trocoPara.value) : null,
      observacao: obsPdv.value.trim() };
    imprimir.onclick = () => imprimirComanda(
      venda, dados.largura_impressora, dados.nome_loja);
    partes.push(imprimir);
    sucesso.replaceChildren(...partes);
    sucesso.hidden = false;
    comanda = [];
    identificacao.value = obsPdv.value = trocoPara.value = "";
    desenharComanda();
    sucesso.scrollIntoView({ behavior: "smooth" });
  } finally {
    fecharVenda.disabled = false;
  }
};

carregar().catch(() => {
  itensPdv.replaceChildren(Object.assign(
    el("p", "Não consegui abrir o PDV. Confira se a venda presencial " +
            "está ligada em Recursos."),
    { className: "vazio" }));
});
