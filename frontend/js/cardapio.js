let itens = JSON.parse(sessionStorage.getItem("carrinho") || "[]")
  .flatMap(i => Array.from({ length: i.quantidade }, () => ({ ...i, quantidade: 1 })));
const dinheiro = (v) => "R$ " + Number(v).toFixed(2).replace(".", ",");

document.head.insertAdjacentHTML("beforeend", `<style>
  .card input[type=checkbox] { appearance:none; width:20px; height:20px; padding:0;
    border:2px solid #ffd000; border-radius:50%; vertical-align:middle; }
  .card input[type=checkbox]:checked { background:#ffd000; }
  .unidade { border-top:1px solid #5b2a86; padding:8px 0; }
</style>`);

function el(tag, texto = "", classe = "") {
  const e = document.createElement(tag);
  e.textContent = texto;
  e.className = classe;
  return e;
}

function salvar() {
  const soma = itens.reduce((s, i) => s + i.preco, 0);
  total.textContent = "🛒 Seu pedido: " + dinheiro(soma);
  sessionStorage.setItem("carrinho", JSON.stringify(itens));
}

async function criarCard(p) {
  const card = el("div", "", "card");
  const img = el("img");
  img.src = p.foto_url;
  card.append(img, el("h3", p.nome), el("p", p.descricao),
              el("div", dinheiro(p.preco), "preco"));

  const complementos = await api(`/produtos/${p.id}/complementos`);
  const unidades = el("div");
  const menos = el("button", "−");
  const numero = el("span", "0");
  const mais = el("button", "+");
  const contador = el("div", "", "contador");
  contador.append(menos, numero, mais);
  card.append(contador, unidades);

  function desenhar() {
    const minhas = itens.filter(i => i.produto_id === p.id);
    numero.textContent = minhas.length;
    unidades.replaceChildren(...minhas.map((item, n) => {
      const bloco = el("div", "", "unidade");
      bloco.append(el("strong", `${p.nome} ${n + 1}`));

      complementos.forEach(comp => {
        const rotulo = el("label");
        const caixa = el("input");
        caixa.type = "checkbox";
        caixa.checked = item.complementos.includes(comp.id);
        const extra = Number(comp.preco) ? ` +${dinheiro(comp.preco)}` : "";
        rotulo.append(caixa, comp.nome + extra);
        caixa.onchange = () => {
          const ids = caixa.checked
            ? [...item.complementos, comp.id]
            : item.complementos.filter(id => id !== comp.id);
          const marcados = complementos.filter(c => ids.includes(c.id));
          item.complementos = marcados.map(c => c.id);
          item.nomes = marcados.map(c => c.nome);
          item.preco = marcados.reduce((s, c) => s + Number(c.preco), Number(p.preco));
          salvar();
        };
        bloco.append(rotulo);
      });

      const remover = el("button", "Remover este");
      remover.onclick = () => {
        itens.splice(itens.indexOf(item), 1);
        desenhar();
      };
      bloco.append(remover);
      return bloco;
    }));
    salvar();
  }

  mais.onclick = () => {
    itens.push({ produto_id: p.id, nome: p.nome, complementos: [], nomes: [],
                 preco: Number(p.preco), quantidade: 1 });
    desenhar();
  };

  menos.onclick = () => {
    const ultimo = itens.filter(i => i.produto_id === p.id).pop();
    if (!ultimo) return;
    itens.splice(itens.indexOf(ultimo), 1);
    desenhar();
  };

  desenhar();
  return card;
}

async function carregar() {
  const produtos = await api("/produtos");
  for (const c of await api("/categorias")) {
    const daCategoria = produtos.filter(p => p.categoria_id === c.id);
    if (!daCategoria.length) continue;
    const grade = el("div", "", "grade");
    lista.append(el("h2", c.nome), grade);
    for (const p of daCategoria) grade.append(await criarCard(p));
  }
  salvar();
}

obs.value = sessionStorage.getItem("obs") || "";
obs.oninput = () => sessionStorage.setItem("obs", obs.value);

continuar.onclick = () => {
  if (!itens.length) return alert("Adicione um produto");
  location.href = "confirmacao.html";
};

salvar();
carregar();