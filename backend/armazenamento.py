import os
from urllib.request import Request, urlopen

def guardar(nome, conteudo, tipo):
    url = os.getenv("SUPABASE_URL", "").rstrip("/")
    chave = os.getenv("SUPABASE_KEY")
    if not url or not chave:  # testes no PC
        os.makedirs("fotos", exist_ok=True)
        with open(f"fotos/{nome}", "wb") as f:
            f.write(conteudo)
        return f"/fotos/{nome}"
    pedido = Request(f"{url}/storage/v1/object/fotos/{nome}", data=conteudo,
                     method="POST", headers={"apikey": chave,
                     "Authorization": f"Bearer {chave}", "Content-Type": tipo})
    urlopen(pedido, timeout=30).close()
    return f"{url}/storage/v1/object/public/fotos/{nome}"
