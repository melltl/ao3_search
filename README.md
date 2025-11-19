# AO3 Recommender (Streamlit)

Aplicação simples em Streamlit que recebe um pedido em linguagem natural e retorna links de fanfics do Archive of Our Own (AO3) compatíveis, usando a API da OpenAI para extrair critérios de busca e scraping do AO3 para encontrar trabalhos.

Pré-requisitos
- Python 3.9+
- Variável de ambiente `OPENAI_API_KEY` configurada com sua chave da OpenAI

Instalação

1. Crie e ative um ambiente virtual (recomendado)

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

2. Configure a variável de ambiente (exemplo Windows PowerShell):

```powershell
$env:OPENAI_API_KEY = "sk-..."
```

Execução

```powershell
streamlit run streamlit_app.py
```

Observações
- A raspagem do AO3 é best-effort e pode quebrar se o site mudar o HTML. Respeite robots.txt e use com moderação.
- O app depende de conectividade com a OpenAI; sem chave válida os endpoints falharão.

Playwright (fallback para 403)
- Para lidar com bloqueios (403) o scraper tem um fallback que usa Playwright (navegador headless).
- Para instalar e configurar Playwright localmente:

```powershell
pip install playwright
python -m playwright install
```

Após isso, o scraper usará automaticamente o fallback quando necessário.
