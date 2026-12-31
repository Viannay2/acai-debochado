// Conta do cliente (telefone + código). Token separado do painel da loja.
const dinheiro = (v) => "R$ " + Number(v).toFixed(2).replace(".", ",");

async function capi(rota, opcoes = {}) {
  const token = localStorage.getItem("cliente_token");
  opcoes.headers = { ...opcoes.headers };
  if (token) opcoes.headers.Authorization = "Bearer " + token;
  const r = await fetch(rota, opcoes);
  if (!r.ok) {
    const erro = await r.json().catch(() => ({}));
    alert(typeof erro.detail === "string" ? erro.detail : "Confira os dados");
    throw new Error(r.status);
  }
  return r.json();
}

function el(tag, texto = "", classe = "") {
  const e = document.createElement(tag);
  e.textContent = texto;
  if (classe) e.className = classe;
  return e;
}

// Repete um pedido antigo: busca os itens e monta o carrinho de novo,
// recalculando o preço pela regra atual da loja (cardapio.js completa).
async function repetirPedido(pedidoId) {
  const { itens } = await capi("/cliente/repetir/" + pedidoId);
  sessionStorage.setItem("repetir", JSON.stringify(itens));
  location.href = "cardapio.html";
}
