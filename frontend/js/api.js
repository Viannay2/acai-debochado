async function api(rota, opcoes = {}) {
  const token = sessionStorage.getItem("token");
  opcoes.headers = { ...opcoes.headers };
  if (token) opcoes.headers.Authorization = "Bearer " + token;
  const r = await fetch(rota, opcoes);
  if ((r.status === 401 || r.status === 403) && rota !== "/login") location.href = "/app/admin/login.html";
  if (!r.ok) {
    const erro = await r.json().catch(() => ({}));
    alert(typeof erro.detail === "string" ? erro.detail : "Confira os dados");
    throw new Error(r.status);
  }
  return r.json();
}

const json = (metodo, dados) => ({
  method: metodo,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(dados)
});
