# Açaí Delivery

## Rodar no PC (Windows)

    cd backend
    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt
    python criar_admin.py
    uvicorn main:app --reload

- Loja e clientes: http://127.0.0.1:8000/app/
- Login: http://127.0.0.1:8000/app/admin/login.html
