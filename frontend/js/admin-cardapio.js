function criar(tag, texto, acao) {
  const e = document.createElement(tag);
  e.textContent = texto;
  if (acao) e.onclick = async () => { await acao(); carregar(); };
  return e;
}

const dinheiro = (v) => "R$ " + Number(v).toFixed(2).replace(".", ",");
const numero = (t) => Number(t.replace(",", "."));
const mudar = (p, campos) => api("/produtos/" + p.id, json("PUT", { ...p, ...campos }));

async function editar(p) {
  const nome = prompt("Nome:", p.nome);
  if (nome === null) return;
  const descricao = prompt("Descrição:", p.descricao || "");
  if (descricao === null) return;
  const preco = prompt("Preço:", p.preco);
  if (preco === null) return;
  const tipo = prompt(
    "Tipo: simples, acai (montável) ou hamburguer:", p.tipo || "simples");
  if (tipo === null) return;
  const canal = prompt(
    "Onde vende: ambos, delivery ou presencial:", p.canal || "ambos");
  if (canal === null) return;
  let itens_gratis = p.itens_gratis, preco_extra = p.preco_extra;
  if (tipo === "acai") {
    const ig = prompt("Itens grátis neste tamanho (vazio = regra da loja, -1 = ilimitado):",
                      p.itens_gratis ?? "");
    if (ig === null) return;
    itens_gratis = ig === "" ? null : Number(ig);
    const pe = prompt("Preço do item extra neste tamanho (vazio = regra da loja):",
                      p.preco_extra ?? "");
    if (pe === null) return;
    preco_extra = pe === "" ? null : numero(pe);
  }
  await mudar(p, { nome, descricao, preco: numero(preco), tipo,
                   canal: canal.trim(), itens_gratis, preco_extra });
}

async function novoComplemento(p) {
  const nome = prompt("Nome do item:");
  if (!nome) return;
  const ajuda = p.tipo === "acai"
    ? "Grupo: meio, cima ou calda"
    : p.tipo === "hamburguer"
      ? "Grupo: ingrediente (já vem no lanche) ou extra (cobrado)"
      : "Grupo: acompanhamento";
  const grupo = prompt(ajuda, p.tipo === "acai" ? "cima"
                       : p.tipo === "hamburguer" ? "ingrediente" : "acompanhamento");
  if (grupo === null) return;
  const preco = prompt("Preço (0 = grátis / dentro do limite):", "0");
  if (preco === null) return;
  await api(`/produtos/${p.id}/complementos`,
            json("POST", { nome, preco: numero(preco), grupo: grupo.trim() }));
}

function botaoFoto(p) {
  const rotulo = criar("label", "Trocar foto: ");
  const campo = document.createElement("input");
  campo.type = "file";
  campo.accept = "image/jpeg,image/png,image/webp";
  campo.onchange = async () => {
    if (!campo.files[0]) return;
    const ajustada = await ajustarFoto(campo.files[0],
      { proporcao: 4 / 3, larguraSaida: 800, titulo: "Foto do produto" });
    campo.value = "";
    if (!ajustada) return;
    const dados = new FormData();
    dados.append("foto", ajustada);
    await api(`/produtos/${p.id}/foto`, { method: "PUT", body: dados });
    carregar();
  };
  rotulo.append(campo);
  return rotulo;
}

async function carregar() {
  const escolhida = categorias.value;
  const cats = await api("/categorias");
  categorias.replaceChildren(...cats.map(c => new Option(c.nome, c.id)));
  if (escolhida) categorias.value = escolhida;

  const blocos = cats.map(c => {
    const bloco = criar("section", "");
    bloco.append(
      criar("h3", "Categoria: " + c.nome),
      criar("button", "Renomear", async () => {
        const nome = prompt("Novo nome:", c.nome);
        if (nome) await api("/categorias/" + c.id, json("PUT", { nome }));
      }),
      criar("button", "Apagar categoria", async () => {
        if (confirm("Apagar " + c.nome + "?"))
          await api("/categorias/" + c.id, { method: "DELETE" });
      }));
    return bloco;
  });

  for (const p of await api("/produtos/todos")) {
    const bloco = criar("section", "");
    const img = document.createElement("img");
    img.src = p.foto_url;
    bloco.append(img, criar("h3", `${p.nome} - ${dinheiro(p.preco)}`),
      criar("p", (p.descricao || "") +
        (p.tipo && p.tipo !== "simples" ? ` [${p.tipo}]` : "") +
        " · " + ({ ambos: "🛵🏪 delivery + presencial",
                   delivery: "🛵 só delivery",
                   presencial: "🏪 só presencial" }[p.canal || "ambos"])));

    for (const c of await api(`/produtos/${p.id}/complementos`)) {
      bloco.append(criar("button", `${c.nome} [${c.grupo || "acompanhamento"}] (${dinheiro(c.preco)}) ✕`, async () => {
        if (confirm("Apagar " + c.nome + "?"))
          await api("/produtos/complementos/" + c.id, { method: "DELETE" });
      }));
    }

    const mover = document.createElement("select");
    cats.forEach(c => mover.add(new Option("Categoria: " + c.nome, c.id)));
    mover.value = p.categoria_id;
    mover.onchange = async () => {
      await mudar(p, { categoria_id: Number(mover.value) });
      carregar();
    };

    bloco.append(mover, botaoFoto(p),
      criar("button", "+ Complemento", () => novoComplemento(p)),
      criar("button", "Editar", () => editar(p)),
      criar("button", p.ativo ? "Desativar" : "Ativar", () => mudar(p, { ativo: !p.ativo })));
    blocos.push(bloco);
  }
  lista.replaceChildren(...blocos);
}

formCategoria.onsubmit = async (e) => {
  e.preventDefault();
  await api("/categorias", json("POST", Object.fromEntries(new FormData(formCategoria))));
  formCategoria.reset();
  carregar();
};

ligarAjusteFoto(formProduto.elements.foto,
  { proporcao: 4 / 3, larguraSaida: 800, titulo: "Foto do produto" });

formProduto.onsubmit = async (e) => {
  e.preventDefault();
  const dados = new FormData(formProduto);
  const foto = fotoDoCampo(formProduto.elements.foto);
  if (foto) dados.set("foto", foto);
  for (const campo of ["itens_gratis", "preco_extra"])
    if (!dados.get(campo)) dados.delete(campo);
  await api("/produtos", { method: "POST", body: dados });
  formProduto.reset();
  carregar();
};

carregar();
