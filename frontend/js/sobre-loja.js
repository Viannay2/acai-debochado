// Seção "Sobre a loja": só mostra os dados da empresa preenchidos.
(async () => {
  const caixa = document.getElementById("sobreLoja");
  if (!caixa) return;
  try {
    const recursos = await api("/recursos").catch(() => ({}));
    if (recursos.sobre_loja === false) return;
    const loja = await api("/loja/publica");
    const e = loja.empresa || {};
    const linhas = [];
    const add = (rotulo, valor) => { if (valor) linhas.push([rotulo, valor]); };
    add("", e.nome_fantasia);
    add("Razão social: ", e.razao_social);
    add("CNPJ: ", e.cnpj);
    add("📍 ", e.endereco);
    add("☎️ ", e.telefone);
    add("✉️ ", e.email);
    add("🕐 ", e.horario);
    // Grade de horários já existente (Configurações → Horários)
    try {
      const h = await api("/horarios");
      const dias = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"];
      const grade = (h.horarios || [])
        .sort((a, b) => a.dia - b.dia)
        .map(x => `${dias[x.dia]} ${x.abre}–${x.fecha}`).join(" · ");
      if (grade && !e.horario) add("🕐 ", grade);
    } catch { /* sem grade, segue só com o texto */ }
    if (!linhas.length) return;
    const titulo = document.createElement("h2");
    titulo.textContent = "Sobre a loja";
    caixa.append(titulo, ...linhas.map(([rotulo, valor]) => {
      const p = document.createElement("p");
      p.textContent = rotulo + valor;
      return p;
    }));
    if (e.whatsapp) {
      const a = document.createElement("a");
      a.href = "https://wa.me/55" + e.whatsapp;
      a.textContent = "💬 WhatsApp da loja";
      caixa.append(a);
    }
  } catch { /* página segue sem a seção */ }
})();
