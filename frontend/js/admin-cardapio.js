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
  await mudar(p, { nome, descricao, preco: numero(preco) });
}

async function novoComplemento(p) {
  const nome = prompt("Nome do complemento:");
  if (!nome) return;
  const preco = prompt("Preço (0 = grátis):", "0");
  if (preco === null) return;
  await api(`/produtos/${p.id}/complementos`, json("POST", { nome, preco: numero(preco) }));
}

function botaoFoto(p) {
  const rotulo = criar("label", "Trocar foto: ");
  const campo = document.createElement("input");
  campo.type = "file";
  campo.accept = "image/jpeg,image/png,image/webp";
  campo.onchange = async () => {
    const dados = new FormData();
    dados.append("foto", campo.files[0]);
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
    bloco.append(img, criar("h3", `${p.nome} - ${dinheiro(p.preco)}`), criar("p", p.descricao));

    for (const c of await api(`/produtos/${p.id}/complementos`)) {
      bloco.append(criar("button", `${c.nome} (${dinheiro(c.preco)}) ✕`, async () => {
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

formProduto.onsubmit = async (e) => {
  e.preventDefault();
  await api("/produtos", { method: "POST", body: new FormData(formProduto) });
  formProduto.reset();
  carregar();
};

carregar();
