// Cardápio moderno: busca, categorias fixas, montar açaí/hambúrguer.
let itens = JSON.parse(sessionStorage.getItem("carrinho") || "[]")
  .flatMap(i => Array.from({ length: i.quantidade || 1 },
                           () => ({ ...i, quantidade: 1 })));
let loja = { itens_gratis: 5, preco_extra: 2 };
let recursos = { montar_acai: true, montar_hamburguer: true };
const produtosPorId = {};
const complementosPorProduto = {};

function salvar() {
  const soma = itens.reduce((s, i) => s + i.preco, 0);
  total.textContent = "🛒 " + dinheiro(soma);
  sessionStorage.setItem("carrinho", JSON.stringify(itens));
  document.querySelectorAll("[data-contador]").forEach(span => {
    span.textContent = itens.filter(i => i.produto_id == span.dataset.contador).length;
  });
}

// Mesma regra do servidor (backend/routes/pedidos.py: montar_item)
function calcular(p, complementos, selecionados, excluidos) {
  const comps = complementos.filter(c => selecionados.includes(c.id));
  let preco = Number(p.preco);
  const partes = [];
  if (p.tipo === "acai") {
    const caldas = comps.filter(c => c.grupo === "calda");
    const meio = comps.filter(c => c.grupo === "meio");
    const cima = comps.filter(c => ["cima", "acompanhamento"].includes(c.grupo));
    const outros = comps.filter(c => ![...meio, ...cima, ...caldas].includes(c));
    const gratis = p.itens_gratis ?? loja.itens_gratis;
    const precoExtra = p.preco_extra ?? loja.preco_extra;
    const extras = gratis < 0 ? 0 : Math.max(meio.length + cima.length - gratis, 0);
    preco += Number(precoExtra) * extras;
    preco += [...caldas, ...outros].reduce((s, c) => s + Number(c.preco), 0);
    if (meio.length) partes.push("No meio: " + meio.map(c => c.nome).join(", "));
    if (cima.length) partes.push("Em cima: " + cima.map(c => c.nome).join(", "));
    partes.push("Calda: " + (caldas.length ? caldas[0].nome : "sem calda"));
    if (outros.length) partes.push(outros.map(c => c.nome).join(", "));
    if (extras) partes.push(`(${extras} item(ns) extra(s))`);
  } else if (p.tipo === "hamburguer") {
    const sem = complementos.filter(c => excluidos.includes(c.id));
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
  const { preco, detalhes } = calcular(
    p, complementosPorProduto[p.id], selecionados, excluidos);
  itens.push({ produto_id: p.id, nome: p.nome, complementos: selecionados,
               excluidos, nomes: detalhes ? [detalhes] : [],
               preco, quantidade: 1 });
  salvar();
}

// ---------- janela de montar ----------
function abrirMontagem(p) {
  const complementos = complementosPorProduto[p.id];
  const selecionados = new Set();
  const excluidos = new Set();
  janela.replaceChildren(el("h2", p.nome), el("p", p.descricao || "", "dica"));

  const precoBox = el("div", "", "");
  precoBox.id = "precoMontagem";
  function atualizar() {
    const { preco } = calcular(p, complementos, [...selecionados], [...excluidos]);
    precoBox.textContent = dinheiro(preco);
  }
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
        caixa.type = "checkbox"; caixa.checked = true;  // completo por padrão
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
    const gratis = p.itens_gratis ?? loja.itens_gratis;
    const precoExtra = p.preco_extra ?? loja.preco_extra;
    const regra = gratis < 0
      ? "Pode colocar quantos itens quiser, sem custo extra."
      : `${gratis} itens grátis; cada item a mais custa ${dinheiro(precoExtra)}.`;
    grupo("No meio", regra, complementos.filter(c => c.grupo === "meio"), "check");
    grupo("Em cima", "", complementos.filter(
      c => ["cima", "acompanhamento"].includes(c.grupo)), "check");
    grupo("Calda (escolha 1)", "", complementos.filter(c => c.grupo === "calda"), "calda");
    grupo("Outros", "", complementos.filter(
      c => !["meio", "cima", "acompanhamento", "calda"].includes(c.grupo)), "check");
  } else if (p.tipo === "hamburguer") {
    grupo("Ingredientes (já vem completo)",
          "Desmarque o que você não quer.",
          complementos.filter(c => c.grupo === "ingrediente"), "ingrediente");
    grupo("Adicionar extra", "",
          complementos.filter(c => c.grupo === "extra"), "check");
    grupo("Outros", "", complementos.filter(
      c => !["ingrediente", "extra"].includes(c.grupo)), "check");
  } else {
    grupo("Complementos", "", complementos, "check");
  }

  const rodape = el("div", "", "rodape");
  const cancelar = el("button", "Voltar", "secundario");
  cancelar.onclick = () => { veu.hidden = true; };
  const confirmar = el("button", "Adicionar");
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

// ---------- cartões ----------
function criarCard(p) {
  const card = el("div", "", "card");
  card.dataset.nome = (p.nome + " " + (p.descricao || "")).toLowerCase();
  const img = el("img");
  img.src = p.foto_url;
  img.alt = p.nome;
  const acoes = el("div", "", "acoes");
  const menos = el("button", "−", "secundario");
  const numero = el("span", "0");
  numero.dataset.contador = p.id;
  const podeMontar = p.tipo === "acai" ? recursos.montar_acai
    : p.tipo === "hamburguer" ? recursos.montar_hamburguer : true;
  const montar = el("button",
    podeMontar && ["acai", "hamburguer"].includes(p.tipo)
      ? "Montar" : "Adicionar", "montar");
  montar.onclick = () => {
    if (podeMontar && complementosPorProduto[p.id].length) abrirMontagem(p);
    else adicionar(p, [], []);
  };
  menos.onclick = () => {
    const ultimo = itens.filter(i => i.produto_id === p.id).pop();
    if (!ultimo) return;
    itens.splice(itens.indexOf(ultimo), 1);
    salvar();
  };
  acoes.append(menos, numero, montar);
  card.append(img, el("h3", p.nome), el("p", p.descricao || ""),
              el("div", dinheiro(p.preco), "preco"), acoes);
  return card;
}

async function carregar() {
  loja = await api("/loja/publica");
  recursos = await api("/recursos").catch(() => recursos);
  const produtos = await api("/produtos");
  await Promise.all(produtos.map(async p => {
    produtosPorId[p.id] = p;
    complementosPorProduto[p.id] = await api(`/produtos/${p.id}/complementos`);
  }));
  for (const c of await api("/categorias")) {
    const daCategoria = produtos.filter(p => p.categoria_id === c.id);
    if (!daCategoria.length) continue;
    const grade = el("div", "", "grade");
    const titulo = el("h2", c.nome);
    titulo.id = "cat-" + c.id;
    lista.append(titulo, grade);
    const chip = el("button", c.nome);
    chip.onclick = () => {
      document.querySelectorAll("#categorias button")
        .forEach(b => b.classList.remove("ativa"));
      chip.classList.add("ativa");
      titulo.scrollIntoView({ behavior: "smooth" });
    };
    categorias.append(chip);
    daCategoria.forEach(p => grade.append(criarCard(p)));
  }
  // Repetir pedido antigo (veio da conta do cliente)
  const repetir = JSON.parse(sessionStorage.getItem("repetir") || "null");
  if (repetir) {
    sessionStorage.removeItem("repetir");
    itens = [];
    repetir.forEach(i => {
      const p = produtosPorId[i.produto_id];
      if (!p) return;
      for (let n = 0; n < (i.quantidade || 1); n++)
        adicionar(p, i.complementos || [], i.excluidos || []);
    });
    if (itens.length) alert("Seu pedido anterior está no carrinho. Confira e finalize!");
  }
  salvar();
}

busca.oninput = () => {
  const termo = busca.value.trim().toLowerCase();
  document.querySelectorAll(".card").forEach(card =>
    card.style.display = card.dataset.nome.includes(termo) ? "" : "none");
  document.querySelectorAll("#lista h2").forEach(h2 => {
    const grade = h2.nextElementSibling;
    const visivel = [...grade.children].some(c => c.style.display !== "none");
    h2.style.display = visivel ? "" : "none";
    grade.style.display = visivel ? "" : "none";
  });
};

obs.value = sessionStorage.getItem("obs") || "";
obs.oninput = () => sessionStorage.setItem("obs", obs.value);

continuar.onclick = () => {
  if (!itens.length) return alert("Adicione um produto");
  location.href = "confirmacao.html";
};

salvar();
carregar();
